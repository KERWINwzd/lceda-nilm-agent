"""兼容性审计：对每家厂商跑一组维度检查，产出可提交的兼容性矩阵。

维度（对齐赛事"同一任务实测厂商越多加分越多"）：
  D1 工具定义渲染    - TOOLS 能否渲染成该族线格式
  D2 System Prompt  - 能否按该族位置注入
  D3 响应解析        - 该族线格式的模型响应能否解析出正确工具调用
  D4 真实工具执行    - 解析出的参数能否驱动真实规则引擎
  D5 退出码闭环      - 违规(1)→修正→全绿(0) 是否成立
  D6 fix_hint 可读   - 违规报告是否带可执行的修复建议
  D7 工具结果回灌    - 结果能否按该族格式回灌给模型
  D8 真实模型运行    - RUN-PROVED(环境检出身份) / RUN-CLAIMED(会话声明身份) / READY / NO-KEY

注意诚实边界：D1-D7 是离线回放实测（协议+工具+闭环真实执行）。
D8 分级：RUN-PROVED 需 demo/<厂商>_run_evidence.json 中 model_id_matched=true
（环境自动检出身份）；RUN-CLAIMED 为闭环真实执行但环境无模型标识、改由
demo/<厂商>_session_statement.json 声明身份（强度较低，矩阵如实标注）。
两者都必须 loop_ok=true 且退出码 [1,0]，否则 READY/NO-KEY，绝不伪造。
"""
from __future__ import annotations

import glob
import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .adapters import render_tools, system_instruction, tool_result_message
from .contract import TOOLS, build_system_prompt
from .providers import PROVIDERS, PROTOCOLS, Provider
from .replay import (BAD_NETLIST, GOOD_NETLIST, recorded_response,
                     replay_provider, execute_check)
from .adapters import parse_tool_calls


@dataclass
class AuditRow:
    provider: Provider
    dims: Dict[str, str] = field(default_factory=dict)
    exit_sequence: List[int] = field(default_factory=list)
    violation_ids: List[str] = field(default_factory=list)
    run_evidence: Optional[Dict[str, Any]] = None

    @property
    def max_offline_score(self) -> int:
        return 7  # D1–D7，D8 在线调用不计入离线分

    @property
    def offline_score(self) -> int:
        # D8 不计入离线分（无 Key 不算通过）
        return sum(1 for k, v in self.dims.items() if k != "D8" and v == "PASS")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider": self.provider.key,
            "name": self.provider.name,
            "vendor": self.provider.vendor,
            "protocol": self.provider.protocol,
            "dims": self.dims,
            "offline_score": self.offline_score,
            "max_offline_score": 7,
            "exit_sequence": self.exit_sequence,
            "violation_ids": self.violation_ids,
            "run_evidence": self.run_evidence,
        }


DIM_NAMES = {
    "D1": "工具定义渲染",
    "D2": "System Prompt 注入",
    "D3": "响应解析",
    "D4": "真实工具执行",
    "D5": "退出码闭环",
    "D6": "fix_hint 可读",
    "D7": "工具结果回灌",
    "D8": "真实模型运行(PROVED=环境检出/CLAIMED=会话声明)",
}


def _yn(cond: bool) -> str:
    return "PASS" if cond else "FAIL"


def find_run_evidence(provider_key: str) -> Optional[Dict[str, Any]]:
    """查找某厂商的会话接力运行证据，严格校验后分级认可。

    证据文件名约定：demo/<provider_key>_run_evidence.json
    公共校验：kind、claimed_model 匹配 provider key、loop_ok=true、退出码序列 [1,0]。

    分级（诚实边界）：
      RUN-PROVED  model_id_matched=true —— 会话环境自动检出模型身份，最高等级；
      RUN-CLAIMED model_id_matched=false 但存在 demo/<key>_session_statement.json
                  声明式证据（会话称由该模型驱动，但环境无标识无法自动证明）—— 次等级。
    两者都算"真实跑过闭环"，但身份证据强度不同，矩阵中明确区分。
    """
    demo_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo")
    for path in glob.glob(os.path.join(demo_dir, "*_run_evidence.json")):
        try:
            with open(path, encoding="utf-8") as f:
                ev = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue
        if ev.get("kind") != "model-run-evidence":
            continue
        if str(ev.get("claimed_model", "")).lower() != provider_key.lower():
            continue
        if not ev.get("loop_ok") or ev.get("exit_sequence") != [1, 0]:
            continue

        env = ev.get("model_identity", {}).get("env", {}) or {}
        model_id = env.get("CODEBUDDY_CURRENT_MODEL_ID", "")
        base = {
            "file": os.path.relpath(path, os.path.dirname(demo_dir)).replace("\\", "/"),
            "model_id": model_id,
            "session_id": ev.get("model_identity", {}).get("session_id", ""),
            "captured_at": ev.get("model_identity", {}).get("captured_at", ""),
            "model_id_matched": bool(ev.get("model_id_matched")),
        }

        if ev.get("model_id_matched") and model_id:
            base["grade"] = "RUN-PROVED"
            base["model_id"] = model_id
            return base

        # 环境未检出身份：尝试读取会话声明式证据
        stmt_path = os.path.join(demo_dir, f"{provider_key}_session_statement.json")
        if os.path.exists(stmt_path):
            try:
                with open(stmt_path, encoding="utf-8") as f:
                    stmt = json.load(f)
            except (OSError, json.JSONDecodeError):
                stmt = {}
            if (stmt.get("kind") == "model-identity-statement"
                    and str(stmt.get("provider_key", "")).lower() == provider_key.lower()
                    and stmt.get("declared_model")):
                base["grade"] = "RUN-CLAIMED"
                base["declared_model"] = stmt["declared_model"]
                base["statement_file"] = f"demo/{provider_key}_session_statement.json"
                base["model_id"] = stmt["declared_model"]  # 展示用
                return base
        # 无身份证据、无声明：不认可为真实运行
        return None
    return None
    return None


