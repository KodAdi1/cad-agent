"""Claude Code CLI adapter for the UI: runs a project subagent headless (`claude -p --agent <name>`).

Why the CLI and not the Agent SDK (docs, 2026-11-16): a user signing in to the unmodified Claude Code binary with
their own subscription is allowed; offering claude.ai login inside a product built on the Agent SDK is not (API key
only). One adapter covers both modes:
  subscription  the user's own Claude Code login; ANTHROPIC_API_KEY is removed from the child environment
                (the CLI would otherwise prefer it)
  api_key       the key comes from the environment or from memory (never written to a file) and is passed on
The agent runs as the main session with only Read/Grep/Glob; --json-schema makes the CLI validate the answer
(structured_output). Usage and cost from --output-format json are returned for the run log.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

AGENT_TOOLS = "Read,Grep,Glob"
MODES = ("subscription", "api_key")
# passed as --model: the user's own default model may need extra usage credits (11-17: Fable 5.2 did); user choice
MODELS = ("opus", "sonnet", "fable")
DEFAULT_MODEL = "opus"
# 11-28: thinking depth (claude --effort). Opus analyses spent 5-8 min in one silent thinking pass (32-48k output
# tokens); a lower effort is faster but may miss drawing details. None = the CLI default.
EFFORTS = ("low", "medium", "high", "xhigh", "max")

_STR_LIST = {"type": "array", "items": {"type": "string"}}
ANALYST_SCHEMA = {   # spec, or (Faz 10 C.1.6) measurement requests first: the pipeline measures and resumes the agent
    "type": "object", "required": ["ozet", "okunan_dosyalar"],
    "properties": {"ozet": {"type": "string"}, "spec": {"type": "object"}, "edit_test": {"type": "object"},
                   "olcum_istekleri": {"type": "array", "items": {"type": "object"}},
                   "modelleme_plani": _STR_LIST,
                   "okunan_dosyalar": _STR_LIST, "gorsel_bulgular": _STR_LIST, "notlar": _STR_LIST},
}
CHANGES_SCHEMA = {
    "type": "object", "required": ["ozet", "degisiklikler", "okunan_dosyalar"],
    "properties": {"ozet": {"type": "string"}, "degisiklikler": {"type": "object"}, "edit_test": {"type": "object"},
                   "okunan_dosyalar": _STR_LIST, "gorsel_bulgular": _STR_LIST, "notlar": _STR_LIST},
}
VERIFIER_SCHEMA = {
    "type": "object", "required": ["ozet", "verdict", "items", "okunan_dosyalar"],
    "properties": {
        "ozet": {"type": "string"},
        "verdict": {"type": "string", "enum": ["uyumlu", "farklı", "belirsiz"]},
        "items": {"type": "array", "items": {"type": "object", "properties": {
            "no": {"type": "integer"}, "sonuc": {"type": "string"}, "not": {"type": "string"}}}},
        "ek_bulgular": {"type": "array", "items": {"type": "object", "properties": {
            "onem": {"type": "string", "enum": ["önemli", "küçük"]}, "not": {"type": "string"}}}},
        "onerilen_spec_degisiklikleri": _STR_LIST, "okunan_dosyalar": _STR_LIST},
}
_AUTH_HINTS = re.compile(r"log ?in|authenticat|unauthori[sz]ed|invalid api key|\b401\b|credential|oauth", re.I)
_LIMIT_HINTS = re.compile(r"usage credits|usage limit|rate limit|limit reached|switch to another model|\b429\b", re.I)


class ClaudeError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


NATIVE_EXE = Path.home() / ".local" / "bin" / "claude.exe"   # native installer target (install.ps1)


def find_exe():
    """claude on PATH, else the native install location: a process started before the install has a stale PATH."""
    found = shutil.which("claude")
    if found:
        return found
    return str(NATIVE_EXE) if NATIVE_EXE.is_file() else None


def stream_run(cmd, input, cwd, env, timeout, on_line=None, **_):
    """subprocess.run for --output-format stream-json (11-25): stdout is read line by line and every line goes to
    on_line as it arrives (progress), stderr is drained in a thread, the process is killed at the timeout."""
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace")
    timer = threading.Timer(timeout, proc.kill)
    err = []
    drain = threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True)
    timer.start()
    drain.start()
    lines = []
    try:
        proc.stdin.write(input)
        proc.stdin.close()
        for line in proc.stdout:
            lines.append(line)
            if on_line:
                on_line(line)
        rc = proc.wait()
    finally:
        expired = not timer.is_alive()
        timer.cancel()
    drain.join(5)
    if expired:
        raise subprocess.TimeoutExpired(cmd, timeout)
    return subprocess.CompletedProcess(cmd, rc, "".join(lines), "".join(err))


def tool_summary(event):
    """'Read outputs/x/girdi/on.png' for each tool use in a stream-json assistant event."""
    out = []
    if event.get("type") != "assistant":
        return out
    for c in (event.get("message") or {}).get("content") or []:
        if c.get("type") != "tool_use":
            continue
        args = c.get("input") or {}
        target = args.get("file_path") or args.get("pattern") or args.get("path") or ""
        if target:
            target = str(target).replace("\\", "/")
            target = target.split("/cad-agent/", 1)[-1]
        out.append(f"{c.get('name')} {target}".strip())
    return out


class ClaudeCli:
    def __init__(self, root, mode="subscription", api_key=None, exe=None, run=stream_run, model=DEFAULT_MODEL):
        if mode not in MODES:
            raise ValueError(f"mode {mode!r} not in {MODES}")
        if model not in MODELS:
            raise ValueError(f"model {model!r} not in {MODELS}")
        self.root, self.mode, self.api_key, self.model = str(root), mode, api_key, model
        self.exe = exe if exe is not None else find_exe()
        self._run = run

    def env(self):
        env = dict(os.environ)
        if self.mode == "subscription":
            env.pop("ANTHROPIC_API_KEY", None)
        else:
            key = self.api_key or os.environ.get("ANTHROPIC_API_KEY")
            if not key:
                raise ClaudeError("E_CLAUDE_AUTH", "API key mode is selected but there is no key (ANTHROPIC_API_KEY or "
                                                   "a key entered in the UI)")
            env["ANTHROPIC_API_KEY"] = key
        return env

    def command(self, agent, schema=None, max_turns=40, resume=None, effort=None):
        """The prompt goes to stdin (no command-line length limit)."""
        cmd = [self.exe, "-p", "--agent", agent, "--model", self.model, "--tools", AGENT_TOOLS,
               "--output-format", "stream-json", "--verbose", "--max-turns", str(max_turns)]
        if effort is not None:
            if effort not in EFFORTS:
                raise ValueError(f"effort {effort!r} not in {EFFORTS}")
            cmd += ["--effort", effort]
        if schema is not None:
            cmd += ["--json-schema", json.dumps(schema, ensure_ascii=False, separators=(",", ":"))]
        if resume:
            cmd += ["--resume", resume]
        return cmd

    def run_agent(self, agent, prompt, schema=None, max_turns=40, timeout=1800, resume=None, progress=None,
                  effort=None):
        """-> {"output", "text", "session_id", "usage", "cost_usd", "turns", "duration_s", "tools"}; raises
        ClaudeError. progress(text) gets every tool use as it happens ("Read …/on.png"); effort: EFFORTS or None."""
        if not self.exe:
            raise ClaudeError("E_CLAUDE_MISSING", "Claude Code CLI not found (claude). Setup: docs/kurulum.md")
        t0 = time.time()
        tools = []

        def on_line(line):
            event = _parse_json(line.strip())
            for s in tool_summary(event or {}):
                tools.append(s)
                if progress:
                    progress(f"{s}  ({time.time() - t0:.0f} s)")
        try:
            proc = self._run(self.command(agent, schema, max_turns, resume, effort), input=prompt, cwd=self.root,
                             env=self.env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=timeout, on_line=on_line)
        except FileNotFoundError:
            raise ClaudeError("E_CLAUDE_MISSING", f"cannot run the Claude Code CLI: {self.exe}") from None
        except subprocess.TimeoutExpired:
            raise ClaudeError("E_CLAUDE_TIMEOUT", f"{agent} did not finish within {timeout:.0f} s") from None
        data = _result_event(proc.stdout)
        if proc.returncode != 0 or data is None or data.get("is_error"):
            text = (data or {}).get("result") or proc.stderr or proc.stdout
            code = ("E_CLAUDE_LIMIT" if _LIMIT_HINTS.search(str(text)) else
                    "E_CLAUDE_AUTH" if _AUTH_HINTS.search(str(text)) else "E_CLAUDE_OUTPUT")
            raise ClaudeError(code, f"{agent}: {str(text).strip()[:600]}")
        output = data.get("structured_output") if schema is not None else None
        if schema is not None and output is None:
            output = _json_block(data.get("result"))
            if output is None:
                raise ClaudeError("E_CLAUDE_OUTPUT", f"{agent}: no structured output "
                                                     f"(last text: {str(data.get('result'))[:300]!r})")
        return {"output": output, "text": data.get("result"), "session_id": data.get("session_id"),
                "usage": data.get("usage"), "cost_usd": data.get("total_cost_usd"), "turns": data.get("num_turns"),
                "duration_s": round(time.time() - t0, 1), "tools": tools}


def _result_event(stdout):
    """The final result of a run: the `result` event of stream-json output (or one JSON object)."""
    whole = _parse_json(stdout)
    if whole is not None:
        return whole
    for line in reversed((stdout or "").splitlines()):
        event = _parse_json(line.strip())
        if event is not None and event.get("type") == "result":
            return event
    return None


def _parse_json(text):
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _json_block(text):
    """Fallback: the last ```json block (or the whole text) of a plain answer."""
    if not isinstance(text, str):
        return None
    blocks = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.S)
    for candidate in reversed(blocks or [text.strip()]):
        data = _parse_json(candidate)
        if data is not None:
            return data
    return None


class FakeRunner:
    """Test stand-in for ClaudeCli: returns queued answers per agent and records the prompts."""

    def __init__(self, answers):
        self.answers = {k: list(v) for k, v in answers.items()}
        self.calls = []

    def run_agent(self, agent, prompt, schema=None, max_turns=40, timeout=1800, resume=None, progress=None,
                  effort=None):
        self.calls.append({"agent": agent, "prompt": prompt, "schema": schema, "resume": resume, "effort": effort})
        if progress:
            progress("Read (sahte)")
        answer = self.answers[agent].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"output": answer, "text": "", "session_id": f"fake-{len(self.calls)}", "usage": {},
                "cost_usd": 0.0, "turns": 1, "duration_s": 0.0}
