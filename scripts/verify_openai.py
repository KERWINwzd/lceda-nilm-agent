#!/usr/bin/env python
"""OpenAI（GPT 系列）兼容性验证入口。

等价于：python scripts/verify_vendor.py --provider openai

有 Key 时真实在线闭环（发请求 → 解析 tool_call → 真实执行 → 回灌）；
无 Key 时只做离线协议回放并明确 SKIP，不伪造。

用法：
  python scripts/verify_openai.py
  OPENAI_API_KEY=sk-xxx python scripts/verify_openai.py
  OPENAI_API_KEY=sk-xxx python scripts/verify_openai.py --model gpt-4o-mini
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_vendor import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(default_provider="openai"))