def audit_provider(provider: Provider) -> AuditRow:
    row = AuditRow(provider=provider)
    proto = provider.protocol

    # D1: 工具定义渲染
    try:
        rendered = render_tools(proto, TOOLS)
        if proto == "openai":
            ok1 = len(rendered.get("tools", [])) == len(TOOLS) and all(
                t.get("type") == "function" and "function" in t for t in rendered["tools"])
        elif proto == "anthropic":
            ok1 = all("input_schema" in t for t in rendered.get("tools", []))
        else:
            decls = rendered.get("tools", [{}])[0].get("function_declarations", [])
            ok1 = len(decls) == len(TOOLS)
        row.dims["D1"] = _yn(ok1)
    except Exception:  # noqa: BLE001
        row.dims["D1"] = "FAIL"

    # D2: System Prompt 位置
    try:
        sp = build_system_prompt()
        inj = system_instruction(proto, sp)
        if proto == "openai":
            ok2 = bool(inj.get("messages")) and inj["messages"][0].get("role") == "system"
        elif proto == "anthropic":
            ok2 = isinstance(inj.get("system"), str) and "退出码" in inj["system"]
        else:  # gemini
            ok2 = "system_instruction" in inj
            ok2 = bool(ok2) and "退出码" in str(inj.get("system_instruction"))
        row.dims["D2"] = _yn(ok2)
    except Exception:  # noqa: BLE001
        row.dims["D2"] = "FAIL"

    # D3: 响应解析（违规那一步的录制响应）
    try:
        resp = recorded_response(proto, BAD_NETLIST, 1)
        calls = parse_tool_calls(proto, resp)
        ok3 = len(calls) == 1 and calls[0].name == "lceda_nilm_check" and \
              calls[0].arguments.get("netlist") == BAD_NETLIST
        row.dims["D3"] = _yn(ok3)
    except Exception:  # noqa: BLE001
        row.dims["D3"] = "FAIL"

    # D4-D6 + 退出码序列：走真实回放
    trace = replay_provider(provider)
    row.exit_sequence = trace.exit_sequence
    row.dims["D4"] = _yn(trace.steps and trace.steps[0].exit_code == 1)
    row.dims["D5"] = _yn(trace.exit_sequence == [1, 0])
    row.dims["D6"] = _yn(bool(trace.steps and trace.steps[0].fix_hints))
    if trace.steps:
        row.violation_ids = trace.steps[0].violation_ids

    # D7: 工具结果回灌（用真实执行结果）
    try:
        resp = recorded_response(proto, BAD_NETLIST, 1)
        call = parse_tool_calls(proto, resp)[0]
        result = execute_check(call)
        msg = tool_result_message(proto, call.call_id, result.payload)
        ok7 = bool(msg)
        row.dims["D7"] = _yn(ok7)
    except Exception:  # noqa: BLE001
        row.dims["D7"] = "FAIL"

    # D8: 真实模型运行证据优先（按身份证据强度分级）；其次 API Key 就绪状态
    evidence = find_run_evidence(provider.key)
    if evidence:
        row.dims["D8"] = evidence.get("grade", "RUN-CLAIMED")
        row.run_evidence = evidence
    else:
        configured = bool(os.environ.get(provider.env_key))
        row.dims["D8"] = "READY" if configured else "NO-KEY"

    return row


def audit_all() -> List[AuditRow]:
    return [audit_provider(p) for p in PROVIDERS]


def summary(rows: List[AuditRow]) -> Dict[str, Any]:
    total = len(rows)
    all_offline = all(r.offline_score == r.max_offline_score for r in rows)
    protocol_cov = {}
    for r in rows:
        protocol_cov[r.provider.protocol] = protocol_cov.get(r.provider.protocol, 0) + 1
    return {
        "vendors": total,
        "protocols": protocol_cov,
        "all_offline_pass": all_offline,
        "run_proved": [r.provider.key for r in rows if r.dims["D8"] == "RUN-PROVED"],
        "run_claimed": [r.provider.key for r in rows if r.dims["D8"] == "RUN-CLAIMED"],
        "key_configured": [r.provider.key for r in rows if r.dims["D8"] == "READY"],
        "offline_full_score_vendors": sum(
            1 for r in rows if r.offline_score == r.max_offline_score),
    }
