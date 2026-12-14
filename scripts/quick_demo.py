"""评委快速体验：一条命令跑完"违规拦截 → 修复 → 放行"闭环，零依赖、无需 EDA、无需 Key。

用法：
  python scripts/quick_demo.py                 # 终端彩色演示 + 退出码
  python scripts/quick_demo.py --html out.html # 同时导出可视化报告

设计目的：
  赛事评委不会先装嘉立创 EDA 再来看作品。本脚本让任何人 clone 仓库后 5 秒内
  看到本作品的核心价值：领域规则能拦住 ERC/DRC 全绿也漏掉的硬件陷阱，
  并给出可执行的 fix_hint，Agent 据此改图后退出码从 1 变 0。

所有数据来自 tests/fixtures/ 的真实工程 JSON，规则引擎是同一套 lceda_nilm.rules，
不是预设答案、不是硬编码输出。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lceda_nilm.datasource import load_netlist  # noqa: E402
from lceda_nilm.report import to_html  # noqa: E402
from lceda_nilm.rules import load_contract, run_checks  # noqa: E402

CASES = [
    ("bad_multiple.json", "违规工程（AI 常犯的 3 个错）", "bad_multiple.json"),
    ("good.json", "按 fix_hint 修正后的工程", "good.json"),
]
CONTRACT = os.path.join(ROOT, "tests", "fixtures", "contract.json")

# 终端色（Windows 10+ 与 POSIX 均支持 ANSI）
C_OK = "\033[92m"
C_BAD = "\033[91m"
C_DIM = "\033[90m"
C_BOLD = "\033[1m"
C_END = "\033[0m"


def _check(name: str) -> dict:
    path = os.path.join(ROOT, "tests", "fixtures", name)
    nl = load_netlist(path, kind="auto")
    c = load_contract(CONTRACT)
    return run_checks(nl, c, project="quick-demo")


def main() -> int:
    ap = argparse.ArgumentParser(description="5 秒看懂硬件契约门禁")
    ap.add_argument("--html", default=None, help="导出可视化 HTML 报告路径")
    ap.add_argument("--no-color", action="store_true", help="关闭 ANSI 颜色")
    ns = ap.parse_args()

    ok, bad, dim, bold, end = ("", "", "", "", "") if ns.no_color else (
        C_OK, C_BAD, C_DIM, C_BOLD, C_END)

    print(f"\n{bold}=== lceda-nilm-guard · 硬件契约门禁 30 秒体验 ==={end}")
    print(f"{dim}同一套规则引擎，两个工程；无需 EDA / Key / API。{end}\n")

    results = {}
    seq = []
    for filename, label, key in CASES:
        r = _check(filename)
        results[key] = r
        seq.append(r.exit_code())
        color = bad if not r.ok else ok
        verdict = "VIOLATION" if not r.ok else "PASS"
        print(f"[{label}]")
        print(f"  退出码 {color}{r.exit_code()} ({verdict}){end}  "
              f"规则 {r.passed}/{r.total}  违规 {len(r.violations)}")
        if r.violations:
            for v in r.violations:
                print(f"  {bad}✗{end} {v.rule_id}: {v.message}")
                print(f"    {dim}fix_hint → {v.fix_hint}{end}")
        else:
            print(f"  {ok}✓ 全部领域规则通过，可交付{end}")
        print()

    loop_ok = seq == [1, 0]
    print(f"{bold}闭环：{seq[0]} → {seq[1]}  "
          f"{ok + '成立' if loop_ok else bad + '失败'}{end}")
    print(f"{dim}退出码可被 Agent/CI 直接消费：0 收工 / 1 按 fix_hint 改 / 2 人工 / 3 查环境{end}")

    if ns.html:
        # 导出合规工程的可视化报告（评委可直接双击打开）
        html = to_html(results["good.json"])
        with open(ns.html, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"{dim}HTML 报告：{ns.html}{end}")

    return 0 if loop_ok else 1


if __name__ == "__main__":
    sys.exit(main())
