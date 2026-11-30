"""SolidWorks probe 7 (11-22): the remaining part_spec 1.0 feature types, one isolated experiment per own document.
  cut_dir_*     offset plane (InsertRefPlane distance) above a box; which way does FeatureCut4 Flip=False/True cut?
  symmetric     mid-plane extrude: is D1 the total depth?
  revolve       reference axis from two planes (InsertAxis2), FeatureRevolve2 (axis mark 16 or 4), equal-distance
                chamfer of an edge chosen by IEdge.GetClosestPointOn
  fillet        FeatureFillet3 on 4 edges chosen by points (empty array arguments)
  lpattern      FeatureLinearPattern5 of a cut (axis marks 1/2, feature mark 4), its dimensions
  cpattern      FeatureCircularPattern5 about the Y reference axis
  mirror        InsertMirrorFeature2 about the Front plane
  hole_wizard   HoleWizard5 simple through-all hole: is the diameter a dimension a global variable can drive?
Measurements through sw/measure.py; expected values next to them. Usage:
  .venv/Scripts/python.exe scripts/sw/probe_07_features.py [experiment ...]
"""
import json
import math
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from sw import com, constants, measure, session, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"
M = units.mm_to_m
C = constants.SW
EMPTY_R8 = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [])


def plain(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v][:40]
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    return f"<{type(v).__name__}>"


class Log(dict):
    def __call__(self, name, fn):
        t0 = time.time()
        try:
            v = fn()
            self[name] = {"ok": True, "value": plain(v), "s": round(time.time() - t0, 3)}
            return v
        except Exception as e:  # noqa: BLE001
            self[name] = {"ok": False, "error": f"{type(e).__name__}: {e}", "s": round(time.time() - t0, 3)}
            return None


# -- small builders (no dimensions: these experiments probe solid features only) --------------------------
def sketch_on(model, entity):
    model.ClearSelection2(True)
    com.flag(entity, "Select2", "Select4")
    try:
        entity.Select2(False, 0)
    except Exception:  # noqa: BLE001  (faces have Select4 only)
        entity.Select4(False, com.NOTHING)
    sm = com.flag(model.SketchManager, "InsertSketch", "CreateCenterRectangle", "CreateCircleByRadius", "CreateLine")
    sm.InsertSketch(True)
    sm.AddToDB = True
    return sm, sm.ActiveSketch


def close_sketch(model, sm, name):
    sm.AddToDB = False
    sm.InsertSketch(True)
    f = session.last_feature(model)
    f.Name = name
    return f


def extrude(model, sk_feat, depth_m, flip=False, mid=False):
    model.ClearSelection2(True)
    sk_feat.Select2(False, 0)
    t = C["swEndCondMidPlane"] if mid else C["swEndCondBlind"]
    fm = com.flag(model.FeatureManager, "FeatureExtrusion3")
    return fm.FeatureExtrusion3(True, flip, False, t, 0, depth_m, 0.0, False, False, False, False, 0.0, 0.0,
                                False, False, False, False, True, True, True, C["swStartSketchPlane"], 0.0, False)


def cut(model, sk_feat, end, depth_m=0.0, flip=False):
    model.ClearSelection2(True)
    sk_feat.Select2(False, 0)
    fm = com.flag(model.FeatureManager, "FeatureCut4")
    return fm.FeatureCut4(True, flip, False, end, 0, depth_m, 0.0, False, False, False, False, 0.0, 0.0, False, False,
                          False, False, False, True, True, True, True, False, C["swStartSketchPlane"], 0.0, False, False)


def box(sw, model, w, d, h):
    """w (x) x d (z) rectangle on Top centred on the origin, extruded h up (+Y)."""
    sm, sk = sketch_on(model, session.origin_plane(model, "XZ"))
    sm.CreateCenterRectangle(0, 0, 0, M(w / 2), M(d / 2), 0)
    f = close_sketch(model, sm, "Kutu_Sketch")
    e = extrude(model, f, M(h))
    e = session.feature(e)
    e.Name = "Kutu"
    return e


def top_face(model, y_mm):
    for face in com.flag(measure.bodies(model)[0], "GetFaces").GetFaces():
        f = com.flag(face, "GetSurface", "Select4", "GetArea")
        s = com.flag(f.GetSurface(), "IsPlane")  # PlaneParams, Normal: properties
        if s.IsPlane():
            n = list(f.Normal)
            p = s.PlaneParams
            if abs(n[1] - 1) < 1e-9 and abs(units.m_to_mm(p[4]) - y_mm) < 1e-6:
                return f
    raise RuntimeError(f"y={y_mm} üst yüzü yok")


