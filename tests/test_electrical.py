"""电气参数层测试：IEC 解析 / 实测 / E1–E4 / 契约抽取 / CLI。

重点锁定两件事：
  1) 老契约零配置时电气层绝不改变退出码（保护跨模型 [1,0] 闭环证据）；
  2) AI 写出 1pF 占位电容、1Ω 采样电阻这类"拓扑合规但电气失效"的错误能被抓住。
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lceda_nilm.contract_extract import extract_contract  # noqa: E402
from lceda_nilm.datasource import load_netlist  # noqa: E402
from lceda_nilm.electrical import (check_electrical, measure,  # noqa: E402
                                   parse_capacitance, parse_ct_ratio,
                                   parse_resistance)
from lceda_nilm.model import Component, Net, Netlist  # noqa: E402
from lceda_nilm.rules import load_contract, run_checks  # noqa: E402

GOOD = os.path.join(ROOT, "tests", "fixtures", "good.json")
ELEC_CONTRACT = os.path.join(ROOT, "examples", "electrical-contract.json")


class TestIECParser(unittest.TestCase):
    def test_resistance_forms(self):
        cases = {"470R": 470, "4k7": 4700, "0R1": 0.1, "0.1R": 0.1,
                 "1k": 1000, "10mR": 0.01, "1M": 1e6, "2M2": 2.2e6,
                 "1R5": 1.5, "100": 100, "1.5k": 1500}
        for text, want in cases.items():
            with self.subTest(text=text):
                got = parse_resistance(text)
                self.assertIsNotNone(got)
                self.assertTrue(math.isclose(got, want, rel_tol=1e-9),
                                f"{text} -> {got} != {want}")

    def test_capacitance_forms(self):
        cases = {"10nF": 10e-9, "100nF": 100e-9, "2u2": 2.2e-6,
                 "1µF": 1e-6, "100p": 100e-12, "0.1uF": 1e-7}
        for text, want in cases.items():
            with self.subTest(text=text):
                got = parse_capacitance(text)
                self.assertIsNotNone(got)
                self.assertTrue(math.isclose(got, want, rel_tol=1e-9))

    def test_milli_vs_mega_not_confused(self):
        """大小写敏感：10mR 是 10 毫欧，10MR 是 10 兆欧，差 1e9 倍。"""
        self.assertTrue(math.isclose(parse_resistance("10mR"), 0.01))
        self.assertTrue(math.isclose(parse_resistance("10MR"), 1e7))
        self.assertNotEqual(parse_resistance("10mR"), parse_resistance("10MR"))

    def test_unparseable_returns_none_not_zero(self):
        for text in ("", None, "NC", "DNP", "???"):
            with self.subTest(text=text):
                self.assertIsNone(parse_resistance(text))
                self.assertIsNone(parse_capacitance(text))

    def test_ct_ratio(self):
        self.assertEqual(parse_ct_ratio("CT 1000:1"), 1000.0)
        self.assertEqual(parse_ct_ratio("600:1"), 600.0)
        self.assertIsNone(parse_ct_ratio("ESP32-S3"))


class TestElectricalMeasurement(unittest.TestCase):
    def setUp(self):
        self.nl = load_netlist(GOOD, kind="auto")
        self.contract = load_contract()

    def test_measures_real_values(self):
        m = {x.name: x.value for x in measure(self.nl, self.contract)}
        self.assertTrue(math.isclose(m["抗混叠串联电阻"], 470))
        self.assertTrue(math.isclose(m["抗混叠对地电容"], 10e-9, rel_tol=1e-9))
        self.assertTrue(math.isclose(m["采样电阻阻值"], 0.1))
        self.assertTrue(math.isclose(m["电流互感器变比"], 1000))
        fc = m["抗混叠截止频率 fc"]
        self.assertTrue(math.isclose(fc, 1 / (2 * math.pi * 470 * 10e-9), rel_tol=1e-9))

    def test_zero_config_check_is_empty(self):
        """零配置必须只实测不判定——否则既有跨模型证据会被改变。"""
        self.assertEqual(check_electrical(self.nl, self.contract), [])
        r = run_checks(self.nl, self.contract, project="probe")
        self.assertEqual(r.exit_code(), 0)
        self.assertTrue(r.electrical_metrics)


class TestElectricalRules(unittest.TestCase):
    def setUp(self):
        self.nl = load_netlist(GOOD, kind="auto")
        self.base = load_contract(ELEC_CONTRACT)

    def ids(self, contract=None):
        return [v.rule_id for v in check_electrical(self.nl, contract or self.base)]

    def test_good_board_passes_all_electrical(self):
        self.assertEqual(self.ids(), [])

    def test_e1_fc_below_bandwidth(self):
        c = dict(self.base)
        c["electrical"] = dict(self.base["electrical"], signal_bandwidth_hz=1e6)
        self.assertIn("E1_ANTIALIAS_BANDWIDTH", self.ids(c))

    def test_e1_fc_above_nyquist(self):
        c = dict(self.base)
        c["electrical"] = dict(self.base["electrical"], sample_rate_hz=1000)
        self.assertIn("E1_ANTIALIAS_NYQUIST", self.ids(c))

    def test_e2_shunt_power_and_burden(self):
        c = dict(self.base)
        c["electrical"] = dict(self.base["electrical"], max_current_a=10,
                               adc_fullscale_v=0.05)
        ids = self.ids(c)
        self.assertIn("E2_SENSE_POWER", ids)
        self.assertIn("E2_SENSE_BURDEN_V", ids)

    def test_e3_placeholder_capacitor_caught(self):
        """AI 常写 1pF 占位去耦电容：拓扑 R5 只看"有没有"看不出，E3 必须抓出。"""
        nl = load_netlist(GOOD, kind="auto")
        for comp in nl.components:
            if comp.designator == "C2":  # C2 是 3V3 的对地去耦电容
                comp.value = "1pF"
        v = check_electrical(nl, self.base)
        self.assertTrue(any(x.rule_id == "E3_DECOUPLING_TOO_SMALL" and
                            "C2" in x.message for x in v))

    def test_e1_catches_placeholder_antialias_cap(self):
        """抗混叠电容被写成 1pF 时 fc 飙升，E1 按 Nyquist 抓出。"""
        nl = load_netlist(GOOD, kind="auto")
        for comp in nl.components:
            if comp.designator == "C1":
                comp.value = "1pF"
        v = check_electrical(nl, self.base)
        self.assertTrue(any(x.rule_id == "E1_ANTIALIAS_NYQUIST" for x in v))

    def test_e4_ct_burden(self):
        c = dict(self.base)
        c["electrical"] = dict(self.base["electrical"], primary_max_a=500,
                               adc_fullscale_v=0.1)
        self.assertIn("E4_CT_BURDEN_V", self.ids(c))

    def test_electrical_violation_changes_exit_code(self):
        c = dict(self.base)
        c["electrical"] = dict(self.base["electrical"], max_current_a=10)
        r = run_checks(self.nl, c, project="probe")
        self.assertEqual(r.exit_code(), 1)
        self.assertTrue(any(v.rule_id.startswith("E") for v in r.violations))
        data = r.to_dict()
        self.assertTrue(any(m["name"] == "抗混叠截止频率 fc"
                            for m in data["electrical_metrics"]))

    def test_bad_topology_still_dominates(self):
        """违规工程仍由 R2/R3/R4 主导，电气层叠加不改变拓扑结论。

        注意用窄引脚白名单的 fixture 契约：电气示例契约为了通用用了 41 脚
        全开放白名单，U1.22 在它下面本来就是合法引脚，不会触发 R4。
        """
        bad = load_netlist(os.path.join(ROOT, "tests", "fixtures", "bad_multiple.json"),
                           kind="auto")
        c = load_contract(os.path.join(ROOT, "tests", "fixtures", "contract.json"))
        c["electrical"] = dict(self.base["electrical"], max_current_a=10)
        r = run_checks(bad, c, project="probe")
        self.assertEqual(r.exit_code(), 1)
        ids = {v.rule_id for v in r.violations}
        self.assertTrue({"R2_ANTIALIASING_RC", "R3_SENSE_KELVIN",
                         "R4_PIN_LEGALITY"}.issubset(ids))


class TestContractExtraction(unittest.TestCase):
    def test_extracts_key_fields(self):
        nl = load_netlist(GOOD, kind="auto")
        contract, notes = extract_contract(nl)
        self.assertEqual(contract["ct_secondary_net"], "CT_OUT")
        self.assertEqual(contract["adc_net"], "ADC_CT")
        self.assertEqual(contract["sense_resistor"], "R_SENSE")
        self.assertIn("GND", contract["gnd_nets"])
        self.assertIn("3V3", contract["power_nets"])
        self.assertTrue(notes)  # 必须提示人工复核

    def test_mcu_not_mistaken_for_sense_resistor(self):
        """回归：U1 同时接 SENSE_P/SENSE_N，但采样电阻必须是 R_SENSE。"""
        nl = load_netlist(GOOD, kind="auto")
        contract, _ = extract_contract(nl)
        self.assertNotEqual(contract["sense_resistor"], "U1")
        self.assertEqual(contract["sense_resistor"], "R_SENSE")

    def test_extracted_contract_runs_green(self):
        nl = load_netlist(GOOD, kind="auto")
        contract, _ = extract_contract(nl)
        r = run_checks(nl, contract, project="probe")
        self.assertEqual(r.exit_code(), 0)


class TestCLIElectrical(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, "-m", "lceda_nilm", *args],
                              capture_output=True, text=True, cwd=ROOT)

    def test_electrical_zero_config_exit0(self):
        r = self._run("electrical", GOOD)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("抗混叠截止频率", r.stdout)
        self.assertIn("仅实测不判定", r.stdout)

    def test_electrical_json_shape(self):
        r = self._run("electrical", GOOD, "--contract", ELEC_CONTRACT,
                      "--format", "json")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertTrue(d["electrical_configured"])
        self.assertTrue(d["metrics"])
        self.assertEqual(d["violations"], [])

    def test_init_from_netlist(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "c.json")
            r = self._run("init", "--from-netlist", GOOD, "--out", out)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(out, encoding="utf-8") as f:
                d = json.load(f)
            self.assertEqual(d["sense_resistor"], "R_SENSE")
            self.assertIn("请人工复核", r.stdout)

    def test_electrical_violation_exit1(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            bad = os.path.join(td, "c.json")
            c = load_contract(ELEC_CONTRACT)
            c["electrical"] = dict(c["electrical"], max_current_a=20)
            with open(bad, "w", encoding="utf-8") as f:
                json.dump(c, f)
            r = self._run("electrical", GOOD, "--contract", bad)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("E2_SENSE_POWER", r.stdout)


if __name__ == "__main__":
    unittest.main()
