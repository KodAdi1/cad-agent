"""SolidWorks probe 18 (11-27, C.2a.4): sense of an angled FeatureRevolve2 (ReverseDir False, 90 deg) on three sketch
planes, where "right hand about +axis" and "toward the sketch normal" disagree. One own document per case; a 10 x 10
square off the axis; the bbox tells where the profile went.
  XY_Y   Front (normal +Z), square x 10..20, y 0..10, about Y: right-hand about +Y takes +X to -Z
  YZ_Z   Right (normal +X), square y 10..20, z 0..10, about Z: right-hand about +Z takes +Y to -X
  XZ_X   Top, square z 10..20 (x 0..10), about X: right-hand about +X takes +Z to -Y
  XZ_Z   Top, square x 10..20, about Z (probe_14 case): right-hand about +Z takes +X to +Y
Records the reference axis feature sign and the sketch normal (model) of each plane.
Usage: .venv/Scripts/python.exe scripts/sw/probe_18_revolve_sense.py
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
from sw import com, constants, features, session  # noqa: E402

CASES = {"XY_Y": ("XY", "Y", (10, 0, 0), (20, 10, 0)), "YZ_Z": ("YZ", "Z", (0, 10, 0), (0, 20, 10)),
         "XZ_X": ("XZ", "X", (0, 0, 10), (10, 0, 20)), "XZ_Z": ("XZ", "Z", (10, 0, 0), (20, 0, 10))}


def case(sw, model, plane, axis, p0, p1):
    sm, sk = sketch_on(model, session.origin_plane(model, plane))
    a = session.to_sketch(sw, sk, tuple(M(c) for c in p0))
    b = session.to_sketch(sw, sk, tuple(M(c) for c in p1))
    com.flag(sm, "CreateCornerRectangle").CreateCornerRectangle(a[0], a[1], 0, b[0], b[1], 0)
    xf = com.flag(sk, "ModelToSketchTransform")
    f = close_sketch(model, sm, "Kare")
    ax, sign = features.reference_axis(model, axis, f"Eksen_{axis}")
    model.ClearSelection2(True)
    f.Select2(False, 0)
    ax.Select2(True, 16)
    rv = com.flag(model.FeatureManager, "FeatureRevolve2").FeatureRevolve2(
        True, True, False, False, False, False, C["swEndCondBlind"], 0, math.pi / 2, 0.0, False, False, 0.0, 0.0,
        0, 0.0, 0.0, True, True, True)
    s = snap(model)
    return {"created": rv is not None, "axis_sign": sign, "bbox": s["bbox"], "volume": round(s["volume_mm3"], 3)}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    log = Log()
    try:
        sw.SetUserPreferenceToggle(tid, False)
        for name, args in CASES.items():
            model, title = session.new_part(sw)
            try:
                log(name, lambda: case(sw, model, *args))
            except Exception:  # noqa: BLE001
                log[name] = {"ok": False, "error": traceback.format_exc()[-800:]}
            finally:
                session.close_own(sw, title)
    finally:
        sw.SetUserPreferenceToggle(tid, old)
    for k, v in log.items():
        print("OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:400])
    return 0


if __name__ == "__main__":
    sys.exit(main())
