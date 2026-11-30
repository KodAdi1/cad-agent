"""SolidWorks probe 26c (11-29): when does the mass property accuracy level take effect? (probe_26: the first
measurement of an extruded ellipse stayed +0.024 % off at every level; after a rebuild the level-2 value was exact.)
Own new part, 40 x 20 ellipse at the origin extruded 30 (exact pi*40*20/4*30), then in order:
  a  body.GetMassProperties (what sw/measure.volume_mm3 uses)
  b  CreateMassProperty2: level as created, Volume
  c  AccuracyLevel 2 + Recalculate, Volume
  d  ForceRebuild3, then the same object Recalculate, a NEW CreateMassProperty2 (level?), body.GetMassProperties
Closed unsaved. Usage: .venv/Scripts/python.exe scripts/sw/probe_26c_mass_accuracy.py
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
EXACT = math.pi * 40 * 20 / 4 * 30


def show(key, value):
    print(json.dumps({key: value}, default=str), flush=True)


def rel(v):
    return f"{(v - EXACT) / EXACT * 100:+.6f} %"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    model, title = session.new_part(sw)
    ok = True
    try:
        sw.SetUserPreferenceToggle(tid, False)
        plane = sketcher.resolve_plane(model, None, {"ref": "XY"}, float, "P", lambda *a: None)
        plane.select(model)
        sm = com.flag(model.SketchManager, "InsertSketch", "CreateEllipse")
        sm.InsertSketch(True)
        sm.AddToDB = True
        seg = sm.CreateEllipse(0.0, 0.0, 0.0, M(20), 0.0, 0.0, 0.0, M(10), 0.0)
        sm.AddToDB = False
        show("ellipse", seg is not None)
        sm.InsertSketch(True)
        f = {"id": "X", "operation": "new_body", "extent": {"type": "distance", "distance": "30"}}
        features.extrude(model, f, session.last_feature(model), 1, float)
        body = measure.bodies(model)[0]
        va = measure.volume_mm3(body)
        show("a.body_GetMassProperties", [round(va, 6), rel(va)])
        mp = com.flag(model.Extension, "CreateMassProperty2").CreateMassProperty2()
        mp.UseSystemUnits = True
        show("b.level_as_created", mp.AccuracyLevel)
        show("b.volume", [round(mp.Volume * 1e9, 6), rel(mp.Volume * 1e9)])
        mp.AccuracyLevel = 2
        show("c.recalculate", com.flag(mp, "Recalculate").Recalculate())
        show("c.volume_level2", [round(mp.Volume * 1e9, 6), rel(mp.Volume * 1e9)])
        show("d.rebuild", model.ForceRebuild3(False))
        show("d.same_object_recalculate", com.flag(mp, "Recalculate").Recalculate())
        show("d.same_object_volume", [round(mp.Volume * 1e9, 6), rel(mp.Volume * 1e9)])
        mp2 = com.flag(model.Extension, "CreateMassProperty2").CreateMassProperty2()
        mp2.UseSystemUnits = True
        show("d.new_object_level", mp2.AccuracyLevel)
        show("d.new_object_volume", [round(mp2.Volume * 1e9, 6), rel(mp2.Volume * 1e9)])
        vb = measure.volume_mm3(measure.bodies(model)[0])
        show("d.body_GetMassProperties", [round(vb, 6), rel(vb)])
    except Exception:
        ok = False
        show("error", traceback.format_exc())
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        session.close_own(sw, title)
        show("closed", title)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
