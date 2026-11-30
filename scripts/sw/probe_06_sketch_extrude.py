"""SolidWorks probe 6 (11-22): the builder's basic chain, isolated experiments, each in its own new document
(closed by its own title; the Modify dialog preference is restored in finally).
  A  Top plane (2nd RefPlane), MMGS, sketch transform model <-> sketch, closed loop of 4 lines with AddToDB:
     are shared end points merged? H/V relations, centre point on a construction diagonal (midpoint), alignment
     with the model origin point, distance dimensions, constrained status, exit + rename, dimension full names,
     global variables + equations, blind extrude (FeatureExtrusion3) + rename + its dimensions bound, rebuild,
     volume, edit_snapshot.
  B  sketch on the top face of A's box (face found through the body, outward normal +Y): transform, a point
     dimensioned from the model origin, constrained status, circle cut through all.
Usage: .venv/Scripts/python.exe scripts/sw/probe_06_sketch_extrude.py
"""
import json
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from sw import com, connection, constants, measure, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"
M = units.mm_to_m
ENUMS = {}


def plain(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v][:32]
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    return f"<{type(v).__name__}>"


class Log:
    def __init__(self):
        self.steps = {}

    def __call__(self, name, fn):
        t0 = time.time()
        try:
            value = fn()
            self.steps[name] = {"ok": True, "value": plain(value), "s": round(time.time() - t0, 3)}
            return value
        except Exception as e:  # noqa: BLE001  (discovery: record and continue)
            self.steps[name] = {"ok": False, "error": f"{type(e).__name__}: {e}", "s": round(time.time() - t0, 3)}
            return None


MODEL_METHODS = ("GetTitle", "FirstFeature", "GetEquationMgr", "ClearSelection2", "ForceRebuild3", "AddDimension2",
                 "AddHorizontalDimension2", "AddVerticalDimension2", "SketchAddConstraints", "Parameter",
                 "FeatureByPositionReverse", "GetBodies2", "SetUserPreferenceInteger", "GetUserPreferenceInteger")


def features(model):
    out, f = [], com.flag(model.FirstFeature(), "GetTypeName2", "GetNextFeature")
    while f is not None:
        out.append(f)
        f = com.flag(f.GetNextFeature(), "GetTypeName2", "GetNextFeature") if f.GetNextFeature() else None
    return out


def ref_planes(model):
    return [f for f in features(model) if f.GetTypeName2() == "RefPlane"]


def origin_point(model):
    """The model origin's sketch point (OriginProfileFeature -> ISketch -> its only sketch point)."""
    of = next(f for f in features(model) if f.GetTypeName2() == "OriginProfileFeature")
    sk = com.flag(com.flag(of, "GetSpecificFeature2").GetSpecificFeature2(), "GetSketchPoints2")
    pts = list(sk.GetSketchPoints2() or [])
    return pts


def math_point(sw, xyz):
    mu = com.flag(sw.GetMathUtility(), "CreatePoint")
    return mu.CreatePoint(VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, list(xyz)))


def to_sketch(sw, sketch, xyz_m):
    xf = sketch.ModelToSketchTransform  # a property: never flag it
    p = com.flag(math_point(sw, xyz_m), "MultiplyTransform").MultiplyTransform(xf)
    return list(p.ArrayData)


def dims_of(feat):
    out = []
    f = com.flag(feat, "GetFirstDisplayDimension", "GetNextDisplayDimension")
    dd = f.GetFirstDisplayDimension()
    while dd is not None:
        d = com.flag(dd, "GetDimension2").GetDimension2(0)
        out.append({"full_name": d.FullName, "value_m": d.SystemValue})
        dd = f.GetNextDisplayDimension(dd)
    return out


def select(obj, append=True):
    return com.flag(obj, "Select4").Select4(append, com.NOTHING)


