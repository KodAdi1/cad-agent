"""Re-verify a recorded build without Fusion, against the CURRENT spec (and expected.json), optionally write report.md.

Usage:
  .venv/Scripts/python.exe scripts/verify_part.py <build_log.json | result.json> [--expected PATH | --no-expected]
        [--report-out PATH]
Input: outputs/<part>/build_log*.json (written by build_part.py --export) or a --save-result file
(tests/verify_cases/*.result.json). The spec and expected.json paths recorded in it are used unless overridden.
Exit codes: 0 no verification errors, 1 errors.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from build_part import print_summary  # noqa: E402  (scripts/ is on sys.path when this file runs)
from verify import compare  # noqa: E402
from verify import report as vreport  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Kayıtlı bir build'i Fusion olmadan yeniden doğrula.")
    parser.add_argument("record")
    parser.add_argument("--expected", help="expected.json yolu (varsayılan: kayıttaki)")
    parser.add_argument("--no-expected", action="store_true", help="yalnızca spec ile doğrula")
    parser.add_argument("--report-out", help="report.md yaz (proje içinde, üzerine yazmaz)")
    a = parser.parse_args()

    record = json.loads(Path(a.record).read_text(encoding="utf-8"))
    spec = json.loads((ROOT / record["spec"]).read_text(encoding="utf-8"))
    expected_path = "" if a.no_expected else (a.expected or record.get("expected") or "")
    expected = json.loads((ROOT / expected_path).read_text(encoding="utf-8")) if expected_path else None

    verification = compare.verify(spec, record["result"], expected)
    record = dict(record, expected=expected_path, verification=verification)
    print_summary(record["result"], verification)

    if a.report_out:
        out = Path(a.report_out).resolve()
        if ROOT not in out.parents:
            raise SystemExit(f"Proje klasörü dışında: {out}")
        with open(out, "x", encoding="utf-8") as fh:  # never overwrite
            fh.write(vreport.render(record, spec, ROOT, out))
        print(f"\nrapor: {out}")
    return 0 if verification["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
