#!/usr/bin/env python
"""Google Gemini（functionDeclarations）兼容性验证入口。

等价于：python scripts/verify_vendor.py --provider gemini

Gemini 用 tools=[{function_declarations:[...]}] 且 Key 走 query 参数，
与 OpenAI / Anthropic 均不同；本脚本验证该族线格式的解析、真实执行
与 functionResponse 回灌。

用法：
  python scripts/verify_gemini.py
  GEMINI_API_KEY=xxx python scripts/verify_gemini.py
  GEMINI_API_KEY=xxx python scripts/verify_gemini.py --model gemini-2.0-flash
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_vendor import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(default_provider="gemini"))
