"""安全与稳定性回归：fail-closed 前置校验 + 报告转义。

这些测试锁定的是"评审/用户最容易忽略、但后果最严重"的漏洞：
  1) 空网表不能判 PASS（fail-open）；
  2) 契约所指对象不存在不能判 PASS（契约矛盾必须停下人工确认）；
  3) 网表/契约内容不能注入 HTML/Markdown 报告。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lceda_nilm.datasource import load_netlist  # noqa: E402
from lceda_nilm.model import Component, Net, Netlist, PinRef  # noqa: E402
from lceda_nilm.report import to_html, to_json, to_markdown  # noqa: E402
from lceda_nilm.rules import (CheckResult, Violation, load_contract,  # noqa: E402
                              run_checks)

GOOD = os.path.join(ROOT, "tests", "fixtures", "good.json")


class TestFailClosed(unittest.TestCase):
    def setUp(self):
        self.contract = load_contract(os.path.join(ROOT, "tests", "fixtures", "contract.json"))
        self.good = load_netlist(GOOD, kind="auto")

    def test_empty_netlist_is_input_error_not_pass(self):
        """空网表 → 退出码 3 INPUT_ERROR，绝不能是 0 PASS。"""
        empty = Netlist(source="probe:empty")
        r = run_checks(empty, self.contract, project="probe")
        self.assertEqual(r.exit_code(), 3)
        self.assertEqual(r.result_label, "INPUT_ERROR")
        self.assertTrue(any(v.rule_id == "E_INPUT_EMPTY_NETLIST" for v in r.input_errors))

    def test_missing_contract_net_is_contract_error(self):
        """契约网络不存在 → 退出码 2 CONTRACT_ERROR（不是 PASS、也不是 1）。"""
        c = dict(self.contract)
        c["adc_net"] = "NO_SUCH_ADC_NET"
        r = run_checks(self.good, c, project="probe")
        self.assertEqual(r.exit_code(), 2)
        self.assertEqual(r.result_label, "CONTRACT_ERROR")
        self.assertTrue(any(v.field if hasattr(v, "field") else True
                            for v in r.contract_errors))
        self.assertTrue(any(v.rule_id == "E_CONTRACT_NET_MISSING" for v in r.contract_errors))

    def test_missing_contract_component_is_contract_error(self):
        """契约采样电阻不存在 → 退出码 2。"""
        c = dict(self.contract)
        c["sense_resistor"] = "NO_SUCH_RS"
        r = run_checks(self.good, c, project="probe")
        self.assertEqual(r.exit_code(), 2)
        self.assertTrue(any(v.rule_id == "E_CONTRACT_COMPONENT_MISSING"
                            for v in r.contract_errors))

    def test_normal_good_board_still_passes(self):
        """回归：正常合规工程仍必须通过（前置校验不误伤）。"""
        r = run_checks(self.good, self.contract, project="probe")
        self.assertEqual(r.exit_code(), 0)
        self.assertEqual(r.result_label, "PASS")

    def test_absent_power_net_is_visible_warning_not_silent(self):
        """契约电源网络全缺失：不判契约错（工程变体合法），但必须留下可见提示。

        这是"静默跳过检查"漏洞的回归：R5 对不存在的电源网络直接 continue，
        若完全不提示，Agent 无法区分"检查通过"和"检查被跳过"。
        """
        c = dict(self.contract)
        c["power_nets"] = ["NO_SUCH_PWR_A", "NO_SUCH_PWR_B"]
        r = run_checks(self.good, c, project="probe")
        self.assertEqual(r.exit_code(), 0)  # 退出码不变：不是契约矛盾
        self.assertEqual(len(r.warnings), 2)
        self.assertTrue(all(v.rule_id == "W_CONTRACT_NET_ABSENT"
                            for v in r.warnings))
        self.assertIn("NO_SUCH_PWR_A", r.warnings[0].message)
        d = r.to_dict()
        self.assertIn("warnings", d)
        self.assertEqual(len(d["warnings"]), 2)

    def test_absent_power_net_does_not_break_closed_loop(self):
        """回归：不存在的电源网络（bad 工程没有 3V3/VCC）不得改变 [1,0] 闭环。"""
        bad = load_netlist(os.path.join(ROOT, "tests", "fixtures", "bad_multiple.json"),
                           kind="auto")
        r_bad = run_checks(bad, self.contract, project="probe")
        r_good = run_checks(self.good, self.contract, project="probe")
        self.assertEqual([r_bad.exit_code(), r_good.exit_code()], [1, 0])
        # bad 工程电源网络缺失应以 warning 体现，而非 error/契约矛盾
        self.assertTrue(any(v.rule_id == "W_CONTRACT_NET_ABSENT"
                            for v in r_bad.warnings))
        self.assertNotIn(2, [r_bad.exit_code(), r_good.exit_code()])

    def test_warning_rendered_in_reports(self):
        """提示必须在 Markdown/HTML 报告里可见，否则修复对评委不可感知。"""
        c = dict(self.contract)
        c["gnd_nets"] = ["NO_SUCH_GND"]
        r = run_checks(self.good, c, project="probe")
        self.assertIn("非致命提示", to_markdown(r))
        self.assertIn("NO_SUCH_GND", to_markdown(r))
        self.assertIn("非致命提示", to_html(r))
        self.assertIn("NO_SUCH_GND", to_html(r))

    def test_cli_exit_code_contract_error(self):
        """CLI 层真实透传退出码 2。"""
        with tempfile.TemporaryDirectory() as td:
            bad_contract = os.path.join(td, "bad_contract.json")
            import json
            c = dict(self.contract)
            c["adc_net"] = "NO_SUCH_ADC_NET"
            with open(bad_contract, "w", encoding="utf-8") as f:
                json.dump(c, f)
            r = subprocess.run(
                [sys.executable, "-m", "lceda_nilm", "check", GOOD,
                 "--contract", bad_contract, "--format", "json"],
                capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


class TestReportEscaping(unittest.TestCase):
    def _result(self):
        return CheckResult(
            project="<script>alert(1)</script>", total=1, passed=0,
            violations=[Violation(
                "R4_PIN_LEGALITY", "error",
                "引脚 <img src=x onerror=alert(1)> 不存在",
                "fix <b>x</b> | y")])

    def test_html_escaped(self):
        h = to_html(self._result())
        self.assertNotIn("<script>alert(1)</script>", h)
        self.assertNotIn("<img src=x onerror=alert(1)>", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertIn("&lt;img", h)

    def test_markdown_escaped(self):
        m = to_markdown(self._result())
        self.assertNotIn("<script>", m)
        self.assertIn("&lt;script&gt;", m)
        self.assertIn("\\|", m)  # 竖线转义，表格不被破坏

    def test_json_has_exit_code_and_fatal_details(self):
        d = to_json(self._result())
        self.assertIn('"exit_code": 1', d)
        self.assertIn("contract_errors", d)
        self.assertIn("input_errors", d)


if __name__ == "__main__":
    unittest.main()
