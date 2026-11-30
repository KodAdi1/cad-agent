"""SolidWorks probe 24 (11-28, Faz 10 A.2): splines, lofts and shell for the 1.2 / 1.3 features. One own document each.
  spline_open    open spline through 5 points on Front (CreateSpline2); each fit point (GetPoints2) dimensioned from
                 the origin -> fully defined? then one dimension changed -> the point follows?
  spline_closed  closed superellipse section (specs/sections, 24 points, first point repeated) -> closed? fit point
                 count; quarter dimensions + sgSYMMETRIC about construction lines -> fully defined?
  loft2          rectangle 60x40 on Front and 30x20 on a plane 50 mm away, InsertProtrusionBlend2 -> volume vs the
                 prismatoid (a two-section loft is ruled like Fusion's)
  loft_point     circle r 20 on Front + a point 40 mm away, end tangency types 0..2 -> volume (Fusion probe_21 E2:
                 tangent nose) and health
  shell_loft     5 superellipse sections lofted, InsertFeatureShell 2 mm -> created? volume
Usage: .venv/Scripts/python.exe scripts/sw/probe_24_loft.py [experiment ...]
"""
import json
import math
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_07_features import C, M, Log, close_sketch, sketch_on, snap  # noqa: E402
from specs import sections as sec  # noqa: E402
import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from sw import com, constants, session  # noqa: E402


def doubles(values):
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(v) for v in values])


def info(model):
    s = snap(model)
    return {"volume": round(s["volume_mm3"], 4), "bbox": s["bbox"], "bodies": s["bodies"]}


def status(sk):
    return com.flag(sk, "GetConstrainedStatus").GetConstrainedStatus()


def dim_from_origin(model, sm, origin, pt):
    out = []
    for horizontal in (True, False):
        model.ClearSelection2(True)
        com.flag(origin, "Select4").Select4(False, com.NOTHING)
        com.flag(pt, "Select4").Select4(True, com.NOTHING)
        add = model.AddHorizontalDimension2 if horizontal else model.AddVerticalDimension2
        out.append(add(pt.X + 0.003, pt.Y + 0.003, 0))
    return out


def offset_plane(model, base, d_mm, name):
    model.ClearSelection2(True)
    session.origin_plane(model, base).Select2(False, 0)
    fm = com.flag(model.FeatureManager, "InsertRefPlane")
    p = fm.InsertRefPlane(C["swRefPlaneReferenceConstraint_Distance"], M(d_mm), 0, 0, 0, 0)
    p = session.feature(p)
    p.Name = name
    return p


