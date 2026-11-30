"""Compare a recorded build with a body of a STEP file (a known answer drawn by someone else).
Placement and orientation do not matter: volume, sorted bounding-box sizes, hole counts per diameter and
countersink counts are compared (verify/step_compare.py).

Usage:
  .venv/Scripts/python.exe scripts/compare_to_step.py <build_log.json> <model.step | model.f3d | olcum.json> [--body AD]
        [--sections Sketch=Bilesen,...] [--body-info] [--save-measure PATH] [--timeout S]
- --sections: section areas (the builder's sketch profile areas) vs one-face surface bodies of the answer, ±0.1 %.
- --body-info: the body comparison is printed as information only (does not decide the result), e.g. when the
  answer body carries details the spec leaves out on purpose.
- <model.step>: measured in Fusion through CadAgentBridge (imported into a temporary document, closed unsaved).
- <olcum.json>: measurements saved earlier with --save-measure (no Fusion needed).
- --body: component name inside the STEP (e.g. top). Without it the body with the closest volume is used.
Exit codes: 0 same, 1 a difference or unknown body, 2 bridge not running, 3 timeout.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import fusion_run  # noqa: E402
from _common import rel, write_new  # noqa: E402
from verify import step_compare  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Kurulan parçayı bir STEP gövdesiyle karşılaştırır.")
    parser.add_argument("build_log")
    parser.add_argument("step", help="STEP dosyası ya da --save-measure ile kaydedilmiş ölçüm (json)")
    parser.add_argument("--body", help="STEP içindeki bileşen adı")
    parser.add_argument("--save-measure", help="STEP ölçümünü bu dosyaya yaz (proje içinde, üzerine yazmaz)")
    parser.add_argument("--sections", help="kesit eşlemesi: Sketch_Adi=bilesen adi, virgülle")
    parser.add_argument("--body-info", action="store_true", help="gövde karşılaştırması yalnızca bilgi")
    parser.add_argument("--timeout", type=float, default=400.0)
    a = parser.parse_args()

    record = json.loads(Path(a.build_log).read_text(encoding="utf-8"))
    measured = record["result"]["measured"]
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
            print(f"ölçüm kaydedildi: {rel(a.save_measure)}")

    print(f"Kayıt: {a.build_log}\nSTEP:  {step_result['file']}")
    print("STEP gövdeleri: " + ", ".join(
        f"{b['occurrence'] or b['component']} ({b['measured']['volume_mm3']:.3f} mm³)" if "measured" in b
        else f"{b['occurrence'] or b['component']} (ölçülemedi)" for b in step_result["bodies"]))
    def show(rows, info=False):
        for r in rows:
            code = f" [{r['code']}]" if r["code"] else ""
            mark = ("bilgi" if info else "OK  ") if r["ok"] else ("bilgi" if info else "FARK")
            tol = "" if r["tol"] is None else f"  ±{r['tol']:g}"
            print(f"  {mark} {r['check']}{code}\n        bizim: {r['measured']}   cevap: {r['expected']}{tol}")

    ok = True
    if a.sections:
        mapping = dict(item.split("=", 1) for item in a.sections.split(",") if "=" in item)
        sec_ok, rows = step_compare.compare_sections(record["result"], step_result,
                                                     {k.strip(): v.strip() for k, v in mapping.items()})
        print("Kesitler:")
        show(rows)
        ok = ok and sec_ok
    if a.body or not a.sections:
        try:
            body = step_compare.find_body(step_result, a.body, measured["volume_mm3"])
        except step_compare.StepBodyError as e:
            print(f"HATA: {e}")
            return 1
        print(f"\nKarşılaştırılan gövde: {body['occurrence'] or body['component']}"
              + ("" if a.body else "  (ad verilmedi; hacmi en yakın olan seçildi)")
              + ("  — yalnızca bilgi" if a.body_info else ""))
        body_ok, rows = step_compare.compare(measured, body["measured"])
        if a.body_info:
            for r in rows:
                if r["expected"] and isinstance(r["measured"], (int, float)) and isinstance(r["expected"], (int, float)):
                    r["check"] += f" (fark {100 * (r['measured'] - r['expected']) / r['expected']:+.3f} %)"
        show(rows, info=a.body_info)
        ok = ok and (body_ok or a.body_info)
    print(f"\nSONUÇ: {'cevapla aynı' if ok else 'FARK VAR'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
