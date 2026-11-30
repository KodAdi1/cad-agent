"""Compare a built assembly with a truth STEP assembly, placement by placement in world coordinates.

Usage:
  .venv/Scripts/python.exe scripts/compare_assembly_to_step.py <build_log.json | result.json> <model.step | olcum.json>
        [--up z|y] [--save-measure PATH] [--timeout S]
- build_log / result: build_assembly.py --export build_log, or --save-result record (both carry plan + result).
- the STEP is measured in a temporary document (scripts/fusion/measure_step.py), or a saved measurement is used.
- up: the STEP's up axis (default z); it is turned to +Y, the up axis of our builds.
Exit codes: 0 every placement matches a STEP body (same box ±0.05 mm, volume ±0.1 %, holes); 1 differences.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fusion_run  # noqa: E402
from _common import rel, write_new  # noqa: E402
from verify import assembly_compare as ac  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Kurulan montajı bir STEP montajıyla yerleşim yerleşim karşılaştırır.")
    parser.add_argument("record")
    parser.add_argument("step", help="STEP dosyası ya da kaydedilmiş ölçüm (json)")
    parser.add_argument("--up", choices=["z", "y"], default="z", help="STEP'in yukarı ekseni")
    parser.add_argument("--save-measure", help="STEP ölçümünü bu dosyaya yaz (proje içinde, üzerine yazmaz)")
    parser.add_argument("--timeout", type=float, default=400.0)
    a = parser.parse_args()

    record = json.loads(Path(a.record).read_text(encoding="utf-8"))
    if a.step.lower().endswith(".json"):
        step_result = json.loads(Path(a.step).read_text(encoding="utf-8"))
    else:
        code, job, message, job_id, roundtrip = fusion_run.submit_job("measure_step", {"step": rel(a.step)}, a.timeout)
        if job is None:
            print(message)
            return code
        if not job.get("ok"):
            print(f"İş hatası: {job.get('error')}\n{job.get('traceback', '')}")
            return 1
        step_result = job["result"]
        print(f"[measure_step] {roundtrip:.1f} s, iş {job_id}, belge sayısı önce/sonra {step_result['docs_before_after']}")
        if a.save_measure:
            write_new(a.save_measure, json.dumps(step_result, ensure_ascii=False, indent=1))

    print(f"Montaj: {record['plan']['name']} ({a.record})\nSTEP:   {step_result['file']} (yukarı {a.up.upper()} → +Y)")
    ok, rows = ac.compare_to_step(record["plan"], record["result"], step_result, a.up)
    for r in rows:
        mark = "bilgi" if r.get("info") else ("OK  " if r["ok"] else "FARK")
        code = f" [{r['code']}]" if r["code"] else ""
        tol = "" if r["tol"] is None else f"  ±{r['tol']:g}"
        print(f"  {mark} {r['check']}{code}\n        bizim: {ac._text(r['measured'])}\n        STEP:  {ac._text(r['expected'])}{tol}")
    print(f"\nSONUÇ: {'STEP montajıyla aynı' if ok else 'FARK VAR'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
