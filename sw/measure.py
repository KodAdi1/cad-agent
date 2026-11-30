"""Raw measurements of SolidWorks bodies in mm / mm3, the same shape as fusion/measure.py (verify/ judges them).
Grouping of cylinder / cone faces is shared: specs/faces.py. Unit conversion only through sw/units.py.

probe_04 (11-22, STEP files exported by Fusion): GetMassProperties(1.0)[3] = volume (m3) equal to Fusion's to
1e-6 mm3; GetExtremePoint(direction, byref x, y, z) gives the tight extreme along each axis; CylinderParams =
[origin xyz, axis xyz, radius], ConeParams = [origin xyz, axis xyz, radius, half angle rad] (m, rad).
"""
from specs import faces as sf
from sw import com
from sw import units

SOLID_BODY = 0   # swBodyType_e.swSolidBody
ACCURACY_HIGHER = 2   # swMassPropertyAccuracyLevel_Higher (probe_26c)


def mass_property(model):
    """IMassProperty2 of the part at the Higher accuracy, recalculated (SI units), or None (no body).
    probe_26c (11-29): the default (Lower) level put an extruded 40 x 20 ellipse +0.024 % over pi*a*b*L, Higher
    +0.00001 %. The level is stored in the document and takes effect only at the next rebuild (set on an empty
    document it does nothing): the first call sets it and rebuilds once. body.GetMassProperties never uses it."""
    mp = com.flag(model.Extension, "CreateMassProperty2").CreateMassProperty2()
    if mp is None:
        return None
    mp = com.flag(mp, "Recalculate")
    mp.UseSystemUnits = True
    if mp.AccuracyLevel != ACCURACY_HIGHER:   # probe_26c order: set, Recalculate, rebuild, Recalculate
        mp.AccuracyLevel = ACCURACY_HIGHER
        mp.Recalculate()
        com.flag(model, "ForceRebuild3").ForceRebuild3(False)
    mp.Recalculate()
    return mp
_DIRS = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def bodies(model):
    com.flag(model, "GetBodies2")
    return list(model.GetBodies2(SOLID_BODY, True) or [])


def _body(body):
    return com.flag(body, "GetMassProperties", "GetExtremePoint", "GetFaces", "GetBodyBox")


def volume_mm3(body):
    return units.m3_to_mm3(_body(body).GetMassProperties(1.0)[3])


def bbox_mm(body):
    """Tight box from the extreme point along -X/+X, -Y/+Y, -Z/+Z."""
    b = _body(body)
    lo, hi = [], []
    for i, d in enumerate(_DIRS):
        for sign, store in ((-1, lo), (1, hi)):
            x, y, z = com.byref_double(), com.byref_double(), com.byref_double()
            if not b.GetExtremePoint(*(sign * c for c in d), x, y, z):
                raise RuntimeError(f"GetExtremePoint failed along {'-+'[sign > 0]}{'XYZ'[i]}")
            store.append(units.m_to_mm((x.value, y.value, z.value)[i]))
    return {"min": lo, "max": hi}


def _tess(face):
    """Vertices and outward normals of the face tessellation (mm, unit vectors)."""
    f = com.flag(face, "GetTessTriangles", "GetTessNorms")
    pts, nrm = list(f.GetTessTriangles(True) or []), list(f.GetTessNorms() or [])
    verts = [tuple(units.m_to_mm(v) for v in pts[i:i + 3]) for i in range(0, len(pts), 3)]
    norms = [tuple(nrm[i:i + 3]) for i in range(0, len(nrm), 3)]
    return verts, norms


def _record(face, axis, origin_m):
    verts, norms = _tess(face)
    if not verts:
        raise RuntimeError("face without tessellation")
    origin = tuple(units.m_to_mm(c) for c in origin_m)
    return {"axis": tuple(axis), "origin": origin,
            "concave": sf.concave_of(tuple(axis), origin, verts, norms),
            "lo": tuple(min(v[i] for v in verts) for i in range(3)),
            "hi": tuple(max(v[i] for v in verts) for i in range(3))}


def _surface(face):
    f = com.flag(face, "GetSurface", "GetArea", "GetEdges")
    return f, com.flag(f.GetSurface(), "IsCylinder", "IsCone")


