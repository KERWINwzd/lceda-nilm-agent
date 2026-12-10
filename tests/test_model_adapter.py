"""跨模型适配层测试：协议兼容 + 闭环回放 + 矩阵确定性。"""
from __future__ import annotations

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from model_adapter.adapters import (parse_tool_calls, render_tools,
                                    system_instruction, tool_result_message)
from model_adapter.audit import audit_all, summary
from model_adapter.contract import TOOLS, build_system_prompt
from model_adapter.live import build_request
from model_adapter.providers import (PROTO_ANTHROPIC, PROTO_GEMINI,
                                     PROTO_OPENAI, PROVIDERS, get_provider)
from model_adapter.replay import (BAD_NETLIST, GOOD_NETLIST,
                                  recorded_response, replay_provider)


class TestProtocolRendering(unittest.TestCase):
    def test_render_all_three_protocols(self):
        for proto in (PROTO_OPENAI, PROTO_ANTHROPIC, PROTO_GEMINI):
            with self.subTest(protocol=proto):
                out = render_tools(proto, TOOLS)
                self.assertIn("tools", out)
                if proto == PROTO_OPENAI:
                    self.assertTrue(all(t["type"] == "function" for t in out["tools"]))
                    names = [t["function"]["name"] for t in out["tools"]]
                elif proto == PROTO_ANTHROPIC:
                    self.assertTrue(all("input_schema" in t for t in out["tools"]))
                    names = [t["name"] for t in out["tools"]]
                else:
                    decls = out["tools"][0]["function_declarations"]
                    names = [t["name"] for t in decls]
                self.assertIn("lceda_nilm_check", names)

    def test_system_prompt_placement(self):
        sp = build_system_prompt()
        self.assertIn("退出码", sp)
        oa = system_instruction(PROTO_OPENAI, sp)
        self.assertEqual(oa["messages"][0]["role"], "system")
        an = system_instruction(PROTO_ANTHROPIC, sp)
        self.assertIn("退出码", an["system"])
        ge = system_instruction(PROTO_GEMINI, sp)
        self.assertIn("system_instruction", ge)


class TestResponseParsing(unittest.TestCase):
    def test_three_wire_formats_parse_to_same_call(self):
        parsed = []
        for i, proto in enumerate((PROTO_OPENAI, PROTO_ANTHROPIC, PROTO_GEMINI), 1):
            resp = recorded_response(proto, BAD_NETLIST, i)
            calls = parse_tool_calls(proto, resp)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0].name, "lceda_nilm_check")
            parsed.append(calls[0].arguments)
        # 三家线格式解析出的参数必须完全一致
        self.assertEqual(parsed[0], parsed[1])
        self.assertEqual(parsed[1], parsed[2])
        self.assertEqual(parsed[0]["netlist"], BAD_NETLIST)

    def test_tool_result_roundtrip(self):
        for proto in (PROTO_OPENAI, PROTO_ANTHROPIC, PROTO_GEMINI):
            msg = tool_result_message(proto, "call_x", {"exit_code": 1})
            self.assertTrue(msg)
            self.assertIn("exit_code", json.dumps(msg, ensure_ascii=False))


class TestReplayLoop(unittest.TestCase):
    def test_all_vendors_offline_loop(self):
        self.assertEqual(len(PROVIDERS), 10)
        for p in PROVIDERS:
            with self.subTest(provider=p.key):
                t = replay_provider(p)
                self.assertTrue(t.ok, t.reason)
                self.assertEqual(t.exit_sequence, [1, 0])
                # 违规步骤必须带可执行 fix_hint
                self.assertTrue(t.steps[0].fix_hints)
                self.assertIn("R2_ANTIALIASING_RC", t.steps[0].violation_ids)

    def test_three_protocol_families_covered(self):
        protos = {p.protocol for p in PROVIDERS}
        self.assertEqual(protos, {PROTO_OPENAI, PROTO_ANTHROPIC, PROTO_GEMINI})


