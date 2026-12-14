"""一键演示脚本测试：确保评委体验路径永远可用、闭环成立。"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestQuickDemo(unittest.TestCase):
    def test_demo_loop_and_exit_codes(self):
        """零依赖演示：违规工程退出1 → 合规工程退出0，闭环成立。"""
        r = subprocess.run(
            [sys.executable, os.path.join(ROOT, "scripts", "quick_demo.py"),
             "--no-color"],
            capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("退出码 1 (VIOLATION)", r.stdout)
        self.assertIn("退出码 0 (PASS)", r.stdout)
        self.assertIn("闭环：1 → 0  成立", r.stdout)
        self.assertIn("R2_ANTIALIASING_RC", r.stdout)
        self.assertIn("fix_hint", r.stdout)

    def test_html_report_export(self):
        """HTML 报告可导出（评委可直接双击打开）。"""
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "report.html")
            r = subprocess.run(
                [sys.executable, os.path.join(ROOT, "scripts", "quick_demo.py"),
                 "--no-color", "--html", out],
                capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(os.path.exists(out))
            with open(out, encoding="utf-8") as f:
                html = f.read()
            self.assertIn("<html", html.lower())
            self.assertIn("PASS", html)


if __name__ == "__main__":
    unittest.main()
