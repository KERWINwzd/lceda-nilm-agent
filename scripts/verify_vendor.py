"""厂商在线兼容性验证器：一条命令验证某厂商的协议兼容 + 工具真实执行 + 结果回灌。

与 prove_model_run.py 的分工（两者互补，不要混用）：
  prove_model_run.py —— WorkBuddy 会话接力，证明"某模型会话驱动本 Skill"（RUN-PROVED / RUN-CLAIMED）；
  verify_vendor.py   —— 独立进程 + 厂商 API Key，证明"该厂商线格式能被正确解析并驱动真实工具"
                        （LIVE-VERIFIED）；无 Key 时只做离线协议回放并明确 SKIP。

在线闭环三步（全部真实执行，不伪造）：
  1) 第一次请求：同一 System Prompt + 同一工具定义 + 同一任务（检查 bad_multiple.json）；
  2) 按该厂商线格式解析 tool_call → 真实调用规则引擎（load_netlist + run_checks）；
  3) 把工具结果按该厂商格式回灌 → 第二次请求 → 取模型最终结论。

诚实边界：
  - 无 Key 时**不发任何网络请求**，online.status=SKIP，绝不伪造在线结果；
  - 在线证据只声明"协议兼容 + 工具真实执行 + 结果可回灌"，不冒充模型身份证明；
  - 在线成功记为 LIVE-VERIFIED，与 RUN-PROVED（会话身份可自证）是两种不同强度的证据。

用法：
  python scripts/verify_vendor.py --provider openai
  OPENAI_API_KEY=sk-xxx python scripts/verify_vendor.py --provider openai
  python scripts/verify_openai.py          # 薄入口，等价于上面第一条
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import replace
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from model_adapter.adapters import parse_tool_calls  # noqa: E402
from model_adapter.live import USER_TASK, build_request  # noqa: E402
from model_adapter.providers import (PROTO_ANTHROPIC, PROTO_GEMINI,  # noqa: E402
                                     PROTO_OPENAI, Provider, get_provider)
from model_adapter.replay import execute_check, replay_provider  # noqa: E402


def _post(url: str, headers: dict, body: dict, timeout: int) -> dict:
    """发一次 JSON POST，返回解析后的响应。"""
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _final_text(protocol: str, raw: dict) -> str:
    """按协议族抽取模型最终文本。"""
    if protocol == PROTO_OPENAI:
        choices = raw.get("choices") or [{}]
        return (choices[0].get("message") or {}).get("content") or ""
    if protocol == PROTO_ANTHROPIC:
        return "".join(b.get("text", "") for b in raw.get("content", [])
                       if b.get("type") == "text")
    cands = raw.get("candidates") or [{}]
    parts = ((cands[0].get("content") or {}).get("parts")) or []
    return "".join(p.get("text", "") for p in parts if "text" in p)


def _roundtrip_body(provider: Provider, base: dict, raw1: dict,
                    call, payload: dict) -> dict:
    """把工具结果按该厂商线格式回灌，构造第二次请求 body。"""
    body = copy.deepcopy(base["body"])
    text = json.dumps(payload, ensure_ascii=False)

    if provider.protocol == PROTO_OPENAI:
        msg = ((raw1.get("choices") or [{}])[0].get("message")) or {}
        body["messages"].append({
            "role": "assistant",
            "content": msg.get("content"),
            "tool_calls": msg.get("tool_calls"),
        })
        body["messages"].append({
            "role": "tool", "tool_call_id": call.call_id, "content": text})
        body.pop("tool_choice", None)  # 允许模型收尾成自然语言
        return body

    if provider.protocol == PROTO_ANTHROPIC:
        body["messages"].append({"role": "assistant", "content": raw1.get("content", [])})
        body["messages"].append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call.call_id, "content": text}]})
        return body

    # Gemini：functionCall 回灌成 functionResponse
    cand = (raw1.get("candidates") or [{}])[0]
    body["contents"].append({"role": "model",
                             "parts": (cand.get("content") or {}).get("parts", [])})
    body["contents"].append({"role": "user", "parts": [
        {"functionResponse": {"name": call.name, "response": payload}}]})
    return body


def online_verify(provider: Provider, timeout: int = 60, roundtrip: bool = True) -> dict:
    """在线验证：真实调用 → 解析工具调用 → 真实执行 → 回灌。无 Key 返回 SKIP。"""
    base = build_request(provider)
    if base is None:
        return {"status": "SKIP",
                "reason": f"未设置 {provider.env_key}，未发起任何网络请求"}

    try:
        raw1 = _post(base["url"], base["headers"], base["body"], timeout)
    except urllib.error.HTTPError as exc:
        return {"status": "HTTP_ERROR", "code": exc.code,
                "detail": exc.read().decode("utf-8", errors="replace")[:500]}
    except Exception as exc:  # noqa: BLE001
        return {"status": "ERROR", "detail": f"{type(exc).__name__}: {exc}"}

    calls = parse_tool_calls(provider.protocol, raw1)
    if not calls:
        return {"status": "NO_TOOL_CALL",
                "detail": "模型未按契约返回工具调用（可能未遵循 System Prompt）",
                "raw_keys": sorted(raw1.keys())}

    call = calls[0]
    result = execute_check(call)
    out = {
        "status": "TOOL_EXECUTED",
        "tool_call": {"name": call.name, "arguments": call.arguments},
        "exit_code": result.payload.get("exit_code"),
        "violation_ids": [v.get("rule_id") for v in result.payload.get("violations", [])],
        "fix_hints": [v.get("fix_hint") for v in result.payload.get("violations", [])][:3],
    }
    if not roundtrip:
        return out

    try:
        body2 = _roundtrip_body(provider, base, raw1, call, result.payload)
        raw2 = _post(base["url"], base["headers"], body2, timeout)
        out["roundtrip_ok"] = True
        out["final_text"] = _final_text(provider.protocol, raw2)[:1000]
        out["status"] = "VERIFIED"
    except urllib.error.HTTPError as exc:
        out["roundtrip_ok"] = False
        out["roundtrip_error"] = f"HTTP {exc.code}: " + \
            exc.read().decode("utf-8", errors="replace")[:300]
    except Exception as exc:  # noqa: BLE001
        out["roundtrip_ok"] = False
        out["roundtrip_error"] = f"{type(exc).__name__}: {exc}"
    return out


def main(argv=None, default_provider: str = None) -> int:
    ap = argparse.ArgumentParser(
        description="验证某厂商的协议兼容 + 工具真实执行（无 Key 自动 SKIP）")
    ap.add_argument("--provider", default=default_provider,
                    required=default_provider is None,
                    help="厂商 key：openai / claude / doubao / gemini / deepseek ...")
    ap.add_argument("--out", default=None, help="证据输出路径，默认 demo/<key>_verify_evidence.json")
    ap.add_argument("--offline-only", action="store_true", help="只跑离线协议回放，不发起在线请求")
    ap.add_argument("--no-roundtrip", action="store_true", help="在线只做第一轮工具调用，不回灌结果")
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--model", default=None, help="覆盖默认模型 id（厂商模型名更新频繁时用）")
    ap.add_argument("--base-url", default=None, help="覆盖默认端点")
    ns = ap.parse_args(argv)

    provider = get_provider(ns.provider)
    if provider is None:
        print(f"未知厂商 '{ns.provider}'。可选：openai / claude / doubao / gemini / deepseek / "
              f"qwen / kimi / glm / hunyuan / ernie")
        return 2
    if ns.model or ns.base_url:
        provider = replace(provider,
                           model=ns.model or provider.model,
                           base_url=ns.base_url or provider.base_url)

    key_ready = bool(os.environ.get(provider.env_key))

    # ---- 离线阶段：协议渲染/解析/真实执行/闭环（D1–D7 同源）----
    trace = replay_provider(provider)
    offline = {
        "exit_sequence": trace.exit_sequence,
        "loop_ok": trace.ok,
        "reason": trace.reason,
        "violation_ids": trace.steps[0].violation_ids if trace.steps else [],
        "fix_hints_present": bool(trace.steps and trace.steps[0].fix_hints),
    }

    # ---- 在线阶段 ----
    if ns.offline_only:
        online = {"status": "SKIP", "reason": "--offline-only 指定，未发起网络请求"}
    else:
        online = online_verify(provider, timeout=ns.timeout,
                               roundtrip=not ns.no_roundtrip)

    evidence = {
        "kind": "provider-verification-evidence",
        "provider": provider.key,
        "name": provider.name,
        "vendor": provider.vendor,
        "protocol": provider.protocol,
        "model": provider.model,
        "endpoint": provider.base_url,
        "key_env": provider.env_key,
        "key_ready": key_ready,
        "captured_at": datetime.now(timezone.utc).astimezone().isoformat(),
        "task": USER_TASK,
        "offline": offline,
        "online": online,
        "boundary": ("离线=协议回放+真实规则引擎；在线=LIVE-VERIFIED（协议兼容+工具真实执行+回灌）；"
                     "无 Key 时 SKIP，不伪造"),
    }

    out_path = ns.out or os.path.join(ROOT, "demo", f"{provider.key}_verify_evidence.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(evidence, f, ensure_ascii=False, indent=2)

    print(f"厂商: {provider.name}（{provider.key}） 协议族: {provider.protocol}")
    print(f"端点: {provider.base_url}  模型: {provider.model}")
    print(f"Key 变量: {provider.env_key}  {'已配置' if key_ready else '未配置'}")
    print(f"离线闭环: 退出码 {offline['exit_sequence']}  "
          f"{'成立' if offline['loop_ok'] else '失败'}  违规 {offline['violation_ids']}")
    print(f"在线验证: {online['status']}"
          + (f"  退出码 {online.get('exit_code')}  违规 {online.get('violation_ids')}"
             if online.get("exit_code") is not None else "")
          + (f"  原因: {online.get('reason') or online.get('detail') or ''}"
             if online["status"] not in ("VERIFIED",) else ""))
    print(f"证据已写入: {out_path}")

    if not offline["loop_ok"]:
        return 1
    if online["status"] in ("HTTP_ERROR", "ERROR", "NO_TOOL_CALL"):
        return 1
    if online["status"] == "TOOL_EXECUTED" and online.get("roundtrip_ok") is False:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
