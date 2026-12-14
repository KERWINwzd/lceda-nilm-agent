#!/usr/bin/env python
"""Anthropic（Claude）兼容性验证入口。

等价于：python scripts/verify_vendor.py --provider claude

Claude 用 tool_use content block，与 OpenAI 格式不同；本脚本验证该族线格式
能被正确解析并驱动真实规则引擎，再把 tool_result 回灌。

用法：
  python scripts/verify_anthropic.py
  ANTHROPIC_API_KEY=sk-ant-xxx python scripts/verify_anthropic.py
  ANTHROPIC_API_KEY=sk-ant-xxx python scripts/verify_anthropic.py --model claude-3-5-haiku-latest
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_vendor import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(default_provider="claude"))
