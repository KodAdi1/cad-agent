"""Compare a recorded build with a known answer, independent of placement and variable names.
For synthetic tests of the image-analyst agent (Faz 4): its spec is built, then compared with the reference part.

Usage: .venv/Scripts/python.exe scripts/compare_to_truth.py <build_log.json | result.json> <truth expected.json>
Exit codes: 0 all rows ok, 1 a difference.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from verify import benchmark  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    record = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    truth = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    ok, rows = benchmark.compare(record["result"], truth)
    print(f"Kayıt: {sys.argv[1]}\nDoğru cevap: {sys.argv[2]}\n")
    for r in rows:
        tol = "" if r["tol"] is None else f"  ±{r['tol']:g}"
        print(f"  {'OK  ' if r['ok'] else 'FARK'} {r['check']}\n        ölçülen: {r['measured']}   doğru: {r['expected']}{tol}")
    print(f"\nSONUÇ: {'doğru cevapla aynı' if ok else 'FARK VAR'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