def experiment_a(sw, template, log):
    model = com.flag(sw.NewDocument(template, 0, 0, 0), *MODEL_METHODS)
    title = model.GetTitle()
    log("title", lambda: title)
    try:
        log("mmgs_set", lambda: model.Extension.SetUserPreferenceInteger(
            constants.SW["swUnitSystem"], 0, constants.SW["swUnitSystem_MMGS"]))
        log("mmgs_read", lambda: com.flag(model.Extension, "GetUserPreferenceInteger").GetUserPreferenceInteger(
            constants.SW["swUnitSystem"], 0))
        planes = ref_planes(model)
        log("planes", lambda: [p.Name for p in planes])
        opts = log("origin_points", lambda: origin_point(model)) or []
        log("origin_point_count", lambda: len(opts))
        top = com.flag(planes[1], "Select2")
        model.ClearSelection2(True)
        log("select_top", lambda: top.Select2(False, 0))
        sm = com.flag(model.SketchManager, "InsertSketch", "CreateLine", "CreatePoint", "CreateCircleByRadius")
        sm.InsertSketch(True)
        sketch = com.flag(sm.ActiveSketch, "GetSketchPoints2", "GetSketchSegments", "GetConstrainedStatus")
        log("transform_origin", lambda: to_sketch(sw, sketch, (0, 0, 0)))
        log("transform_x", lambda: to_sketch(sw, sketch, (1, 0, 0)))
        log("transform_z", lambda: to_sketch(sw, sketch, (0, 0, 1)))
        log("transform_y", lambda: to_sketch(sw, sketch, (0, 1, 0)))
        sm.AddToDB = True
        # spec frame XZ: u = x, v = -z; rectangle 40 (u) x 30 (v) centred at (u, v) = (5, 0) -> model x 5, z 0
        corners_m = [(M(-15), 0, M(15)), (M(25), 0, M(15)), (M(25), 0, M(-15)), (M(-15), 0, M(-15))]
        sk_pts = [to_sketch(sw, sketch, c) for c in corners_m]
        log("corners_sketch_m", lambda: sk_pts)
        lines = []
        for i in range(4):
            a, b = sk_pts[i], sk_pts[(i + 1) % 4]
            lines.append(com.flag(sm.CreateLine(a[0], a[1], 0, b[0], b[1], 0), "Select4", "GetStartPoint2",
                                  "GetEndPoint2"))
        log("points_after_loop", lambda: len(sketch.GetSketchPoints2() or []))
        # merge the shared corners if they are separate points
        if len(sketch.GetSketchPoints2() or []) > 4:
            for i in range(4):
                model.ClearSelection2(True)
                select(lines[i].GetEndPoint2())
                select(lines[(i + 1) % 4].GetStartPoint2())
                log(f"merge_{i}", lambda: model.SketchAddConstraints("sgMERGEPOINTS"))
            log("points_after_merge", lambda: len(sketch.GetSketchPoints2() or []))
        for i, ln in enumerate(lines):
            model.ClearSelection2(True)
            select(ln)
            log(f"hv_{i}", lambda i=i: model.SketchAddConstraints("sgHORIZONTAL2D" if i % 2 == 0 else "sgVERTICAL2D"))
        c0, c2 = sk_pts[0], sk_pts[2]
        diag = com.flag(sm.CreateLine(c0[0], c0[1], 0, c2[0], c2[1], 0), "Select4", "GetStartPoint2", "GetEndPoint2")
        diag.ConstructionGeometry = True
        log("diag_construction", lambda: diag.ConstructionGeometry)
        log("points_after_diag", lambda: len(sketch.GetSketchPoints2() or []))
        for end, corner in ((diag.GetStartPoint2(), lines[0].GetStartPoint2()), (diag.GetEndPoint2(), lines[2].GetStartPoint2())):
            model.ClearSelection2(True)
            select(end)
            select(corner)
            log(f"diag_merge_{len(log.steps)}", lambda: model.SketchAddConstraints("sgMERGEPOINTS"))
        cen_sk = to_sketch(sw, sketch, (M(5), 0, 0))
        centre = com.flag(sm.CreatePoint(cen_sk[0], cen_sk[1], 0), "Select4")
        model.ClearSelection2(True)
        select(centre)
        select(diag)
        log("midpoint", lambda: model.SketchAddConstraints("sgATMIDDLE"))
        sm.AddToDB = False
        dims = []
        # width (u, sketch x), height (v, sketch y), centre u = 5 from origin, centre v = 0 -> alignment with origin
        model.ClearSelection2(True)
        select(lines[0])
        dims.append(("Kutu_En", log("dim_width", lambda: model.AddDimension2(cen_sk[0], cen_sk[1] + M(25), 0))))
        model.ClearSelection2(True)
        select(lines[1])
        dims.append(("Kutu_Boy", log("dim_height", lambda: model.AddDimension2(cen_sk[0] + M(30), cen_sk[1], 0))))
        if opts:
            model.ClearSelection2(True)
            select(opts[0])
            select(centre)
            dims.append(("Kutu_Kayik", log("dim_centre_u", lambda: model.AddHorizontalDimension2(M(2), M(-5), 0))))
            model.ClearSelection2(True)
            select(opts[0])
            select(centre)
            log("align_centre_v", lambda: model.SketchAddConstraints("sgHORIZONTALPOINTS2D"))
        log("constrained_status", lambda: sketch.GetConstrainedStatus())
        names = log("dim_names_in_sketch", lambda: [com.flag(d, "GetDimension2").GetDimension2(0).FullName
                                                     for _, d in dims if d is not None])
        sm.InsertSketch(True)
        sk_feat = com.flag(model.FeatureByPositionReverse(0), "GetTypeName2", "Select2")
        log("sketch_feature_type", lambda: sk_feat.GetTypeName2())
        log("rename_sketch", lambda: setattr(sk_feat, "Name", "Kutu_Sketch") or sk_feat.Name)
        log("dim_names_after_rename", lambda: [com.flag(d, "GetDimension2").GetDimension2(0).FullName
                                                for _, d in dims if d is not None])
        eq = com.flag(model.GetEquationMgr(), "Add2", "EvaluateAll", "GetCount")
        for var, val in (("Kutu_En", 40), ("Kutu_Boy", 30), ("Kutu_Kayik", 5), ("Kutu_Yukseklik", 10)):
            log(f"var_{var}", lambda var=var, val=val: eq.Add2(-1, f'"{var}" = {val}', True))
        for var, d in dims:
            if d is None:
                continue
            short = "@".join(com.flag(d, "GetDimension2").GetDimension2(0).FullName.split("@")[:2])
            log(f"bind_{var}", lambda var=var, short=short: eq.Add2(-1, f'"{short}" = "{var}"', True))
        model.ClearSelection2(True)
        log("select_sketch_for_extrude", lambda: sk_feat.Select2(False, 0))
        fm = com.flag(model.FeatureManager, "FeatureExtrusion3", "FeatureCut4")
        blind = constants.SW["swEndCondBlind"]
        ext = log("extrude", lambda: fm.FeatureExtrusion3(
            True, False, False, blind, blind, M(10), 0.0, False, False, False, False, 0.0, 0.0,
            False, False, False, False, True, True, True, constants.SW["swStartSketchPlane"], 0.0, False))
        if ext is not None:
            ext = com.flag(ext, "GetTypeName2")
            log("extrude_type", lambda: ext.GetTypeName2())
            log("rename_extrude", lambda: setattr(ext, "Name", "Kutu_Govde") or ext.Name)
            fdims = log("extrude_dims", lambda: dims_of(ext)) or []
            depth = next((d["full_name"] for d in fdims if d["full_name"].startswith("D1@")), None)
            if depth:
                short = "@".join(depth.split("@")[:2])
                log("bind_depth", lambda: eq.Add2(-1, f'"{short}" = "Kutu_Yukseklik"', True))
        log("equations", lambda: [eq.Equation(i) for i in range(eq.GetCount())])
        log("evaluate", lambda: eq.EvaluateAll())
        log("rebuild", lambda: model.ForceRebuild3(False))
        log("whats_wrong", lambda: com.flag(model.Extension, "GetWhatsWrongCount").GetWhatsWrongCount())
        snap = log("snapshot", lambda: measure.snapshot(model))
        log("expected_volume", lambda: 40 * 30 * 10)
        log("expected_bbox", lambda: {"min": [-15, 0, -15], "max": [25, 10, 15]})
        log("edit_Kutu_En_50", lambda: {k: v for k, v in measure.edit_snapshot(model, "Kutu_En", "50").items()
                                        if k != "restored"} if snap else None)
        log("tree", lambda: [(f.Name, f.GetTypeName2()) for f in features(model)][-6:])
        experiment_b(sw, model, log, eq)
    finally:
        com.flag(sw, "CloseDoc").CloseDoc(title)
        log("closed_own_document", lambda: title)


