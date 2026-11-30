"""SolidWorks probe 5 (11-22): sw/measure.py body_measurements vs Fusion's measured data for the same exported part.
Every Fusion export (STEP + build_log with the same suffix) is loaded into an own new document and closed again.
Compared: volume (rel 1e-4), bbox (0.01 mm), cylinder groups (axis, at, diameter 0.01 mm; concave; coverage 0.01),
cone groups (axis, at, angle, max/min diameter, range). Face counts are not compared (a CAD may split faces).
Usage: .venv/Scripts/python.exe scripts/sw/probe_05_snapshot.py
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sw import com, connection, measure  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"
PAIRS = {"taban_plaka": "_v2", "cepli_blok": "_v2", "flans": "_v2", "kademeli_mil": "_v2", "l_braket": "_v2",
         "sabit_plaka": "", "podracer_alt_plaka": "_v2"}
TOL = 0.01


def close(a, b, tol=TOL):
    return a is None and b is None or (a is not None and b is not None and abs(a - b) <= tol)


def key_match(f, s, fields):
    if f["axis"] != s["axis"] or (f["at"] is None) != (s["at"] is None):
        return False
    if f["at"] and any(not close(f["at"][k], s["at"].get(k)) for k in f["at"]):
        return False
    return all(close(f[k], s[k]) for k in fields)


def compare_groups(fusion, sw, fields, extra):
    problems, left = [], list(sw)
    for f in fusion:
        m = next((s for s in left if key_match(f, s, fields)), None)
        if m is None:
            problems.append(f"yok: {f}")
            continue
        left.remove(m)
        for k in extra:
            same = close(f[k], m[k]) if isinstance(f[k], (int, float)) and not isinstance(f[k], bool) else f[k] == m[k]
            if not same:
                problems.append(f"{k}: Fusion {f[k]} ≠ SW {m[k]} @ {f['axis']} {f['at']}")
    problems += [f"fazla: {s}" for s in left]
    return problems


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sw = com.flag(connection.connect(), "LoadFile4", "CloseDoc")
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    report, all_ok = {}, True
    for name, sfx in PAIRS.items():
        folder = ROOT / "outputs" / name
        ref = json.loads((folder / f"build_log{sfx}.json").read_text(encoding="utf-8"))["result"]["measured"]
        t0 = time.time()
        model = sw.LoadFile4(str(folder / f"{name}{sfx}.step"), "r", com.NOTHING, com.byref_int())
        title = com.flag(model, "GetTitle").GetTitle()
        try:
            bodies = measure.bodies(model)
            got = measure.body_measurements(bodies[0])
        finally:
            sw.CloseDoc(title)
        problems = []
        if abs(got["volume_mm3"] / ref["volume_mm3"] - 1) > 1e-4:
            problems.append(f"hacim: Fusion {ref['volume_mm3']} ≠ SW {got['volume_mm3']}")
        for side in ("min", "max"):
            if any(not close(a, b) for a, b in zip(ref["bbox"][side], got["bbox"][side])):
                problems.append(f"bbox {side}: Fusion {ref['bbox'][side]} ≠ SW {got['bbox'][side]}")
        problems += compare_groups(ref["cylinders"], got["cylinders"], ("diameter",), ("concave", "coverage", "length_mm"))
        problems += compare_groups(ref.get("cones", []), got["cones"], ("angle_deg", "max_diameter"),
                                   ("min_diameter", "concave", "range_mm"))
        ok = not problems
        all_ok &= ok
        report[name] = {"ok": ok, "s": round(time.time() - t0, 2), "bodies": len(bodies), "volume_mm3": got["volume_mm3"],
                        "cylinder_groups": len(got["cylinders"]), "cone_groups": len(got["cones"]),
                        "problems": problems, "closed_own_document": title}
        print(f"{'OK  ' if ok else 'FARK'} {name}: {report[name]['s']} s, hacim {got['volume_mm3']}, silindir grubu "
              f"{len(got['cylinders'])}, koni grubu {len(got['cones'])}{'' if ok else ' | ' + '; '.join(problems[:4])}")
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe05_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SONUÇ:", "Fusion ölçümüyle aynı" if all_ok else "FARK VAR", "| rapor:", path)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
