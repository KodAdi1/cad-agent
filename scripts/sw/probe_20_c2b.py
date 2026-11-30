"""SolidWorks probe 20 (11-28, Faz 10 C.2b.1): the same questions as Fusion probe_29, one own document per experiment.
  taper     60x40 rectangle (corner at the origin) on Front (XY), extrude 30 mm with draft 5 deg, Ddir1 False / True
            -> which grows; volume vs the prismatoid formula
  two_sides same rectangle, Sd False: D1 20 along the sketch normal, D2 10 the other way
  draft     60x40x30 box; neutral plane Front (mark 1), the 4 side faces (mark 2), InsertMultiFaceDraft 5 deg,
            FlipDir False / True -> shrinks or grows going up
  sweep     circle r 5 on Right (YZ) at the origin; path on Front: line (0,0)->(50,0) + tangent arc to (80,30);
            profile mark 1, path mark 4, InsertProtrusionSwept4 -> volume vs pi r^2 L
  rib       plate + wall corner (like probe_29 E5); diagonal line on Right; InsertRib 2-sided 4 mm, in the sketch
            plane, material direction both ways -> volume vs analytic
Usage: .venv/Scripts/python.exe scripts/sw/probe_20_c2b.py [experiment ...]
"""
import json
import math
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_07_features import C, M, Log, close_sketch, extrude, sketch_on, snap  # noqa: E402
from sw import com, constants, session  # noqa: E402

T5 = math.radians(5)


def prismatoid(w, l, h, d):
    a1, a2, am = w * l, (w + 2 * d) * (l + 2 * d), (w + d) * (l + d)
    return round(h / 6 * (a1 + 4 * am + a2), 4)


def rect(model, plane, x0, y0, x1, y1, name="Kutu_Sketch"):
    sm, sk = sketch_on(model, session.origin_plane(model, plane))
    com.flag(sm, "CreateCornerRectangle").CreateCornerRectangle(M(x0), M(y0), 0, M(x1), M(y1), 0)
    return close_sketch(model, sm, name)


def info(model):
    s = snap(model)
    return {"volume": round(s["volume_mm3"], 4), "bbox": s["bbox"], "bodies": s["bodies"]}


def fm(model, *names):
    return com.flag(model.FeatureManager, *names)


def taper(sw, model, log, outward):
    f = rect(model, "XY", 0, 0, 60, 40)
    model.ClearSelection2(True)
    f.Select2(False, 0)
    feat = fm(model, "FeatureExtrusion3").FeatureExtrusion3(
        True, False, False, C["swEndCondBlind"], 0, M(30), 0.0, True, False, outward, False, T5, 0.0, False, False,
        False, False, True, True, True, C["swStartSketchPlane"], 0.0, False)
    log("created", lambda: feat is not None)
    log("info", lambda: info(model))


def two_sides(sw, model, log):
    f = rect(model, "XY", 0, 0, 60, 40)
    model.ClearSelection2(True)
    f.Select2(False, 0)
    feat = fm(model, "FeatureExtrusion3").FeatureExtrusion3(
        False, False, False, C["swEndCondBlind"], C["swEndCondBlind"], M(20), M(10), False, False, False, False, 0.0,
        0.0, False, False, False, False, True, True, True, C["swStartSketchPlane"], 0.0, False)
    log("created", lambda: feat is not None)
    log("info", lambda: info(model))


def draft(sw, model, log, flip):
    f = rect(model, "XY", 0, 0, 60, 40)
    extrude(model, f, M(30))
    model.ClearSelection2(True)
    session.origin_plane(model, "XY").Select2(False, 1)
    body = com.flag(model, "GetBodies2").GetBodies2(0, True)[0]
    n = 0
    for face in com.flag(body, "GetFaces").GetFaces() or []:
        fc = com.flag(face, "GetSurface", "Select4")
        s = com.flag(fc.GetSurface(), "IsPlane")
        if s.IsPlane() and abs(list(face.Normal)[2]) < 1e-9:
            data = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
            data.Mark = 2
            fc.Select4(True, data)
            n += 1
    log("side_faces", lambda: n)
    feat = fm(model, "InsertMultiFaceDraft").InsertMultiFaceDraft(T5, flip, False, 0, False, False)
    log("created", lambda: feat is not None)
    log("info", lambda: info(model))


def sweep(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "YZ"))
    c = session.to_sketch(sw, sk, (0, 0, 0))
    sm.CreateCircleByRadius(c[0], c[1], 0, M(5))
    prof = close_sketch(model, sm, "Profil")
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    sm.CreateLine(0, 0, 0, M(50), 0, 0)
    com.flag(sm, "CreateArc").CreateArc(M(50), M(30), 0, M(50), 0, 0, M(80), M(30), 0, 1)
    path = close_sketch(model, sm, "Yol")
    model.ClearSelection2(True)
    data = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
    data.Mark = 1
    com.flag(prof, "Select4").Select4(True, data)
    data4 = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
    data4.Mark = 4
    com.flag(path, "Select4").Select4(True, data4)
    feat = fm(model, "InsertProtrusionSwept4").InsertProtrusionSwept4(
        False, False, 0, False, False, 0, 0, False, 0.0, 0.0, 0, 0, True, True, True, 0.0, True, False, 0.0, 0)
    log("created", lambda: feat is not None)
    log("info", lambda: info(model))
    log("expected", lambda: round(math.pi * 25 * (50 + math.pi / 2 * 30), 4))


def rib(sw, model, log, reverse):
    f = rect(model, "XY", -50, 0, 50, 60)
    extrude(model, f, M(10))                                   # plate z 0..10
    w = rect(model, "XY", -50, 0, 50, 10, "Duvar_Sketch")
    extrude(model, w, M(60))                                   # wall y 0..10, z 0..60
    log("before", lambda: info(model))
    sm, sk = sketch_on(model, session.origin_plane(model, "YZ"))
    a = session.to_sketch(sw, sk, (0, M(10), M(40)))
    b = session.to_sketch(sw, sk, (0, M(40), M(10)))
    sm.CreateLine(a[0], a[1], 0, b[0], b[1], 0)
    r = close_sketch(model, sm, "Rib_Sketch")
    model.ClearSelection2(True)
    r.Select2(False, 0)
    feat = fm(model, "InsertRib").InsertRib(True, False, M(4), 0, reverse, False, False, 0.0, False, False)
    log("created", lambda: feat is not None)
    log("info", lambda: info(model))
    log("expected", lambda: 100 * 60 * 10 + 100 * 10 * 50 + 30 * 30 / 2 * 4)


EXPERIMENTS = {"taper_in": lambda s, m, l: taper(s, m, l, False), "taper_out": lambda s, m, l: taper(s, m, l, True),
               "two_sides": two_sides, "draft": lambda s, m, l: draft(s, m, l, False),
               "draft_flip": lambda s, m, l: draft(s, m, l, True), "sweep": sweep,
               "rib": lambda s, m, l: rib(s, m, l, False), "rib_reverse": lambda s, m, l: rib(s, m, l, True)}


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
                print("  ", "OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:400])
    finally:
        sw.SetUserPreferenceToggle(tid, old)
    d = 30 * math.tan(T5)
    print("expected grow", prismatoid(60, 40, 30, d), "shrink", prismatoid(60, 40, 30, -d), "two_sides", 72000)
    return 0


if __name__ == "__main__":
    sys.exit(main())
