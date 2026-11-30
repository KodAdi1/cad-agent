"""SolidWorks probe 9 (11-22): Hole Wizard details and the chamfer type, one isolated experiment per own document.
  chamfer_dd       swChamferDistanceDistance, both distances bound to one variable -> edit follows?
  hw_face_multi    HoleWizard5 on the top face (picked at the first position), Depth 0, a second point added to the
                   placement sketch; both points dimensioned from the origin -> 2 holes, fully constrained
  hw_plane_*       HoleWizard5 on the Right plane (YZ, x = 0) of a block lying at x >= 0; RevDir False / True:
                   which way is drilled? (spec 'normal' = +X)
Usage: .venv/Scripts/python.exe scripts/sw/probe_09_hole_chamfer.py [experiment ...]
"""
import json
import math
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_07_features import C, M, Log, close_sketch, dims, edges_at, extrude, ref_axis, sketch_on, snap  # noqa: E402
from probe_08_followup import full_cyl  # noqa: E402
from sw import com, measure, session, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"


def sub_features(feat):
    out, sub = [], com.flag(feat, "GetFirstSubFeature").GetFirstSubFeature()
    while sub is not None:
        sub = session.feature(com.flag(sub, "GetNextSubFeature"))
        out.append(sub)
        sub = sub.GetNextSubFeature()
    return out


def hole_wizard(model, rev_dir=False):
    return com.flag(model.FeatureManager, "HoleWizard5").HoleWizard5(
        C["swWzdHole"], C["swStandardISO"], C["swStandardISODrillSizes"], "Ø9.0", C["swEndCondThroughAll"],
        M(9), 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, "", rev_dir, True, True,
        True, True, False)


