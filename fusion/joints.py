"""Rigid joints for assembly_spec 1.1 (probe_31, 11-28). Fusion Python: stdlib + adsk only.

- JointGeometry.createByCurve(circle edge proxy, CenterKeyPoint): the joint origin is the edge centre; the frame
  axes are NOT fixed to the body (they come out the same whatever the occurrence's rotation), so the flip and angle
  that give the planned placement cannot be read from them.
- A joint cannot be edited after it is added ("Cannot be edited before rolling back"): flip, angle and offset go on
  the input; a wrong try is deleted and made again.
- The offset moves geometry one's origin along geometry two's primary axis: origin_1 = origin_2 + offset * primary_2.
- With the occurrences placed by the mate solver first, the joint is tried with flip False / angle 0; the turn
  still missing D = R_plan . R_got^T is either a rotation about the hole axis (-> angle) or one more flip.
- A rigid joint follows edits of the parts (Plaka_Kalinlik 2 -> 3: the upper plate moved +1 mm); an as-built joint
  does not.
"""
import math

import adsk.core
import adsk.fusion

from fusion import units

ROT_TOL = 1e-6
POS_TOL_MM = 1e-4


class JointError(Exception):
    """No joint try gives the planned placement (E_ASM_JOINT)."""


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _matvec(m, v):
    return [_dot(row, v) for row in m]


def _unit(v):
    n = math.sqrt(_dot(v, v))
    return [x / n for x in v]


def read_matrix(occ):
    """(rotation 3x3, translation mm) of an occurrence (Matrix3D.asArray is row-major, translation in cm last)."""
    a = occ.transform2.asArray()
    return ([[a[4 * r + q] for q in range(3)] for r in range(3)], [units.cm_to_mm(a[4 * r + 3]) for r in range(3)])


def mismatch(occ, rotation, translation_mm):
    """(rotation error, translation error mm) against a plan."""
    rot, t = read_matrix(occ)
    return (max(abs(rot[r][q] - rotation[r][q]) for r in range(3) for q in range(3)),
            max(abs(t[r] - translation_mm[r]) for r in range(3)))


def circle_edges(comp, ref):
    """Circle edges of a cylinder reference {point, dir, diameter} (part mm): [(edge, centre mm)]."""
    p, d = ref["point"], _unit(ref["dir"])
    r_cm = units.mm_to_cm(ref["diameter"] / 2.0)
    out = []
    for body in comp.bRepBodies:
        for e in body.edges:
            g = e.geometry
            if g.objectType != adsk.core.Circle3D.classType() or abs(g.radius - r_cm) > 1e-6:
                continue
            c = [units.cm_to_mm(v) for v in (g.center.x, g.center.y, g.center.z)]
            n = [g.normal.x, g.normal.y, g.normal.z]
            w = [c[k] - p[k] for k in range(3)]
            off_axis = [w[k] - d[k] * _dot(w, d) for k in range(3)]
            if abs(abs(_dot(_unit(n), d)) - 1.0) < 1e-6 and math.sqrt(_dot(off_axis, off_axis)) < 1e-3:
                out.append((e, c))
    return out


def _world(rotation, translation_mm, p):
    return [_dot(rotation[r], p) + translation_mm[r] for r in range(3)]


def nearest_edges(comp_a, ref_a, plan_a, comp_b, ref_b, plan_b):
    """The pair of circle edges (one per side) whose centres are closest in the planned placement:
    (edge_a, edge_b, centre_a world mm, centre_b world mm). Raises JointError if a side has none."""
    ea, eb = circle_edges(comp_a, ref_a), circle_edges(comp_b, ref_b)
    if not ea or not eb:
        raise JointError(f"delik kenarı bulunamadı ({len(ea)} / {len(eb)}): Ø{ref_a['diameter']:g} / Ø{ref_b['diameter']:g}")
    best = None
    for e1, c1 in ea:
        w1 = _world(*plan_a, c1)
        for e2, c2 in eb:
            w2 = _world(*plan_b, c2)
            dist = math.sqrt(sum((x - y) ** 2 for x, y in zip(w1, w2)))
            if best is None or dist < best[0]:
                best = (dist, e1, e2, w1, w2)
    return best[1:]


