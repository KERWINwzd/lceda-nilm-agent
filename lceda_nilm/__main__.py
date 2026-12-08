"""命令行入口：python -m lceda_nilm <command>

子命令：
  init      生成默认硬件契约 JSON（可编辑、可从已验证工程抽取基线）
  check     对网表 / .eprj3 执行领域规则检查，输出 JSON/MD/HTML
  doctor    探测 lceda-pro CLI 端点连通状态
  netlist   从已打开工程会话读取真实 JLCEDA 网表并存盘
  rules     列出内置规则

退出码：0=通过; 1=违反契约; 2=契约/输入矛盾; 3=环境/文件异常
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional

from . import __version__
from .cli import CLIError, LCedaPro
from .datasource import load_netlist
from .report import to_html, to_json, to_markdown
from .rules import DEFAULT_CONTRACT, RULE_REGISTRY, load_contract, run_checks

EXIT_OK, EXIT_VIOLATION, EXIT_CONTRACT, EXIT_INPUT = 0, 1, 2, 3


def _cmd_init(args: argparse.Namespace) -> int:
    path = args.out
    with open(path, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_CONTRACT, f, ensure_ascii=False, indent=2)
    print(f"已生成默认硬件契约: {path}")
    return EXIT_OK


def _cmd_check(args: argparse.Namespace) -> int:
    if not os.path.exists(args.input):
        print(f"[INPUT_ERROR] 输入不存在: {args.input}", file=sys.stderr)
        return EXIT_INPUT
    try:
        contract = load_contract(args.contract)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[CONTRACT_ERROR] 契约读取失败: {e}", file=sys.stderr)
        return EXIT_CONTRACT
    try:
        nl = load_netlist(args.input, kind=args.kind)
    except Exception as e:  # noqa: BLE001 - CLI 边界需兜底
        print(f"[INPUT_ERROR] 网表解析失败: {e}", file=sys.stderr)
        return EXIT_INPUT

    result = run_checks(nl, contract, project=args.project or os.path.basename(args.input))
    summary = nl.summary()
    print(f"[INFO] 网表: {summary['nets']} 网络 / {summary['components']} 器件 / {summary['pins']} 引脚"
          f" 来源={nl.source}", file=sys.stderr)

    fmt = args.format
    if fmt == "json":
        out = to_json(result)
    elif fmt == "md":
        out = to_markdown(result)
    elif fmt == "html":
        out = to_html(result)
    else:
        raise SystemExit(f"未知格式: {fmt}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"报告已写入: {args.out}")
    else:
        print(out)
    return result.exit_code()


def _cmd_doctor(args: argparse.Namespace) -> int:
    cli = LCedaPro(exe=args.exe, timeout=args.timeout)
    try:
        info = cli.doctor()
    except CLIError as e:
        print(f"[INPUT_ERROR] {e}", file=sys.stderr)
        return EXIT_INPUT
    print(json.dumps(info, ensure_ascii=False, indent=2))
    connected = bool(info.get("connected"))
    print("端点已连接" if connected else "端点未连接：请启动嘉立创 EDA 专业版并执行 lceda-pro activate")
    return EXIT_OK if connected else EXIT_INPUT


def _cmd_netlist(args: argparse.Namespace) -> int:
    cli = LCedaPro(exe=args.exe, timeout=args.timeout)
    sid = args.session
    owned = False
    try:
        if not sid:
            sid = cli.open_session(path=args.project, headless=not args.visible)
            owned = True
        raw = cli.get_netlist_json(session=sid)
    except CLIError as e:
        print(f"[INPUT_ERROR] {e}", file=sys.stderr)
        return EXIT_INPUT
    finally:
        if owned and args.close:
            cli.close_session(sid)

    text = json.dumps(raw, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"真实网表已保存: {args.out}")
    else:
        print(text)
    return EXIT_OK


def _cmd_rules(args: argparse.Namespace) -> int:
    for rid, fn in RULE_REGISTRY:
        print(f"{rid:4} {fn.__name__:32} {fn.__doc__.splitlines()[0] if fn.__doc__ else ''}")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lceda-nilm",
        description="嘉立创EDA NILM采集板 AI 设计与领域自检工具 v" + __version__,
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("init", help="生成默认硬件契约 JSON")
    pi.add_argument("--out", default="hardware-contract.json")
    pi.set_defaults(func=_cmd_init)

    pc = sub.add_parser("check", help="执行领域规则检查")
    pc.add_argument("input", help="网表 JSON 文件 / .eprj3 工程目录")
    pc.add_argument("--contract", help="硬件契约 JSON（缺省用内置契约）")
    pc.add_argument("--kind", choices=["auto", "jlceda", "nets", "eprj3"], default="auto")
    pc.add_argument("--format", choices=["json", "md", "html"], default="json")
    pc.add_argument("--out", help="报告输出文件（缺省打印到 stdout）")
    pc.add_argument("--project", help="项目名（用于报告标题）")
    pc.set_defaults(func=_cmd_check)

    pd = sub.add_parser("doctor", help="探测 lceda-pro CLI 端点")
    pd.add_argument("--exe", default="lceda-pro")
    pd.add_argument("--timeout", type=int, default=120)
    pd.set_defaults(func=_cmd_doctor)

    pn = sub.add_parser("netlist", help="从工程会话读取真实 JLCEDA 网表")
    pn.add_argument("--session", help="会话 ID（缺省自动 open 一个）")
    pn.add_argument("--project", help="要打开的 .eprj3 工程路径")
    pn.add_argument("--visible", action="store_true", help="打开可见窗口（默认 headless）")
    pn.add_argument("--close", action="store_true", help="结束后关闭自己创建的会话")
    pn.add_argument("--out", help="网表保存路径")
    pn.add_argument("--exe", default="lceda-pro")
    pn.add_argument("--timeout", type=int, default=120)
    pn.set_defaults(func=_cmd_netlist)

    pr = sub.add_parser("rules", help="列出内置规则")
    pr.set_defaults(func=_cmd_rules)
    return p


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except BrokenPipeError:
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