def experiment_b(sw, model, log, eq):
    """Top face (y = 10) of the box: point at (u, v) = (-8, 6) -> model x -8, z -6; circle d 6 cut through all."""
    body = com.flag(measure.bodies(model)[0], "GetFaces")
    top = None
    for face in body.GetFaces():
        f = com.flag(face, "GetSurface", "Select4", "GetBox")  # Normal is a property
        s = com.flag(f.GetSurface(), "IsPlane")
        if s.IsPlane():
            n = list(f.Normal)
            if abs(n[1] - 1) < 1e-9:
                top = f
    log("b_top_face_found", lambda: top is not None)
    if top is None:
        return
    model.ClearSelection2(True)
    log("b_select_face", lambda: select(top, False))
    sm = com.flag(model.SketchManager, "InsertSketch", "CreatePoint", "CreateCircleByRadius")
    sm.InsertSketch(True)
    sketch = com.flag(sm.ActiveSketch, "GetSketchPoints2", "GetConstrainedStatus",
                      "GetSketchSegments")
    log("b_points_on_new_face_sketch", lambda: len(sketch.GetSketchPoints2() or []))
    log("b_segments_on_new_face_sketch", lambda: len(sketch.GetSketchSegments() or []))
    log("b_transform_origin", lambda: to_sketch(sw, sketch, (0, 0, 0)))
    log("b_transform_x", lambda: to_sketch(sw, sketch, (1, 0, 0)))
    log("b_transform_z", lambda: to_sketch(sw, sketch, (0, 0, 1)))
    log("b_transform_y", lambda: to_sketch(sw, sketch, (0, 1, 0)))
    c = to_sketch(sw, sketch, (M(-8), M(10), M(-6)))
    log("b_centre_sketch_m", lambda: c)
    sm.AddToDB = True
    circ = com.flag(sm.CreateCircleByRadius(c[0], c[1], 0, M(3)), "Select4", "GetCenterPoint2")
    sm.AddToDB = False
    opts = origin_point(model)
    centre = circ.GetCenterPoint2()
    model.ClearSelection2(True)
    select(circ)
    d_dia = log("b_dim_diameter", lambda: model.AddDimension2(c[0] + M(5), c[1] + M(5), 0))
    model.ClearSelection2(True)
    select(opts[0])
    select(centre)
    d_h = log("b_dim_h_from_origin", lambda: model.AddHorizontalDimension2(c[0], c[1] + M(4), 0))
    model.ClearSelection2(True)
    select(opts[0])
    select(centre)
    d_v = log("b_dim_v_from_origin", lambda: model.AddVerticalDimension2(c[0] + M(4), c[1], 0))
    log("b_dim_values_mm", lambda: [units.m_to_mm(com.flag(d, "GetDimension2").GetDimension2(0).SystemValue)
                                    for d in (d_dia, d_h, d_v) if d is not None])
    log("b_constrained_status", lambda: sketch.GetConstrainedStatus())
    sm.InsertSketch(True)
    sk_feat = com.flag(model.FeatureByPositionReverse(0), "Select2", "GetTypeName2")
    sk_feat.Name = "Delik_Sketch"
    model.ClearSelection2(True)
    sk_feat.Select2(False, 0)
    fm = com.flag(model.FeatureManager, "FeatureCut4")
    ta = constants.SW["swEndCondThroughAll"]
    # FeatureCut4(Sd, Flip, Dir, T1, T2, D1, D2, Dchk1, Dchk2, Ddir1, Ddir2, Dang1, Dang2, OffsetReverse1,
    #   OffsetReverse2, TranslateSurface1, TranslateSurface2, NormalCut, UseFeatScope, UseAutoSelect,
    #   AssemblyFeatureScope, AutoSelectComponents, PropagateFeatureToParts, T0, StartOffset, FlipStartOffset,
    #   OptimizeGeometry)
    cut = log("b_cut_through_all", lambda: fm.FeatureCut4(
        True, False, False, ta, ta, 0.0, 0.0, False, False, False, False, 0.0, 0.0, False, False, False, False,
        False, True, True, True, True, False, constants.SW["swStartSketchPlane"], 0.0, False, False))
    if cut is not None:
        com.flag(cut, "GetTypeName2")
        cut.Name = "Delik"
        log("b_cut_dims", lambda: dims_of(cut))
    model.ForceRebuild3(False)
    log("b_whats_wrong", lambda: com.flag(model.Extension, "GetWhatsWrongCount").GetWhatsWrongCount())
    snap = log("b_snapshot", lambda: measure.snapshot(model))
    log("b_expected", lambda: {"volume": 40 * 30 * 10 - 3.141592653589793 * 9 * 10, "hole_at": {"x": -8, "z": -6}})
    if snap:
        log("b_cylinders", lambda: snap["cylinders"])


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sw = com.flag(connection.connect(), "NewDocument", "GetUserPreferenceToggle", "SetUserPreferenceToggle",
                      "GetMathUtility", "CloseDoc", "GetExecutablePath")
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    template = connection.app_info(sw)["default_part_template"]
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    log = Log()
    try:
        sw.SetUserPreferenceToggle(tid, False)
        try:
            experiment_a(sw, template, log)
        except Exception:  # noqa: BLE001
            log.steps["crash"] = {"ok": False, "error": traceback.format_exc()}
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        log.steps["modify_toggle_restored"] = {"ok": sw.GetUserPreferenceToggle(tid) == old, "value": old}
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe06_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(log.steps, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in log.steps.items():
        print(("OK  " if v["ok"] else "HATA"), k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:300])
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
