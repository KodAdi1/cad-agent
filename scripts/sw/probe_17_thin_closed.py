"""SolidWorks probe 17 (11-27, C.2a.4): does the default side of a thin wall on a CLOSED profile depend on the drawing
direction? One own document per case, Front (XY) plane, thickness 2 mm.
  extrude   60 x 40 rectangle drawn ccw / cw, FeatureExtrusionThin2 one direction 30 mm
            outside wall = (64*44 - 60*40) * 30 = 12480 mm3, inside = (60*40 - 56*36) * 30 = 11520 mm3
  revolve   10 x 10 square x 10..20, y 0..10, drawn ccw / cw, FeatureRevolve2 thin about Y 360 deg, ThinType 0 / 1
            outside wall = pi*(22^2-8^2)*14 - pi*(20^2-10^2)*10, inside = pi*(20^2-10^2)*10 - pi*(18^2-12^2)*6
Usage: .venv/Scripts/python.exe scripts/sw/probe_17_thin_closed.py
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
from probe_14_c2a import polyline, thin_extrude  # noqa: E402
from sw import com, constants, features, session  # noqa: E402

RECT = [(0, 0), (60, 0), (60, 40), (0, 40)]
SQUARE = [(10, 0), (20, 0), (20, 10), (10, 10)]


def run_case(sw, log, name, fn):
    model, title = session.new_part(sw)
    try:
        log(name, lambda: fn(sw, model))
    finally:
        session.close_own(sw, title)


def extrude_case(pts):
    def go(sw, model):
        sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
        polyline(sm, pts, True)
        f = close_sketch(model, sm, "Profil")
        feat = thin_extrude(model, f, False)
        return {"created": feat is not None, "volume": round(snap(model)["volume_mm3"], 3)}
    return go


def revolve_case(pts, thin_type):
    def go(sw, model):
        sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
        polyline(sm, pts, True)
        f = close_sketch(model, sm, "Profil")
        ax, _ = features.reference_axis(model, "Y", "Eksen_Y")
        model.ClearSelection2(True)
        f.Select2(False, 0)
        ax.Select2(True, 16)
        fm = com.flag(model.FeatureManager, "FeatureRevolve2")
        rv = fm.FeatureRevolve2(True, True, True, False, False, False, C["swEndCondBlind"], 0, 2 * math.pi, 0.0, False,
                                False, 0.0, 0.0, thin_type, M(2), M(2), True, True, True)
        return {"created": rv is not None, "volume": round(snap(model)["volume_mm3"], 3)}
    return go


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    log = Log()
    try:
        sw.SetUserPreferenceToggle(tid, False)
        for name, fn in (("extrude_ccw", extrude_case(RECT)), ("extrude_cw", extrude_case(RECT[::-1])),
                         ("revolve_ccw_0", revolve_case(SQUARE, 0)), ("revolve_cw_0", revolve_case(SQUARE[::-1], 0)),
                         ("revolve_ccw_1", revolve_case(SQUARE, 1)), ("revolve_cw_1", revolve_case(SQUARE[::-1], 1))):
            try:
                run_case(sw, log, name, fn)
            except Exception:  # noqa: BLE001
                log[name] = {"ok": False, "error": traceback.format_exc()[-800:]}
    finally:
        sw.SetUserPreferenceToggle(tid, old)
    out = math.pi * (22 ** 2 - 8 ** 2) * 14 - math.pi * (20 ** 2 - 10 ** 2) * 10
    ins = math.pi * (20 ** 2 - 10 ** 2) * 10 - math.pi * (18 ** 2 - 12 ** 2) * 6
    print("expected extrude outside 12480 inside 11520; revolve outside", round(out, 3), "inside", round(ins, 3))
    for k, v in log.items():
        print("OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:400])
    return 0


if __name__ == "__main__":
    sys.exit(main())