def face_records(body):
    """(cylinder records, cone records) in the specs/faces.py format."""
    cyls, cones = [], []
    for face in _body(body).GetFaces() or []:
        f, s = _surface(face)
        if s.IsCylinder():
            p = s.CylinderParams
            cyls.append(dict(_record(f, p[3:6], p[0:3]), radius=units.m_to_mm(p[6]),
                             area=f.GetArea() * 1e6))   # m2 -> mm2
        elif s.IsCone():
            p = s.ConeParams
            radii = []
            for edge in f.GetEdges() or []:
                curve = com.flag(com.flag(edge, "GetCurve").GetCurve(), "IsCircle")
                if curve.IsCircle():
                    radii.append(units.m_to_mm(curve.CircleParams[6]))
            cones.append(dict(_record(f, p[3:6], p[0:3]), half_angle_deg=units.rad_to_deg(p[7]), radii=radii))
    return cyls, cones


def body_measurements(body):
    bb = bbox_mm(body)
    cyls, cones = face_records(body)
    return {"volume_mm3": round(volume_mm3(body), 6),
            "bbox": {"min": [round(c, 6) + 0.0 for c in bb["min"]], "max": [round(c, 6) + 0.0 for c in bb["max"]]},
            "cylinders": sf.group_cylinders(cyls), "cones": sf.group_cones(cones)}


def snapshot(model):
    """Raw state: body count, rebuild health (What's Wrong list empty), first body's measurements."""
    bs = bodies(model)
    ext = com.flag(model.Extension, "GetWhatsWrongCount")
    out = {"bodies": len(bs), "timeline_healthy": ext.GetWhatsWrongCount() == 0}
    if bs:
        out.update(body_measurements(bs[0]))
        if len(bs) == 1:   # 11-29: the part's volume at the Higher accuracy (one body = the part)
            mp = mass_property(model)
            if mp is not None:
                out["volume_mm3"] = round(units.m3_to_mm3(mp.Volume), 6)
        out.update(mass_properties(model))
    return out


def mass_properties(model):
    """1.5 (probe_15): mass g, centre of mass mm, inertia about the centre of mass in g*mm2 (Ixx, Iyy, Izz and the
    products Pxy = sum m x y, Pyz, Pxz) from the part's material or document density; Higher accuracy (11-29)."""
    mp = mass_property(model)
    if mp is None:
        return {}
    t = list(com.flag(mp, "GetMomentOfInertia").GetMomentOfInertia(0))   # 3x3 about the centre of mass, kg*m2
    k = 1e9                                                             # kg*m2 -> g*mm2
    return {"mass_g": round(mp.Mass * 1e3, 6),
            "center_of_mass_mm": [round(units.m_to_mm(c), 6) + 0.0 for c in mp.CenterOfMass],
            "inertia_com_g_mm2": {"Ixx": round(t[0] * k, 3), "Iyy": round(t[4] * k, 3), "Izz": round(t[8] * k, 3),
                                  "Pxy": round(t[1] * k, 3) + 0.0, "Pyz": round(t[5] * k, 3) + 0.0,
                                  "Pxz": round(t[2] * k, 3) + 0.0}}


def _equation_index(eq, variable):
    com.flag(eq, "GetCount")
    for i in range(eq.GetCount()):
        if eq.Equation(i).replace(" ", "").startswith(f'"{variable}"='):
            return i
    raise ValueError(f"global değişken yok: {variable}")


def edit_snapshot(model, variable, value_text):
    """Editability: global variable = value_text (document units: mm, deg), rebuild, measure; then ALWAYS
    restore the old equation, rebuild and measure again (probe_03: Equation property put)."""
    com.flag(model, "GetEquationMgr", "ForceRebuild3")
    eq = com.flag(model.GetEquationMgr(), "EvaluateAll")
    i = _equation_index(eq, variable)
    old = eq.Equation(i)
    try:
        com.set_equation(eq, i, f'"{variable}" = {value_text}')
        eq.EvaluateAll()
        model.ForceRebuild3(False)
        edited = snapshot(model)
    finally:
        com.set_equation(eq, i, old)
        eq.EvaluateAll()
        model.ForceRebuild3(False)
    return {"variable": variable, "expression": str(value_text),
            "restored_expression": eq.Equation(i).split("=", 1)[1].strip(),   # right-hand side, as Fusion records it
            "edited": edited, "restored": snapshot(model)}
