"""SolidWorks probe 25 (11-28, Faz 10 A.3.3): a mate-based assembly of two sabit_plaka parts
(outputs/sabit_plaka/sabit_plaka_v2.SLDPRT, the SolidWorks build; 60 x 2 x 40, 4x Ø3.2).
Plan (specs/mates.py): Alt fixed at the origin, Ust turned 180° about Y at (0, 2, 0).
  doc      new assembly from the user's default assembly template (swDefaultTemplateAssembly 9), MMGS
  open     the part read-only + silent (OpenDoc6); was it already open?
  add      AddComponent5 twice; Transform2 after adding; set through a MathTransform (array layout checked by
           mapping the unit points); Alt fixed (FixComponent); Ust put 10 mm off its plan place
  faces    component bodies (GetBodies2) -> faces: are PlaneParams / CylinderParams in part or assembly coordinates?
  mates    coincident anti-aligned (Ust bottom on Alt top) + 2 concentric; AddMate5 error status -> Ust at the plan?
  status   IComponent2.GetConstrainedStatus before / after the mates
  interf   InterferenceDetectionManager (coincidence is no interference) -> count, volumes
  edit     part equation Plaka_Kalinlik 2 -> 3 in memory -> assembly rebuild -> Ust +1 mm Y? -> back to 2
  close    the assembly and the part, by their own titles (the part is never saved)
Usage: .venv/Scripts/python.exe scripts/sw/probe_25_assembly.py
"""
import json
import sys
import traceback
from pathlib import Path

import pythoncom
from win32com.client import VARIANT

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sw import com, constants, measure, session  # noqa: E402

PART = ROOT / "outputs" / "sabit_plaka" / "sabit_plaka_v2.SLDPRT"
PLAN_ROT = [[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]
PLAN_T = [0.0, 2.0, 0.0]
ASM_METHODS = ("GetTitle", "AddComponent5", "AddMate5", "FixComponent", "ClearSelection2", "EditRebuild3",
               "ForceRebuild3", "GetComponents", "SelectByID2")


def doubles(values):
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(v) for v in values])


def transform(sw, rot, t_mm):
    """Layout A: the images of the local X, Y, Z axes one after the other (R columns), then t (m), scale 1."""
    data = [rot[r][q] for q in range(3) for r in range(3)] + [v / 1000.0 for v in t_mm] + [1.0, 0.0, 0.0, 0.0]
    return com.flag(sw.GetMathUtility(), "CreateTransform").CreateTransform(doubles(data))


def read_transform(sw, comp):
    """(R, t mm) from where Transform2 sends the unit points (independent of the array layout)."""
    xf = comp.Transform2
    pts = []
    for p in ([0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]):
        mp = session.math_point(sw, [c / 1000.0 for c in p]).MultiplyTransform(xf)
        pts.append([c * 1000.0 for c in mp.ArrayData])
    o = pts[0]
    rot = [[round(pts[q + 1][r] - o[r], 9) + 0.0 for q in range(3)] for r in range(3)]   # unit points 1 mm out
    return {"rot": rot, "t_mm": [round(c, 6) + 0.0 for c in o], "array": [round(c, 9) for c in xf.ArrayData]}


def faces_of(comp):
    out = []
    for body in comp.GetBodies2(constants.SW.get("swSolidBody", 0)) or []:
        for f in com.flag(body, "GetFaces").GetFaces() or []:
            f = com.flag(f, "GetSurface", "Select4", "GetBox")
            s = com.flag(f.GetSurface(), "IsPlane", "IsCylinder")
            if s.IsPlane():
                out.append(("plane", f, [round(v, 9) for v in s.PlaneParams]))
            elif s.IsCylinder():
                out.append(("cylinder", f, [round(v, 9) for v in s.CylinderParams]))
    return out


def find_plane(faces, normal, point_m):
    for kind, f, prm in faces:
        if kind != "plane":
            continue
        n, p = prm[:3], prm[3:6]
        if all(abs(a - b) < 1e-6 for a, b in zip(n, normal)) and abs(sum((x - y) * c for x, y, c in zip(point_m, p, n))) < 1e-9:
            return f, prm
    return None, None


def find_cylinder(faces, point_m, radius_m):
    for kind, f, prm in faces:
        if kind != "cylinder" or abs(prm[6] - radius_m) > 1e-9:
            continue
        o, a = prm[:3], prm[3:6]
        w = [x - y for x, y in zip(point_m, o)]
        along = sum(x * y for x, y in zip(w, a))
        off = [w[k] - a[k] * along for k in range(3)]
        if sum(c * c for c in off) ** 0.5 < 1e-8:
            return f, prm
    return None, None


