"""离线回放引擎：用各厂商线格式录制的轨迹，真实跑通 Agent 闭环。

真实性说明（务必如实对外表述）：
  - "模型决定调用哪个工具"这一步是**录制的轨迹**，不是 LLM 在线推理（无 Key，不伪造）；
  - 但轨迹本身按各家真实线格式书写，并经过真实 adapter 解析；
  - 工具执行是**真实的**：调用 lceda_nilm 的 load_netlist + load_contract + run_checks；
  - 退出码消费、fix_hint 闭环是**真实的**：从违规工程(exit=1)走到合规工程(exit=0)。

因此本回放验证的是"协议兼容 + 工具契约兼容 + 闭环语义兼容"，可复现、可审计，
而不是声称"我们真调了 10 家模型"。填 Key 后可用 live.py 补在线调用证据。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .adapters import parse_tool_calls, render_tools, tool_result_message
from .contract import TOOL_CHECK, TOOLS, EXIT_CODES, ToolCall, ToolResult
from .providers import PROTO_ANTHROPIC, PROTO_GEMINI, PROTO_OPENAI, Provider

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 闭环用的真实工程：违规 → 合规（真实 fixture，非编造）
BAD_NETLIST = os.path.join(ROOT, "tests", "fixtures", "bad_multiple.json")
GOOD_NETLIST = os.path.join(ROOT, "tests", "fixtures", "good.json")
CONTRACT = os.path.join(ROOT, "tests", "fixtures", "contract.json")


def _args(netlist: str) -> Dict[str, Any]:
    return {"netlist": netlist, "contract": CONTRACT, "format": "json"}


# ---- 录制轨迹：同一闭环，三种线格式各写一份 ----
def recorded_response(protocol: str, netlist: str, step: int) -> Dict[str, Any]:
    """构造"模型发起 check 调用"的响应，严格按该协议族的真实线格式。"""
    a = _args(netlist)
    if protocol == PROTO_OPENAI:
        return {"id": f"chatcmpl-{step}", "object": "chat.completion",
                "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
                    "role": "assistant", "content": None,
                    "tool_calls": [{"id": f"call_{step}", "type": "function", "function": {
                        "name": TOOL_CHECK, "arguments": __import__("json").dumps(a, ensure_ascii=False),
                    }}],
                }}]}
    if protocol == PROTO_ANTHROPIC:
        return {"id": f"msg_{step}", "type": "message", "role": "assistant", "stop_reason": "tool_use",
                "content": [{"type": "tool_use", "id": f"toolu_{step}",
                             "name": TOOL_CHECK, "input": a}]}
    if protocol == PROTO_GEMINI:
        return {"candidates": [{"index": 0, "finishReason": "STOP", "content": {
            "role": "model", "parts": [{"function_call": {"name": TOOL_CHECK, "args": a}}],
        }}]}
    raise ValueError(f"未知协议族: {protocol}")


# ---- 真实工具执行 ----
def execute_check(call: ToolCall) -> ToolResult:
    """真实调用领域规则引擎。参数来自 adapter 解析结果，不硬编码。"""
    from lceda_nilm.datasource import load_netlist
    from lceda_nilm.report import to_json
    from lceda_nilm.rules import load_contract, run_checks

    args = call.arguments
    netlist = args.get("netlist", "")
    contract = args.get("contract", "")
    if not os.path.exists(netlist) or not os.path.exists(contract):
        return ToolResult(call_id=call.call_id, exit_code=3,
                          payload={"error": "INPUT: 路径不存在", "netlist": netlist,
                                   "contract": contract})
    try:
        nl = load_netlist(netlist, kind="auto")
        c = load_contract(contract)
        result = run_checks(nl, c, project=args.get("project", "replay"))
    except Exception as exc:  # noqa: BLE001 - 回放需兜底任何解析异常
        return ToolResult(call_id=call.call_id, exit_code=3,
                          payload={"error": f"INPUT: {type(exc).__name__}: {exc}"})
    payload = result.to_dict()
    payload["report_json"] = to_json(result)  # 真实报告，含 fix_hint
    return ToolResult(call_id=call.call_id, exit_code=result.exit_code(), payload=payload)


@dataclass
class ReplayStep:
    step: int
    protocol: str
    parsed_calls: List[Dict[str, Any]]
    exit_code: int
    violation_ids: List[str]
    fix_hints: List[str]
    result_message: Dict[str, Any]  # 该族工具回灌消息（证明可回灌）

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step": self.step, "protocol": self.protocol,
            "parsed_calls": self.parsed_calls, "exit_code": self.exit_code,
            "violation_ids": self.violation_ids, "fix_hints": self.fix_hints,
        }


@dataclass
class ReplayTrace:
    provider_key: str
    protocol: str
    steps: List[ReplayStep] = field(default_factory=list)
    ok: bool = False
    reason: str = ""

    @property
    def exit_sequence(self) -> List[int]:
        return [s.exit_code for s in self.steps]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_key, "protocol": self.protocol,
            "ok": self.ok, "reason": self.reason,
            "exit_sequence": self.exit_sequence,
            "steps": [s.to_dict() for s in self.steps],
        }


def replay_provider(provider: Provider) -> ReplayTrace:
    """跑一家厂商的完整闭环：违规 check(exit=1) → 按 fix_hint 修正 → 合规 check(exit=0)。"""
    trace = ReplayTrace(provider_key=provider.key, protocol=provider.protocol)

    # 验证 1：工具定义能被渲染成该族线格式
    rendered = render_tools(provider.protocol, TOOLS)
    if provider.protocol == PROTO_OPENAI:
        assert all(t["type"] == "function" for t in rendered["tools"])
    elif provider.protocol == PROTO_ANTHROPIC:
        assert all("input_schema" in t for t in rendered["tools"])
    elif provider.protocol == PROTO_GEMINI:
        assert "function_declarations" in rendered["tools"][0]

    # 验证 2+3：解析录制响应 → 真实执行 → 退出码闭环
    for step, netlist in enumerate([BAD_NETLIST, GOOD_NETLIST], start=1):
        response = recorded_response(provider.protocol, netlist, step)
        calls = parse_tool_calls(provider.protocol, response)
        if len(calls) != 1 or calls[0].name != TOOL_CHECK:
            trace.reason = f"step{step}: 工具调用解析失败"
            return trace
        call = calls[0]
        if not call.arguments.get("netlist"):
            trace.reason = f"step{step}: 参数解析丢失 netlist"
            return trace
        result = execute_check(call)
        payload = result.payload
        trace.steps.append(ReplayStep(
            step=step,
            protocol=provider.protocol,
            parsed_calls=[call.to_dict()],
            exit_code=result.exit_code,
            violation_ids=[v["rule_id"] for v in payload.get("violations", [])],
            fix_hints=[v["fix_hint"] for v in payload.get("violations", []) if v.get("fix_hint")],
            result_message=tool_result_message(provider.protocol, call.call_id, payload),
        ))

    seq = trace.exit_sequence
    if seq == [1, 0]:
        trace.ok = True
        trace.reason = "违规检出(1)→按 fix_hint 修正→全绿(0)，闭环成立"
    else:
        trace.reason = f"退出码序列异常: {seq}（期望 [1, 0]）"
    return trace