def chamfer_dd(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    pts = [(0, 0), (40, 0), (40, 15), (0, 15)]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        sm.CreateLine(M(a[0]), M(a[1]), 0, M(b[0]), M(b[1]), 0)
    f = close_sketch(model, sm, "Mil_Sketch")
    ax = ref_axis(model, "XY", "XZ", "Eksen_X")
    model.ClearSelection2(True)
    f.Select2(False, 0)
    ax.Select2(True, 16)
    com.flag(model.FeatureManager, "FeatureRevolve2").FeatureRevolve2(
        True, True, False, False, False, False, C["swEndCondBlind"], 0, 2 * math.pi, 0.0, False, False, 0.0, 0.0,
        0, 0.0, 0.0, True, True, True)
    hits = edges_at(model, [(0, 15, 0)])
    model.ClearSelection2(True)
    for e in hits[0]:
        session.select(e)
    v0 = measure.volume_mm3(measure.bodies(model)[0])
    ch = log("chamfer", lambda: com.flag(model.FeatureManager, "InsertFeatureChamfer").InsertFeatureChamfer(
        C["swFeatureChamferTangentPropagation"], C["swChamferDistanceDistance"], M(1), 0.0, M(1), 0.0, 0.0, 0.0))
    if ch is None:
        return
    ch = session.feature(ch)
    ch.Name = "Pah"
    log("dims", lambda: dims(ch))
    log("volume_change", lambda: measure.volume_mm3(measure.bodies(model)[0]) - v0)
    log("expected_change", lambda: -math.pi * (15 ** 2 * 1 - (15 ** 2 + 15 * 14 + 14 ** 2) / 3))
    log("cones", lambda: snap(model)["cones"])
    eq = com.flag(model.GetEquationMgr(), "Add2", "EvaluateAll", "GetCount")
    eq.Add2(-1, '"Pah_Olcu" = 1', True)
    for d, n in session.dimensions(ch):
        eq.Add2(-1, f'"{n}" = "Pah_Olcu"', True)
    model.ForceRebuild3(False)
    log("equations", lambda: [eq.Equation(i) for i in range(eq.GetCount())])
    log("edit_2", lambda: {k: (v["cones"] if isinstance(v, dict) else v)
                           for k, v in measure.edit_snapshot(model, "Pah_Olcu", "2").items()})


def block_top(sw, model):
    """60 (x) x 40 (z) x 10 (y) block on Top, corner at the origin side: x 0..60, z -20..20."""
    sm, sk = sketch_on(model, session.origin_plane(model, "XZ"))
    sm.CreateCenterRectangle(M(30), 0, 0, M(60), M(20), 0)
    f = close_sketch(model, sm, "Blok_Sketch")
    session.feature(extrude(model, f, M(10))).Name = "Blok"


def place_points(model, placement, targets_uv, log):
    """Edit the HW placement sketch: points beyond the first are added; every point dimensioned from the origin."""
    model.ClearSelection2(True)
    placement.Select2(False, 0)
    com.flag(model, "EditSketch").EditSketch()
    sm = com.flag(model.SketchManager, "CreatePoint", "InsertSketch")
    sk = com.flag(sm.ActiveSketch, "GetSketchPoints2", "GetConstrainedStatus")
    pts = list(sk.GetSketchPoints2() or [])
    log("placement_points_initial", lambda: [(units.m_to_mm(p.X), units.m_to_mm(p.Y), units.m_to_mm(p.Z)) for p in pts])
    sm.AddToDB = True
    for u, v in targets_uv[len(pts):]:
        pts.append(sm.CreatePoint(M(u), M(v), 0))
    sm.AddToDB = False
    o = session.origin_point(model)
    for p in pts:
        for kind in ("AddHorizontalDimension2", "AddVerticalDimension2"):
            model.ClearSelection2(True)
            session.select(o)
            session.select(p)
            getattr(model, kind)(units.mm_to_m(5), units.mm_to_m(5), 0)
    log("placement_status", lambda: sk.GetConstrainedStatus())
    sm.InsertSketch(True)
    return pts


def hw_face_multi(sw, model, log):
    block_top(sw, model)
    model.ClearSelection2(True)
    com.flag(model.Extension, "SelectByID2").SelectByID2("", "FACE", M(15), M(10), M(-10), False, 0, com.NOTHING, 0)
    hw = log("hw", lambda: hole_wizard(model))
    if hw is None:
        return
    hw = session.feature(hw)
    subs = sub_features(hw)
    log("subs", lambda: [(s.Name, s.GetTypeName2(), dims(s)) for s in subs])
    placement = next(s for s in subs if not dims(s))
    log("placement_sketch_transform_origin", lambda: session.to_sketch(
        sw, com.flag(placement.GetSpecificFeature2(), "GetSketchPoints2"), (0, 0, 0)))
    # spec frame XZ: (u, v) = (x, -z); holes at x 15, z -10 and x 45, z 10
    place_points(model, placement, [(15, 10), (45, -10)], log)
    log("placement_dims", lambda: dims(placement))
    names = [n for d, n in session.dimensions(placement)]
    log("dim_values_mm", lambda: [units.m_to_mm(model.Parameter(n).SystemValue) for n in names])
    model.ForceRebuild3(False)
    log("whats_wrong", lambda: session.whats_wrong_count(model))
    log("cylinders", lambda: [(c["at"], c["diameter"], c["length_mm"]) for c in full_cyl(model)])
    log("hw_dims", lambda: [dims(s) for s in subs])


def hw_plane(sw, model, log, rev):
    block_top(sw, model)
    model.ClearSelection2(True)
    session.origin_plane(model, "YZ").Select2(False, 0)
    hw = log("hw", lambda: hole_wizard(model, rev))
    if hw is None:
        return
    hw = session.feature(hw)
    subs = sub_features(hw)
    placement = next(s for s in subs if not dims(s))
    # YZ frame: u = -z, v = y; hole axis X at y 5, z 0  -> (u, v) = (0, 5)
    place_points(model, placement, [(0, 5)], log)
    log("placement_dims", lambda: dims(placement))
    model.ForceRebuild3(False)
    log("whats_wrong", lambda: session.whats_wrong_count(model))
    log("volume", lambda: measure.volume_mm3(measure.bodies(model)[0]))
    log("cylinders", lambda: [(c["axis"], c["at"], c["diameter"], c["length_mm"]) for c in full_cyl(model)])
    log("note", lambda: "material is at x >= 0; a hole drilled toward -X cuts nothing")


EXPERIMENTS = {"chamfer_dd": chamfer_dd, "hw_face_multi": hw_face_multi,
               "hw_plane_false": lambda s, m, l: hw_plane(s, m, l, False),
               "hw_plane_true": lambda s, m, l: hw_plane(s, m, l, True)}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    tid = C["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    report = {}
    try:
        sw.SetUserPreferenceToggle(tid, False)
        for name in sys.argv[1:] or EXPERIMENTS:
            log = Log()
            model, title = session.new_part(sw)
            try:
                EXPERIMENTS[name](sw, model, log)
            except Exception:  # noqa: BLE001
                log["crash"] = {"ok": False, "error": traceback.format_exc()[-1500:]}
            finally:
                session.close_own(sw, title)
                log["closed_own_document"] = {"ok": True, "value": title}
            report[name] = dict(log)
            print(f"== {name}")
            for k, v in log.items():
                print("  ", "OK  " if v["ok"] else "HATA", k,
                      json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:700])
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        print("Modify tercihi geri yüklendi:", sw.GetUserPreferenceToggle(tid) == old)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe09_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
