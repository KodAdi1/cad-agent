"""Local web server of the UI (standard library only). Listens on 127.0.0.1 only.

Security:
- every /api call needs the per-launch token in the X-Cad-Token header (a page from another site cannot add it
  without a CORS preflight, which this server never allows) -> no cross-site requests;
- the Host header must be 127.0.0.1:<port> or localhost:<port> (DNS rebinding);
- uploads: one raw file per PUT (allowed extensions, size limit, ASCII name, never overwrites; ui/pipeline.Run);
- /files/<parca>/<path> serves only files under outputs/<parca>/ (no '..', no other folder);
- skills (Faz E): /api/skills lists skills/ and skills_local/, /api/skills/view?id= serves one catalog entry as
  text, uploads go only to skills_local/ (.md, size limit, never overwrite), removal moves to skills_local/_kaldirilan/.
Usage: .venv/Scripts/python.exe -m ui.server [--port 8765] [--no-browser]
"""
import argparse
import json
import mimetypes
import os
import secrets
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import fusion_run  # noqa: E402
from ui import llm  # noqa: E402
from ui import pipeline as pl  # noqa: E402
from ui import skills as sk  # noqa: E402
from sw import connection as sw_connection  # noqa: E402

CADS = tuple(pl.CAD_NAMES)   # fusion, solidworks (scripts/build_part.CADS)

STATIC = Path(__file__).resolve().parent / "static"
MAX_BODY = pl.UPLOAD_MAX_BYTES + 1024


def pick_folder(initial=""):
    """Native Windows folder dialog on this machine (stdlib tkinter, own thread, on top). Returns a path or ''."""
    result = {"path": ""}

    def dialog():
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            result["path"] = filedialog.askdirectory(parent=root, initialdir=initial or None, mustexist=True,
                                                     title="Folder for the .f3d and .step files") or ""
        finally:
            root.destroy()
    worker = threading.Thread(target=dialog, daemon=True)
    worker.start()
    worker.join()
    return str(Path(result["path"])) if result["path"] else ""


class App:
    """Server state: one run at a time, LLM settings (the API key only in memory)."""

    def __init__(self, out_root=None, runner_factory=None, build=None, skills_root=None):
        self.token = secrets.token_urlsafe(24)
        self.out_root = Path(out_root or ROOT / "outputs")
        self.run = None
        # lang (11-30): the agent language (pl.LANGS); Turkish by default
        self.settings = {"mode": "subscription", "model": llm.DEFAULT_MODEL, "cad": "fusion", "lang": "tr"}
        self.api_key = None
        self.runner_factory = runner_factory or (lambda model=None: llm.ClaudeCli(
            ROOT, self.settings["mode"], self.api_key, model=model or self.settings["model"]))
        self.build = build
        self.skills_root = Path(skills_root or ROOT)   # skills/ and skills_local/ live here
        self.picker = pick_folder   # replaced in tests
        self.sw_status = sw_connection.status   # never starts SolidWorks; replaced in tests
        self.lock = threading.Lock()

    def check(self):
        alive, age, hb = fusion_run.bridge_alive()
        exe = llm.find_exe()
        return {"bridge": {"alive": alive, "version": (hb or {}).get("bridge_version"),
                           "age_s": None if age is None else round(age, 1)},
                "solidworks": self.sw_status(), "cad": self.settings["cad"],
                "claude": {"installed": bool(exe), "path": exe},
                "mode": self.settings["mode"], "model": self.settings["model"], "lang": self.settings["lang"],
                "api_key_set": bool(self.api_key or os.environ.get("ANTHROPIC_API_KEY")),
                "python": sys.version.split()[0]}


