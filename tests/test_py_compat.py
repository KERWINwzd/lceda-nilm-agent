"""Python 跨版本语法兼容测试。

背景：README 声明支持 Python 3.9+。通义 agent 在较老 Python（≤3.11）上运行时，
datasource.py 因 f-string 表达式内出现反斜杠（PEP 701 仅 3.12+ 允许）报 SyntaxError。
本测试防止此类"只在老版本暴露"的语法回退，保证任意模型 agent 的环境都能加载本包。
"""
from __future__ import annotations

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# f-string 的 {} 表达式内含反斜杠 —— Python ≤3.11 会 SyntaxError
# 字符类只排除 } 与换行（不能排除引号，否则 rstrip('/\\') 里的引号会漏检）
FSTRING_BACKSLASH = re.compile(
    r"""f"[^"\n]*\{[^}\n]*\\[^}\n]*\}|f'[^'\n]*\{[^}\n]*\\[^}\n]*\}"""
)
SRC_DIRS = ["lceda_nilm", "model_adapter", "scripts"]


class TestPythonCompat(unittest.TestCase):
    def _py_files(self):
        files = []
        for d in SRC_DIRS:
            full = os.path.join(ROOT, d)
            for name in os.listdir(full):
                if name.endswith(".py"):
                    files.append(os.path.join(full, name))
        return files

    def test_no_backslash_inside_fstring_expr(self):
        offenders = []
        for fp in self._py_files():
            with open(fp, encoding="utf-8") as f:
                for lineno, line in enumerate(f, 1):
                    if FSTRING_BACKSLASH.search(line):
                        offenders.append(
                            f"{os.path.relpath(fp, ROOT)}:{lineno}: {line.strip()}"
                        )
        self.assertEqual(offenders, [],
                         "f-string 表达式内不得含反斜杠（Python ≤3.11 会 SyntaxError）:\n"
                         + "\n".join(offenders))

    def test_all_source_parses(self):
        """所有源码能被 ast 解析（语法合法）。"""
        import ast
        for fp in self._py_files():
            with self.subTest(file=os.path.basename(fp)):
                with open(fp, encoding="utf-8") as f:
                    ast.parse(f.read(), filename=fp)


if __name__ == "__main__":
    unittest.main()
