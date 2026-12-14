#!/usr/bin/env python
"""字节跳动豆包（Doubao / 火山方舟）兼容性验证入口。

等价于：python scripts/verify_vendor.py --provider doubao

注意：火山方舟的 model 通常需要填推理接入点 ID（形如 ep-2024xxxx-xxxxx），
而不是模型展示名。用 --model 覆盖即可：
  ARK_API_KEY=xxx python scripts/verify_doubao.py --model ep-2024xxxx-xxxxx

用法：
  python scripts/verify_doubao.py
  ARK_API_KEY=xxx python scripts/verify_doubao.py --model <endpoint-id>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_vendor import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(default_provider="doubao"))