class Handler(BaseHTTPRequestHandler):
    app = None            # set by make_server
    server_version = "CadAgentUI/1.0"

    def log_message(self, fmt, *args):   # quiet: the UI has its own log
        pass

    # -- helpers ---------------------------------------------------------------------------------------
    def _send(self, status, body=b"", ctype="application/json; charset=utf-8", headers=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data, status=HTTPStatus.OK):
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def _error(self, status, message):
        self._json({"error": message}, status)

    def _host_ok(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _token_ok(self):
        token = self.headers.get("X-Cad-Token", "")
        url = urlparse(self.path)
        if not token and url.path.startswith("/files/"):   # <img src> cannot send headers: ?t=<token> for files only
            token = (parse_qs(url.query).get("t") or [""])[0]
        return secrets.compare_digest(token, self.app.token)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError(f"request body too large ({n} bytes)")
        return self.rfile.read(n) if n else b""

    def _guard(self, api=True):
        if not self._host_ok():
            self._error(HTTPStatus.FORBIDDEN, "invalid Host header")
            return False
        if api and not self._token_ok():
            self._error(HTTPStatus.FORBIDDEN, "missing or wrong session token")
            return False
        return True

    # -- routes ----------------------------------------------------------------------------------------
    def do_GET(self):
        url = urlparse(self.path)
        if url.path in ("/", "/index.html"):
            if not self._guard(api=False):
                return
            html = (STATIC / "index.html").read_text(encoding="utf-8").replace("{{TOKEN}}", self.app.token)
            return self._send(HTTPStatus.OK, html.encode("utf-8"), "text/html; charset=utf-8")
        if url.path.startswith("/static/"):
            if not self._guard(api=False):
                return
            return self._static(url.path[len("/static/"):])
        if not self._guard():
            return
        if url.path == "/api/state":
            return self._json({"run": self.app.run.state() if self.app.run else None, "settings": self.app.settings})
        if url.path == "/api/check":
            return self._json(self.app.check())
        if url.path.startswith("/files/"):
            return self._file(unquote(url.path[len("/files/"):]))
        if url.path == "/api/skills":
            return self._json({"skills": sk.catalog(self.app.skills_root)})
        if url.path == "/api/skills/view":
            try:
                text = sk.read((parse_qs(url.query).get("id") or [""])[0], self.app.skills_root)
            except sk.SkillError as e:
                return self._error(HTTPStatus.NOT_FOUND, str(e))
            return self._send(HTTPStatus.OK, text.encode("utf-8"), "text/plain; charset=utf-8")
        self._error(HTTPStatus.NOT_FOUND, "not found")

    def do_PUT(self):
        url = urlparse(self.path)
        if not self._guard():
            return
        name = (parse_qs(url.query).get("name") or [""])[0]
        if url.path == "/api/skills/upload":
            try:
                with self.app.lock:
                    saved = sk.upload(name, self._body(), self.app.skills_root)
            except (sk.SkillError, ValueError) as e:
                return self._error(HTTPStatus.BAD_REQUEST, str(e))
            return self._json({"saved": saved})
        if url.path != "/api/upload":
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        try:
            data = self._body()
            with self.app.lock:
                if self.app.run is None:
                    raise pl.RunError("enter a part name first (new run)")
                saved = self.app.run.add_input(name, data)
        except (pl.RunError, ValueError) as e:
            return self._error(HTTPStatus.BAD_REQUEST, str(e))
        self._json({"saved": saved})

    def do_POST(self):
        url = urlparse(self.path)
        if not self._guard():
            return
        try:
            body = json.loads(self._body() or b"{}")
            if not isinstance(body, dict):
                raise ValueError("a JSON object is expected")
            result = self._post(url.path, body)
        except (pl.RunError, ValueError, llm.ClaudeError, sk.SkillError) as e:
            return self._error(HTTPStatus.BAD_REQUEST, str(e))
        if result is None:
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        self._json(result)

    def _post(self, path, body):
        app = self.app
        if path == "/api/pick-folder":                     # waits for the user: outside the lock
            chosen = app.picker(str(body.get("initial") or ""))
            if chosen and app.run:
                app.run.set_model_dir(chosen)
            return {"path": chosen}
        with app.lock:
            if path == "/api/new":
                if app.run and app.run.status in ("calisiyor",):
                    raise pl.RunError("a run is in progress; wait until it finishes")
                app.run = pl.Run(str(body.get("parca", "")).strip(), runner=app.runner_factory(),
                                 build=app.build, out_root=app.out_root)
                app.run.cad, app.run.lang = app.settings["cad"], app.settings["lang"]
                return {"ok": True}
            if path in ("/api/input/remove", "/api/input/restore"):
                run = self._require_run()
                fn = run.remove_input if path.endswith("remove") else run.restore_input
                return {"name": fn(str(body.get("name", "")))}
            if path == "/api/skills/remove":
                return {"moved_to": sk.remove(str(body.get("id", "")), app.skills_root)}
            if path == "/api/model-dir":
                self._require_run().set_model_dir(body.get("path") or "")
                return {"ok": True}
            if path == "/api/start":   # 11-25: CAD and model are chosen per run, next to Start analysis
                run = self._require_run()
                cad = body.get("cad") or app.settings["cad"]
                model = body.get("model") or app.settings["model"]
                if cad not in CADS:
                    raise ValueError(f"cad must be one of {CADS}")
                if model not in llm.MODELS:
                    raise ValueError(f"model must be one of {llm.MODELS}")
                chosen = sk.validate_selection(body.get("skills") or [], app.skills_root)   # Faz E: per run
                effort = body.get("effort") or None   # 11-28: thinking depth per run; None = the CLI default
                if effort is not None and effort not in llm.EFFORTS:
                    raise ValueError(f"effort must be one of {llm.EFFORTS}")
                lang = body.get("lang") or app.settings["lang"]   # 11-30: agent language per run
                if lang not in pl.LANGS:
                    raise ValueError(f"lang must be one of {pl.LANGS}")
                if run.status == "girdi":
                    run.cad, run.model, run.skills, run.effort, run.lang = cad, model, chosen, effort, lang
                    if body.get("model"):
                        run.runner = app.runner_factory(model)
                run.start()
                return {"ok": True}
            if path == "/api/gate/preview":   # 11-29: sketch preview with the table's values; saves nothing
                return self._require_run().preview(body.get("values") or {})
            if path == "/api/gate":
                self._require_run().answer_gate(body.get("action"), body.get("values") or {},
                                                body.get("answers") or [], body.get("note") or "")
                return {"ok": True}
            if path == "/api/settings":
                mode = body.get("mode", app.settings["mode"])
                model = body.get("model", app.settings["model"])
                cad = body.get("cad", app.settings["cad"])
                lang = body.get("lang", app.settings["lang"])
                if cad not in CADS:
                    raise ValueError(f"cad must be one of {CADS}")
                if lang not in pl.LANGS:
                    raise ValueError(f"lang must be one of {pl.LANGS}")
                if mode not in llm.MODES:
                    raise ValueError(f"mode must be one of {llm.MODES}")
                if model not in llm.MODELS:
                    raise ValueError(f"model must be one of {llm.MODELS}")
                if app.run and app.run.status == "calisiyor":
                    raise pl.RunError("settings cannot change while a run is in progress")
                app.settings.update(mode=mode, model=model, cad=cad, lang=lang)
                if "api_key" in body:                      # memory only, never written to disk
                    app.api_key = str(body["api_key"]).strip() or None
                if app.run:
                    app.run.runner = app.runner_factory()
                    app.run.cad = cad
                    if app.run.status == "girdi":   # the agent language is fixed once the analysis has started
                        app.run.lang = lang
                return {"ok": True, "settings": app.settings}
        return None

    def _require_run(self):
        if self.app.run is None:
            raise pl.RunError("start a new run first")
        return self.app.run

    def _static(self, rel_path):
        path = (STATIC / rel_path).resolve()
        if STATIC.resolve() not in path.parents or not path.is_file():
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._send(HTTPStatus.OK, path.read_bytes(), ctype)

    def _file(self, rel_path):
        """/files/<parca>/<path>: only inside outputs/<parca>/ of the current run."""
        run = self.app.run
        parts = rel_path.split("/", 1)
        if run is None or len(parts) != 2 or parts[0] != run.parca:
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        base = run.folder.resolve()
        path = (base / parts[1]).resolve()
        if base not in path.parents or not path.is_file():
            return self._error(HTTPStatus.NOT_FOUND, "not found")
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if path.suffix.lower() in (".md", ".txt", ".json"):
            ctype = "text/plain; charset=utf-8"
        self._send(HTTPStatus.OK, path.read_bytes(), ctype)


def make_server(port=8765, app=None):
    app = app or App()
    handler = type("BoundHandler", (Handler,), {"app": app})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    return server, app


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="cad-agent UI (127.0.0.1 only)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()
    server, app = make_server(a.port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"cad-agent UI: {url}  (Ctrl+C or close this window to stop)")
    if not llm.find_exe():
        print("Warning: Claude Code CLI not found; analysis and the visual check will not work (docs/kurulum.md).")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