def _angle_about(axis, d):
    """Angle (deg) of the rotation d about the unit axis (d maps axis to itself)."""
    e = [1.0, 0.0, 0.0] if abs(axis[0]) < 0.9 else [0.0, 1.0, 0.0]
    u = _unit([e[k] - axis[k] * _dot(e, axis) for k in range(3)])
    v = _matvec(d, u)
    return math.degrees(math.atan2(_dot(axis, _cross(u, v)), _dot(u, v)))


def rigid_joint(design, root, moving, partner, find_edges, centre_moving, plan_moving, axis_world):
    """A rigid joint that keeps `moving` (an occurrence already at plan_moving) where the plan puts it. find_edges()
    returns fresh (edge of moving, edge of partner): BRep objects go invalid after a recompute. Returns
    (joint, {flip, angle_deg, offset_mm, tries}). Raises JointError."""
    rot_plan, t_plan = plan_moving
    tries = []

    def make(flip, angle, offset):
        edge_moving, edge_partner = find_edges()
        g1 = adsk.fusion.JointGeometry.createByCurve(edge_moving.createForAssemblyContext(moving),
                                                     adsk.fusion.JointKeyPointTypes.CenterKeyPoint)
        g2 = adsk.fusion.JointGeometry.createByCurve(edge_partner.createForAssemblyContext(partner),
                                                     adsk.fusion.JointKeyPointTypes.CenterKeyPoint)
        ji = root.joints.createInput(g1, g2)
        ji.setAsRigidJointMotion()
        ji.isFlipped = flip
        ji.angle = adsk.core.ValueInput.createByString(f"{angle:.9f} deg")
        ji.offset = adsk.core.ValueInput.createByString(f"{offset:.9f} mm")
        j = root.joints.add(ji)
        design.computeAll()
        rot_err, pos_err = mismatch(moving, rot_plan, t_plan)
        tries.append({"flip": flip, "angle_deg": round(angle, 6), "offset_mm": round(offset, 6),
                      "rot_err": rot_err, "pos_err_mm": pos_err})
        return j, rot_err, pos_err

    g2 = adsk.fusion.JointGeometry.createByCurve(find_edges()[1].createForAssemblyContext(partner),
                                                 adsk.fusion.JointKeyPointTypes.CenterKeyPoint)
    o, p2 = g2.origin, g2.primaryAxisVector
    origin2 = [units.cm_to_mm(v) for v in (o.x, o.y, o.z)]
    offset = _dot([centre_moving[k] - origin2[k] for k in range(3)], [p2.x, p2.y, p2.z])
    flip, angle, sign, last_step = False, 0.0, 1.0, None
    for _ in range(6):
        j, rot_err, pos_err = make(flip, angle, offset)
        if rot_err <= ROT_TOL and pos_err <= POS_TOL_MM:
            return j, {"flip": flip, "angle_deg": round(angle, 6), "offset_mm": round(offset, 6), "tries": tries}
        rot_got, _ = read_matrix(moving)
        j.deleteMe()
        design.computeAll()
        if rot_err <= ROT_TOL:          # turned right, sitting on the wrong side of the edge
            offset = -offset
            continue
        d = [[sum(rot_plan[r][k] * rot_got[q][k] for k in range(3)) for q in range(3)] for r in range(3)]   # R_plan R^T
        da = _matvec(d, axis_world)
        if all(abs(da[k] + axis_world[k]) < ROT_TOL for k in range(3)):
            flip, last_step = not flip, None     # the axis points the other way: one more flip, then the angle
            continue
        if not all(abs(da[k] - axis_world[k]) < ROT_TOL for k in range(3)):
            break                                # not a turn about the hole axis: the joint cannot fix it
        if last_step is not None:                # the previous angle step went the wrong way round
            sign = -sign
            angle = last_step[0] + sign * last_step[1]
            last_step = None
            continue
        step = _angle_about(axis_world, d)
        last_step = (angle, step)
        angle += sign * step
    raise JointError(f"rigid joint planlanan konumu vermedi: {tries}")
