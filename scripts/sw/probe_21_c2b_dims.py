"""SolidWorks probe 21 (11-28, C.2b.4): dimension names of the new features (for equation binding) and two open
questions: does a taper keep its side when the extrusion runs against the sketch normal (Dir True), and does
InsertMultiFaceDraft narrow along the normal of the Top (XZ) and Right (YZ) planes as on Front?
Reuses the probe_20 builders. One own document per experiment.
Usage: .venv/Scripts/python.exe scripts/sw/probe_21_c2b_dims.py
"""
import json
import math
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_07_features import C, M, Log, dims, extrude  # noqa: E402
from probe_20_c2b import T5, fm, info, rect, rib, sweep, two_sides  # noqa: E402
from sw import com, constants, session  # noqa: E402


def last_dims(model):
    return dims(session.last_feature(model))


def taper_dir(sw, model, log, reverse):
    f = rect(model, "XY", 0, 0, 60, 40)
    model.ClearSelection2(True)
    f.Select2(False, 0)
    fm(model, "FeatureExtrusion3").FeatureExtrusion3(
        True, False, reverse, C["swEndCondBlind"], 0, M(30), 0.0, True, False, True, False, T5, 0.0, False, False,
        False, False, True, True, True, C["swStartSketchPlane"], 0.0, False)
    log("dims", lambda: last_dims(model))
    log("info", lambda: info(model))


def draft_plane(sw, model, log, plane):
    box_planes = {"XZ": ("XZ", (0, 0, 60, 40)), "YZ": ("YZ", (0, 0, 60, 40))}
    pl, (x0, y0, x1, y1) = box_planes[plane]
    f = rect(model, pl, x0, y0, x1, y1)
    extrude(model, f, M(30))
    log("box", lambda: info(model))
    model.ClearSelection2(True)
    session.origin_plane(model, plane).Select2(False, 1)
    body = com.flag(model, "GetBodies2").GetBodies2(0, True)[0]
    normal_axis = {"XZ": 1, "YZ": 0}[plane]
    for face in com.flag(body, "GetFaces").GetFaces() or []:
        fc = com.flag(face, "GetSurface", "Select4")
        if com.flag(fc.GetSurface(), "IsPlane").IsPlane() and abs(list(face.Normal)[normal_axis]) < 1e-9:
            data = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
            data.Mark = 2
            fc.Select4(True, data)
    fm(model, "InsertMultiFaceDraft").InsertMultiFaceDraft(T5, False, False, 0, False, False)
    log("dims", lambda: last_dims(model))
    log("info", lambda: info(model))


EXPERIMENTS = {"taper_along": lambda s, m, l: taper_dir(s, m, l, False),
               "taper_against": lambda s, m, l: taper_dir(s, m, l, True),
               "two_sides": lambda s, m, l: (two_sides(s, m, l), l("dims", lambda: last_dims(m))),
               "draft_XZ": lambda s, m, l: draft_plane(s, m, l, "XZ"),
               "draft_YZ": lambda s, m, l: draft_plane(s, m, l, "YZ"),
               "sweep": lambda s, m, l: (sweep(s, m, l), l("dims", lambda: last_dims(m))),
               "rib": lambda s, m, l: (rib(s, m, l, False), l("dims", lambda: last_dims(m)),
                                      l("last_type", lambda: session.last_feature(m).GetTypeName2()))}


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
                log["crash"] = {"ok": False, "error": traceback.format_exc()[-1000:]}
            finally:
                session.close_own(sw, title)
            print(f"== {name}")
            for k, v in log.items():
                print("  ", "OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:300])
    finally:
        sw.SetUserPreferenceToggle(tid, old)
    print("taper grow 80149.5333 shrink 64401.5739 (degrees 5:", round(math.degrees(T5), 6), ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
