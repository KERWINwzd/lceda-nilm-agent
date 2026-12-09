"""协议适配器：统一 IR ↔ 三类线格式（openai / anthropic / gemini）。

每个协议族实现 4 个纯函数，全部确定性、零第三方依赖：
  render_tools(specs)              → 该族 tools 参数
  parse_tool_calls(response)       → List[ToolCall]（模型响应 → 统一 IR）
  system_instruction(system)       → System Prompt 在该族的放置位置
  tool_result_message(call, payload) → 工具结果回灌消息

测试重点：同一份 TOOLS 渲染成 3 种格式后结构合法；构造 3 种典型响应都能解析出
同名同参的 ToolCall。这就是"跨模型兼容"的实质证据——不是口头声称支持某模型，
而是真的按该模型的线格式渲染/解析并通过回放验证。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from .contract import ToolCall, ToolSpec
from .providers import PROTO_ANTHROPIC, PROTO_GEMINI, PROTO_OPENAI


class AdapterError(ValueError):
    pass


def _parse_args(value: Any) -> Dict[str, Any]:
    """参数可能是 dict，也可能是 JSON 字符串（OpenAI 风格）。"""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


# ============ 渲染工具定义 ============
def render_tools(protocol: str, tools: List[ToolSpec]) -> Dict[str, Any]:
    if protocol == PROTO_OPENAI:
        return {"tools": [
            {"type": "function",
             "function": {"name": t.name, "description": t.description,
                          "parameters": t.parameters}}
            for t in tools
        ]}
    if protocol == PROTO_ANTHROPIC:
        return {"tools": [
            {"name": t.name, "description": t.description, "input_schema": t.parameters}
            for t in tools
        ]}
    if protocol == PROTO_GEMINI:
        return {"tools": [{"function_declarations": [
            {"name": t.name, "description": t.description, "parameters": t.parameters}
            for t in tools
        ]}]}
    raise AdapterError(f"未知协议族: {protocol}")


# ============ 解析模型响应 ============
def parse_tool_calls(protocol: str, response: Dict[str, Any]) -> List[ToolCall]:
    if not isinstance(response, dict):
        return []
    calls: List[ToolCall] = []

    if protocol == PROTO_OPENAI:
        for choice in response.get("choices", []) or []:
            msg = choice.get("message", {}) or {}
            for tc in msg.get("tool_calls", []) or []:
                fn = tc.get("function", {}) or {}
                calls.append(ToolCall(
                    name=fn.get("name", ""), arguments=_parse_args(fn.get("arguments", {})),
                    call_id=tc.get("id", ""), raw=tc,
                ))
            if not calls:
                fc = msg.get("function_call")  # 部分厂商的简化格式
                if fc:
                    calls.append(ToolCall(
                        name=fc.get("name", ""), arguments=_parse_args(fc.get("arguments", {})),
                        raw=fc,
                    ))
        return calls

    if protocol == PROTO_ANTHROPIC:
        for block in response.get("content", []) or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                calls.append(ToolCall(
                    name=block.get("name", ""), arguments=_parse_args(block.get("input", {})),
                    call_id=block.get("id", ""), raw=block,
                ))
        return calls

    if protocol == PROTO_GEMINI:
        try:
            parts = response["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError):
            return calls
        for part in parts or []:
            fc = part.get("function_call") or part.get("functionCall")
            if fc:
                calls.append(ToolCall(
                    name=fc.get("name", ""),
                    arguments=_parse_args(fc.get("args") or fc.get("arguments") or {}),
                    raw=fc,
                ))
        return calls

    raise AdapterError(f"未知协议族: {protocol}")


# ============ System Prompt 放置位置 ============
def system_instruction(protocol: str, system: str) -> Dict[str, Any]:
    if protocol == PROTO_OPENAI:
        return {"messages": [{"role": "system", "content": system}]}
    if protocol == PROTO_ANTHROPIC:
        return {"system": system, "messages": []}
    if protocol == PROTO_GEMINI:
        return {"system_instruction": {"parts": [{"text": system}]}, "contents": []}
    raise AdapterError(f"未知协议族: {protocol}")


# ============ 工具结果回灌 ============
def tool_result_message(protocol: str, call_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    text = json.dumps(payload, ensure_ascii=False)
    if protocol == PROTO_OPENAI:
        return {"role": "tool", "tool_call_id": call_id, "content": text}
    if protocol == PROTO_ANTHROPIC:
        return {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call_id, "content": text}
        ]}
    if protocol == PROTO_GEMINI:
        return {"role": "user", "parts": [
            {"function_response": {"name": "tool_output", "response": payload}}
        ]}
    raise AdapterError(f"未知协议族: {protocol}")