def hole_cut(sw, model, face, x, z, dia, name):
    sm, sk = sketch_on(model, face)
    c = session.to_sketch(sw, sk, (M(x), 0, M(z)))
    sm.CreateCircleByRadius(c[0], c[1], 0, M(dia / 2))
    f = close_sketch(model, sm, name + "_Sketch")
    h = cut(model, f, C["swEndCondThroughAll"])
    h = session.feature(h)
    h.Name = name
    return h


def ref_axis(model, a, b, name):
    model.ClearSelection2(True)
    session.origin_plane(model, a).Select2(False, 0)
    session.origin_plane(model, b).Select2(True, 0)
    ok = model.InsertAxis2(True)
    f = session.last_feature(model)
    if not ok or f.GetTypeName2() != "RefAxis":
        raise RuntimeError(f"eksen oluşmadı ({ok}, {f.GetTypeName2()})")
    f.Name = name
    return f


def edges_at(model, points_mm, tol_mm=0.01):
    """Edges of the body that pass within tol of each point (IEdge.GetClosestPointOn)."""
    out = []
    for p in points_mm:
        hits = []
        for e in com.flag(measure.bodies(model)[0], "GetEdges").GetEdges():
            e = com.flag(e, "GetClosestPointOn", "Select4", "GetCurve")
            q = e.GetClosestPointOn(*(M(c) for c in p))
            if q and math.dist([units.m_to_mm(c) for c in q[:3]], p) <= tol_mm:
                hits.append(e)
        out.append(hits)
    return out


def dims(f):
    return [(n, round(units.m_to_mm(d.SystemValue), 6), round(d.SystemValue, 9)) for d, n in session.dimensions(f)]


def snap(model):
    s = measure.snapshot(model)
    return {k: s[k] for k in ("bodies", "timeline_healthy", "volume_mm3", "bbox")} | {
        "cylinders": [(c["axis"], c["at"], c["diameter"], c["concave"]) for c in s["cylinders"]],
        "cones": [(c["axis"], c["at"], c["angle_deg"], c["max_diameter"], c["min_diameter"]) for c in s["cones"]]}


# -- experiments ----------------------------------------------------------------------------------------
def cut_direction(sw, model, log, flip):
    box(sw, model, 100, 60, 30)
    model.ClearSelection2(True)
    session.origin_plane(model, "XZ").Select2(False, 0)
    fm = com.flag(model.FeatureManager, "InsertRefPlane")
    pl = log("ref_plane", lambda: fm.InsertRefPlane(C["swRefPlaneReferenceConstraint_Distance"], M(30), 0, 0, 0, 0))
    pl = session.feature(pl)
    pl.Name = "Cep_Duzlem"
    log("ref_plane_dims", lambda: dims(pl))
    sm, sk = sketch_on(model, pl)
    log("plane_sketch_origin", lambda: session.to_sketch(sw, sk, (0, 0, 0)))
    log("plane_sketch_normal", lambda: [a - b for a, b in zip(session.to_sketch(sw, sk, (0, 1, 0)),
                                                              session.to_sketch(sw, sk, (0, 0, 0)))])
    sm.CreateCenterRectangle(0, 0, 0, M(30), M(15), 0)
    f = close_sketch(model, sm, "Cep_Sketch")
    c = log("cut", lambda: cut(model, f, C["swEndCondBlind"], M(10), flip))
    model.ForceRebuild3(False)
    log("whats_wrong", lambda: session.whats_wrong_count(model))
    log("snapshot", lambda: snap(model))
    log("expected_if_into_box", lambda: 100 * 60 * 30 - 60 * 30 * 10)