def world(rot, t_mm, p_mm):
    return [(sum(rot[r][q] * p_mm[q] for q in range(3)) + t_mm[r]) / 1000.0 for r in range(3)]


class Log(dict):
    """Every entry is printed at once (flush): if SolidWorks dies, the last line shows how far it got (11-28: the
    first run crashed SolidWorks and the log was lost)."""

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        print(json.dumps({key: value}, ensure_ascii=False, default=str)[:3000], flush=True)


def step(name):
    print(f"-- {name}", flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = com.flag(session.connect(), "OpenDoc6", "GetOpenDocumentByName", "ActivateDoc3", "CloseDoc")
    log = Log()
    asm_title = part_title = None
    part_was_open = sw.GetOpenDocumentByName(str(PART)) is not None
    try:
        template = sw.GetUserPreferenceStringValue(9)
        model = sw.NewDocument(template, 0, 0, 0)
        model = com.flag(model, *ASM_METHODS, *session.MODEL_METHODS)
        asm_title = model.GetTitle()
        ext = com.flag(model.Extension, "SetUserPreferenceInteger", "GetUserPreferenceInteger")
        ext.SetUserPreferenceInteger(constants.SW["swUnitSystem"], 0, constants.SW["swUnitSystem_MMGS"])
        log["doc"] = {"template": template, "title": asm_title, "type": com.flag(model, "GetType").GetType()}

        err, warn = com.byref_int(), com.byref_int()
        part = sw.OpenDoc6(str(PART), 1, 1 | 2, "", err, warn)   # swDocPART, Silent | ReadOnly
        part = com.flag(part, *session.MODEL_METHODS)
        part_title = part.GetTitle()
        log["open"] = {"was_open": part_was_open, "title": part_title, "errors": err.value, "warnings": warn.value,
                       "read_only": com.flag(part, "IsOpenedReadOnly").IsOpenedReadOnly()}
        sw.ActivateDoc3(asm_title, False, 0, com.byref_int())

        alt = com.flag(model.AddComponent5(str(PART), 0, "", False, "", 0.0, 0.0, 0.0),
                       "GetConstrainedStatus", "GetBodies2", "IsFixed", "Select4")
        ust = com.flag(model.AddComponent5(str(PART), 0, "", False, "", 0.05, 0.0, 0.0),
                       "GetConstrainedStatus", "GetBodies2", "IsFixed", "Select4")
        log["add"] = {"alt_after_add": read_transform(sw, alt), "ust_after_add": read_transform(sw, ust),
                      "names": [alt.Name2, ust.Name2]}
        alt.Transform2 = transform(sw, [[1, 0, 0], [0, 1, 0], [0, 0, 1]], [0, 0, 0])
        ust.Transform2 = transform(sw, PLAN_ROT, [PLAN_T[0] + 10, PLAN_T[1] + 10, PLAN_T[2] + 10])
        model.ClearSelection2(True)
        alt.Select4(False, com.NOTHING, False)   # IComponent2.Select4(Append, Data, ShowPopup)
        model.FixComponent()
        model.ClearSelection2(True)
        model.EditRebuild3()
        log["placed"] = {"alt": read_transform(sw, alt), "ust": read_transform(sw, ust), "alt_fixed": alt.IsFixed(),
                         "status": [alt.GetConstrainedStatus(), ust.GetConstrainedStatus()]}

        # array layout with a turn that is not its own transpose (Y 90°: local X -> world -Z)
        step("Transform2 Y 90")
        r90 = [[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]
        ust.Transform2 = transform(sw, r90, [1, 2, 3])
        log["layout_y90"] = {"set": r90, "read": read_transform(sw, ust)["rot"]}
        ust.Transform2 = transform(sw, PLAN_ROT, [PLAN_T[0] + 10, PLAN_T[1] + 10, PLAN_T[2] + 10])
        model.EditRebuild3()

        step("GetBodies2 faces (read only, never selected)")
        fa, fu = faces_of(alt), faces_of(ust)
        # GetBodies2 faces carry PART coordinates; PlaneParams is the surface normal (the bottom face says +Y)
        ust_bottom_planes = [(p, com.flag(f, "FaceInSurfaceSense").FaceInSurfaceSense(), list(f.Normal))
                             for k, f, p in fu if k == "plane" and abs(p[4]) < 1e-9 and abs(abs(p[1]) - 1) < 1e-9]
        log["plane_sense"] = ust_bottom_planes[:2]
        a1, pa1 = find_cylinder(fa, [0.022, 0, 0.012], 0.0016)
        u1, pu1 = find_cylinder(fu, [-0.022, 0, -0.012], 0.0016)
        a2, pa2 = find_cylinder(fa, [-0.022, 0, 0.012], 0.0016)
        u2, pu2 = find_cylinder(fu, [0.022, 0, -0.012], 0.0016)
        boxes = [list(com.flag(f, "GetBox").GetBox()) for f in (a1, u1, a2, u2)]
        log["found_local"] = {"holes": [x is not None for x in (a1, u1, a2, u2)], "axes": [pa1, pu1, pa2, pu2],
                              "boxes": boxes}

        mates = []
        sel = com.flag(model.SelectionManager, "GetSelectedObjectCount2", "GetSelectedObjectsComponent4",
                       "GetSelectedObjectType3", "GetSelectedObject6")
        comps = {"alt": alt, "ust": ust}
        # faces of the PART document (documented input of IComponent2.GetCorrespondingEntity); outward normal from
        # IFace2.Normal (PlaneParams is the surface normal). Never pass None to a COM call (first run's crash).
        step("part document faces")

        def collect():   # fresh every time: faces go stale after any rebuild (lessons 11-22)
            out = []
            for body in part.GetBodies2(0, True) or []:
                for f in com.flag(body, "GetFaces").GetFaces() or []:
                    f = com.flag(f, "GetSurface", "GetBox")
                    s = com.flag(f.GetSurface(), "IsPlane", "IsCylinder")
                    if s.IsPlane():
                        out.append(("plane", f, list(f.Normal), list(s.PlaneParams)[3:6]))
                    elif s.IsCylinder():
                        out.append(("cylinder", f, list(s.CylinderParams), None))
            return out

        part_faces = collect()
        log["part_faces"] = {"planes": sum(1 for x in part_faces if x[0] == "plane"),
                             "cylinders": sum(1 for x in part_faces if x[0] == "cylinder")}

        def part_plane(normal, point_m):
            for kind, f, n, root in collect():
                if kind == "plane" and all(abs(a - b) < 1e-6 for a, b in zip(n, normal)) and \
                        abs(sum((x - y) * c for x, y, c in zip(point_m, root, n))) < 1e-9:
                    return f
            raise RuntimeError(f"parçada yüz yok: n {normal} p {point_m}")

        def part_cylinder(point_m, radius_m):
            for kind, f, prm, _ in collect():
                if kind != "cylinder" or abs(prm[6] - radius_m) > 1e-9:
                    continue
                w = [x - y for x, y in zip(point_m, prm[:3])]
                along = sum(x * y for x, y in zip(w, prm[3:6]))
                if sum((w[k] - prm[3 + k] * along) ** 2 for k in range(3)) ** 0.5 < 1e-8:
                    return f
            raise RuntimeError(f"parçada silindir yok: p {point_m} r {radius_m}")

        def pick(name, face, append):
            step(f"GetCorrespondingEntity {name}")
            ent = com.flag(comps[name], "GetCorrespondingEntity").GetCorrespondingEntity(face)
            if ent is None:
                raise RuntimeError(f"{name}: montajda karşılık yok")
            step(f"Select4 {name}")
            ok = com.flag(ent, "Select4").Select4(append, com.NOTHING)
            n = sel.GetSelectedObjectCount2(-1)
            c = sel.GetSelectedObjectsComponent4(n, -1) if n else None
            return {"ok": ok, "n": n, "component": None if c is None else c.Name2,
                    "type": sel.GetSelectedObjectType3(n, -1) if n else None}

        def mate(kind, align, first, second, dist=0.0, flip=False):
            model.ClearSelection2(True)
            s1, s2 = pick(*first, False), pick(*second, True)
            step(f"AddMate5 type {kind} align {align}")
            es = com.byref_int()
            m = model.AddMate5(kind, align, flip, dist, dist, dist, 0.0, 0.0, 0.0, 0.0, 0.0, False, False, 0, es)
            model.ClearSelection2(True)
            model.EditRebuild3()
            mates.append({"type": kind, "align": align, "selected": [s1, s2], "created": m is not None,
                          "error_status": es.value, "ust_after": read_transform(sw, ust)["t_mm"]})
            log[f"mate_{len(mates)}"] = mates[-1]
            return m

        bottom, top = part_plane([0, -1, 0], [0, 0, 0.012]), part_plane([0, 1, 0], [0, 0.002, 0.012])
        mate(0, 1, ("ust", bottom), ("alt", top))                                     # coincident, anti-aligned
        mate(1, 2, ("ust", part_cylinder([-0.022, 0, -0.012], 0.0016)), ("alt", part_cylinder([0.022, 0, 0.012], 0.0016)))
        mate(1, 2, ("ust", part_cylinder([0.022, 0, -0.012], 0.0016)), ("alt", part_cylinder([-0.022, 0, 0.012], 0.0016)))
        step("EditRebuild3 after mates")
        model.EditRebuild3()
        log["mates"] = mates
        log["solved"] = {"ust": read_transform(sw, ust), "status": [alt.GetConstrainedStatus(), ust.GetConstrainedStatus()],
                         "whats_wrong": session.whats_wrong_count(model)}

        step("interference")
        idm = model.InterferenceDetectionManager
        idm.TreatCoincidenceAsInterference = False
        com.flag(idm, "GetInterferenceCount", "GetInterferences", "Done")
        n = idm.GetInterferenceCount()
        vols = [com.flag(i, "GetComponentCount").Volume * 1e9 for i in (idm.GetInterferences() or [])]
        idm.Done()
        log["interference"] = {"count": n, "volumes_mm3": vols}

        log["part_dirty_before_edit"] = com.flag(part, "GetSaveFlag").GetSaveFlag()
        step("edit (equations change only while the part document is active)")
        eq = com.flag(part.GetEquationMgr(), "EvaluateAll")
        i = measure._equation_index(eq, "Plaka_Kalinlik")
        old = eq.Equation(i)

        def set_part_equation(text):
            sw.ActivateDoc3(part_title, False, 0, com.byref_int())
            com.set_equation(eq, i, text)
            eq.EvaluateAll()
            part.ForceRebuild3(False)
            sw.ActivateDoc3(asm_title, False, 0, com.byref_int())
            model.ForceRebuild3(False)
            return eq.Equation(i)

        try:
            log["edit"] = {"equation": set_part_equation('"Plaka_Kalinlik" = 3'), "ust": read_transform(sw, ust)["t_mm"],
                           "status": [alt.GetConstrainedStatus(), ust.GetConstrainedStatus()],
                           "whats_wrong": session.whats_wrong_count(model)}
        finally:
            restored = set_part_equation(old)
        log["edit_back"] = {"equation": restored, "ust": read_transform(sw, ust)["t_mm"]}
        log["part_dirty_after"] = com.flag(part, "GetSaveFlag").GetSaveFlag()

        step("distance mate -1 mm (third component)")
        ic = com.flag(model.AddComponent5(str(PART), 0, "", False, "", 0.1, 0.0, 0.0),
                      "GetConstrainedStatus", "GetBodies2", "IsFixed", "Select4")
        ic.Transform2 = transform(sw, PLAN_ROT, [10, 11, 10])
        model.EditRebuild3()
        comps["ic"] = ic
        bottom, top = part_plane([0, -1, 0], [0, 0, 0.012]), part_plane([0, 1, 0], [0, 0.002, 0.012])
        dm = mate(5, 1, ("ic", bottom), ("alt", top), dist=0.001, flip=False)       # distance 1 mm, anti-aligned
        mate(1, 2, ("ic", part_cylinder([-0.022, 0, -0.012], 0.0016)), ("alt", part_cylinder([0.022, 0, 0.012], 0.0016)))
        mate(1, 2, ("ic", part_cylinder([0.022, 0, -0.012], 0.0016)), ("alt", part_cylinder([-0.022, 0, 0.012], 0.0016)))
        model.EditRebuild3()
        dist = {"flip_false": read_transform(sw, ic)["t_mm"], "status": ic.GetConstrainedStatus()}
        m2 = com.flag(session.feature(dm).GetSpecificFeature2(), "GetMateEntityCount")
        dist["can_flip"] = m2.CanBeFlipped
        m2.Flipped = not m2.Flipped
        model.EditRebuild3()
        dist["flip_toggled"] = read_transform(sw, ic)["t_mm"]
        dist["flipped_now"] = m2.Flipped
        log["distance"] = dist
    except Exception:  # noqa: BLE001
        log["crash"] = traceback.format_exc()[-1800:]
    finally:
        try:
            if asm_title:
                sw.CloseDoc(asm_title)
            if part_title and not part_was_open:
                sw.CloseDoc(part_title)
            log["closed"] = {"asm": asm_title, "part": part_title if not part_was_open else "(kullanıcınındı, açık kaldı)",
                             "part_still_open": sw.GetOpenDocumentByName(str(PART)) is not None}
        except Exception as e:  # noqa: BLE001  (SolidWorks gone: nothing left to close)
            log["closed"] = f"kapatılamadı: {type(e).__name__}: {e}"
    return 0


if __name__ == "__main__":
    sys.exit(main())
