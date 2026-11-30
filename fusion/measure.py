"""Raw measurements in mm / mm³. Runs inside Fusion. Unit conversion only through fusion.units.

Spec builds return RAW data (snapshot, edit_snapshot); judging it is the CAD-independent verifier's job
(verify/). The box helpers below serve the Faz 0 smoke tests.
"""

import adsk.core
import adsk.fusion

from fusion import session
from fusion import units
from specs import faces as sf

LENGTH_TOL_MM = 0.01
VOLUME_REL_TOL = 1e-4  # 0.01 %
AXES = "XYZ"


def find_body(root, name):
    for i in range(root.bRepBodies.count):
        body = root.bRepBodies.item(i)
        if body.name == name:
            return body
    raise RuntimeError(f"body {name!r} not found")


def volume_mm3(body):
    # Default accuracy is Low (±1 %); VeryHigh is needed for a 0.01 % tolerance.
    props = body.getPhysicalProperties(adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy)
    return units.cm3_to_mm3(props.volume)


def bbox_mm(body):
    bb = body.boundingBox
    mn = [units.cm_to_mm(v) for v in (bb.minPoint.x, bb.minPoint.y, bb.minPoint.z)]
    mx = [units.cm_to_mm(v) for v in (bb.maxPoint.x, bb.maxPoint.y, bb.maxPoint.z)]
    return {"min": mn, "max": mx, "span": [b - a for a, b in zip(mn, mx)],
            "center": [(a + b) / 2 for a, b in zip(mn, mx)]}


def _row(quantity, measured, expected, tol):
    return {"quantity": quantity, "measured": round(measured, 6), "expected": expected,
            "tol": tol, "ok": abs(measured - expected) <= tol}


def box_rows(body, axes, en, boy, yukseklik):
    """Measured vs expected for a box: En along sketch X, Boy along sketch Y, Yukseklik along up,
    centred on the origin in the ground plane, bottom face on the ground plane."""
    vol = volume_mm3(body)
    bb = bbox_mm(body)
    expected_span = [0.0, 0.0, 0.0]
    expected_span[axes["sketch_x"]] = en
    expected_span[axes["sketch_y"]] = boy
    expected_span[axes["up"]] = yukseklik
    expected_vol = en * boy * yukseklik
    rows = [_row("volume_mm3", vol, expected_vol, VOLUME_REL_TOL * expected_vol)]
    for i in range(3):
        rows.append(_row(f"span_{AXES[i]}_mm", bb["span"][i], expected_span[i], LENGTH_TOL_MM))
    for i in (axes["sketch_x"], axes["sketch_y"]):
        rows.append(_row(f"center_{AXES[i]}_mm", bb["center"][i], 0.0, LENGTH_TOL_MM))
    rows.append(_row(f"min_{AXES[axes['up']]}_mm", bb["min"][axes["up"]], 0.0, LENGTH_TOL_MM))
    return rows


def all_ok(rows):
    return all(r["ok"] for r in rows)


# -- raw data for spec builds -------------------------------------------------------------------------------
# Grouping is CAD-independent (specs/faces.py); here only one record per face is extracted, in mm.
def _xyz(p):
    return (p.x, p.y, p.z)


def _face_common(face, axis, origin_cm):
    ok, n = face.evaluator.getNormalAtPoint(face.pointOnFace)
    bb = face.boundingBox
    return {"axis": _xyz(axis), "origin": tuple(units.cm_to_mm(c) for c in _xyz(origin_cm)),
            "concave": sf.concave_at(_xyz(axis), _xyz(origin_cm), _xyz(face.pointOnFace), _xyz(n)),
            "lo": tuple(units.cm_to_mm(c) for c in _xyz(bb.minPoint)),
            "hi": tuple(units.cm_to_mm(c) for c in _xyz(bb.maxPoint))}


