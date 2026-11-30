"""SolidWorks probe 8 (11-22): open points of probe_07, one isolated experiment per own document.
  dir_extrude   FeatureExtrusion3 3rd argument Dir (Flip = flip side to cut, probe_07): Dir False/True on Top
  dir_cut       FeatureCut4 Dir False/True: circle cut blind 5 from an offset plane at y=20 inside a 30 high box
  chamfer       why probe_07's equal-distance chamfer changed nothing: error code, variants (OtherDist, angle-distance)
  hole_wizard   HoleWizard5 + global variable bound to 'Thru Hole Dia.@<sketch>' -> edit -> does the hole follow?
                placement sketch: point dimensioned from the origin (EditSketch of the sub-sketch)
  lpattern      spacing dimension order (spacings 30 / 20) and reference axis direction (IRefAxis.GetRefAxisParams)
Usage: .venv/Scripts/python.exe scripts/sw/probe_08_followup.py [experiment ...]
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

from probe_07_features import (C, M, Log, box, close_sketch, cut, dims, edges_at, extrude, hole_cut,  # noqa: E402
                               ref_axis, sketch_on, snap, top_face)
from sw import com, measure, session, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"


def full_cyl(model):
    return [{k: c[k] for k in ("axis", "at", "diameter", "concave", "length_mm") if k in c}
            | {"range": c.get("range_mm")} for c in measure.snapshot(model)["cylinders"]]


def extrude_dir(sw, model, log, d):
    sm, sk = sketch_on(model, session.origin_plane(model, "XZ"))
    sm.CreateCenterRectangle(0, 0, 0, M(10), M(10), 0)
    f = close_sketch(model, sm, "S")
    model.ClearSelection2(True)
    f.Select2(False, 0)
    fm = com.flag(model.FeatureManager, "FeatureExtrusion3")
    log("extrude", lambda: fm.FeatureExtrusion3(True, False, d, C["swEndCondBlind"], 0, M(10), 0.0, False, False, False,
                                                False, 0.0, 0.0, False, False, False, False, True, True, True,
                                                C["swStartSketchPlane"], 0.0, False))
    log("bbox_y", lambda: [measure.snapshot(model)["bbox"][k][1] for k in ("min", "max")])


def cut_dir(sw, model, log, d):
    box(sw, model, 100, 60, 30)
    model.ClearSelection2(True)
    session.origin_plane(model, "XZ").Select2(False, 0)
    pl = session.feature(com.flag(model.FeatureManager, "InsertRefPlane").InsertRefPlane(
        C["swRefPlaneReferenceConstraint_Distance"], M(20), 0, 0, 0, 0))
    pl.Name = "P20"
    sm, sk = sketch_on(model, pl)
    sm.CreateCircleByRadius(0, 0, 0, M(5))
    f = close_sketch(model, sm, "C")
    model.ClearSelection2(True)
    f.Select2(False, 0)
    fm = com.flag(model.FeatureManager, "FeatureCut4")
    log("cut", lambda: fm.FeatureCut4(True, False, d, C["swEndCondBlind"], 0, M(5), 0.0, False, False, False, False, 0.0,
                                      0.0, False, False, False, False, False, True, True, True, True, False,
                                      C["swStartSketchPlane"], 0.0, False, False))
    log("cylinders", lambda: full_cyl(model))
    log("hole_y_range", lambda: [(c["lo"][1], c["hi"][1]) for c in measure.face_records(measure.bodies(model)[0])[0]])


def chamfer(sw, model, log):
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
    fm = com.flag(model.FeatureManager, "InsertFeatureChamfer")
    variants = {
        "equal_other_dist": (C["swFeatureChamferTangentPropagation"], C["swChamferEqualDistance"], M(1), 0.0, M(1)),
        "angle_distance": (C["swFeatureChamferTangentPropagation"], C["swChamferAngleDistance"], M(1), math.pi / 4, 0.0),
        "equal_no_options": (0, C["swChamferEqualDistance"], M(1), 0.0, 0.0),
    }
    for label, (opt, typ, w, ang, other) in variants.items():
        x = 0 if label != "angle_distance" else 40
        r = 15
        hits = edges_at(model, [(x, r, 0)])
        model.ClearSelection2(True)
        for e in hits[0]:
            session.select(e)
        log(f"{label}_selected", lambda: com.flag(model.SelectionManager, "GetSelectedObjectCount2")
            .GetSelectedObjectCount2(-1))
        v0 = measure.volume_mm3(measure.bodies(model)[0])
        ch = log(label, lambda: fm.InsertFeatureChamfer(opt, typ, w, ang, other, 0.0, 0.0, 0.0))
        if ch is None:
            continue
        ch = session.feature(ch)
        log(f"{label}_error_code", lambda: ch.GetErrorCode2())
        log(f"{label}_dims", lambda: dims(ch))
        model.ForceRebuild3(False)
        log(f"{label}_whats_wrong", lambda: session.whats_wrong_count(model))
        log(f"{label}_volume_change", lambda: measure.volume_mm3(measure.bodies(model)[0]) - v0)
        log(f"{label}_cones", lambda: snap(model)["cones"])
        if label == "angle_distance":
            break
        model.ClearSelection2(True)
        ch.Select2(False, 0)
        com.flag(model.Extension, "DeleteSelection2").DeleteSelection2(0)
    log("expected_volume_change", lambda: -math.pi * (15 ** 2 * 1 - (15 ** 2 + 15 * 14 + 14 ** 2) / 3))


def hole_wizard(sw, model, log):
    box(sw, model, 100, 60, 10)
    model.ClearSelection2(True)
    ext = com.flag(model.Extension, "SelectByID2")
    ext.SelectByID2("", "FACE", M(-30), M(10), M(-15), False, 0, com.NOTHING, 0)
    hw = com.flag(model.FeatureManager, "HoleWizard5").HoleWizard5(
        C["swWzdHole"], C["swStandardISO"], C["swStandardISODrillSizes"], "Ø9.0", C["swEndCondThroughAll"],
        M(9), M(10), M(10), 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, "", False, True, True,
        True, True, False)
    hw = session.feature(hw)
    hw.Name = "M8_Delik"
    subs, sub = [], com.flag(hw, "GetFirstSubFeature").GetFirstSubFeature()
    while sub is not None:
        sub = session.feature(com.flag(sub, "GetNextSubFeature"))
        subs.append(sub)
        sub = sub.GetNextSubFeature()
    log("sub_features", lambda: [(s.Name, s.GetTypeName2(), dims(s)) for s in subs])
    profile = next(s for s in subs if dims(s))
    placement = next(s for s in subs if not dims(s))
    profile.Name = "M8_Delik_Profil"
    placement.Name = "M8_Delik_Konum"
    dia = next(n for d, n in session.dimensions(profile) if "Dia" in n)
    log("diameter_dim", lambda: dia)
    eq = com.flag(model.GetEquationMgr(), "Add2", "EvaluateAll", "GetCount")
    log("var", lambda: eq.Add2(-1, '"Delik_Cap" = 9', True))
    log("bind", lambda: eq.Add2(-1, f'"{dia}" = "Delik_Cap"', True))
    log("equations", lambda: [eq.Equation(i) for i in range(eq.GetCount())])
    model.ForceRebuild3(False)
    log("whats_wrong_bound", lambda: session.whats_wrong_count(model))
    log("cyl_bound", lambda: full_cyl(model))
    log("edit_11", lambda: {k: [(c["at"], c["diameter"]) for c in v["cylinders"]] if isinstance(v, dict) else v
                            for k, v in measure.edit_snapshot(model, "Delik_Cap", "11").items()})
    # placement: edit the sub-sketch, dimension its point from the origin (x = -30 -> u, z = -15)
    model.ClearSelection2(True)
    placement.Select2(False, 0)
    com.flag(model, "EditSketch").EditSketch()
    sk = com.flag(model.SketchManager.ActiveSketch, "GetSketchPoints2", "GetConstrainedStatus")
    pts = list(sk.GetSketchPoints2() or [])
    log("placement_points", lambda: [(units.m_to_mm(p.X), units.m_to_mm(p.Y)) for p in pts])
    log("placement_status_before", lambda: sk.GetConstrainedStatus())
    o = session.origin_point(model)
    if pts:
        p = pts[0]
        model.ClearSelection2(True)
        session.select(o)
        session.select(p)
        log("dim_u", lambda: model.AddHorizontalDimension2(M(-15), M(5), 0))
        model.ClearSelection2(True)
        session.select(o)
        session.select(p)
        log("dim_v", lambda: model.AddVerticalDimension2(M(5), M(5), 0))
        log("placement_status_after", lambda: sk.GetConstrainedStatus())
    com.flag(model.SketchManager, "InsertSketch").InsertSketch(True)
    log("placement_dims", lambda: dims(placement))
    names = [n for d, n in session.dimensions(placement)]
    for n, val in zip(names, (30, 15)):
        d = model.Parameter(n)
        log(f"set_{n}", lambda d=d, val=val: setattr(d, "SystemValue", M(val)))
    model.ForceRebuild3(False)
    log("whats_wrong_end", lambda: session.whats_wrong_count(model))
    log("cyl_end", lambda: full_cyl(model))


def lpattern(sw, model, log):
    box(sw, model, 100, 60, 10)
    h = hole_cut(sw, model, top_face(model, 10), -30, 15, 6, "Delik")
    axes = {}
    for a, b, n in (("XY", "XZ", "Eksen_X"), ("XZ", "YZ", "Eksen_Z"), ("XY", "YZ", "Eksen_Y"),
                    ("XZ", "XY", "Eksen_X2")):
        f = ref_axis(model, a, b, n)
        axes[n] = f
        log(f"{n}_params", lambda f=f: list(com.flag(f.GetSpecificFeature2(), "GetRefAxisParams").GetRefAxisParams()))
    fm = com.flag(model.FeatureManager, "FeatureLinearPattern5")
    model.ClearSelection2(True)
    axes["Eksen_X"].Select2(False, 1)
    axes["Eksen_Z"].Select2(True, 2)
    h.Select2(True, 4)
    lp = session.feature(fm.FeatureLinearPattern5(3, M(30), 2, M(20), False, True, "", "", False, False, False, False,
                                                  False, False, False, False, False, False, 0.0, 0.0, False, False))
    log("dims", lambda: dims(lp))
    log("cylinders", lambda: [(c["at"], c["diameter"]) for c in full_cyl(model)])


EXPERIMENTS = {"dir_extrude_false": lambda s, m, l: extrude_dir(s, m, l, False),
               "dir_extrude_true": lambda s, m, l: extrude_dir(s, m, l, True),
               "dir_cut_false": lambda s, m, l: cut_dir(s, m, l, False),
               "dir_cut_true": lambda s, m, l: cut_dir(s, m, l, True),
               "chamfer": chamfer, "hole_wizard": hole_wizard, "lpattern": lpattern}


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
    path = OUT / f"probe08_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
