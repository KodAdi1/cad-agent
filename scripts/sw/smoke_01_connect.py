"""SolidWorks smoke test 1: connect to the running SolidWorks and print version, language, template.

Usage: .venv/Scripts/python.exe scripts/sw/smoke_01_connect.py
Exit codes: 0 ok, 1 unexpected error, 2 SolidWorks not installed / not running.
Never starts SolidWorks.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sw import connection  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sw = connection.connect()
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    info = connection.app_info(sw)
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
