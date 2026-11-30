"""CadAgentBridge: Fusion add-in that runs project jobs sent from the project venv.

Flow:
  scripts/fusion_run.py writes outputs/_bridge/inbox/<id>.json
  -> background thread claims it (moves it to running/) and fires a custom event
  -> handler runs scripts/fusion/<job>.py : run_job(ctx) on Fusion's main thread
  -> result is written to outputs/_bridge/results/<id>.json, job file moves to done/

Safety: only scripts directly inside scripts/fusion/ can run; no network; no modal UI during jobs.
Job files are checked (size, JSON object, job name, args object) before anything runs, and no job runs while a
top-level name in the project root would shadow a standard-library module (the root is put on sys.path).
Files are never deleted; finished job files are moved to done/.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import threading
import time
import traceback
from pathlib import Path

import adsk.core

PROJECT_ROOT = Path(__file__).resolve().parents[2]
JOBS_DIR = (PROJECT_ROOT / "scripts" / "fusion").resolve()
# 0.2: purge fusion + specs packages before each job; 0.3: job file checks, stdlib shadowing check, safe stop
BRIDGE_VERSION = "0.3"
JOB_FILE_MAX_BYTES = 1_000_000
JOB_NAME = re.compile(r"[a-z0-9_]+")
# Project packages imported by jobs; purged before every job so edits are picked up without restarting Fusion.
HELPER_PACKAGES = ("fusion", "specs")
BRIDGE_DIR = PROJECT_ROOT / "outputs" / "_bridge"
INBOX = BRIDGE_DIR / "inbox"
RUNNING = BRIDGE_DIR / "running"
RESULTS = BRIDGE_DIR / "results"
DONE = BRIDGE_DIR / "done"
HEARTBEAT = BRIDGE_DIR / "heartbeat.json"
ERROR_LOG = BRIDGE_DIR / "addin_errors.log"

EVENT_ID = "CadAgentBridge.RunJob"
POLL_S = 0.5
HEARTBEAT_S = 2.0

_app = None
_event = None
_handlers = []  # Fusion drops handlers that get garbage-collected, so keep references here.
_stop = threading.Event()
_in_flight = threading.Event()
_thread = None
_info = {}
_status = {"busy_job": None, "jobs_done": 0}

# Survives across jobs while the add-in runs.
# owned_docs: only documents that our jobs created (key -> adsk.core.Document).
STATE = {"owned_docs": {}}


class JobContext:
    """Passed to run_job(ctx). Jobs put measured values into ctx.evidence as they go,
    so the evidence is reported even if the job fails halfway."""

    def __init__(self, job_id, args):
        self.app = _app
        self.project_root = PROJECT_ROOT
        self.job_id = job_id
        self.args = args
        self.state = STATE
        self.evidence = {}
        self.messages = []

    def log(self, msg):
        self.messages.append(str(msg))


def _write_json_atomic(path, data):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    os.replace(tmp, path)


def _log_error(where, text):
    try:
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%dT%H:%M:%S')}] {where}\n{text}\n")
    except Exception:
        pass


def _write_heartbeat(status):
    data = {
        "status": status,
        "time": time.time(),
        "time_iso": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "busy_job": _status["busy_job"],
        "jobs_done": _status["jobs_done"],
    }
    data.update(_info)
    try:
        _write_json_atomic(HEARTBEAT, data)
    except PermissionError:
        pass  # client was reading the file at that moment (Windows); next beat retries


def _helper_mtimes():
    return {f"{pkg}/{p.name}": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(p.stat().st_mtime))
            for pkg in HELPER_PACKAGES for p in sorted((PROJECT_ROOT / pkg).glob("*.py"))}


def _purge_helper_modules():
    # Fusion's Python process lives on between jobs; drop cached helper modules so edits are picked up.
    for name in list(sys.modules):
        if any(name == pkg or name.startswith(pkg + ".") for pkg in HELPER_PACKAGES):
            del sys.modules[name]


def read_job(path):
    """Job file -> (name, args). Raises ValueError for anything but a small JSON object with a valid job name
    (a direct child of scripts/fusion/) and an args object."""
    if path.stat().st_size > JOB_FILE_MAX_BYTES:
        raise ValueError(f"job file larger than {JOB_FILE_MAX_BYTES} bytes")
    job = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(job, dict):
        raise ValueError("job file must hold a JSON object")
    name, args = job.get("job"), job.get("args", {})
    if not isinstance(name, str) or not JOB_NAME.fullmatch(name):
        raise ValueError(f"job name must match [a-z0-9_]+: {name!r}")
    if not isinstance(args, dict):
        raise ValueError("job args must be a JSON object")
    script = (JOBS_DIR / f"{name}.py").resolve()
    if script.parent != JOBS_DIR or not script.is_file():
        raise ValueError(f"job not allowed or missing: {name!r}")
    return name, args


def shadowed_stdlib(root=PROJECT_ROOT):
    """Top-level names in the project root that would hide a standard-library module once the root is on sys.path."""
    names = {p.stem if p.suffix == ".py" else p.name for p in Path(root).iterdir()
             if p.suffix == ".py" or (p.is_dir() and not p.name.startswith("."))}
    return sorted(names & set(sys.stdlib_module_names))


def _finish(job_id, result):
    _write_json_atomic(RESULTS / f"{job_id}.json", result)
    running_file = RUNNING / f"{job_id}.json"
    if running_file.exists():
        os.replace(running_file, DONE / running_file.name)


def _execute(job_id):
    started = time.time()
    result = {"id": job_id, "ok": False, "started_iso": time.strftime("%Y-%m-%dT%H:%M:%S")}
    ctx = None
    out = io.StringIO()
    try:
        name, args = read_job(RUNNING / f"{job_id}.json")
        result["job"] = name
        shadowed = shadowed_stdlib()
        if shadowed:
            raise ValueError(f"project root names shadow standard-library modules: {shadowed}; rename them first")
        _purge_helper_modules()
        if str(PROJECT_ROOT) not in sys.path:
            sys.path.insert(0, str(PROJECT_ROOT))
        spec = importlib.util.spec_from_file_location(f"cadagent_job_{name}", JOBS_DIR / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        ctx = JobContext(job_id, args)
        with contextlib.redirect_stdout(out):
            spec.loader.exec_module(module)
            result["result"] = module.run_job(ctx)
        result["ok"] = True
    except Exception as e:
        result["error"] = f"{type(e).__name__}: {e}"
        result["traceback"] = traceback.format_exc()
    finally:
        result["elapsed_s"] = round(time.time() - started, 3)
        result["evidence"] = ctx.evidence if ctx else {}
        result["log"] = ctx.messages if ctx else []
        result["stdout"] = out.getvalue()
        result["helper_mtimes"] = _helper_mtimes()
        _finish(job_id, result)
        _status["jobs_done"] += 1


class _RunJobHandler(adsk.core.CustomEventHandler):
    def __init__(self):
        super().__init__()

    def notify(self, args):
        try:
            _execute(args.additionalInfo)
        except Exception:
            _log_error("handler", traceback.format_exc())
        finally:
            _status["busy_job"] = None
            _in_flight.clear()


def _poll_loop():
    last_beat = 0.0
    while not _stop.is_set():
        now = time.time()
        if now - last_beat >= HEARTBEAT_S:
            _write_heartbeat("running")
            last_beat = now
        if not _in_flight.is_set():
            jobs = sorted(INBOX.glob("*.json"))
            if jobs:
                job_id = jobs[0].stem
                try:
                    os.replace(jobs[0], RUNNING / jobs[0].name)
                    _status["busy_job"] = job_id
                    _in_flight.set()
                    _app.fireCustomEvent(EVENT_ID, job_id)
                except Exception:
                    tb = traceback.format_exc()
                    _log_error("dispatch", tb)
                    try:
                        _finish(job_id, {"id": job_id, "ok": False, "error": "dispatch failed", "traceback": tb})
                    except Exception:
                        _log_error("dispatch-finish", traceback.format_exc())
                    _status["busy_job"] = None
                    _in_flight.clear()
        _stop.wait(POLL_S)


def _recover_abandoned():
    # Jobs left in running/ by a previous session never finished.
    for f in sorted(RUNNING.glob("*.json")):
        _finish(f.stem, {"id": f.stem, "ok": False, "error": "abandoned: add-in restarted while the job was running"})


def run(context):
    global _app, _event, _thread
    try:
        _app = adsk.core.Application.get()
        for d in (INBOX, RUNNING, RESULTS, DONE):
            d.mkdir(parents=True, exist_ok=True)
        _info.clear()
        _info.update({
            "pid": os.getpid(),
            "bridge_version": BRIDGE_VERSION,
            "fusion_version": _app.version,
            "python": sys.version.split()[0],
            "addin_started_iso": time.strftime("%Y-%m-%dT%H:%M:%S"),
        })
        _recover_abandoned()
        try:
            _app.unregisterCustomEvent(EVENT_ID)  # leftover from an unclean stop
        except Exception:
            pass
        _event = _app.registerCustomEvent(EVENT_ID)
        handler = _RunJobHandler()
        _event.add(handler)
        _handlers.append(handler)
        _stop.clear()
        _in_flight.clear()
        _write_heartbeat("running")
        _thread = threading.Thread(target=_poll_loop, name="CadAgentBridgePoll", daemon=True)
        _thread.start()
    except Exception:
        tb = traceback.format_exc()
        _log_error("run", tb)
        try:
            # Startup only (user-initiated); never during jobs.
            _app.userInterface.messageBox("CadAgentBridge failed to start:\n" + tb)
        except Exception:
            pass


def stop(context):
    global _event, _thread
    try:
        _stop.set()
        if _thread is not None and _thread.is_alive():  # a failed start leaves an unstarted thread (11-15 log)
            _thread.join(timeout=3)
        _thread = None
        if _event is not None:
            for h in _handlers:
                _event.remove(h)
        _handlers.clear()
        if _app is not None:
            _app.unregisterCustomEvent(EVENT_ID)
        _event = None
        _write_heartbeat("stopped")
    except Exception:
        _log_error("stop", traceback.format_exc())
