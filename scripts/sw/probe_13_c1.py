"""SolidWorks probe 13 (11-23, Faz 10 C.1.1): the same questions as Fusion probe_26, one own document each.
  fillet_rect  dimensioned rectangle, CreateFillet on the 4 corner points -> dimensions kept? relations / radius
               dimension added by SolidWorks? fully defined? volume of a 10 mm extrude vs analytic
  profile      line, CreateArc (radius dim), line, tangent arc (sgTANGENT); vertices dimensioned from the origin;
               exact vs perturbed start geometry (Fusion over-constrains equal coordinates), values set afterwards
  shell_open   box + InsertFeatureShell with the top face selected; shell_closed: nothing selected
  angled       reference axis + origin plane -> InsertRefPlane(angle, coincident): normal / sketch axes in model
               space for 5 base/axis pairs; angle edit through D1
  to_face      cylinder; arm circle on an offset Right plane extruded up to the cylinder face (swEndCondUpToSurface)
Usage: .venv/Scripts/python.exe scripts/sw/probe_13_c1.py [experiment ...]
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

from probe_07_features import C, M, Log, close_sketch, extrude, sketch_on  # noqa: E402
from sw import com, constants, features, measure, session, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"
E = {}   # typelib enums, filled in main()


def vol(model):
    return round(measure.volume_mm3(measure.bodies(model)[0]), 4)


def status(sk):
    return com.flag(sk, "GetConstrainedStatus").GetConstrainedStatus()


def sel(model, *objs):
    model.ClearSelection2(True)
    for o in objs:
        session.select(o)


def rel(model, name, *objs):
    sel(model, *objs)
    model.SketchAddConstraints(name)


def dim(model, kind, objs, xy):
    sel(model, *objs)
    add = {"h": model.AddHorizontalDimension2, "v": model.AddVerticalDimension2, "smart": model.AddDimension2}[kind]
    return add(xy[0], xy[1], 0)


def sketch_dims(feat):
    return [(n, round(units.m_to_mm(d.SystemValue), 6)) for d, n in session.dimensions(feat)]


def fillet_rect(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    sm = com.flag(sm, "CreateFillet")
    o = session.origin_point(model)
    pts = [(10, 10), (70, 10), (70, 50), (10, 50)]
    lines = [com.flag(sm.CreateLine(M(a[0]), M(a[1]), 0, M(b[0]), M(b[1]), 0), "Select4", "GetStartPoint2")
             for a, b in zip(pts, pts[1:] + pts[:1])]
    for i, ln in enumerate(lines):
        rel(model, "sgHORIZONTAL2D" if i % 2 == 0 else "sgVERTICAL2D", ln)
    dim(model, "smart", (lines[0],), (M(40), M(0)))
    dim(model, "smart", (lines[1],), (M(80), M(30)))
    c0 = lines[0].GetStartPoint2()
    dim(model, "h", (o, c0), (M(5), M(-5)))
    dim(model, "v", (o, c0), (M(-5), M(5)))
    log("status_rect", lambda: status(sk))
    corners = [ln.GetStartPoint2() for ln in lines]
    sel(model, *corners)
    log("create_fillet", lambda: sm.CreateFillet(M(4), E["swConstrainedCornerKeepGeometry"]))
    log("status_after_fillet", lambda: status(sk))
    f = close_sketch(model, sm, "Rect_Sketch")
    log("dims_after_fillet", lambda: sketch_dims(f))
    log("segments", lambda: [com.flag(s, "GetType").GetType() for s in com.flag(f.GetSpecificFeature2(), "GetSketchSegments").GetSketchSegments()])
    extrude(model, f, M(10))
    log("volume", lambda: vol(model))
    log("expected", lambda: round(10 * (60 * 40 - (4 - math.pi) * 16), 4))


def arc_mid_centre(a, b, r, ccw):
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx, dy = b[0] - a[0], b[1] - a[1]
    c = math.hypot(dx, dy)
    h = math.sqrt(r * r - (c / 2) ** 2)
    nx, ny = -dy / c, dx / c
    s = 1 if ccw else -1
    return (mx + s * nx * h, my + s * ny * h)


def profile(sw, model, log, perturbed):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    sm = com.flag(sm, "CreateArc")
    o = session.origin_point(model)
    p1, p2, p3 = ((59.4, 0), (61.3, 30.7), (0, 31.1)) if perturbed else ((60, 0), (60, 30), (0, 30))
    r1 = 20.6 if perturbed else 20
    l1 = sm.CreateLine(0, 0, 0, M(p1[0]), 0, 0)
    cx, cy = arc_mid_centre(p1, p2, r1, True)
    a1 = sm.CreateArc(M(cx), M(cy), 0, M(p1[0]), M(p1[1]), 0, M(p2[0]), M(p2[1]), 0, 1)
    l2 = sm.CreateLine(M(p2[0]), M(p2[1]), 0, M(p3[0]), M(p3[1]), 0)
    a2 = sm.CreateArc(0, M(p3[1] / 2), 0, M(p3[0]), M(p3[1]), 0, 0, 0, 0, 1)
    segs = [com.flag(s, "Select4", "GetStartPoint2", "GetEndPoint2") for s in (l1, a1, l2, a2)]
    l1, a1, l2, a2 = segs
    log("curves", lambda: [s is not None for s in segs])
    rel(model, "sgTANGENT", l2, a2)
    P0, P1, P2, P3 = l1.GetStartPoint2(), l1.GetEndPoint2(), l2.GetStartPoint2(), l2.GetEndPoint2()
    log("status_curves", lambda: status(sk))
    d = {}
    steps = [("P0u", lambda: rel(model, "sgVERTICALPOINTS2D", o, P0)),
             ("P0v", lambda: rel(model, "sgHORIZONTALPOINTS2D", o, P0)),
             ("P1u", lambda: dim(model, "h", (o, P1), (M(30), M(-5)))),
             ("P1v", lambda: rel(model, "sgHORIZONTALPOINTS2D", o, P1)),
             ("P2u", lambda: dim(model, "h", (o, P2), (M(30), M(40)))),
             ("P2v", lambda: dim(model, "v", (o, P2), (M(90), M(15)))),
             ("P3u", lambda: rel(model, "sgVERTICALPOINTS2D", o, P3)),
             ("P3v", lambda: dim(model, "v", (o, P3), (M(-30), M(15)))),
             ("R1", lambda: dim(model, "smart", (a1,), (M(85), M(15))))]
    for name, fn in steps:
        d[name] = log(name, fn)
        log(f"status_{name}", lambda: status(sk))
    targets = {"P1u": 60, "P2u": 60, "P2v": 30, "P3v": 30, "R1": 20}
    for name, value in targets.items():
        dd = d.get(name)
        if dd is not None:
            dimension = com.flag(dd, "GetDimension2").GetDimension2(0)
            log(f"set_{name}", lambda: setattr(dimension, "SystemValue", M(value)))
    model.EditRebuild3()
    log("status_final", lambda: status(sk))
    f = close_sketch(model, sm, "Profil_Sketch")
    log("dims", lambda: sketch_dims(f))
    extrude(model, f, M(10))
    seg = 400 * math.asin(15 / 20) - 15 * math.sqrt(175)
    log("volume", lambda: vol(model))
    log("expected", lambda: round(10 * (60 * 30 + seg + math.pi * 225 / 2), 4))


def box_xy(sw, model, w, d, h):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    com.flag(sm, "CreateCornerRectangle").CreateCornerRectangle(0, 0, 0, M(w), M(d), 0)
    f = close_sketch(model, sm, "Kutu_Sketch")
    return session.feature(extrude(model, f, M(h)))


def face_at(model, point_mm):
    hits = []
    for face in com.flag(measure.bodies(model)[0], "GetFaces").GetFaces():
        f = com.flag(face, "GetClosestPointOn", "Select4", "GetSurface")
        q = f.GetClosestPointOn(*(M(c) for c in point_mm))
        if q and math.dist([units.m_to_mm(c) for c in q[:3]], point_mm) <= 1e-6:
            hits.append(f)
    return hits


def shell(sw, model, log, open_top):
    box_xy(sw, model, 60, 40, 30)
    model.ClearSelection2(True)
    if open_top:
        faces = face_at(model, (30, 20, 30))
        log("faces_at_point", lambda: len(faces))
        session.select(faces[0], False)
    com.flag(model, "InsertFeatureShell")
    log("shell", lambda: model.InsertFeatureShell(M(2), False))
    last = session.last_feature(model)
    log("last_feature", lambda: last.GetTypeName2())
    log("dims", lambda: [(n, round(units.m_to_mm(d.SystemValue), 6)) for d, n in session.dimensions(last)])
    log("volume", lambda: vol(model))
    log("expected", lambda: 60 * 40 * 30 - 56 * 36 * (28 if open_top else 26))
    log("bodies", lambda: len(measure.bodies(model)))


def frame_of(sw, sk):
    """Sketch x / y / normal directions in model space, from sketch coordinates of model unit points."""
    s0 = session.to_sketch(sw, sk, (0, 0, 0))
    cols = [[a - b for a, b in zip(session.to_sketch(sw, sk, e), s0)] for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    return {k: [round(cols[i][j], 6) for i in range(3)] for j, k in enumerate(("x", "y", "n"))}


def angled(sw, model, log):
    out = {}
    for base, axis in (("XY", "X"), ("XY", "Y"), ("XZ", "Z"), ("XZ", "X"), ("YZ", "Y")):
        ax, sign = features.reference_axis(model, axis, f"Eksen_{base}_{axis}")
        model.ClearSelection2(True)
        session.origin_plane(model, base).Select2(False, 0)
        ax.Select2(True, 1)
        fm = com.flag(model.FeatureManager, "InsertRefPlane")
        flags = E["swRefPlaneReferenceConstraint_Angle"] | (E["swRefPlaneReferenceConstraint_OptionFlip"]
                                                             if FLIP and sign < 0 else 0)
        pl = fm.InsertRefPlane(flags, math.radians(30),
                               E["swRefPlaneReferenceConstraint_Coincident"], 0, 0, 0)
        key = f"{base}_about_{axis}"
        if pl is None:
            out[key] = "InsertRefPlane None"
            continue
        pl = session.feature(pl)
        pl.Name = f"Egik_{base}_{axis}"
        sm, sk = sketch_on(model, pl)
        out[key] = {"axis_sign": sign, **frame_of(sw, sk)}
        close_sketch(model, sm, f"Sk_{base}_{axis}")
        if base == "XY" and axis == "X":
            d1 = [d for d, n in session.dimensions(pl)]
            out[key]["dims"] = [round(math.degrees(d.SystemValue), 6) for d in d1]
            if d1:
                d1[0].SystemValue = math.radians(45)
                model.EditRebuild3()
                sm2, sk2 = sketch_on(model, pl)
                out[key]["after_45"] = frame_of(sw, sk2)
                close_sketch(model, sm2, "Sk_45")
    log("frames", lambda: out)


def to_face(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    sm.CreateCircleByRadius(0, 0, 0, M(20))
    f = close_sketch(model, sm, "Silindir_Sketch")
    extrude(model, f, M(100))
    model.ClearSelection2(True)
    session.origin_plane(model, "YZ").Select2(False, 0)
    pl = session.feature(com.flag(model.FeatureManager, "InsertRefPlane").InsertRefPlane(
        C["swRefPlaneReferenceConstraint_Distance"], M(100), 0, 0, 0, 0))
    sm, sk = sketch_on(model, pl)
    c = session.to_sketch(sw, sk, (M(100), 0, M(50)))
    sm.CreateCircleByRadius(c[0], c[1], 0, M(5))
    arm = close_sketch(model, sm, "Kol_Sketch")
    faces = face_at(model, (20, 0, 50))
    log("faces_at_point", lambda: len(faces))
    fm = com.flag(model.FeatureManager, "FeatureExtrusion3")
    for mark in (1, 0):
        for d in (False, True):
            model.ClearSelection2(True)
            arm.Select2(False, 0)
            session.select(faces[0], True, mark, model)
            feat = fm.FeatureExtrusion3(True, False, d, E["swEndCondUpToSurface"], 0, 0.0, 0.0, False, False, False,
                                        False, 0.0, 0.0, False, False, False, False, True, True, True,
                                        C["swStartSketchPlane"], 0.0, False)
            if feat is not None:
                log("worked_with", lambda: {"mark": mark, "dir": d})
                log("volume", lambda: vol(model))
                log("bbox", lambda: measure.bbox_mm(measure.bodies(model)[0]))
                log("bodies", lambda: len(measure.bodies(model)))
                return
    log("worked_with", lambda: None)


FLIP = True
EXPERIMENTS = {"fillet_rect": fillet_rect, "profile_exact": lambda s, m, l: profile(s, m, l, False),
               "profile_perturbed": lambda s, m, l: profile(s, m, l, True),
               "shell_open": lambda s, m, l: shell(s, m, l, True), "shell_closed": lambda s, m, l: shell(s, m, l, False),
               "angled": angled, "to_face": to_face}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    E.update(constants.read_typelib_enums(Path(sw.GetExecutablePath()) / "swconst.tlb"))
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
            report[name] = dict(log)
            print(f"== {name}")
            for k, v in log.items():
                print("  ", "OK  " if v["ok"] else "HATA", k,
                      json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:900])
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        print("Modify tercihi geri yüklendi:", sw.GetUserPreferenceToggle(tid) == old)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe13_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
