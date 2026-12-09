"""规则引擎单元测试：用真实结构的网表 fixture 验证每条规则的正确性。

运行：python -m unittest discover -s tests -v
没有 pytest 依赖，纯标准库，评委可离线复现。
"""
import json
import os
import unittest

from lceda_nilm.datasource import load_netlist
from lceda_nilm.rules import load_contract, run_checks

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")


def load_fixture(name, contract="contract.json"):
    nl = load_netlist(os.path.join(FIX, name))
    c = load_contract(os.path.join(FIX, contract))
    return nl, c


class TestGoodBoard(unittest.TestCase):
    """合规工程：全部规则通过，退出码 0。"""

    def test_all_pass(self):
        nl, c = load_fixture("good.json")
        r = run_checks(nl, c, "good")
        self.assertTrue(r.ok, f"合规工程被误判: {[v.message for v in r.violations]}")
        self.assertEqual(r.exit_code(), 0)
        self.assertEqual(r.violation_count if hasattr(r, "violation_count") else len(r.violations), 0)

    def test_netlist_parsed(self):
        nl, _ = load_fixture("good.json")
        s = nl.summary()
        self.assertEqual(s["nets"], 7)
        self.assertGreaterEqual(s["components"], 8)
        self.assertEqual(nl.net_by_name("ADC_CT").pin_refs(),
                         {"R1.2", "D1.2", "C1.1", "U1.3"})


class TestBadIsolation(unittest.TestCase):
    """互感器二次侧无保护直连 ADC：R1 必须拦截。"""

    def test_r1_fires(self):
        nl, c = load_fixture("bad_isolation.json")
        r = run_checks(nl, c, "bad_isolation")
        ids = [v.rule_id for v in r.violations]
        self.assertIn("R1_CT_SECONDARY_PROTECTION", ids)
        self.assertEqual(r.exit_code(), 1)


class TestBadMultiple(unittest.TestCase):
    """多个真实陷阱：抗混叠缺失、幻觉引脚、开尔文违规。"""

    def test_multiple_violations(self):
        nl, c = load_fixture("bad_multiple.json")
        r = run_checks(nl, c, "bad_multiple")
        ids = [v.rule_id for v in r.violations]
        self.assertIn("R2_ANTIALIASING_RC", ids)
        self.assertIn("R4_PIN_LEGALITY", ids)
        self.assertIn("R3_SENSE_KELVIN", ids)
        self.assertFalse(r.ok)

    def test_fix_hint_present(self):
        nl, c = load_fixture("bad_multiple.json")
        r = run_checks(nl, c)
        for v in r.violations:
            self.assertTrue(v.fix_hint, f"{v.rule_id} 缺少修复建议")


class TestDeterminism(unittest.TestCase):
    """确定性：同输入 20 次结果哈希一致（赛事要求可复现）。"""

    def test_stable_hash(self):
        import hashlib
        from lceda_nilm.report import to_json
        nl, c = load_fixture("bad_multiple.json")
        hashes = set()
        for _ in range(20):
            r = run_checks(nl, c, "determinism")
            hashes.add(hashlib.sha256(to_json(r).encode("utf-8")).hexdigest())
        self.assertEqual(len(hashes), 1, "20 次连跑结果不一致")


class TestJlcedaFormat(unittest.TestCase):
    """JLCEDA 原生网表格式（components[].pins[].net）解析。"""

    def test_parse_jlceda(self):
        from lceda_nilm.datasource import parse_jlceda_netlist
        raw = {
            "components": [
                {"designator": "U1", "properties": {"Value": "ESP32-S3"},
                 "pins": [
                     {"pinNumber": "3", "net": "ADC_CT"},
                     {"pinNumber": "2", "net": "GND"},
                 ]},
                {"designator": "R1", "properties": {"Value": "1k"},
                 "pins": [
                     {"pinNumber": "1", "net": "CT_OUT"},
                     {"pinNumber": "2", "net": "ADC_CT"},
                 ]},
            ]
        }
        nl = parse_jlceda_netlist(raw)
        self.assertEqual(nl.net_by_name("ADC_CT").pin_refs(), {"U1.3", "R1.2"})
        self.assertEqual(nl.component_by_ref("R1").value, "1k")


