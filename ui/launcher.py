"""CadAgent.exe entry point (PyInstaller --onefile): finds the project, starts the UI server with the project's
venv Python on a free 127.0.0.1 port; the server opens the browser. Standard library only (bundled alone).

Project root: "root" in cad-agent.json next to the exe, else the exe's folder or one of its parents that holds
ui/server.py and .venv/Scripts/python.exe. Closing this window stops the server.
"""
import json
import socket
import subprocess
import sys
from pathlib import Path


def _is_root(p):
    return (p / "ui" / "server.py").is_file() and (p / ".venv" / "Scripts" / "python.exe").is_file()


def find_root(start):
    start = Path(start).resolve()
    cfg = start / "cad-agent.json"
    if cfg.is_file():
        root = Path(json.loads(cfg.read_text(encoding="utf-8"))["root"]).resolve()
        if not _is_root(root):
            raise SystemExit(f"cad-agent.json 'root' is not a cad-agent folder (no ui/server.py or .venv): {root}")
        return root
    for p in (start, *start.parents):
        if _is_root(p):
            return p
    raise SystemExit("cad-agent folder not found. Put CadAgent.exe into the project folder or write "
                     'cad-agent.json next to it: {"root": "C:/path/cad-agent"}  (setup: docs/kurulum.md)')


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    try:
        root = find_root(here)
        python = root / ".venv" / "Scripts" / "python.exe"
        print(f"cad-agent: {root}\nStarting the UI… (close this window to stop it)")
        return subprocess.call([str(python), "-m", "ui.server", "--port", str(free_port())], cwd=root)
    except SystemExit as e:
        print(e)
    except KeyboardInterrupt:
        return 0
    input("\nPress Enter to close…")
    return 1


if __name__ == "__main__":
    sys.exit(main())
