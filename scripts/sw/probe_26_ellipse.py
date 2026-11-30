"""SolidWorks probe 26 (11-29, elips kesit): a native sketch ellipse instead of the 24-point spline of a
{"superellipse": 2} section. Own new part document, closed unsaved at the end; every step printed at once.
  E1  XY plane: CreateEllipse(centre, major point, minor point) for 40 x 20 at (10, 5); the returned object's
      centre / major / minor points; centre placed from the origin (SketchBuilder.place), horizontal relation centre
      -> major point, horizontal dimension centre -> major point (W/2), vertical centre -> minor point (H/2);
      constrained status; sketch point / segment count
  X1  extrude 30 -> volume vs pi*W*H/4*L
  D1  major half-axis 20 -> 25 (W 50): volume follows?
  D2  minor half-axis 10 -> 30 (H 60 > W 50, the axes swap): rebuild error? volume?
  E2  angled plane (XZ turned 30 deg about X), 35 x 15 at (0, 7): status, extrude 20 -> volume
Usage: .venv/Scripts/python.exe scripts/sw/probe_26_ellipse.py
"""
import json
import math
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sw import com, constants, features, measure, session, sketcher, units  # noqa: E402

M = units.mm_to_m


class Log(dict):
    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        print(json.dumps({key: value}, ensure_ascii=False, default=str)[:3000], flush=True)


def step(name):
    print(f"-- {name}", flush=True)


def ellipse(sb, cu, cv, w, h, log, key):
    """Draw and constrain one ellipse with the major axis along u (w >= h assumed here). Returns the dims list part."""
    c = sb.xy(cu, cv)
    a = sb.xy(cu + w / 2, cv)
    b = sb.xy(cu, cv + h / 2)
    sm = com.flag(sb.model.SketchManager, "CreateEllipse")
    seg = sm.CreateEllipse(c[0], c[1], 0.0, a[0], a[1], 0.0, b[0], b[1], 0.0)
    log[f"{key}.created"] = seg is not None
    if seg is None:
        raise RuntimeError("CreateEllipse returned nothing")
    seg = com.flag(seg, "GetType", "GetCenterPoint2", "GetMajorPoint2", "GetMinorPoint2", "Select4")
    log[f"{key}.segment_type"] = seg.GetType()
    centre, major, minor = seg.GetCenterPoint2(), seg.GetMajorPoint2(), seg.GetMinorPoint2()
    pts = {}
    for name, p in (("centre", centre), ("major", major), ("minor", minor)):
        p = com.flag(p, "Select4")
        pts[name] = p
        log[f"{key}.{name}_mm"] = [round(units.m_to_mm(p.X), 6), round(units.m_to_mm(p.Y), 6)]
    n0 = len(sb.dims)
    sb.place(pts["centre"], "u", str(cu), cu)
    sb.place(pts["centre"], "v", str(cv), cv)
    log[f"{key}.after_place"] = sb.status()
    axis = sb.axes["u"]   # sketch axis of u: the major axis lies along it
    sb.relation("sgHORIZONTALPOINTS2D" if axis == "x" else "sgVERTICALPOINTS2D", pts["centre"], pts["major"])
    log[f"{key}.after_axis_relation"] = sb.status()
    sb.dimension("h" if axis == "x" else "v", (pts["centre"], pts["major"]), "W / 2", w / 2,
                 (a[0], a[1] + M(3)))
    log[f"{key}.after_major_dim"] = sb.status()
    sb.dimension("v" if axis == "x" else "h", (pts["centre"], pts["minor"]), "H / 2", h / 2,
                 (b[0] + M(3), b[1]))
    log[f"{key}.after_minor_dim"] = sb.status()
    log[f"{key}.dims_added"] = len(sb.dims) - n0
    sk = com.flag(sb.sketch, "GetSketchPoints2", "GetSketchSegments")
    log[f"{key}.sketch_points"] = len(list(sk.GetSketchPoints2() or []))
    log[f"{key}.sketch_segments"] = [com.flag(s, "GetType").GetType() for s in (sk.GetSketchSegments() or [])]
    return sb.dims[n0:]


def sketch_on(sw, model, plane_spec, name):
    plane = sketcher.resolve_plane(model, None, plane_spec, float, name, lambda *a: None,
                                   lambda letter: features.reference_axis(model, letter, f"Eksen_{letter}"))
    plane.select(model)
    sm = com.flag(model.SketchManager, "InsertSketch")
    sm.InsertSketch(True)
    sk = sm.ActiveSketch
    return plane, sm, sketcher.SketchBuilder(sw, model, sk, plane, lambda e: float(eval(e, {"W": 0, "H": 0})))


def volume(model):
    bodies = measure.bodies(model)
    return round(measure.volume_mm3(bodies[0]), 6) if bodies else None


