"""Fusion probe 31 (11-28, Faz 10 A.3.2): rigid joints between two sabit_plaka occurrences (60 x 2 x 40, 4x Ø3.2).
Alt grounded at the origin; Ust starts away from its place (identity, +10 mm) and a rigid joint between the centres
of two hole edges is expected to put it where the mate solver does (Y 180°, t = (0, 2, 0)):
  frames   JointGeometry.createByCurve(circle edge, CenterKeyPoint): origin and axes of both geometries
  variants isFlipped x angle 0/90/180/270 on the same joint -> Ust matrix after computeAll (which one is the plan?)
  edit     Plaka_Kalinlik 2 -> 3 mm with the matching variant -> does Ust follow (+1 mm Y)? then back to 2 mm
  offset   joint offset -1 mm -> Ust at y = 1?
  asbuilt  as-built rigid joint with Ust already in place -> Plaka_Kalinlik 3 mm: does Ust follow?
Own new documents only, closed at the end."""
import math
import traceback
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import session
from fusion import units

PLAN_ROT = [[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, -1.0]]
PLAN_T = [0.0, 2.0, 0.0]
UST_HOLE = (-22.0, 0.0, -12.0)    # Ust's bottom edge of its hole (part mm)
ALT_HOLE = (22.0, 2.0, 12.0)      # Alt's top edge of its hole


def _matrix(rot, t_mm):
    m = adsk.core.Matrix3D.create()
    col = [adsk.core.Vector3D.create(rot[0][q], rot[1][q], rot[2][q]) for q in range(3)]
    m.setWithCoordinateSystem(adsk.core.Point3D.create(*(units.mm_to_cm(v) for v in t_mm)), *col)
    return m


def _read(occ):
    a = occ.transform2.asArray()
    return {"rot": [[round(a[4 * r + q], 9) + 0.0 for q in range(3)] for r in range(3)],
            "t_mm": [round(units.cm_to_mm(a[4 * r + 3]), 6) + 0.0 for r in range(3)]}


def _matches(m, rot=PLAN_ROT, t=PLAN_T):
    return all(abs(m["rot"][r][q] - rot[r][q]) < 1e-6 for r in range(3) for q in range(3)) and \
        all(abs(m["t_mm"][r] - t[r]) < 1e-4 for r in range(3))


def _edge(comp, occ, centre_mm, radius_mm=1.6):
    want = [units.mm_to_cm(v) for v in centre_mm]
    for body in comp.bRepBodies:
        for e in body.edges:
            g = e.geometry
            if g.objectType != adsk.core.Circle3D.classType():
                continue
            c = g.center
            if abs(g.radius - units.mm_to_cm(radius_mm)) < 1e-6 and \
                    all(abs(x - y) < 1e-6 for x, y in zip((c.x, c.y, c.z), want)):
                return e.createForAssemblyContext(occ)
    raise RuntimeError(f"daire kenarı yok: {centre_mm}")


def _vec(v):
    return [round(v.x, 6) + 0.0, round(v.y, 6) + 0.0, round(v.z, 6) + 0.0]


def _frame(geo):
    o = geo.origin
    return {"origin_mm": [round(units.cm_to_mm(c), 6) + 0.0 for c in (o.x, o.y, o.z)],
            "primary": _vec(geo.primaryAxisVector), "secondary": _vec(geo.secondaryAxisVector),
            "third": _vec(geo.thirdAxisVector)}


def _setup(ctx, key):
    doc, design = session.new_owned_design(ctx, key)
    root = design.rootComponent
    occs = root.occurrences
    im = ctx.app.importManager
    f3d = Path(ctx.project_root) / "outputs" / "sabit_plaka" / "sabit_plaka.f3d"
    im.importToTarget2(im.createFusionArchiveImportOptions(str(f3d)), root)
    alt = occs.item(occs.count - 1)
    comp = alt.component
    alt.isGrounded = True
    ust = occs.addExistingComponent(comp, _matrix([[1, 0, 0], [0, 1, 0], [0, 0, 1]], [10, 10, 10]))
    ust.transform2 = _matrix([[1, 0, 0], [0, 1, 0], [0, 0, 1]], [10, 10, 10])
    if design.snapshots.hasPendingSnapshot:
        design.snapshots.add()
    return design, root, comp, alt, ust


def _param(design, name):
    p = design.allParameters.itemByName(name)
    if p is None:
        raise RuntimeError(f"parametre yok: {name}; var olanlar: "
                           f"{[design.allParameters.item(i).name for i in range(design.allParameters.count)][:20]}")
    return p


def _health(obj):
    return session.enum_name(adsk.fusion.FeatureHealthStates, obj.healthState)