def symmetric(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    sm.CreateCenterRectangle(0, 0, 0, M(20), M(10), 0)
    f = close_sketch(model, sm, "S_Sketch")
    e = session.feature(log("extrude_mid", lambda: extrude(model, f, M(40), mid=True)))
    log("dims", lambda: dims(e))
    log("snapshot", lambda: snap(model))
    log("expected", lambda: {"volume": 40 * 20 * 40, "z": [-20, 20]})


def revolve(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    pts = [(0, 0), (40, 0), (40, 15), (0, 15)]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        sm.CreateLine(M(a[0]), M(a[1]), 0, M(b[0]), M(b[1]), 0)
    f = close_sketch(model, sm, "Mil_Sketch")
    ax = log("axis_x", lambda: ref_axis(model, "XY", "XZ", "Eksen_X"))
    fm = com.flag(model.FeatureManager, "FeatureRevolve2")
    rev = None
    for mark in (16, 4):
        model.ClearSelection2(True)
        f.Select2(False, 0)
        ax.Select2(True, mark)
        rev = log(f"revolve_mark_{mark}", lambda: fm.FeatureRevolve2(
            True, True, False, False, False, False, C["swEndCondBlind"], 0, 2 * math.pi, 0.0, False, False, 0.0, 0.0,
            0, 0.0, 0.0, True, True, True))
        if rev is not None:
            break
    if rev is None:
        return
    rev = session.feature(rev)
    rev.Name = "Mil"
    log("revolve_dims", lambda: dims(rev))
    log("snapshot_revolve", lambda: snap(model))
    log("expected_revolve", lambda: math.pi * 15 ** 2 * 40)
    hits = edges_at(model, [(0, 15, 0)])
    log("chamfer_edges_found", lambda: [len(h) for h in hits])
    model.ClearSelection2(True)
    for h in hits:
        for e in h:
            session.select(e)
    fm = com.flag(model.FeatureManager, "InsertFeatureChamfer")
    ch = log("chamfer", lambda: fm.InsertFeatureChamfer(C["swFeatureChamferTangentPropagation"],
                                                        C["swChamferEqualDistance"], M(1), 0.0, 0.0, 0.0, 0.0, 0.0))
    if ch is not None:
        ch = session.feature(ch)
        ch.Name = "Pah"
        log("chamfer_dims", lambda: dims(ch))
    log("snapshot_chamfer", lambda: snap(model))
    log("expected_chamfer_cone", lambda: {"angle": 90, "max_d": 30, "min_d": 28, "range_x": [0, 1]})


def fillet(sw, model, log):
    box(sw, model, 100, 60, 30)
    pts = [(sx * 50, 15, sz * 30) for sx in (1, -1) for sz in (1, -1)]
    hits = edges_at(model, pts)
    log("edges_found", lambda: [len(h) for h in hits])
    fm = com.flag(model.FeatureManager, "FeatureFillet3")
    opts = C["swFeatureFilletPropagate"] | C["swFeatureFilletUniformRadius"]
    for label, empty in (("variant_empty", EMPTY_R8), ("nothing", com.NOTHING)):
        model.ClearSelection2(True)
        for h in hits:
            for e in h:
                session.select(e)
        fi = log(f"fillet_{label}", lambda: fm.FeatureFillet3(
            opts, M(5), 0.0, 0.0, C["swConstRadiusFillet"], C["swFilletOverFlowType_Default"],
            C["swFeatureFilletCircular"], empty, empty, empty, empty, empty, empty, empty))
        if fi is not None:
            fi = session.feature(fi)
            fi.Name = "Yuvarlatma"
            log("fillet_dims", lambda: dims(fi))
            break
    log("snapshot", lambda: snap(model))
    log("expected", lambda: 100 * 60 * 30 - 4 * (25 - 25 * math.pi / 4) * 30)


def lpattern(sw, model, log):
    box(sw, model, 100, 60, 10)
    h = hole_cut(sw, model, top_face(model, 10), -30, 15, 6, "Delik")
    ax_x = ref_axis(model, "XY", "XZ", "Eksen_X")
    ax_z = ref_axis(model, "XZ", "YZ", "Eksen_Z")
    fm = com.flag(model.FeatureManager, "FeatureLinearPattern5")
    for flip2 in (False, True):
        model.ClearSelection2(True)
        ax_x.Select2(False, 1)
        ax_z.Select2(True, 2)
        h.Select2(True, 4)
        lp = log(f"lpattern_flip2_{flip2}", lambda: fm.FeatureLinearPattern5(
            3, M(30), 2, M(30), False, flip2, "", "", False, False, False, False, False, False, False, False,
            False, False, 0.0, 0.0, False, False))
        if lp is None:
            continue
        lp = session.feature(lp)
        log(f"lpattern_flip2_{flip2}_dims", lambda: dims(lp))
        log(f"snapshot_flip2_{flip2}", lambda: snap(model))
        model.ClearSelection2(True)
        lp.Select2(False, 0)
        com.flag(model.Extension, "DeleteSelection2").DeleteSelection2(0)
    log("expected", lambda: "holes x in {-30, 0, 30}; z in {15, -15} (dir2 toward -Z) or {15, 45}")


def cpattern(sw, model, log):
    sm, sk = sketch_on(model, session.origin_plane(model, "XZ"))
    sm.CreateCircleByRadius(0, 0, 0, M(60))
    f = close_sketch(model, sm, "Disk_Sketch")
    session.feature(extrude(model, f, M(15))).Name = "Disk"
    h = hole_cut(sw, model, top_face(model, 15), 45, 0, 11, "Delik")
    ax = ref_axis(model, "XY", "YZ", "Eksen_Y")
    fm = com.flag(model.FeatureManager, "FeatureCircularPattern5")
    model.ClearSelection2(True)
    ax.Select2(False, 1)
    h.Select2(True, 4)
    cp = log("cpattern", lambda: fm.FeatureCircularPattern5(6, 2 * math.pi, False, "", False, True, False, False,
                                                             False, False, 1, 0.0, "", False))
    if cp is not None:
        cp = session.feature(cp)
        log("cpattern_dims", lambda: dims(cp))
    log("snapshot", lambda: snap(model))
    log("expected", lambda: "6 holes d11 on r45")


def mirror(sw, model, log):
    box(sw, model, 100, 60, 10)
    h = hole_cut(sw, model, top_face(model, 10), 20, 10, 6, "Delik")
    fm = com.flag(model.FeatureManager, "InsertMirrorFeature2")
    model.ClearSelection2(True)
    session.origin_plane(model, "XY").Select2(False, 2)
    h.Select2(True, 1)
    mf = log("mirror", lambda: fm.InsertMirrorFeature2(False, False, False, False, 0))
    if mf is not None:
        mf = session.feature(mf)
        log("mirror_type", lambda: mf.GetTypeName2())
        log("mirror_dims", lambda: dims(mf))
    log("snapshot", lambda: snap(model))
    log("expected", lambda: "holes at (20, 10) and (20, -10)")


def hole_wizard(sw, model, log):
    box(sw, model, 100, 60, 10)
    model.ClearSelection2(True)
    ext = com.flag(model.Extension, "SelectByID2")
    log("select_face_at_point", lambda: ext.SelectByID2("", "FACE", M(-30), M(10), M(-15), False, 0, com.NOTHING, 0))
    sel = com.flag(model.SelectionManager, "GetSelectedObjectCount2", "GetSelectedObjectType3")
    log("selected", lambda: (sel.GetSelectedObjectCount2(-1), sel.GetSelectedObjectType3(1, -1)))
    fm = com.flag(model.FeatureManager, "HoleWizard5")
    hw = log("hole_wizard5", lambda: fm.HoleWizard5(
        C["swWzdHole"], C["swStandardISO"], C["swStandardISODrillSizes"], "Ø9.0", C["swEndCondThroughAll"],
        M(9), M(10), M(10), 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, "", False, True, True,
        True, True, False))
    if hw is None:
        return
    hw = session.feature(hw)
    log("hw_type", lambda: hw.GetTypeName2())
    log("hw_dims", lambda: dims(hw))
    subs = []
    sub = com.flag(hw, "GetFirstSubFeature").GetFirstSubFeature()
    while sub is not None:
        sub = session.feature(com.flag(sub, "GetNextSubFeature"))
        subs.append((sub.Name, sub.GetTypeName2(), dims(sub)))
        sub = sub.GetNextSubFeature()
    log("hw_sub_features", lambda: subs)
    log("snapshot", lambda: snap(model))
    data = com.flag(hw, "GetDefinition").GetDefinition()
    log("hw_definition_diameter", lambda: units.m_to_mm(data.HoleDiameter))


EXPERIMENTS = {"cut_dir_noflip": lambda sw, m, log: cut_direction(sw, m, log, False),
               "cut_dir_flip": lambda sw, m, log: cut_direction(sw, m, log, True),
               "symmetric": symmetric, "revolve": revolve, "fillet": fillet, "lpattern": lpattern,
               "cpattern": cpattern, "mirror": mirror, "hole_wizard": hole_wizard}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sw = session.connect()
    except Exception as e:  # noqa: BLE001
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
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
                log["closed_own_document"] = {"ok": True, "value": title}
            report[name] = dict(log)
            print(f"== {name}")
            for k, v in log.items():
                print("  ", "OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")),
                                                                     ensure_ascii=False)[:600])
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        print("Modify tercihi geri yüklendi:", sw.GetUserPreferenceToggle(tid) == old)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe07_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