def cylinder_faces(body):
    out = []
    for i in range(body.faces.count):
        face = body.faces.item(i)
        if face.geometry.objectType != adsk.core.Cylinder.classType():
            continue
        cyl = adsk.core.Cylinder.cast(face.geometry)
        out.append(dict(_face_common(face, cyl.axis, cyl.origin), radius=units.cm_to_mm(cyl.radius),
                        area=units.cm2_to_mm2(face.area)))
    return out


def cone_faces(body):
    out = []
    for i in range(body.faces.count):
        face = body.faces.item(i)
        if face.geometry.objectType != adsk.core.Cone.classType():
            continue
        cone = adsk.core.Cone.cast(face.geometry)
        # a drill tip cone ends in an apex: its degenerate edge has no geometry = radius 0 (probe_27 E4)
        edges = [face.edges.item(j).geometry for j in range(face.edges.count)]
        radii = [0.0 if g is None else units.cm_to_mm(g.radius) for g in edges
                 if g is None or g.objectType in (adsk.core.Circle3D.classType(), adsk.core.Arc3D.classType())]
        out.append(dict(_face_common(face, cone.axis, cone.origin), half_angle_deg=units.rad_to_deg(cone.halfAngle),
                        radii=radii))
    return out


def cylinder_groups(body):
    """Cylindrical faces grouped by axis line + diameter (specs/faces.group_cylinders)."""
    return sf.group_cylinders(cylinder_faces(body))


def cone_groups(body):
    """Conical faces grouped by axis line + angle (specs/faces.group_cones)."""
    return sf.group_cones(cone_faces(body))


def body_measurements(body):
    """Raw measurements of one body (also a body of an imported STEP): volume, bbox, cylinder and cone groups."""
    bb = bbox_mm(body)
    return {"volume_mm3": round(volume_mm3(body), 6),
            "bbox": {"min": [round(c, 6) + 0.0 for c in bb["min"]], "max": [round(c, 6) + 0.0 for c in bb["max"]]},
            "cylinders": cylinder_groups(body), "cones": cone_groups(body)}


def _ordered_outline(wire, count):
    """Points along the closed outline(s) of a planar wire body, IN ORDER: edges are chained by their end points
    (wire.edges are not ordered) and each edge is sampled with points in proportion to its length.
    Returns [loop, ...], each loop a list of model points (cm)."""
    edges = []
    for i in range(wire.edges.count):
        ev = wire.edges.item(i).evaluator
        ok, p0, p1 = ev.getParameterExtents()
        ok, length = ev.getLengthAtParameter(p0, p1)
        ok, a = ev.getPointAtParameter(p0)
        ok, b = ev.getPointAtParameter(p1)
        edges.append({"ev": ev, "p0": p0, "p1": p1, "len": length, "a": a, "b": b})
    total = sum(e["len"] for e in edges) or 1.0
    loops, left = [], list(range(len(edges)))
    tol = 1e-5   # cm
    while left:
        chain = [(left.pop(0), False)]
        while True:
            last, rev = chain[-1]
            end = edges[last]["a"] if rev else edges[last]["b"]
            nxt = next(((k, False) for k in left if edges[k]["a"].distanceTo(end) <= tol), None) or \
                next(((k, True) for k in left if edges[k]["b"].distanceTo(end) <= tol), None)
            if nxt is None:
                break
            left.remove(nxt[0])
            chain.append(nxt)
        pts = []
        for k, rev in chain:
            e = edges[k]
            n = max(4, int(round(count * e["len"] / total)))
            for j in range(n):
                t = j / n
                par = e["p1"] - (e["p1"] - e["p0"]) * t if rev else e["p0"] + (e["p1"] - e["p0"]) * t
                ok, p = e["ev"].getPointAtParameter(par)
                pts.append(p)
        loops.append(pts)
    return loops


