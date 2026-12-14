"""厂商在线验证器测试：四家入口 + 无 Key 诚实跳过 + 三类协议回灌构造。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from verify_vendor import _roundtrip_body, online_verify  # noqa: E402
from model_adapter.contract import ToolCall  # noqa: E402
from model_adapter.providers import get_provider  # noqa: E402

VENDORS = [
    ("verify_openai.py", "openai", "OPENAI_API_KEY"),
    ("verify_anthropic.py", "claude", "ANTHROPIC_API_KEY"),
    ("verify_doubao.py", "doubao", "ARK_API_KEY"),
    ("verify_gemini.py", "gemini", "GEMINI_API_KEY"),
]


def _run_script(script: str, args: list, env: dict):
    return subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", script)] + args,
        capture_output=True, text=True, cwd=ROOT, env=env)


class TestVendorEntrypoints(unittest.TestCase):
    def test_four_entrypoints_offline(self):
        """四家入口在 --offline-only 下都应跑通真实离线闭环。"""
        with tempfile.TemporaryDirectory() as td:
            for script, key, _ in VENDORS:
                with self.subTest(script=script):
                    out = os.path.join(td, f"{key}.json")
                    r = _run_script(script, ["--offline-only", "--out", out], dict(os.environ))
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    with open(out, encoding="utf-8") as f:
                        ev = json.load(f)
                    self.assertEqual(ev["provider"], key)
                    self.assertEqual(ev["offline"]["exit_sequence"], [1, 0])
                    self.assertTrue(ev["offline"]["loop_ok"])
                    self.assertEqual(ev["online"]["status"], "SKIP")

    def test_four_entrypoints_no_key_skip_live(self):
        """无 Key 且未指定 --offline-only 时也必须 SKIP，不得联网或伪造。"""
        with tempfile.TemporaryDirectory() as td:
            for script, key, env_key in VENDORS:
                with self.subTest(script=script):
                    env = dict(os.environ)
                    env.pop(env_key, None)
                    out = os.path.join(td, f"{key}.json")
                    r = _run_script(script, ["--out", out], env)
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    with open(out, encoding="utf-8") as f:
                        ev = json.load(f)
                    self.assertFalse(ev["key_ready"])
                    self.assertEqual(ev["online"]["status"], "SKIP")
                    self.assertIn(env_key, ev["online"]["reason"])


class TestRoundtripBody(unittest.TestCase):
    def setUp(self):
        self.call = ToolCall(
            name="lceda_nilm_check",
            arguments={"netlist": "tests/fixtures/bad_multiple.json"},
            call_id="call_1")
        self.payload = {"exit_code": 1, "result": "VIOLATION", "violations": []}

    def test_openai_roundtrip(self):
        p = get_provider("openai")
        base = {"body": {"messages": [{"role": "system", "content": "s"},
                                      {"role": "user", "content": "u"}]}}
        raw1 = {"choices": [{"message": {
            "content": None,
            "tool_calls": [{"id": "call_1", "type": "function",
                            "function": {"name": "lceda_nilm_check", "arguments": "{}"}}]}}]}
        body = _roundtrip_body(p, base, raw1, self.call, self.payload)
        self.assertEqual(body["messages"][-2]["role"], "assistant")
        self.assertEqual(body["messages"][-2]["tool_calls"], raw1["choices"][0]["message"]["tool_calls"])
        self.assertEqual(body["messages"][-1]["role"], "tool")
        self.assertEqual(body["messages"][-1]["tool_call_id"], "call_1")
        self.assertIn("VIOLATION", body["messages"][-1]["content"])

    def test_anthropic_roundtrip(self):
        p = get_provider("claude")
        base = {"body": {"messages": [{"role": "user", "content": "u"}]}}
        blocks = [{"type": "tool_use", "id": "call_1", "name": "lceda_nilm_check",
                   "input": {"netlist": "tests/fixtures/bad_multiple.json"}}]
        raw1 = {"content": blocks}
        body = _roundtrip_body(p, base, raw1, self.call, self.payload)
        self.assertEqual(body["messages"][-2], {"role": "assistant", "content": blocks})
        tr = body["messages"][-1]["content"][0]
        self.assertEqual(tr["type"], "tool_result")
        self.assertEqual(tr["tool_use_id"], "call_1")
        self.assertIn("VIOLATION", tr["content"])

    def test_gemini_roundtrip(self):
        p = get_provider("gemini")
        base = {"body": {"contents": [{"role": "user", "parts": [{"text": "u"}]}]}}
        parts = [{"functionCall": {"name": "lceda_nilm_check", "args": {"netlist": "x"}}}]
        raw1 = {"candidates": [{"content": {"parts": parts}}]}
        body = _roundtrip_body(p, base, raw1, self.call, self.payload)
        self.assertEqual(body["contents"][-2], {"role": "model", "parts": parts})
        fr = body["contents"][-1]["parts"][0]["functionResponse"]
        self.assertEqual(fr["name"], "lceda_nilm_check")
        self.assertEqual(fr["response"]["exit_code"], 1)


class TestOnlineVerifyNoKey(unittest.TestCase):
    def test_no_key_returns_skip_without_network(self):
        for _, key, env_key in VENDORS:
            with self.subTest(provider=key):
                saved = os.environ.pop(env_key, None)
                try:
                    out = online_verify(get_provider(key))
                    self.assertEqual(out["status"], "SKIP")
                    self.assertIn(env_key, out["reason"])
                finally:
                    if saved is not None:
                        os.environ[env_key] = saved


if __name__ == "__main__":
    unittest.main()
