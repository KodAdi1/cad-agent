"""SolidWorks probe 14 (11-25, Faz 10 C.2a.1): the same questions as Fusion probe_27, one own document each.
  thin_rect / thin_tri  closed 60x40 rectangle / right triangle on Front (XY), FeatureExtrusionThin2 30 mm, 2 mm,
                        RevThinDir False / True, then ThinWallType = mid plane through the definition -> volume / bbox
  thin_open             open L (0,0)->(40,0)->(40,30) forward and reverse, RevThinDir False / True
  thin_revolve          open L (10,0)->(40,0)->(40,30) about Y, FeatureRevolve2 IsThin, ThinType 0 / 1 / 2
  hole_blind            Hole Wizard swWzdHole ISO drill Ø10 blind 20 on the top face of a 60x40x30 box; dimension
                        names of the profile sketch; drill angle; custom diameter by setting the dimension afterwards
  hole_cbore            swWzdCounterBore ISO socket head cap M8 blind 20; profile dims; set to Ø10 / Ø18 x 5
  hole_csink            swWzdCounterSink ISO CTSK flat head M8 through all; profile dims; set to Ø9 / Ø18 90 deg
  revolve_angle         10x10 square at x 10..20 in the XZ plane about Z, 90 deg, ReverseDir False / True -> cog
  cpattern_angle        disk, hole at (35, 0), circular pattern 3 over 90 deg, Flip False / True -> hole positions
Usage: .venv/Scripts/python.exe scripts/sw/probe_14_c2a.py [experiment ...]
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

from probe_07_features import C, M, Log, close_sketch, dims, extrude, sketch_on, snap  # noqa: E402
from sw import com, constants, features, measure, session, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"
E = {}   # typelib enums, filled in main()


def info(model):
    s = snap(model)
    body = measure.bodies(model)[0]
    props = com.flag(model.Extension, "CreateMassProperty").CreateMassProperty()
    cog = [round(units.m_to_mm(c), 4) for c in props.CenterOfMass] if props else None
    return {"volume": round(s["volume_mm3"], 4), "bbox": s["bbox"], "cog": cog, "bodies": s["bodies"],
            "cylinders": s["cylinders"], "cones": s["cones"], "faces": len(com.flag(body, "GetFaces").GetFaces())}


def polyline(sm, pts, close):
    segs = []
    n = len(pts) if close else len(pts) - 1
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        segs.append(sm.CreateLine(M(a[0]), M(a[1]), 0, M(b[0]), M(b[1]), 0))
    return segs


def thin_extrude(model, sk_feat, rev):
    model.ClearSelection2(True)
    sk_feat.Select2(False, 0)
    fm = com.flag(model.FeatureManager, "FeatureExtrusionThin2")
    return fm.FeatureExtrusionThin2(True, False, False, C["swEndCondBlind"], 0, M(30), 0.0, False, False, False, False,
                                    0.0, 0.0, False, False, False, False, True, M(2), M(2), 0.0, rev, False, False, 0.0,
                                    True, True, C["swStartSketchPlane"], 0.0, False)


def set_wall_type(model, feat, wall_type):
    d = com.flag(feat, "GetDefinition").GetDefinition()
    com.flag(d, "AccessSelections", "ReleaseSelectionAccess")
    d.AccessSelections(model, com.NOTHING)
    before = d.ThinWallType
    d.ThinWallType = wall_type
    ok = feat.ModifyDefinition(d, model, com.NOTHING)
    return {"before": before, "ok": ok}


def thin_closed(sw, model, log, pts):
    for rev in (False, True, "mid"):
        model2, title = (model, None) if rev is False else session.new_part(sw)
        try:
            sm, sk = sketch_on(model2, session.origin_plane(model2, "XY"))
            polyline(sm, pts, True)
            f = close_sketch(model2, sm, "Profil")
            feat = log(f"thin_{rev}", lambda: thin_extrude(model2, f, rev is True))
            if feat is None:
                continue
            feat = session.feature(feat)
            log(f"wall_type_{rev}", lambda: com.flag(feat, "GetDefinition").GetDefinition().ThinWallType)
            if rev == "mid":
                log("set_mid", lambda: set_wall_type(model2, feat, E["swThinWallMidPlane"]))
            log(f"dims_{rev}", lambda: dims(feat))
            log(f"info_{rev}", lambda: info(model2))
        finally:
            if title:
                session.close_own(sw, title)


def thin_open(sw, model, log):
    fwd = [(0, 0), (40, 0), (40, 30)]
    first = True
    for order, pts in (("forward", fwd), ("reverse", fwd[::-1])):
        for rev in (False, True):
            model2, title = (model, None) if first else session.new_part(sw)
            first = False
            try:
                sm, sk = sketch_on(model2, session.origin_plane(model2, "XY"))
                polyline(sm, pts, False)
                f = close_sketch(model2, sm, "Acik")
                feat = log(f"{order}_{rev}", lambda: thin_extrude(model2, f, rev))
                if feat is not None:
                    log(f"{order}_{rev}_info", lambda: info(model2))
            finally:
                if title:
                    session.close_own(sw, title)
    log("note", lambda: "forward left of travel = +y side of the first segment")


def thin_revolve(sw, model, log):
    first = True
    for tt in (0, 1, 2):
        model2, title = (model, None) if first else session.new_part(sw)
        first = False
        try:
            sm, sk = sketch_on(model2, session.origin_plane(model2, "XY"))
            polyline(sm, [(10, 0), (40, 0), (40, 30)], False)
            f = close_sketch(model2, sm, "Acik")
            ax, sign = features.reference_axis(model2, "Y", "Eksen_Y")
            model2.ClearSelection2(True)
            f.Select2(False, 0)
            ax.Select2(True, 16)
            fm = com.flag(model2.FeatureManager, "FeatureRevolve2")
            rv = log(f"revolve_thin_{tt}", lambda: fm.FeatureRevolve2(
                True, True, True, False, False, False, C["swEndCondBlind"], 0, 2 * math.pi, 0.0, False, False, 0.0, 0.0,
                tt, M(2), M(2), True, True, True))
            if rv is not None:
                log(f"dims_{tt}", lambda: dims(session.feature(rv)))
                log(f"info_{tt}", lambda: info(model2))
        finally:
            if title:
                session.close_own(sw, title)
    log("expected_right_of_travel", lambda: round(math.pi * (42 ** 2 - 10 ** 2) * 2 + math.pi * (42 ** 2 - 40 ** 2) * 30, 4))


def box_top(sw, model):
    """60 x 40 box on Front (XY) from the origin, 30 mm along +Z; top face at z = 30."""
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    com.flag(sm, "CreateCornerRectangle").CreateCornerRectangle(0, 0, 0, M(60), M(40), 0)
    f = close_sketch(model, sm, "Kutu_Sketch")
    extrude(model, f, M(30))


def wizard(sw, model, log, gtype, fastener, size, end, depth, values=(0.0,) * 12, at=(30, 20, 30)):
    box_top(sw, model)
    model.ClearSelection2(True)
    ext = com.flag(model.Extension, "SelectByID2")
    log("select_face", lambda: ext.SelectByID2("", "FACE", M(at[0]), M(at[1]), M(at[2]), False, 0, com.NOTHING, 0))
    fm = com.flag(model.FeatureManager, "HoleWizard5")
    hw = log("hole_wizard5", lambda: fm.HoleWizard5(gtype, C["swStandardISO"], fastener, size, end, M(10), M(depth),
                                                     M(depth), *values, "", False, True, True, True, True, False))
    if hw is None:
        return None, None
    hw = session.feature(hw)
    subs = features.sub_features(hw)
    log("subs", lambda: [(s.Name, s.GetTypeName2(), dims(s)) for s in subs])
    log("info_table", lambda: info(model))
    profile = next((s for s in subs if session.dimensions(s)), None)
    return hw, profile


def set_dims(model, log, profile, targets):
    """targets: {name prefix: value (mm, or ('deg', value))} -> set SystemValue, rebuild."""
    for d, n in session.dimensions(profile):
        for prefix, v in targets.items():
            if n.startswith(prefix):
                val = math.radians(v[1]) if isinstance(v, tuple) else M(v)
                log(f"set_{prefix}", lambda: setattr(d, "SystemValue", val))
    model.EditRebuild3()
    log("dims_after_set", lambda: dims(profile))
    log("info_after_set", lambda: info(model))


def hole_blind(sw, model, log):
    hw, profile = wizard(sw, model, log, E["swWzdHole"], C["swStandardISODrillSizes"], "Ø10.0", C["swEndCondBlind"], 20)
    if profile is not None:
        set_dims(model, log, profile, {"Hole Dia.": 10.5, "Hole Depth": 20, "Drill Angle": ("deg", 118)})
    r = 5.0
    log("expected_118", lambda: round(72000 - math.pi * r * r * 20 - math.pi * r * r * (r / math.tan(math.radians(59))) / 3, 4))
    log("expected_custom_10.5_118", lambda: round(72000 - math.pi * 5.25 ** 2 * 20 - math.pi * 5.25 ** 2 * (5.25 / math.tan(math.radians(59))) / 3, 4))


def hole_cbore(sw, model, log):
    hw, profile = wizard(sw, model, log, E["swWzdCounterBore"], E["swStandardISOSocketHeadCap"], "M8",
                         C["swEndCondBlind"], 20)
    if profile is not None:
        set_dims(model, log, profile, {"C'Bore Dia.": 18, "C'Bore Depth": 5, "Hole Dia.": 10, "Hole Depth": 20,
                                       "Drill Angle": ("deg", 180)})
    log("expected_cb_flat", lambda: round(72000 - math.pi * 25 * 15 - math.pi * 81 * 5, 4))


def hole_csink(sw, model, log):
    hw, profile = wizard(sw, model, log, E["swWzdCounterSink"], E["swStandardISOCTSKFlatHead"], "M8",
                         C["swEndCondThroughAll"], 30)
    if profile is not None:
        set_dims(model, log, profile, {"Near C'Sink Dia.": 18, "Near C'Sink Angle": ("deg", 90), "Thru Hole Dia.": 9})
    log("expected_cs", lambda: round(72000 - math.pi * 4.5 ** 2 * 30 - math.pi * 4.5 / 3 * (81 + 9 * 4.5 + 4.5 ** 2) + math.pi * 4.5 ** 2 * 4.5, 4))


def revolve_angle(sw, model, log):
    first = True
    for rev in (False, True):
        model2, title = (model, None) if first else session.new_part(sw)
        first = False
        try:
            sm, sk = sketch_on(model2, session.origin_plane(model2, "XZ"))
            a = session.to_sketch(sw, sk, (M(10), 0, 0))
            b = session.to_sketch(sw, sk, (M(20), 0, M(10)))
            com.flag(sm, "CreateCornerRectangle").CreateCornerRectangle(a[0], a[1], 0, b[0], b[1], 0)
            f = close_sketch(model2, sm, "Kare")
            ax, sign = features.reference_axis(model2, "Z", "Eksen_Z")
            log(f"axis_sign_{rev}", lambda: sign)
            model2.ClearSelection2(True)
            f.Select2(False, 0)
            ax.Select2(True, 16)
            fm = com.flag(model2.FeatureManager, "FeatureRevolve2")
            rv = log(f"revolve_90_rev_{rev}", lambda: fm.FeatureRevolve2(
                True, True, False, False, rev, False, C["swEndCondBlind"], 0, math.pi / 2, 0.0, False, False, 0.0, 0.0,
                0, 0.0, 0.0, True, True, True))
            if rv is not None:
                log(f"dims_{rev}", lambda: dims(session.feature(rv)))
                log(f"info_{rev}", lambda: info(model2))
        finally:
            if title:
                session.close_own(sw, title)
    log("note", lambda: "right-hand about +Z from +X: cog y > 0")


def cpattern_angle(sw, model, log):
    first = True
    for flip in (False, True):
        model2, title = (model, None) if first else session.new_part(sw)
        first = False
        try:
            sm, sk = sketch_on(model2, session.origin_plane(model2, "XY"))
            sm.CreateCircleByRadius(0, 0, 0, M(60))
            f = close_sketch(model2, sm, "Disk_Sketch")
            extrude(model2, f, M(10))
            model2.ClearSelection2(True)
            ext = com.flag(model2.Extension, "SelectByID2")
            ext.SelectByID2("", "FACE", M(0), M(0), M(10), False, 0, com.NOTHING, 0)
            face = com.flag(model2.SelectionManager, "GetSelectedObject6").GetSelectedObject6(1, -1)
            sm, sk = sketch_on(model2, face)
            c = session.to_sketch(sw, sk, (M(35), 0, M(10)))
            sm.CreateCircleByRadius(c[0], c[1], 0, M(5))
            hs = close_sketch(model2, sm, "Delik_Sketch")
            model2.ClearSelection2(True)
            hs.Select2(False, 0)
            cut = session.feature(com.flag(model2.FeatureManager, "FeatureCut4").FeatureCut4(
                True, False, False, C["swEndCondThroughAll"], 0, 0.0, 0.0, False, False, False, False, 0.0, 0.0, False,
                False, False, False, False, True, True, True, True, False, C["swStartSketchPlane"], 0.0, False, False))
            ax, sign = features.reference_axis(model2, "Z", "Eksen_Z")
            log(f"axis_sign_{flip}", lambda: sign)
            model2.ClearSelection2(True)
            ax.Select2(False, 1)
            cut.Select2(True, 4)
            fm = com.flag(model2.FeatureManager, "FeatureCircularPattern5")
            cp = log(f"cpattern_flip_{flip}", lambda: fm.FeatureCircularPattern5(
                3, math.pi / 2, flip, "", False, True, False, False, False, False, 1, 0.0, "", False))
            if cp is not None:
                log(f"dims_{flip}", lambda: dims(session.feature(cp)))
                log(f"holes_{flip}", lambda: [c[1] for c in info(model2)["cylinders"] if c[3] is True])
        finally:
            if title:
                session.close_own(sw, title)
    log("note", lambda: "right-hand about +Z: copies at 45 and 90 deg -> y > 0")


def thin_dir(sw, model, log):
    """One-direction thin, then ThinWallType = swThinWallOppDirection through the definition: closed rectangle
    (outside -> inside?) and the open L forward (right of travel -> left?)."""
    for name, pts, close in (("rect", [(0, 0), (60, 0), (60, 40), (0, 40)], True), ("open", [(0, 0), (40, 0), (40, 30)], False)):
        model2, title = (model, None) if name == "rect" else session.new_part(sw)
        try:
            sm, sk = sketch_on(model2, session.origin_plane(model2, "XY"))
            polyline(sm, pts, close)
            f = close_sketch(model2, sm, "Profil")
            feat = session.feature(thin_extrude(model2, f, False))
            log(f"{name}_one_dir", lambda: info(model2)["volume"])
            log(f"{name}_set_opp", lambda: set_wall_type(model2, feat, E["swThinWallOppDirection"]))
            log(f"{name}_opp_info", lambda: info(model2))
        finally:
            if title:
                session.close_own(sw, title)


EXPERIMENTS = {"thin_dir": thin_dir, "thin_rect": lambda s, m, l: thin_closed(s, m, l, [(0, 0), (60, 0), (60, 40), (0, 40)]),
               "thin_tri": lambda s, m, l: thin_closed(s, m, l, [(0, 0), (60, 0), (0, 40)]),
               "thin_open": thin_open, "thin_revolve": thin_revolve, "hole_blind": hole_blind,
               "hole_cbore": hole_cbore, "hole_csink": hole_csink, "revolve_angle": revolve_angle,
               "cpattern_angle": cpattern_angle}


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
                      json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:700])
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        print("Modify tercihi geri yüklendi:", sw.GetUserPreferenceToggle(tid) == old)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe14_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
