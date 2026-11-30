"""ui/llm.py without the real CLI: command line, environment of both modes, output parsing, error codes."""
import json
import os
import subprocess
import unittest
from unittest import mock

from ui import llm


class Proc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, returncode


def fake_run(answer, record):
    def run(cmd, **kw):
        record.append((cmd, kw))
        if isinstance(answer, Exception):
            raise answer
        return answer
    return run


class CliTest(unittest.TestCase):
    def cli(self, answer, mode="subscription", **kw):
        self.calls = []
        return llm.ClaudeCli("C:/proj", mode=mode, exe="claude.exe", run=fake_run(answer, self.calls), **kw)

    def test_command_and_structured_output(self):
        out = {"type": "result", "is_error": False, "result": "tamam", "structured_output": {"spec": {}, "okunan_dosyalar": []},
               "session_id": "s1", "usage": {"input_tokens": 10}, "total_cost_usd": 0.01, "num_turns": 3}
        cli = self.cli(Proc(json.dumps(out)))
        r = cli.run_agent("image-analyst", "görev", schema=llm.ANALYST_SCHEMA, max_turns=12)
        self.assertEqual((r["output"], r["session_id"], r["cost_usd"], r["turns"]),
                         ({"spec": {}, "okunan_dosyalar": []}, "s1", 0.01, 3))
        cmd, kw = self.calls[0]
        self.assertEqual(cmd[:13], ["claude.exe", "-p", "--agent", "image-analyst", "--model", "opus", "--tools",
                                    "Read,Grep,Glob", "--output-format", "stream-json", "--verbose", "--max-turns", "12"])
        self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1]), llm.ANALYST_SCHEMA)
        self.assertEqual((kw["input"], kw["cwd"]), ("görev", "C:/proj"))      # prompt via stdin
        self.assertNotIn("--resume", cmd)
        self.assertNotIn("--effort", cmd)                                       # default: the CLI's own effort
        cli.run_agent("image-analyst", "görev", schema=llm.ANALYST_SCHEMA, effort="medium")
        cmd = self.calls[1][0]
        self.assertEqual(cmd[cmd.index("--effort") + 1], "medium")
        with self.assertRaises(ValueError):
            cli.command("image-analyst", effort="cok")

    def test_stream_progress_and_result_event(self):
        # 11-25 (stream-json, checked on the real CLI): tool uses arrive as assistant events, the answer in `result`
        events = [{"type": "system", "subtype": "init"},
                  {"type": "assistant", "message": {"content": [{"type": "thinking"}, {
                      "type": "tool_use", "name": "Read", "input": {"file_path": "c:\\dev\\cad-agent\\outputs\\p\\girdi\\on.png"}}]}},
                  {"type": "user"},
                  {"type": "result", "is_error": False, "result": "", "structured_output": {"ozet": "x", "okunan_dosyalar": []},
                   "session_id": "s9", "num_turns": 2, "total_cost_usd": 0.02}]
        lines = [json.dumps(e) + "\n" for e in events]

        def run(cmd, on_line=None, **kw):
            for line in lines:
                on_line(line)
            return Proc("".join(lines))
        seen = []
        cli = llm.ClaudeCli("C:/proj", exe="claude.exe", run=run)
        r = cli.run_agent("image-analyst", "görev", schema=llm.ANALYST_SCHEMA, progress=seen.append)
        self.assertEqual((r["output"]["ozet"], r["session_id"], r["tools"]), ("x", "s9", ["Read outputs/p/girdi/on.png"]))
        self.assertEqual(len(seen), 1)
        self.assertTrue(seen[0].startswith("Read outputs/p/girdi/on.png"))

    def test_resume_and_text_fallback(self):
        text = 'özet\n```json\n{"verdict": "uyumlu", "items": [], "okunan_dosyalar": []}\n```'
        cli = self.cli(Proc(json.dumps({"is_error": False, "result": text, "session_id": "s2"})))
        r = cli.run_agent("verifier", "x", schema=llm.VERIFIER_SCHEMA, resume="s1")
        self.assertEqual(r["output"]["verdict"], "uyumlu")
        self.assertEqual(self.calls[0][0][-2:], ["--resume", "s1"])

    def test_subscription_mode_drops_api_key(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-env"}):
            cli = self.cli(Proc(json.dumps({"is_error": False, "result": "x"})))
            cli.run_agent("verifier", "x")
            self.assertNotIn("ANTHROPIC_API_KEY", self.calls[0][1]["env"])

    def test_model_choice(self):
        self.calls = []
        cli = llm.ClaudeCli("C:/proj", exe="claude.exe", model="sonnet", run=fake_run(Proc(json.dumps({"result": "x"})), self.calls))
        cli.run_agent("verifier", "x")
        cmd = self.calls[0][0]
        self.assertEqual(cmd[cmd.index("--model") + 1], "sonnet")
        with self.assertRaises(ValueError):
            llm.ClaudeCli("C:/proj", exe="claude.exe", model="gpt")

    def test_api_key_mode(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANTHROPIC_API_KEY", None)
            with self.assertRaises(llm.ClaudeError) as cm:
                self.cli(Proc("{}"), mode="api_key").run_agent("verifier", "x")
            self.assertEqual(cm.exception.code, "E_CLAUDE_AUTH")
            cli = self.cli(Proc(json.dumps({"is_error": False, "result": "x"})), mode="api_key", api_key="sk-mem")
            cli.run_agent("verifier", "x")
            self.assertEqual(self.calls[0][1]["env"]["ANTHROPIC_API_KEY"], "sk-mem")

    def test_error_codes(self):
        cases = {
            "E_CLAUDE_MISSING": FileNotFoundError(),
            "E_CLAUDE_TIMEOUT": subprocess.TimeoutExpired("claude", 5),
            "E_CLAUDE_AUTH": Proc(json.dumps({"is_error": True, "result": "Invalid API key · Please run /login"}), returncode=1),
            "E_CLAUDE_OUTPUT": Proc("not json", returncode=0),
            "E_CLAUDE_LIMIT": Proc(json.dumps({"is_error": True, "result": "Fable 5.2 requires usage credits. Switch to another model, or manage usage credits at https://claude.ai/settings/usage"}), returncode=1),
        }
        for code, answer in cases.items():
            with self.assertRaises(llm.ClaudeError, msg=code) as cm:
                self.cli(answer).run_agent("verifier", "x")
            self.assertEqual(cm.exception.code, code)
        with self.assertRaises(llm.ClaudeError) as cm:   # schema asked, no structured output and no JSON text
            self.cli(Proc(json.dumps({"is_error": False, "result": "yalnızca metin"}))).run_agent(
                "verifier", "x", schema=llm.VERIFIER_SCHEMA)
        self.assertEqual(cm.exception.code, "E_CLAUDE_OUTPUT")
        missing = llm.ClaudeCli("C:/proj", exe="", run=fake_run(Proc(), []))
        with self.assertRaises(llm.ClaudeError) as cm:
            missing.run_agent("verifier", "x")
        self.assertEqual(cm.exception.code, "E_CLAUDE_MISSING")


if __name__ == "__main__":
    unittest.main()