def faces_report(model, log, key, a_mm, b_mm):
    """End-face areas against pi*a*b, side face surface type, and the volume from CreateMassProperty."""
    body = measure.bodies(model)[-1]
    out = []
    for f in com.flag(body, "GetFaces").GetFaces() or []:
        f = com.flag(f, "GetSurface", "GetArea")
        s = com.flag(f.GetSurface(), "IsPlane", "IsCylinder", "Identity")
        out.append({"plane": bool(s.IsPlane()), "identity": s.Identity(), "area_mm2": round(f.GetArea() * 1e6, 6)})
    log[f"{key}.faces"] = out
    log[f"{key}.ellipse_area_mm2"] = round(math.pi * a_mm * b_mm, 6)
    mp = com.flag(model.Extension, "CreateMassProperty").CreateMassProperty()
    mp.UseSystemUnits = True
    log[f"{key}.massproperty_volume_mm3"] = round(mp.Volume * 1e9, 6)
    mp2 = com.flag(model.Extension, "CreateMassProperty2").CreateMassProperty2()   # probe_26b: AccuracyLevel
    mp2.UseSystemUnits = True
    log[f"{key}.accuracy_default"] = mp2.AccuracyLevel
    for level in (0, 1, 2):   # swMassPropertyAccuracyLevel_Lower / _Medium / _Higher, then Recalculate
        mp2.AccuracyLevel = level
        log[f"{key}.recalculate{level}"] = com.flag(mp2, "Recalculate").Recalculate()
        log[f"{key}.volume_mm3_accuracy{level}"] = round(mp2.Volume * 1e9, 6)


def set_dim(model, dd, mm, log, key):
    d = com.flag(dd, "GetDimension2").GetDimension2(0)
    d.SystemValue = M(mm)
    log[f"{key}.rebuild"] = model.ForceRebuild3(False)
    log[f"{key}.whats_wrong"] = session.whats_wrong_count(model)
    log[f"{key}.volume_mm3"] = volume(model)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    log = Log()
    sw = session.connect()
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    model, title = session.new_part(sw)
    try:
        sw.SetUserPreferenceToggle(tid, False)
        step("E1 XY ellipse 40 x 20 at (10, 5)")
        plane, sm, sb = sketch_on(sw, model, {"ref": "XY"}, "E1")
        sm.AddToDB = True
        dims = ellipse(sb, 10.0, 5.0, 40.0, 20.0, log, "E1")
        sm.AddToDB = False
        log["E1.status"] = sb.status()
        sm.InsertSketch(True)
        sketch_feat = session.last_feature(model)
        step("X1 extrude 30")
        f = {"id": "X1", "operation": "new_body", "extent": {"type": "distance", "distance": "30"}}
        feat, _, _ = features.extrude(model, f, sketch_feat, sb.normal_sign, float)
        log["X1.feature"] = feat is not None
        log["X1.volume_mm3"] = volume(model)
        log["X1.expected_mm3"] = round(math.pi * 40 * 20 / 4 * 30, 6)
        faces_report(model, log, "X1", 20.0, 10.0)
        step("D1 W 40 -> 50")
        set_dim(model, dims[-2][0], 25.0, log, "D1")
        log["D1.expected_mm3"] = round(math.pi * 50 * 20 / 4 * 30, 6)
        faces_report(model, log, "D1", 25.0, 10.0)
        step("D2 H 20 -> 60 (H > W)")
        set_dim(model, dims[-1][0], 30.0, log, "D2")
        log["D2.expected_mm3"] = round(math.pi * 50 * 60 / 4 * 30, 6)
        step("E2 angled plane XZ / X / 30 deg, 35 x 15 at (0, 7)")
        plane2, sm2, sb2 = sketch_on(sw, model, {"ref": "angled", "base": "XZ", "axis": "X", "angle": "30"}, "E2")
        sm2.AddToDB = True
        ellipse(sb2, 0.0, 7.0, 35.0, 15.0, log, "E2")
        sm2.AddToDB = False
        log["E2.status"] = sb2.status()
        log["E2.axes"] = sb2.axes
        sm2.InsertSketch(True)
        sk2 = session.last_feature(model)
        f2 = {"id": "X2", "operation": "new_body", "extent": {"type": "distance", "distance": "20"}}
        features.extrude(model, f2, sk2, sb2.normal_sign, float)
        vols = [round(measure.volume_mm3(b), 6) for b in measure.bodies(model)]
        log["X2.volumes_mm3"] = vols
        log["X2.expected_mm3"] = round(math.pi * 35 * 15 / 4 * 20, 6)
        faces_report(model, log, "X2", 17.5, 7.5)
    except Exception:
        log["error"] = traceback.format_exc()
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        session.close_own(sw, title)
        log["closed"] = title
    return 0 if "error" not in log else 1


if __name__ == "__main__":
    sys.exit(main())
