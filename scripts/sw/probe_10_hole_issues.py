"""SolidWorks probe 10 (11-22): the two SW.2 failures, isolated. The builder builds the reference part up to the
step before the failure in an own document; the variants are tried one after another (each failed / created
feature is deleted again before the next).
  taban   taban_plaka until M8_Delik; FeatureLinearPattern5 of the Hole Wizard seed returned None in the builder.
          Variants: as the builder (axes mark 1/2, seed mark 4); seed + its placement sketch; GeometryPattern True;
          seed selected by SelectByID2 name.
  flans   flans until Flans_Govde; HoleWizard5 for the 40 mm centre hole returned None (drill-size table "Ø40"?).
          Variants: size strings "Ø40", "Ø40.0", "Ø9" (control), ISO screw clearance M10 normal.
Usage: .venv/Scripts/python.exe scripts/sw/probe_10_hole_issues.py [taban|flans]
"""
import json
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_07_features import C, M, Log  # noqa: E402
from sw import builder, com, features, measure, session, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"


def load(name):
    return json.loads((ROOT / "tests" / "reference_parts" / name / "spec.json").read_text(encoding="utf-8"))


def delete_last(model, feat):
    model.ClearSelection2(True)
    feat.Select2(False, 0)
    com.flag(model.Extension, "DeleteSelection2").DeleteSelection2(0)


def taban(sw, log):
    b = builder.Builder(sw, load("taban_plaka"))
    b.run(until="M8_Delik")
    model = b.model
    log("built_until", lambda: [s["step"] for s in b.steps])
    seed = b.objects["M8_Delik"]
    ax_x, sx = b._axis("X")
    ax_z, sz = b._axis("Z")
    log("axis_signs", lambda: {"X": sx, "Z": sz})
    fm = com.flag(model.FeatureManager, "FeatureLinearPattern5")

    def lp(geometry):
        return fm.FeatureLinearPattern5(2, M(90), 2, M(50), sx < 0, sz < 0, "", "", geometry, False, False, False,
                                        False, False, False, False, False, False, 0.0, 0.0, False, False)
    variants = {}

    def v_builder():
        model.ClearSelection2(True)
        ax_x.Select2(False, 1)
        ax_z.Select2(True, 2)
        seed.Select2(True, 4)
        return lp(False)
    variants["builder_like"] = v_builder

    def v_geometry():
        model.ClearSelection2(True)
        ax_x.Select2(False, 1)
        ax_z.Select2(True, 2)
        seed.Select2(True, 4)
        return lp(True)
    variants["geometry_pattern"] = v_geometry

    def v_by_name():
        model.ClearSelection2(True)
        ext = com.flag(model.Extension, "SelectByID2")
        ext.SelectByID2(ax_x.Name, "AXIS", 0, 0, 0, False, 1, com.NOTHING, 0)
        ext.SelectByID2(ax_z.Name, "AXIS", 0, 0, 0, True, 2, com.NOTHING, 0)
        ext.SelectByID2(seed.Name, "BODYFEATURE", 0, 0, 0, True, 4, com.NOTHING, 0)
        return lp(False)
    variants["select_by_name"] = v_by_name

    def v_selected_count():
        model.ClearSelection2(True)
        ax_x.Select2(False, 1)
        ax_z.Select2(True, 2)
        seed.Select2(True, 4)
        sm = com.flag(model.SelectionManager, "GetSelectedObjectCount2", "GetSelectedObjectMark", "GetSelectedObjectType3")
        n = sm.GetSelectedObjectCount2(-1)
        return [(sm.GetSelectedObjectType3(i, -1), sm.GetSelectedObjectMark(i)) for i in range(1, n + 1)]
    log("selection_marks_types", v_selected_count)

    for name, fn in variants.items():
        feat = log(name, fn)
        if feat is not None:
            feat = session.feature(feat)
            log(f"{name}_cylinders", lambda: [(c["at"], c["diameter"]) for c in measure.snapshot(model)["cylinders"]])
            delete_last(model, feat)
    return b


def flans(sw, log):
    b = builder.Builder(sw, load("flans"))
    b.run(until="Flans_Govde")
    model = b.model
    spec_hole = next(f for f in b.spec["features"] if f["id"] == "Merkez_Delik")
    plane = b._plane("Merkez_Delik", spec_hole["plane"], "x")
    log("face_method", lambda: plane.face_method)
    fm = com.flag(model.FeatureManager, "HoleWizard5")

    def hw(size, dia, fastener=C["swStandardISODrillSizes"]):
        b._plane("Merkez_Delik", spec_hole["plane"], "x").select(model)   # fresh face: deleted features stale it
        return fm.HoleWizard5(C["swWzdHole"], C["swStandardISO"], fastener, size, C["swEndCondThroughAll"], M(dia),
                              0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, "", False, True,
                              True, True, True, False)
    ext = com.flag(model.Extension, "SelectByID2")

    def pick(xyz_mm):
        model.ClearSelection2(True)
        return ext.SelectByID2("", "FACE", *(M(c) for c in xyz_mm), False, 0, com.NOTHING, 0)

    def hw_pick(xyz_mm, size, dia):
        log(f"pick_{xyz_mm}", lambda: pick(xyz_mm))
        return fm.HoleWizard5(C["swWzdHole"], C["swStandardISO"], C["swStandardISODrillSizes"], size,
                              C["swEndCondThroughAll"], M(dia), 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                              0.0, 0.0, 0.0, "", False, True, True, True, True, False)
    q = plane.entity.GetClosestPointOn(0.0, M(15), 0.0)
    log("closest_point_on_face_mm", lambda: [units.m_to_mm(c) for c in q[:3]])
    for label, fn in {"face_object_d9": lambda: hw("Ø9", 9),
                      "pick_point_d40": lambda: hw_pick((0, 15, 0), "Ø40", 40),
                      "pick_point_d9": lambda: hw_pick((0, 15, 0), "Ø9", 9),
                      "pick_offcentre_d40": lambda: hw_pick((45, 15, 0), "Ø40", 40),
                      "clearance_M8": lambda: hw("M8", 9, C["swStandardISOScrewClearances"]),
                      "clearance_M10": lambda: hw("M10", 11, C["swStandardISOScrewClearances"]),
                      "clearance_M6": lambda: hw("M6", 6.6, C["swStandardISOScrewClearances"])}.items():
        feat = log(label, fn)
        if feat is not None:
            feat = session.feature(feat)
            subs = features.sub_features(feat)
            log(f"{label}_dims", lambda: [(n, round(units.m_to_mm(d.SystemValue), 4)) for s in subs
                                          for d, n in session.dimensions(s)])
            delete_last(model, feat)
    return b


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    report = {}
    for name in sys.argv[1:] or ("taban", "flans"):
        log, b = Log(), None
        try:
            b = {"taban": taban, "flans": flans}[name](sw, log)
        except Exception:  # noqa: BLE001
            log["crash"] = {"ok": False, "error": traceback.format_exc()[-1500:]}
        finally:
            if b is not None and b.title:
                session.close_own(sw, b.title)
                log["closed_own_document"] = {"ok": True, "value": b.title}
        report[name] = dict(log)
        print(f"== {name}")
        for k, v in log.items():
            print("  ", "OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:500])
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe10_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
