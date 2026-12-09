"""真实在线调用（可选）：填 API Key 后，用同一任务实测某厂商。

零第三方依赖，用标准库 urllib.request 实现三类协议族的 HTTP 请求。
无 Key 时不发请求、不伪造结果，返回明确 SKIP —— 这是"证据真实性"的底线。

用法：
  DEEPSEEK_API_KEY=sk-xxx python -m model_adapter live deepseek
  ANTHROPIC_API_KEY=sk-xxx python -m model_adapter live claude
  python -m model_adapter live --all        # 只测已配置 Key 的厂商
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from .adapters import render_tools, system_instruction
from .contract import TOOLS, build_system_prompt
from .providers import (PROTO_ANTHROPIC, PROTO_GEMINI, PROTO_OPENAI,
                        PROVIDERS, Provider, get_provider)

# 同一任务：所有厂商用完全相同的 System Prompt + 工具定义 + 用户任务
USER_TASK = (
    "请用 lceda_nilm_check 工具检查工程 tests/fixtures/bad_multiple.json "
    "（契约 tests/fixtures/contract.json）。只调用工具，不要自己编造检查结果；"
    "拿到退出码和 fix_hint 后如实汇报违规项与修复建议。"
)


def key_ready(provider: Provider) -> bool:
    return bool(os.environ.get(provider.env_key))


def build_request(provider: Provider) -> Optional[Dict[str, Any]]:
    """构造该厂商的真实 HTTP 请求（method/url/headers/body）。无 Key 返回 None。"""
    key = os.environ.get(provider.env_key)
    if not key:
        return None
    sp = build_system_prompt()
    tools = render_tools(provider.protocol, TOOLS)
    syspart = system_instruction(provider.protocol, sp)

    if provider.protocol == PROTO_OPENAI:
        url = provider.base_url.rstrip("/") + "/chat/completions"
        body = {"model": provider.model, "temperature": 0,
                "messages": syspart["messages"] + [{"role": "user", "content": USER_TASK}],
                "tools": tools["tools"], "tool_choice": "auto"}
        return {"url": url, "headers": {"Authorization": f"Bearer {key}",
                "Content-Type": "application/json"}, "body": body}
    if provider.protocol == PROTO_ANTHROPIC:
        url = provider.base_url.rstrip("/") + "/messages"
        body = {"model": provider.model, "max_tokens": 1024, "temperature": 0,
                "system": syspart["system"],
                "messages": [{"role": "user", "content": USER_TASK}],
                "tools": tools["tools"]}
        return {"url": url, "headers": {"x-api-key": key,
                "anthropic-version": "2023-06-01", "Content-Type": "application/json"},
                "body": body}
    if provider.protocol == PROTO_GEMINI:
        url = f"{provider.base_url.rstrip('/')}/models/{provider.model}:generateContent?key={key}"
        body = {"system_instruction": syspart["system_instruction"],
                "contents": [{"role": "user", "parts": [{"text": USER_TASK}]}],
                "tools": tools["tools"], "generationConfig": {"temperature": 0}}
        return {"url": url, "headers": {"Content-Type": "application/json"}, "body": body}
    return None


def call_live(provider: Provider, timeout: int = 60) -> Dict[str, Any]:
    """真实发起在线调用。无 Key → SKIP；有 Key → 返回状态与原始响应摘要。"""
    req = build_request(provider)
    if req is None:
        return {"provider": provider.key, "status": "SKIP",
                "reason": f"未设置 {provider.env_key}，未发起任何网络请求"}
    data = json.dumps(req["body"], ensure_ascii=False).encode("utf-8")
    http_req = urllib.request.Request(
        req["url"], data=data, headers=req["headers"], method="POST")
    try:
        with urllib.request.urlopen(http_req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8", errors="replace"))
        return {"provider": provider.key, "status": "OK", "model": provider.model,
                "protocol": provider.protocol, "raw": raw, "task": USER_TASK}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        return {"provider": provider.key, "status": "HTTP_ERROR",
                "code": exc.code, "detail": detail}
    except Exception as exc:  # noqa: BLE001
        return {"provider": provider.key, "status": "ERROR",
                "detail": f"{type(exc).__name__}: {exc}"}


def call_all_configured(timeout: int = 60) -> Dict[str, Any]:
    """按同一任务实测所有已配置 Key 的厂商，产出在线兼容性证据。"""
    results = []
    for p in PROVIDERS:
        if key_ready(p):
            results.append(call_live(p, timeout=timeout))
    return {"task": USER_TASK, "tested": len(results), "results": results}