if __name__ == "__main__":
    unittest.main()


class TestRealJLCEDAFormat(unittest.TestCase):
    """真实 lceda-pro getNetlist('JLCEDA') 格式：components 是 dict，引脚在 pinInfoMap。"""

    def test_real_netlist_parsed(self):
        real = os.path.join(FIX, "real_netlist.json")
        if not os.path.exists(real):
            self.skipTest("真实网表样本未生成（需先运行 lceda-pro getNetlist）")
        nl = load_netlist(real)
        s = nl.summary()
        self.assertEqual(s["components"], 9)
        self.assertEqual(s["nets"], 6)
        self.assertGreaterEqual(s["pins"], 14)
        self.assertEqual(
            nl.net_by_name("ADC_CT").pin_refs(), {"R1.2", "C1.1", "U1.10"}
        )

    def test_real_netlist_rules_run(self):
        real = os.path.join(FIX, "real_netlist.json")
        if not os.path.exists(real):
            self.skipTest("真实网表样本未生成")
        nl = load_netlist(real)
        c = load_contract(os.path.join(FIX, "contract.json"))
        from lceda_nilm.rules import run_checks
        r = run_checks(nl, c, "real-cli")
        self.assertIn(r.exit_code(), (0, 1))  # 真实数据能跑出确定性结论


class TestRealProjectGreen(unittest.TestCase):
    """真实工程按专用契约检查应全绿（赛事提交目标）。"""

    def test_real_project_all_green(self):
        real = os.path.join(FIX, "real_netlist.json")
        contract_path = os.path.join(HERE, "..", "examples", "nilm-contract.json")
        if not os.path.exists(real) or not os.path.exists(contract_path):
            self.skipTest("样本或契约未就绪")
        nl = load_netlist(real)
        c = load_contract(contract_path)
        from lceda_nilm.rules import run_checks
        r = run_checks(nl, c, "NILM-CT-ESP32S3-DEMO")
        self.assertTrue(r.ok, f"真实工程未全绿: {[v.message for v in r.violations]}")
        self.assertEqual(r.exit_code(), 0)


class TestCapacitorShort(unittest.TestCase):
    """R7: 电容两端同网络 = 被短接，必须拦截。"""

    def test_r7_clean_on_real_netlist(self):
        """回归：真实工程 C2 已从短路修好（1→3V3, 2→GND），R7 不应误报。

        短路检出能力由 test_r7_custom_short 与 docs 中的历史证据覆盖；
        这里保护"修复后全绿"这一结果不被回退。
        """
        real = os.path.join(FIX, "real_netlist.json")
        if not os.path.exists(real):
            self.skipTest("真实网表样本未就绪")
        nl = load_netlist(real)
        c = load_contract(os.path.join(HERE, "..", "examples", "nilm-contract.json"))
        from lceda_nilm.rules import run_checks
        r = run_checks(nl, c, "r7-clean")
        ids = [v.rule_id for v in r.violations]
        self.assertNotIn("R7_CAPACITOR_SHORT", ids)
        # 显式确认 C2 两端确实分网，避免 fixture 被误改回短路
        c2_nets = [n.strip().upper() for n in nl.nets_of_component("C2")]
        self.assertIn("3V3", c2_nets)
        self.assertIn("GND", c2_nets)

    def test_r7_clean_on_good_board(self):
        """合规工程中所有电容两端不同网，R7 不应误报。"""
        nl, c = load_fixture("good.json")
        from lceda_nilm.rules import rule_capacitor_short
        self.assertEqual(rule_capacitor_short(nl, c), [])

    def test_r7_custom_short(self):
        """构造最小用例：C9 两端都接 VCC，必须拦截。"""
        from lceda_nilm.datasource import parse_nets_json
        from lceda_nilm.rules import rule_capacitor_short, load_contract
        raw = {
            "components": [{"designator": "C9", "value": "100nF", "device": "Capacitor"}],
            "nets": [
                {"name": "VCC", "pins": [
                    {"designator": "C9", "pinNumber": "1"},
                    {"designator": "C9", "pinNumber": "2"},
                ]},
            ],
        }
        nl = parse_nets_json(raw)
        v = rule_capacitor_short(nl, load_contract())
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0].rule_id, "R7_CAPACITOR_SHORT")
