"""model_adapter CLI：python -m model_adapter <command>

子命令：
  providers 列出 10 家厂商与协议族
  prompt    打印模型无关 System Prompt
  replay    跑 10 家离线闭环回放
  matrix    产出兼容性矩阵（Markdown + JSON 证据）
  live      填 Key 后真实在线调用（无 Key 则 SKIP，不伪造）
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Optional

from .audit import DIM_NAMES, audit_all, summary
from .contract import build_system_prompt
from .providers import PROTOCOLS, PROVIDERS, get_provider
from .replay import replay_provider


def _cmd_providers(args) -> int:
    print(f"{'key':10} {'协议族':10} {'厂商':12} {'模型':20} Key状态")
    for p in PROVIDERS:
        import os
        state = "已配置" if os.environ.get(p.env_key) else "未配置"
        print(f"{p.key:10} {p.protocol:10} {p.vendor:12} {p.model:20} {state}")
    print("\n协议族说明：")
    for k, v in PROTOCOLS.items():
        print(f"  {k}: {v}")
    return 0


def _cmd_prompt(args) -> int:
    print(build_system_prompt())
    return 0


def _cmd_replay(args) -> int:
    all_ok = True
    for p in PROVIDERS:
        t = replay_provider(p)
        all_ok &= t.ok
        print(f"{p.key:10} {p.protocol:10} exit={t.exit_sequence} ok={t.ok} | {t.reason}")
    print(f"\n结论：{'全部闭环通过' if all_ok else '存在失败'}")
    return 0 if all_ok else 1


def _cmd_matrix(args) -> int:
    from .report import matrix_markdown, write_evidence
    rows = audit_all()
    md = matrix_markdown(rows)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"矩阵已写入: {args.out}")
    else:
        print(md)
    if args.evidence:
        write_evidence(rows, args.evidence)
        print(f"证据已写入: {args.evidence}")
    s = summary(rows)
    print("\n摘要:", json.dumps(s, ensure_ascii=False))
    return 0 if s["all_offline_pass"] else 1


def _cmd_live(args) -> int:
    from .live import call_all_configured, call_live
    if args.all:
        result = call_all_configured(timeout=args.timeout)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    p = get_provider(args.provider)
    if not p:
        print(f"未知厂商: {args.provider}", file=sys.stderr)
        return 2
    result = call_live(p, timeout=args.timeout)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("status") in ("OK", "SKIP") else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="model_adapter", description="跨模型兼容适配层")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("providers", help="列出厂商与协议族").set_defaults(func=_cmd_providers)
    sub.add_parser("prompt", help="打印模型无关 System Prompt").set_defaults(func=_cmd_prompt)
    sub.add_parser("replay", help="跑 10 家离线闭环回放").set_defaults(func=_cmd_replay)

    pm = sub.add_parser("matrix", help="产出兼容性矩阵")
    pm.add_argument("--out", help="Markdown 输出路径")
    pm.add_argument("--evidence", help="JSON 证据输出路径")
    pm.set_defaults(func=_cmd_matrix)

    pl = sub.add_parser("live", help="填 Key 后真实在线调用")
    pl.add_argument("provider", nargs="?", help="厂商 key（如 deepseek）")
    pl.add_argument("--all", action="store_true", help="测所有已配置 Key 的厂商")
    pl.add_argument("--timeout", type=int, default=60)
    pl.set_defaults(func=_cmd_live)
    return p


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