class TestAuditMatrix(unittest.TestCase):
    def test_all_offline_full_score(self):
        rows = audit_all()
        s = summary(rows)
        self.assertTrue(s["all_offline_pass"])
        self.assertEqual(s["offline_full_score_vendors"], 10)
        for r in rows:
            self.assertEqual(r.offline_score, 7, f"{r.provider.key}: {r.dims}")

    def test_matrix_deterministic(self):
        from model_adapter.report import matrix_markdown
        a = matrix_markdown(audit_all())
        b = matrix_markdown(audit_all())
        self.assertEqual(a, b)

    def test_d8_no_key_not_fake(self):
        # 无 Key 且无有效证据时 D8 必须是 NO-KEY；不得虚报
        rows = audit_all()
        allowed = ("PASS", "NO-KEY", "READY", "RUN-PROVED", "RUN-CLAIMED")
        for r in rows:
            self.assertIn(r.dims["D8"], allowed)
            if not os.environ.get(r.provider.env_key):
                if r.dims["D8"] in ("RUN-PROVED", "RUN-CLAIMED"):
                    # 真实运行等级必须附带严格校验通过的证据与身份
                    self.assertIsNotNone(r.run_evidence)
                    self.assertTrue(r.run_evidence["model_id"])
                else:
                    self.assertEqual(r.dims["D8"], "NO-KEY")

    def test_deepseek_run_proved_from_real_evidence(self):
        # DeepSeek 的真实会话接力证据应被识别为 RUN-PROVED
        ev_path = os.path.join(ROOT, "demo", "deepseek_run_evidence.json")
        if not os.path.exists(ev_path):
            self.skipTest("DeepSeek 运行证据文件未生成")
        rows = {r.provider.key: r for r in audit_all()}
        ds = rows["deepseek"]
        self.assertEqual(ds.dims["D8"], "RUN-PROVED")
        self.assertIn("deepseek", ds.run_evidence["model_id"].lower())
        self.assertEqual(ds.run_evidence["file"], "demo/deepseek_run_evidence.json")

    def test_qwen_run_proved_from_real_evidence(self):
        # 通义第二次会话：环境检出 custom-local:qwen4-max，身份可自动证明 → RUN-PROVED
        ev_path = os.path.join(ROOT, "demo", "qwen_run_evidence.json")
        if not os.path.exists(ev_path):
            self.skipTest("通义运行证据文件未生成")
        with open(ev_path, encoding="utf-8") as f:
            ev = json.load(f)
        self.assertTrue(ev["model_id_matched"])  # 如实保留环境检出结果
        self.assertIn("qwen", ev["model_identity"]["env"]["CODEBUDDY_CURRENT_MODEL_ID"].lower())
        self.assertEqual(ev["exit_sequence"], [1, 0])
        self.assertTrue(ev["loop_ok"])
        # 证据里的 project 标签必须跟随厂商，不得残留 deepseek-run 误导评委
        self.assertEqual(ev["steps"]["violation"]["report_json"]["project"], "qwen-run")
        self.assertEqual(ev["steps"]["after_fix"]["report_json"]["project"], "qwen-run")

        rows = {r.provider.key: r for r in audit_all()}
        qw = rows["qwen"]
        self.assertEqual(qw.dims["D8"], "RUN-PROVED")
        self.assertTrue(qw.run_evidence["model_id_matched"])
        self.assertIn("qwen", qw.run_evidence["model_id"].lower())
        self.assertEqual(qw.run_evidence["file"], "demo/qwen_run_evidence.json")

    def test_hunyuan_run_proved_with_decoupled_identity(self):
        # 混元：厂商 key=hunyuan，但会话标识为 hy4flash；--identity-key 分离后仍应升级 RUN-PROVED
        ev_path = os.path.join(ROOT, "demo", "hunyuan_run_evidence.json")
        if not os.path.exists(ev_path):
            self.skipTest("混元运行证据文件未生成")
        rows = {r.provider.key: r for r in audit_all()}
        hy = rows["hunyuan"]
        self.assertEqual(hy.dims["D8"], "RUN-PROVED")
        self.assertIn("hy4", hy.run_evidence["model_id"].lower())
        self.assertTrue(hy.run_evidence["model_id_matched"])

    def test_summary_has_graded_real_run_fields(self):
        s = summary(audit_all())
        self.assertIn("run_proved", s)
        self.assertIn("run_claimed", s)
        self.assertNotIn("real_run_proved", s)
        self.assertIn("deepseek", s["run_proved"])
        if os.path.exists(os.path.join(ROOT, "demo", "qwen_run_evidence.json")):
            self.assertIn("qwen", s["run_proved"])
            self.assertNotIn("qwen", s["run_claimed"])


