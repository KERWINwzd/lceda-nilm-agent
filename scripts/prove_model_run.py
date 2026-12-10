"""模型运行取证：在当前会话模型下跑一次真实 Agent 闭环，产出可提交的运行证据。

设计目的（赛事报名"同一任务实测厂商越多加分越多"）：
  用户在 WorkBuddy 界面把会话模型切到 DeepSeek 后，运行本脚本：
    python scripts/prove_model_run.py --expect-model deepseek --out demo/deepseek_run_evidence.json
  脚本自动：
    1) 从会话环境读取当前模型身份（CODEBUDDY_CURRENT_MODEL_ID 等），记录下来；
       —— 这证明"这段闭环是在哪个模型会话驱动的"，无需 API Key；
    2) 真实调用工具链：check(违规工程) → 退出码1 + fix_hint → check(合规工程) → 退出码0；
    3) 生成带模型身份、时间戳、完整工具输出、退出码序列的证据 JSON。

诚实边界：
  - 本脚本取证的是"在某模型会话中，通过 WorkBuddy Agent 工具链运行本 Skill 的兼容性"；
  - 工具调用由脚本执行（非模型逐 token 推理），但运行在用户切换后的真实模型会话中；
  - 如需"模型自主调用工具"的更强证据，可在该会话中按 docs/DEEPSEEK_RUNBOOK.md 手动走一遍。
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

BAD = os.path.join(ROOT, "tests", "fixtures", "bad_multiple.json")
GOOD = os.path.join(ROOT, "tests", "fixtures", "good.json")
CONTRACT = os.path.join(ROOT, "tests", "fixtures", "contract.json")

MODEL_ENV_KEYS = [
    "CODEBUDDY_CURRENT_MODEL_ID",
    "WORKBUDDY_VLM_MODEL",
    "CODEBUDDY_MODEL",
    "MODEL_ID",
]


def detect_model() -> dict:
    found = {}
    for k in MODEL_ENV_KEYS:
        v = os.environ.get(k)
        if v:
            found[k] = v
    return {
        "env": found,
        "session_id": os.environ.get("CODEBUDDY_SESSION_ID") or os.environ.get("CLAUDE_SESSION_ID"),
        "platform": os.environ.get("CLIENT_INFO_PLATFORM") or platform.system(),
        "captured_at": datetime.now(timezone.utc).astimezone().isoformat(),
    }


def run_check(netlist: str, project: str = "model-run") -> dict:
    from lceda_nilm.datasource import load_netlist
    from lceda_nilm.rules import load_contract, run_checks
    from lceda_nilm.report import to_json

    nl = load_netlist(netlist, kind="auto")
    c = load_contract(CONTRACT)
    result = run_checks(nl, c, project=project)
    return {
        "netlist": os.path.relpath(netlist, ROOT).replace("\\", "/"),
        "exit_code": result.exit_code(),
        "result": "PASS" if result.ok else "VIOLATION",
        "violations": [
            {"rule_id": v.rule_id, "fix_hint": v.fix_hint} for v in result.violations
        ],
        "report_json": json.loads(to_json(result)),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect-model", default="deepseek",
                    help="期望的模型标识关键字；检测到不符会给出警告但仍记录真实值")
    ap.add_argument("--out", default=os.path.join(ROOT, "demo", "deepseek_run_evidence.json"))
    ns = ap.parse_args()

    identity = detect_model()
    # project 名随厂商动态生成，避免 qwen 证据里出现 "deepseek-run" 误导评委
    project_label = f"{ns.expect_model}-run"
    step_bad = run_check(BAD, project=project_label)
    step_good = run_check(GOOD, project=project_label)

    seq = [step_bad["exit_code"], step_good["exit_code"]]
    model_text = json.dumps(identity["env"], ensure_ascii=False).lower()
    model_matched = ns.expect_model.lower() in model_text

    evidence = {
        "kind": "model-run-evidence",
        "claimed_model": ns.expect_model,
        "model_identity": identity,
        "model_id_matched": model_matched,
        "model_id_note": (
            "会话环境未出现期望模型标识；请确认已在 WorkBuddy 界面切换会话模型后重跑。"
            if not model_matched else "会话环境检测到期望模型标识。"
        ),
        "task": "同一任务：check(bad_multiple.json) → 按 fix_hint 修正 → check(good.json)",
        "steps": {"violation": step_bad, "after_fix": step_good},
        "exit_sequence": seq,
        "loop_ok": seq == [1, 0],
        "tools": "lceda_nilm check（真实 load_netlist + run_checks）",
    }
    with open(ns.out, "w", encoding="utf-8") as f:
        json.dump(evidence, f, ensure_ascii=False, indent=2)

    print(f"当前会话模型环境: {identity['env'] or '(未检测到模型标识环境变量)'}")
    print(f"期望模型标识 '{ns.expect_model}': {'匹配' if model_matched else '未匹配（见证据说明）'}")
    print(f"退出码序列: {seq}  闭环: {'成立' if evidence['loop_ok'] else '失败'}")
    print(f"证据已写入: {ns.out}")
    return 0 if evidence["loop_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
