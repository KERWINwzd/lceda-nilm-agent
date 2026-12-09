"""从真实嘉立创 EDA 会话导出网表，稳健解析 CLI 混合输出。

赛事硬要求"实质接入 CLI"：本脚本真实调用 lceda-pro invoke，
调用 eda.sch_Netlist.getNetlist('JLCEDA')，不用任何 mock 数据。

用法：
  python scripts/export_real_netlist.py            # 只探测并打印 C1/C2/C3 网络
  python scripts/export_real_netlist.py --write    # 探测通过后覆盖 tests/fixtures/real_netlist.json
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "real_netlist.json")
DEMO_COPY = os.path.join(ROOT, "demo", "real_netlist.json")
SESSION = "1496127d-193f-4993-9385-42da3b07d255"
P1_UUID = "e48dd4605060bb5f"  # 原理图 P1 页；网表/DRC 仅对已打开激活的文档有效

# 用参数列表传 JS，避免 shell 对单引号/括号的转义破坏。
CODE = (
    "const r = await eda.sch_Netlist.getNetlist('JLCEDA');"
    "if (typeof r === 'string') { try { return JSON.parse(r); } catch (e) { return {__raw:r}; } }"
    "return r;"
)
# 打开文档是读取网表的前置条件
OPEN_CODE = (
    "const a=__CLI__.args;"
    "return await eda.dmt_EditorControl.openDocument(a.uuid);"
)


def call_cli(args: list[str]) -> str:
    proc = subprocess.run(
        ["lceda-pro"] + args,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"lceda-pro 退出码 {proc.returncode}: {proc.stderr[:500]}")
    return proc.stdout


def extract_envelope(stdout: str) -> dict:
    """从 Electron 混合日志里抽出最外层 JSON 信封。"""
    candidates = []
    for line in (stdout or "").splitlines():
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                obj = json.loads(s)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and "ok" in obj:
                candidates.append(obj)
    if not candidates:
        raise RuntimeError(f"未找到 JSON 信封，stdout 前 800 字: {stdout[:800]!r}")
    # 取最后一个 ok 信封（invoke 结果）
    return candidates[-1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="探测通过后写回 fixture")
    ap.add_argument("--session", default=SESSION)
    ns = ap.parse_args()

    # 先打开并激活原理图页，否则 getNetlist 返回空字符串
    open_out = call_cli(["invoke", "--session", ns.session, "--code", OPEN_CODE,
                         "--args", json.dumps({"uuid": P1_UUID})])
    open_env = extract_envelope(open_out)
    if not open_env.get("ok"):
        print("打开文档失败:", json.dumps(open_env.get("error"), ensure_ascii=False))
        return 2
    print("文档已打开:", open_env.get("value"))

    stdout = call_cli(["invoke", "--session", ns.session, "--code", CODE, "--args", "{}"])
    env = extract_envelope(stdout)
    if not env.get("ok"):
        print("invoke 失败:", json.dumps(env.get("error"), ensure_ascii=False))
        return 2
    value = env.get("value")

    # value 可能是网表对象，也可能是被 JSON.parse 后的字符串
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            print("value 是非 JSON 字符串，前 500 字:", value[:500])
            return 2
    if not isinstance(value, dict):
        print("value 类型异常:", type(value).__name__)
        return 2
    if "__raw" in value:
        print("getNetlist 返回非 JSON 文本，前 500 字:", value["__raw"][:500])
        return 2

    comps = value.get("components")
    print("顶层键:", list(value.keys())[:12])
    print("components 类型:", type(comps).__name__, "数量:",
          len(comps) if hasattr(comps, "__len__") else "?")

    # 汇总电容网络
    def dump_cap(ref: str):
        ref = ref.upper()
        if isinstance(comps, dict):
            for _uid, c in comps.items():
                props = c.get("props", {}) or {}
                if str(props.get("Designator", "")).strip().upper() == ref:
                    pim = c.get("pinInfoMap", {}) or {}
                    nets = {}
                    if isinstance(pim, dict):
                        for _pid, p in pim.items():
                            num = p.get("number", p.get("pinNumber", p.get("name", "?")))
                            net = p.get("net", p.get("netName", ""))
                            nets[str(num)] = net
                    print(f"  {ref}: {nets}")
                    return
        print(f"  {ref}: <未找到>")

    for r in ("C1", "C2", "C3"):
        dump_cap(r)

    if ns.write:
        # 保持与现有 fixture 相同的原始结构
        with open(FIXTURE, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
        with open(DEMO_COPY, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
        print("已写入:", FIXTURE)
        print("已写入:", DEMO_COPY)
    return 0


if __name__ == "__main__":
    sys.exit(main())