def _joint(design, root, comp, alt, ust, flip, deg, offset_mm=0.0):
    """A new rigid joint Ust hole edge -> Alt hole edge (the input carries flip / angle / offset: a joint cannot be
    edited without rolling the timeline back)."""
    g_ust = adsk.fusion.JointGeometry.createByCurve(_edge(comp, ust, UST_HOLE), adsk.fusion.JointKeyPointTypes.CenterKeyPoint)
    g_alt = adsk.fusion.JointGeometry.createByCurve(_edge(comp, alt, ALT_HOLE), adsk.fusion.JointKeyPointTypes.CenterKeyPoint)
    ji = root.joints.createInput(g_ust, g_alt)
    ji.setAsRigidJointMotion()
    ji.isFlipped = flip
    ji.angle = adsk.core.ValueInput.createByString(f"{deg} deg")
    ji.offset = adsk.core.ValueInput.createByString(f"{offset_mm} mm")
    joint = root.joints.add(ji)
    design.computeAll()
    return joint


def run_job(ctx):
    out = {}
    try:
        design, root, comp, alt, ust = _setup(ctx, "Probe31")
        variants, match = {}, None
        for flip in (False, True):
            for deg in (0, 90, 180, 270):
                key = f"flip={flip} angle={deg}"
                try:
                    joint = _joint(design, root, comp, alt, ust, flip, deg)
                    m = _read(ust)
                    variants[key] = {"ok": _matches(m), **m, "health": _health(joint)}
                    if variants[key]["ok"] and match is None:
                        match = (flip, deg)
                    joint.deleteMe()
                    design.computeAll()
                except Exception as e:  # noqa: BLE001
                    variants[key] = f"{type(e).__name__}: {str(e)[:200]}"
        out["variants"], out["match"] = variants, match
        # frames with Ust already at the plan (how the builder will start)
        ust.transform2 = _matrix(PLAN_ROT, PLAN_T)
        if design.snapshots.hasPendingSnapshot:
            design.snapshots.add()
        design.computeAll()
        out["frames_at_plan"] = {
            "ust": _frame(adsk.fusion.JointGeometry.createByCurve(_edge(comp, ust, UST_HOLE),
                                                                  adsk.fusion.JointKeyPointTypes.CenterKeyPoint)),
            "alt": _frame(adsk.fusion.JointGeometry.createByCurve(_edge(comp, alt, ALT_HOLE),
                                                                  adsk.fusion.JointKeyPointTypes.CenterKeyPoint))}
        if match:
            joint = _joint(design, root, comp, alt, ust, *match)
            p = _param(design, "Plaka_Kalinlik")
            old = p.expression
            p.expression = "3 mm"
            design.computeAll()
            out["edit"] = {"param": p.name, "old": old, "ust": _read(ust), "health": _health(joint)}
            p.expression = old
            design.computeAll()
            out["edit_back"] = _read(ust)
            joint.deleteMe()
            design.computeAll()
            joint = _joint(design, root, comp, alt, ust, *match, offset_mm=-1.0)
            out["offset_minus_1"] = {**_read(ust), "health": _health(joint)}
        tl = design.timeline
        out["timeline"] = [(tl.item(i).name, session.enum_name(adsk.fusion.FeatureHealthStates, tl.item(i).healthState))
                           for i in range(tl.count)]
    except Exception:  # noqa: BLE001
        out["crash"] = traceback.format_exc()[-1500:]
    finally:
        session.close_owned(ctx, "Probe31")

    try:   # as-built: Ust placed by hand first, the joint only records the relation
        design, root, comp, alt, ust = _setup(ctx, "Probe31b")
        ust.transform2 = _matrix(PLAN_ROT, PLAN_T)
        if design.snapshots.hasPendingSnapshot:
            design.snapshots.add()
        abi = root.asBuiltJoints.createInput(ust, alt, None)
        abi.setAsRigidJointMotion()
        abj = root.asBuiltJoints.add(abi)
        design.computeAll()
        before = _read(ust)
        p = _param(design, "Plaka_Kalinlik")
        p.expression = "3 mm"
        design.computeAll()
        out["asbuilt"] = {"health": _health(abj.timelineObject), "before": before, "after_edit": _read(ust)}
    except Exception:  # noqa: BLE001
        out["asbuilt_crash"] = traceback.format_exc()[-1500:]
    finally:
        session.close_owned(ctx, "Probe31b")
    out["plan"] = {"rot": PLAN_ROT, "t_mm": PLAN_T, "edit_t_mm": [0.0, 3.0, 0.0], "offset_t_mm": [0.0, 1.0, 0.0]}
    _ = math
    return out