def spline_open(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    pts = [(0, 0), (20, 10), (40, 5), (60, 15), (80, 0)]
    data = [c for x, y in pts for c in (M(x), M(y), 0.0)]
    sp = com.flag(sm, "CreateSpline2").CreateSpline2(doubles(data), True)
    log("created", lambda: sp is not None)
    sp = com.flag(sp, "GetPoints2", "GetPointCount")
    fit = list(sp.GetPoints2() or [])
    log("fit_points", lambda: len(fit))
    origin = session.origin_point(model)
    dims = []
    for p in fit:
        dims += dim_from_origin(model, sm, origin, com.flag(p, "Select4"))
    log("dims", lambda: sum(1 for d in dims if d is not None))
    log("status_before_close", lambda: status(sk))
    f = close_sketch(model, sm, "Spline_Sketch")
    log("status_after", lambda: status(f.GetSpecificFeature2()))


def spline_closed(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    unit = sec.resolve({"superellipse": 2.5, "points": 24}, {})
    w, h = 60.0, 40.0
    pts = [(w * kx, h * ky) for kx, ky in unit] + [(w * unit[0][0], h * unit[0][1])]
    data = [c for x, y in pts for c in (M(x), M(y), 0.0)]
    sp = com.flag(sm, "CreateSpline2").CreateSpline2(doubles(data), True)
    sp = com.flag(sp, "GetPoints2", "IsClosed")
    fit = list(sp.GetPoints2() or [])
    log("fit_points", lambda: len(fit))
    log("closed", lambda: sp.IsClosed())
    origin = session.origin_point(model)
    source = sec.mirror_sources(unit)
    n = 0
    for i, p in enumerate(fit[:len(unit)]):
        if i in source:
            continue
        dim_from_origin(model, sm, origin, com.flag(p, "Select4"))
        n += 2
    log("dims", lambda: n)
    axes = {}
    for axis in sorted({a for a, _ in source.values()}):
        end = fit[sec.axis_point(unit, axis)]
        ln = sm.CreateLine(0, 0, 0, end.X, end.Y, 0)
        ln.ConstructionGeometry = True
        axes[axis] = ln
    model.ClearSelection2(True)
    log("axes", lambda: sorted(axes))
    sym = 0
    for i, (axis, j) in source.items():
        model.ClearSelection2(True)
        com.flag(fit[i], "Select4").Select4(False, com.NOTHING)
        com.flag(fit[j], "Select4").Select4(True, com.NOTHING)
        com.flag(axes[axis], "Select4").Select4(True, com.NOTHING)
        model.SketchAddConstraints("sgSYMMETRIC")
        sym += 1
    log("symmetries", lambda: sym)
    # the construction line ends must be tied too: the line start is at the origin (merged), its end at the point
    log("status", lambda: status(sk))
    close_sketch(model, sm, "Kesit")


def rect_sketch(model, plane, w, h, name):
    sm, sk = sketch_on(model, plane)
    com.flag(sm, "CreateCenterRectangle").CreateCenterRectangle(0, 0, 0, M(w / 2), M(h / 2), 0)
    return close_sketch(model, sm, name)


def blend(model, sketches, start_type=0, end_type=0, merge=False):
    model.ClearSelection2(True)
    for s in sketches:
        data = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
        data.Mark = 1
        com.flag(s, "Select4").Select4(True, data)
    return com.flag(model.FeatureManager, "InsertProtrusionBlend2").InsertProtrusionBlend2(
        False, True, False, 1.0, start_type, end_type, 1.0, 1.0, False, False, False, 0.0, 0.0, 0, merge, True, True, 0)


def loft2(sw, model, log):
    a = rect_sketch(model, session.origin_plane(model, "XY"), 60, 40, "Alt")
    pl = offset_plane(model, "XY", 50, "Ust_Duzlem")
    b = rect_sketch(model, pl, 30, 20, "Ust")
    f = blend(model, [a, b])
    log("created", lambda: f is not None)
    log("info", lambda: info(model))
    log("expected", lambda: round(50 / 6 * (60 * 40 + 4 * 45 * 30 + 30 * 20), 4))


def loft_point(sw, model, log):
    for t in (0, 1, 2, 3):
        model2, title = (model, None) if t == 0 else session.new_part(sw)
        try:
            sm, sk = sketch_on(model2, session.origin_plane(model2, "XY"))
            sm.CreateCircleByRadius(0, 0, 0, M(20))
            a = close_sketch(model2, sm, "Daire")
            pl = offset_plane(model2, "XY", 40, "Uc_Duzlem")
            sm, sk = sketch_on(model2, pl)
            sm.CreatePoint(0, 0, 0)
            b = close_sketch(model2, sm, "Uc")
            f = blend(model2, [a, b], 0, t)
            log(f"end_type_{t}", lambda: {"created": f is not None, **info(model2)})
        except Exception as e:  # noqa: BLE001
            log[f"end_type_{t}"] = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
        finally:
            if title:
                session.close_own(sw, title)
    log("cone_volume", lambda: round(math.pi * 400 * 40 / 3, 4))


def shell_loft(sw, model, log):
    unit = sec.resolve({"superellipse": 2.5, "points": 24}, {})
    sks = []
    for k, (z, w, h) in enumerate(((0, 40, 30), (60, 60, 45), (120, 70, 50), (180, 55, 40), (240, 30, 20))):
        plane = session.origin_plane(model, "XY") if z == 0 else offset_plane(model, "XY", z, f"D{k}")
        sm, sk = sketch_on(model, plane)
        pts = [(w * kx, h * ky) for kx, ky in unit] + [(w * unit[0][0], h * unit[0][1])]
        com.flag(sm, "CreateSpline2").CreateSpline2(doubles([c for x, y in pts for c in (M(x), M(y), 0.0)]), True)
        sks.append(close_sketch(model, sm, f"K{k}"))
    f = blend(model, sks)
    log("loft", lambda: {"created": f is not None, **info(model)})
    model.ClearSelection2(True)
    com.flag(model, "InsertFeatureShell").InsertFeatureShell(M(2), False)
    last = session.last_feature(model)
    log("shell", lambda: {"type": last.GetTypeName2(), **info(model)})


EXPERIMENTS = {"spline_open": spline_open, "spline_closed": spline_closed, "loft2": loft2, "loft_point": loft_point,
               "shell_loft": shell_loft}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    try:
        sw.SetUserPreferenceToggle(tid, False)
        for name in sys.argv[1:] or EXPERIMENTS:
            log = Log()
            model, title = session.new_part(sw)
            try:
                EXPERIMENTS[name](sw, model, log)
            except Exception:  # noqa: BLE001
                log["crash"] = {"ok": False, "error": traceback.format_exc()[-1200:]}
            finally:
                session.close_own(sw, title)
            print(f"== {name}")
            for k, v in log.items():
                print("  ", "OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:300])
    finally:
        sw.SetUserPreferenceToggle(tid, old)
    print("swFullyConstrained =", constants.SW["swFullyConstrained"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