class TestModelRunProof(unittest.TestCase):
    def test_prove_script_generates_evidence(self):
        """取证脚本：读取会话模型身份 + 真实跑闭环 + 生成证据。"""
        import tempfile
        import subprocess as sp
        out = os.path.join(tempfile.gettempdir(), "lceda_proof_test.json")
        r = sp.run([sys.executable,
                    os.path.join(ROOT, "scripts", "prove_model_run.py"),
                    "--expect-model", "any-model",
                    "--out", out],
                   capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(out, encoding="utf-8") as f:
            ev = json.load(f)
        self.assertEqual(ev["exit_sequence"], [1, 0])
        self.assertTrue(ev["loop_ok"])
        self.assertIn("model_identity", ev)
        self.assertIn("session_id", ev["model_identity"])
        self.assertIn("env", ev["model_identity"])
        self.assertEqual(ev["identity_key"], "any-model")  # 默认与 expect-model 相同
        # project 标签必须跟随 --expect-model，防止 qwen 证据里残留 deepseek-run
        self.assertEqual(ev["steps"]["violation"]["report_json"]["project"], "any-model-run")
        self.assertEqual(ev["steps"]["after_fix"]["report_json"]["project"], "any-model-run")
        # expect-model 故意用不匹配值，验证脚本如实报 False（不伪造匹配）
        self.assertFalse(ev["model_id_matched"])
        os.remove(out)

    def test_identity_key_decouples_vendor_from_session_model(self):
        """厂商 key 与会话模型代号分离：混元厂商=hunyuan，会话标识=hy4flash。"""
        import tempfile
        import subprocess as sp
        out = os.path.join(tempfile.gettempdir(), "lceda_proof_identity_test.json")
        env = dict(os.environ)
        env["CODEBUDDY_CURRENT_MODEL_ID"] = "hy4flash-test"
        r = sp.run([sys.executable,
                    os.path.join(ROOT, "scripts", "prove_model_run.py"),
                    "--expect-model", "hunyuan",
                    "--identity-key", "hy4flash-test",
                    "--out", out],
                   capture_output=True, text=True, cwd=ROOT, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(out, encoding="utf-8") as f:
            ev = json.load(f)
        self.assertEqual(ev["claimed_model"], "hunyuan")       # 厂商 key 用于矩阵识别
        self.assertEqual(ev["identity_key"], "hy4flash-test")  # 会话代号用于身份匹配
        self.assertTrue(ev["model_id_matched"])
        self.assertEqual(ev["model_identity"]["env"]["CODEBUDDY_CURRENT_MODEL_ID"],
                         "hy4flash-test")  # 环境原始值如实记录
        self.assertEqual(ev["steps"]["violation"]["report_json"]["project"], "hunyuan-run")
        os.remove(out)


class TestLiveNoKey(unittest.TestCase):
    def test_no_key_returns_none_request(self):
        # 确保没有 Key 时构造请求返回 None（不发起网络）
        saved = {}
        for p in PROVIDERS:
            saved[p.env_key] = os.environ.pop(p.env_key, None)
        try:
            for p in PROVIDERS:
                self.assertIsNone(build_request(p), f"{p.key} 应无请求")
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v

    def test_unknown_provider(self):
        self.assertIsNone(get_provider("no-such-model"))


if __name__ == "__main__":
    unittest.main()
