"""一键跑全套跨模型兼容性验证：测试 + 回放 + 矩阵 + 证据。

用法：python scripts/run_cross_model.py
退出码：0=全部通过；非 0=有失败项。
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def run(cmd, label):
    print(f"\n{'='*60}\n▶ {label}\n{'='*60}")
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        print(f"[FAIL] {label} 退出码={r.returncode}")
        return False
    print(f"[OK] {label}")
    return True


def main():
    py = sys.executable
    ok = True
    ok &= run([py, "-m", "unittest", "discover", "-s", "tests", "-v"],
              "单元测试（含跨模型适配层）")
    ok &= run([py, "-m", "model_adapter", "replay"],
              "10 家厂商离线闭环回放")
    ok &= run([py, "-m", "model_adapter", "matrix",
               "--out", "docs/COMPAT_MATRIX.md",
               "--evidence", "demo/cross_model_evidence.json"],
              "兼容性矩阵 + 证据落盘")
    print(f"\n{'='*60}")
    print("全部通过 ✅" if ok else "存在失败项 ❌")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