def plane_sections(body, axis_index, positions_mm, points=240):
    """Sections of a solid body by planes perpendicular to model axis axis_index at positions (mm).
    planeIntersection of a solid returns a WIRE body; the area comes from createFaceFromPlanarWires (probe_20/21).
    Each row: position, area (mm²), bbox of the section, ordered outline loops (mm, the two other coordinates)."""
    tbm = adsk.fusion.TemporaryBRepManager.get()
    normal = adsk.core.Vector3D.create(*(1.0 if q == axis_index else 0.0 for q in range(3)))
    others = [q for q in range(3) if q != axis_index]
    rows = []
    for at in positions_mm:
        origin = adsk.core.Point3D.create(*(units.mm_to_cm(at) if q == axis_index else 0.0 for q in range(3)))
        row = {"at_mm": round(at, 6)}
        try:
            wire = tbm.planeIntersection(body, adsk.core.Plane.create(origin, normal))
            if wire is None or wire.edges.count == 0:
                row["area_mm2"] = 0.0
                row["outline"] = []
                rows.append(row)
                continue
            face = tbm.createFaceFromPlanarWires([wire])
            row["area_mm2"] = round(units.cm2_to_mm2(sum(face.faces.item(i).area for i in range(face.faces.count))), 4)
            bb = bbox_mm(wire)
            row["min"] = [round(bb["min"][q], 4) for q in others]
            row["max"] = [round(bb["max"][q], 4) for q in others]
            row["outline"] = [[[round(units.cm_to_mm((p.x, p.y, p.z)[q]), 4) for q in others] for p in loop]
                              for loop in _ordered_outline(wire, points)]
        except Exception as e:   # report the station, do not stop the whole measurement
            row["error"] = f"{type(e).__name__}: {e}"
        rows.append(row)
    return rows


def snapshot(design):
    """Raw state of the built part: body count, volume, bbox, cylinder and cone groups, timeline health."""
    root = design.rootComponent
    out = {"bodies": root.bRepBodies.count,
           "timeline_healthy": session.all_healthy(session.timeline_health(design))}
    if root.bRepBodies.count:
        out.update(body_measurements(root.bRepBodies.item(0)))
        out.update(mass_properties(root.bRepBodies.item(0)))
    return out


def mass_properties(body):
    """1.5 (probe_28): mass g, centre of mass mm, inertia about the centre of mass in g*mm2 (Ixx, Iyy, Izz and the
    products Pxy = sum m x y, Pyz, Pxz; SolidWorks' convention). Fusion gives the moments about the world origin with
    tensor products (-sum m x y), in kg*cm2: moved to the centre of mass by the parallel axis theorem."""
    pp = body.getPhysicalProperties(adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy)
    m = pp.mass                                         # kg
    c = pp.centerOfMass                                 # cm
    _, xx, yy, zz, xy, yz, xz = pp.getXYZMomentsOfInertia()
    dx, dy, dz = c.x, c.y, c.z
    k = 1e5                                             # kg*cm2 -> g*mm2
    return {"mass_g": round(m * 1e3, 6),
            "center_of_mass_mm": [round(units.cm_to_mm(v), 6) + 0.0 for v in (dx, dy, dz)],
            "inertia_com_g_mm2": {"Ixx": round((xx - m * (dy * dy + dz * dz)) * k, 3),
                                  "Iyy": round((yy - m * (dx * dx + dz * dz)) * k, 3),
                                  "Izz": round((zz - m * (dx * dx + dy * dy)) * k, 3),
                                  "Pxy": round((-xy - m * dx * dy) * k, 3) + 0.0,
                                  "Pyz": round((-yz - m * dy * dz) * k, 3) + 0.0,
                                  "Pxz": round((-xz - m * dx * dz) * k, 3) + 0.0}}


def edit_snapshot(design, variable, expression):
    """Editability: set user parameter `variable` to `expression`, recompute, measure; then ALWAYS restore
    the old expression, recompute and measure again."""
    param = design.userParameters.itemByName(variable)
    if param is None:
        raise ValueError(f"kullanıcı parametresi yok: {variable}")
    old = param.expression
    try:
        param.expression = expression
        design.computeAll()
        edited = snapshot(design)
    finally:
        param.expression = old
        design.computeAll()
    return {"variable": variable, "expression": expression, "restored_expression": param.expression,
            "edited": edited, "restored": snapshot(design)}
