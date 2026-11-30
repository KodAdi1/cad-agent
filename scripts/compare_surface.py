"""Compare the outer surface of a built part with a truth design, station by station (Faz 8).

Usage:
  .venv/Scripts/python.exe scripts/compare_surface.py <build_log.json | ours.f3d> <truth.f3d | truth_measure.json>
        [--ours-before ID] [--truth-before NAME] [--stations 30] [--criteria altin|ajan] [--align bbox|none]
        [--save-measure PATH] [--save-ours PATH] [--timeout S]
- ours: a build_log (its exported f3d is measured; a `shell` feature in its spec is rolled back automatically so
  the outer surface is compared).
- truth: an .f3d (with --truth-before, e.g. Shell2) or a saved measurement (--save-measure output).
The truth is cut at N stations along its length; ours is cut at the same stations moved by the alignment
(align bbox: bbox centres coincide; none: same frame, e.g. the golden spec), scripts/fusion/measure_sections.py.
The comparison is verify/surface_compare.py. Exit codes: 0 within the criteria, 1 differences, 2/3/4 bridge.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fusion_run  # noqa: E402
from _common import rel, write_new  # noqa: E402
from verify import surface_compare as sc  # noqa: E402


def _measure(f3d, before, stations, timeout, positions=None):
    args = {"file": rel(f3d), "stations": stations}
    if positions:
        args["positions"] = positions
    if before:
        args["before"] = before
    code, job, message, job_id, roundtrip = fusion_run.submit_job("measure_sections", args, timeout)
    if job is None:
        raise SystemExit(message)
    if not job.get("ok"):
        raise SystemExit(f"İş hatası: {job.get('error')}\n{job.get('traceback', '')}")
    r = job["result"]
    print(f"[measure_sections] {rel(f3d)}{' (önce ' + before + ')' if before else ''}: {roundtrip:.1f} s, "
          f"hacim {r['volume_mm3']:.1f} mm³, eksen {r['axis']}, belge {r['docs_before_after']}")
    return r


def _compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Dış yüzeyi doğru cevapla istasyon istasyon karşılaştırır.")
    p.add_argument("ours")
    p.add_argument("truth")
    p.add_argument("--ours-before", help="bizim timeline'da bu feature'dan önceki hali ölç (varsayılan: spec'teki shell)")
    p.add_argument("--truth-before", help="doğru cevapta bu timeline öğesinden önceki hali ölç (ör. Shell2)")
    p.add_argument("--stations", type=int, default=30)
    p.add_argument("--criteria", choices=sorted(sc.CRITERIA), default="altin")
    p.add_argument("--align", choices=["bbox", "none"], default="bbox",
                   help="bbox: kutu merkezleri çakıştırılır; none: aynı koordinat (altın spec)")
    p.add_argument("--save-measure", help="doğru cevap ölçümünü kaydet (proje içinde, üzerine yazmaz)")
    p.add_argument("--save-ours", help="bizim ölçümü kaydet (proje içinde, üzerine yazmaz)")
    p.add_argument("--timeout", type=float, default=600.0)
    a = p.parse_args()

    if a.truth.lower().endswith(".json"):
        truth = json.loads(Path(a.truth).read_text(encoding="utf-8"))
    else:
        truth = _measure(Path(a.truth), a.truth_before, a.stations, a.timeout)
        if a.save_measure:
            write_new(a.save_measure, _compact(truth))

    record = json.loads(Path(a.ours).read_text(encoding="utf-8"))
    f3d = [f for f in record["export"]["files"] if f.lower().endswith(".f3d")]
    if not f3d:
        raise SystemExit("build_log'da export edilmiş f3d yok")
    before = a.ours_before
    if before is None:
        spec = json.loads((ROOT / record["spec"]).read_text(encoding="utf-8"))
        before = next((f["id"] for f in spec["features"] if f["type"] == "shell"), None)
    # stations of ours = the truth's stations moved by the alignment; ours' bbox from its build (outer surface)
    ours_box = {"axis": truth["axis"], "bbox": record["result"]["measured"]["bbox"]}
    dz = sc.axial_shift(ours_box, truth, a.align)
    positions = [row["at_mm"] - dz for row in truth["sections"]]
    ours = _measure(Path(f3d[0]), before, len(positions), a.timeout, positions)
    if a.save_ours:
        write_new(a.save_ours, _compact(ours))

    result = sc.compare(ours, truth, a.criteria, a.align)
    print(f"\nÖlçüt: {a.criteria}, hizalama {a.align} (eksen boyunca {result['summary']['axial_shift_mm']} mm, "
          f"kesitte {result['summary']['shift_mm']} mm)")
    for r in result["rows"]:
        if r["info"] or not r["ok"] or "sapma" in r["check"]:
            mark = "bilgi" if r["info"] else ("OK  " if r["ok"] else "FARK")
            code = f" [{r['code']}]" if r["code"] else ""
            print(f"  {mark} {r['check']}{code}: bizim {r['measured']}  beklenen {r['expected']}")
    s = result["summary"]
    print(f"\nEn kötü: sapma {s['deviation_mm']:.3f} mm, alan {100 * s['area_rel']:.3f} %, en/yükseklik {s['size_mm']:.2f} mm; "
          f"hacim {100 * s['volume_rel']:+.3f} %")
    print(f"SONUÇ: {'ölçüt içinde' if result['ok'] else 'FARK VAR'} ({a.criteria})")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
