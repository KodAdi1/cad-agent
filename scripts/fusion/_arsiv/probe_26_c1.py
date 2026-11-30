"""Faz 10 C.1.1 probe (Fusion): sketch arcs, open shell, angled plane, extrude to face. Independent experiments,
each in its own owned document (closed unsaved at the end). Read-only on everything else.

E1 rounded rectangle by sketch fillet: dimensioned rectangle, then addFillet at the 4 corners -> are the width /
   height / placement dimensions kept? equal + 1 radius dimension -> fully constrained? edit width -> area?
E2 profile: placed vertices, 3-point arc with a radius dimension, tangent arc (tangent constraint) -> fully
   constrained? area against the analytic value?
E3 open shell: box, shell 2 mm inside with the top face in the collection -> volume?
E4 angled plane: setByAngle(X axis, 30 deg, XY) -> sketch x/y directions in model space; edit to 45 deg.
E5 extrude to face: cylinder, arm sketch on an offset YZ plane, ToEntityExtentDefinition(cylinder face).
"""
import math
import traceback

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import session
from fusion import units

VI = adsk.core.ValueInput
P = adsk.core.Point3D.create
H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation


def cm(mm):
    return units.mm_to_cm(mm)


def vec(v):
    return [round(v.x, 6), round(v.y, 6), round(v.z, 6)]


def new(ctx, key):
    doc, design = session.new_owned_design(ctx, key)
    return doc, design, design.rootComponent


def origin_point(sk, root):
    return sk.project(root.originConstructionPoint).item(0)


def profile_area_mm2(sk):
    return [round(units.cm2_to_mm2(sk.profiles.item(i).areaProperties().area), 4) for i in range(sk.profiles.count)]


def e1_rounded_rect(ctx):
    doc, design, root = new(ctx, "Probe26_E1")
    out = {}
    sk = root.sketches.add(root.xYConstructionPlane)
    o = origin_point(sk, root)
    lines = sk.sketchCurves.sketchLines
    pts = [P(cm(10), cm(10), 0), P(cm(70), cm(10), 0), P(cm(70), cm(50), 0), P(cm(10), cm(50), 0)]
    ls = []
    for i in range(4):
        a = ls[-1].endSketchPoint if ls else pts[0]
        b = ls[0].startSketchPoint if i == 3 else pts[i + 1]
        ls.append(lines.addByTwoPoints(a, b))
    gc, dims = sk.geometricConstraints, sk.sketchDimensions
    gc.addHorizontal(ls[0]); gc.addVertical(ls[1]); gc.addHorizontal(ls[2]); gc.addVertical(ls[3])
    w = dims.addDistanceDimension(ls[0].startSketchPoint, ls[0].endSketchPoint, H, P(cm(40), cm(0), 0))
    h = dims.addDistanceDimension(ls[1].startSketchPoint, ls[1].endSketchPoint, V, P(cm(80), cm(30), 0))
    px = dims.addDistanceDimension(o, ls[0].startSketchPoint, H, P(cm(5), cm(-5), 0))
    py = dims.addDistanceDimension(o, ls[0].startSketchPoint, V, P(cm(-5), cm(5), 0))
    out["before"] = {"full": sk.isFullyConstrained, "dims": dims.count}
    arcs = []
    corners = [(ls[3], ls[0], 10, 10), (ls[0], ls[1], 70, 10), (ls[1], ls[2], 70, 50), (ls[2], ls[3], 10, 50)]
    for a, b, x, y in corners:
        pa = P(cm(x + (0 if a in (ls[1], ls[3]) else (5 if x == 10 else -5))), cm(y + (0 if a in (ls[0], ls[2]) else (5 if y == 10 else -5))), 0)
        pb = P(cm(x + (0 if b in (ls[1], ls[3]) else (5 if x == 10 else -5))), cm(y + (0 if b in (ls[0], ls[2]) else (5 if y == 10 else -5))), 0)
        try:
            arcs.append(sk.sketchCurves.sketchArcs.addFillet(a, pa, b, pb, cm(4)))
        except Exception as e:
            out.setdefault("fillet_errors", []).append(f"{type(e).__name__}: {e}")
    out["after_fillet"] = {"arcs": len(arcs), "full": sk.isFullyConstrained, "dims": dims.count,
                           "dims_valid": [d.isValid for d in (w, h, px, py)],
                           "constraints": sk.geometricConstraints.count}
    if len(arcs) == 4:
        for a in arcs[1:]:
            gc.addEqual(arcs[0], a)
        r = dims.addRadialDimension(arcs[0], P(cm(5), cm(5), 0))
        r.parameter.expression = "4 mm"
        out["after_radius"] = {"full": sk.isFullyConstrained, "dims": dims.count, "areas": profile_area_mm2(sk),
                               "expected": round(60 * 40 - (4 - math.pi) * 16, 4)}
        if w.isValid:
            w.parameter.expression = "80 mm"
            out["after_width_80"] = {"full": sk.isFullyConstrained, "areas": profile_area_mm2(sk),
                                     "expected": round(80 * 40 - (4 - math.pi) * 16, 4)}
    return out


def arc_mid(a, b, r, ccw):
    """Midpoint of the minor arc from a to b with radius r (ccw = counter-clockwise from a)."""
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    dx, dy = b[0] - a[0], b[1] - a[1]
    c = math.hypot(dx, dy)
    hgt = math.sqrt(r * r - (c / 2) ** 2)
    nx, ny = -dy / c, dx / c                      # left normal of a->b
    sign = 1 if ccw else -1                        # centre on the left for ccw minor arc
    cx, cy = mx + sign * nx * hgt, my + sign * ny * hgt
    sag = r - hgt
    return (mx - sign * nx * sag, my - sign * ny * sag), (cx, cy)


def e2_profile(ctx):
    doc, design, root = new(ctx, "Probe26_E2")
    out = {}
    sk = root.sketches.add(root.xYConstructionPlane)
    o = origin_point(sk, root)
    L, A = sk.sketchCurves.sketchLines, sk.sketchCurves.sketchArcs
    gc, dims = sk.geometricConstraints, sk.sketchDimensions
    # P0(0,0) -line-> P1(60,0) -arc r20 ccw-> P2(60,30) -line-> P3(0,30) -tangent arc-> P0
    l1 = L.addByTwoPoints(o, P(cm(60), 0, 0))
    mid, _ = arc_mid((60, 0), (60, 30), 20, True)
    a1 = A.addByThreePoints(l1.endSketchPoint, P(cm(mid[0]), cm(mid[1]), 0), P(cm(60), cm(30), 0))
    out["a1_start_end"] = [vec(a1.startSketchPoint.geometry), vec(a1.endSketchPoint.geometry)]
    a1_end = a1.endSketchPoint if abs(a1.endSketchPoint.geometry.y - cm(30)) < 1e-6 else a1.startSketchPoint
    l2 = L.addByTwoPoints(a1_end, P(0, cm(30), 0))
    a2 = A.addByThreePoints(l2.endSketchPoint, P(cm(-15), cm(15), 0), o)
    gc.addTangent(l2, a2)
    out["after_curves"] = {"full": sk.isFullyConstrained, "profiles": sk.profiles.count,
                           "constraints": [c.objectType.split("::")[-1] for c in sk.geometricConstraints],
                           "a1_pts": [vec(a1.startSketchPoint.geometry), vec(a1.endSketchPoint.geometry)],
                           "a2_pts": [vec(a2.startSketchPoint.geometry), vec(a2.endSketchPoint.geometry)],
                           "a2_center": vec(a2.centerSketchPoint.geometry),
                           "a1_end_is_l1_end": a1_end == l1.endSketchPoint}
    steps = []

    def attempt(label, fn):
        try:
            r = fn()
            if r is not None and hasattr(r, "parameter"):
                pass
            steps.append([label, "ok", sk.isFullyConstrained])
        except Exception as e:
            steps.append([label, str(e)[:80]])
    out["steps"] = steps
    # placement: P1 (u=60 dim, v aligned with origin), P2 (60, 30) dims, P3 (u aligned, v=30)
    attempt("P1u", lambda: dims.addDistanceDimension(o, l1.endSketchPoint, H, P(cm(30), cm(-5), 0)))
    attempt("P1v=0", lambda: gc.addHorizontalPoints(o, l1.endSketchPoint))
    attempt("P2u", lambda: dims.addDistanceDimension(o, a1_end, H, P(cm(30), cm(40), 0)))
    attempt("P2v", lambda: dims.addDistanceDimension(o, a1_end, V, P(cm(90), cm(15), 0)))
    attempt("P3u=0", lambda: gc.addVerticalPoints(o, l2.endSketchPoint))
    attempt("P3v", lambda: dims.addDistanceDimension(o, l2.endSketchPoint, V, P(cm(-30), cm(15), 0)))
    attempt("R1", lambda: dims.addRadialDimension(a1, P(cm(85), cm(15), 0)))
    seg = 20 * 20 * math.asin(15 / 20) - 15 * math.sqrt(400 - 225)   # circular segment of chord 30, r 20
    out["after_radius"] = {"full": sk.isFullyConstrained, "profiles": sk.profiles.count, "areas": profile_area_mm2(sk),
                           "expected": round(60 * 30 + seg + math.pi * 15 * 15 / 2, 4),
                           "a1_center": vec(a1.centerSketchPoint.geometry)}
    return out


def e2_variant(ctx, key, p2=(60, 30), close="tangent_arc", order=("P1u", "P1v", "P2u", "P2v", "P3u", "P3v", "R1")):
    """Same profile, one change at a time: P2 position, closing segment, placement order."""
    doc, design, root = new(ctx, key)
    sk = root.sketches.add(root.xYConstructionPlane)
    o = origin_point(sk, root)
    L, A = sk.sketchCurves.sketchLines, sk.sketchCurves.sketchArcs
    gc, dims = sk.geometricConstraints, sk.sketchDimensions
    l1 = L.addByTwoPoints(o, P(cm(60), 0, 0))
    mid, _ = arc_mid((60, 0), p2, 20, True)
    a1 = A.addByThreePoints(l1.endSketchPoint, P(cm(mid[0]), cm(mid[1]), 0), P(cm(p2[0]), cm(p2[1]), 0))
    a1_end = a1.endSketchPoint if a1.startSketchPoint == l1.endSketchPoint else a1.startSketchPoint
    l2 = L.addByTwoPoints(a1_end, P(0, cm(30), 0))
    if close == "tangent_arc":
        a2 = A.addByThreePoints(l2.endSketchPoint, P(cm(-15), cm(15), 0), o)
        gc.addTangent(l2, a2)
    else:
        L.addByTwoPoints(l2.endSketchPoint, o)
    acts = {"P1u": lambda: dims.addDistanceDimension(o, l1.endSketchPoint, H, P(cm(30), cm(-5), 0)),
            "P1v": lambda: gc.addHorizontalPoints(o, l1.endSketchPoint),
            "P2u": lambda: dims.addDistanceDimension(o, a1_end, H, P(cm(30), cm(40), 0)),
            "P2v": lambda: dims.addDistanceDimension(o, a1_end, V, P(cm(90), cm(15), 0)),
            "P3u": lambda: gc.addVerticalPoints(o, l2.endSketchPoint),
            "P3v": lambda: dims.addDistanceDimension(o, l2.endSketchPoint, V, P(cm(-30), cm(15), 0)),
            "R1": lambda: dims.addRadialDimension(a1, P(cm(85), cm(15), 0))}
    steps = []
    for k in order:
        try:
            acts[k]()
            steps.append(k)
        except Exception as e:
            steps.append(f"{k}: {str(e)[:40]}")
    return {"steps": steps, "full": sk.isFullyConstrained}


def e2_variants(ctx):
    return {"base": e2_variant(ctx, "Probe26_V1"),
            "p2_61": e2_variant(ctx, "Probe26_V2", p2=(61, 30)),
            "line_close": e2_variant(ctx, "Probe26_V3", close="line"),
            "p2v_first": e2_variant(ctx, "Probe26_V4", order=("P1u", "P1v", "P2v", "P2u", "P3u", "P3v", "R1")),
            "radius_first": e2_variant(ctx, "Probe26_V5", order=("R1", "P1u", "P1v", "P2u", "P2v", "P3u", "P3v")),
            "p3_first": e2_variant(ctx, "Probe26_V6", order=("P3u", "P3v", "P1u", "P1v", "P2u", "P2v", "R1"))}


def e2_perturbed(ctx):
    """Curves drawn slightly off the target (P2 at 61.3/30.7, P3 at 0/31.1), dimensions added on that geometry,
    then the expressions are set to the target (60, 30, 30, 20): fully constrained? target area?"""
    doc, design, root = new(ctx, "Probe26_V7")
    sk = root.sketches.add(root.xYConstructionPlane)
    o = origin_point(sk, root)
    L, A = sk.sketchCurves.sketchLines, sk.sketchCurves.sketchArcs
    gc, dims = sk.geometricConstraints, sk.sketchDimensions
    l1 = L.addByTwoPoints(o, P(cm(59.4), 0, 0))
    mid, _ = arc_mid((59.4, 0), (61.3, 30.7), 20.6, True)
    a1 = A.addByThreePoints(l1.endSketchPoint, P(cm(mid[0]), cm(mid[1]), 0), P(cm(61.3), cm(30.7), 0))
    a1_end = a1.endSketchPoint if a1.startSketchPoint == l1.endSketchPoint else a1.startSketchPoint
    l2 = L.addByTwoPoints(a1_end, P(0, cm(31.1), 0))
    a2 = A.addByThreePoints(l2.endSketchPoint, P(cm(-15.55), cm(15.55), 0), o)
    gc.addTangent(l2, a2)
    d = [dims.addDistanceDimension(o, l1.endSketchPoint, H, P(cm(30), cm(-5), 0))]
    gc.addHorizontalPoints(o, l1.endSketchPoint)
    d.append(dims.addDistanceDimension(o, a1_end, H, P(cm(30), cm(40), 0)))
    d.append(dims.addDistanceDimension(o, a1_end, V, P(cm(90), cm(15), 0)))
    gc.addVerticalPoints(o, l2.endSketchPoint)
    d.append(dims.addDistanceDimension(o, l2.endSketchPoint, V, P(cm(-30), cm(15), 0)))
    d.append(dims.addRadialDimension(a1, P(cm(85), cm(15), 0)))
    full_before = sk.isFullyConstrained
    errors = []
    for dim, expr in zip(d, ("60 mm", "60 mm", "30 mm", "30 mm", "20 mm")):
        try:
            dim.parameter.expression = expr
        except Exception as e:
            errors.append(f"{expr}: {str(e)[:60]}")
    seg = 20 * 20 * math.asin(15 / 20) - 15 * math.sqrt(400 - 225)
    return {"full_before_values": full_before, "full": sk.isFullyConstrained, "errors": errors,
            "areas": profile_area_mm2(sk), "expected": round(60 * 30 + seg + math.pi * 15 * 15 / 2, 4),
            "p2": vec(a1_end.geometry), "a1_center": vec(a1.centerSketchPoint.geometry),
            "values": [round(x.parameter.value * 10, 6) for x in d]}


def box(root, w, d, h):
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(0, 0, 0), P(cm(w), cm(d), 0))
    ext = root.features.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString(f"{h} mm"),
                                                  adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    return ext.bodies.item(0)


def e3_open_shell(ctx):
    doc, design, root = new(ctx, "Probe26_E3")
    body = box(root, 60, 40, 30)
    found = root.findBRepUsingPoint(P(cm(30), cm(20), cm(30)), adsk.fusion.BRepEntityTypes.BRepFaceEntityType,
                                    units.mm_to_cm(0.01), True)
    out = {"faces_at_point": found.count}
    coll = adsk.core.ObjectCollection.create()
    coll.add(found.item(0))
    si = root.features.shellFeatures.createInput(coll, False)
    si.insideThickness = VI.createByString("2 mm")
    sh = root.features.shellFeatures.add(si)
    b = root.bRepBodies.item(0)
    out.update({"health": session.enum_name(adsk.fusion.FeatureHealthStates, sh.healthState),
                "volume": round(measure.volume_mm3(b), 4), "expected": 60 * 40 * 30 - 56 * 36 * 28,
                "faces": b.faces.count, "bodies": root.bRepBodies.count,
                "thickness_param": sh.insideThickness.expression if sh.insideThickness else None})
    return out


def e4_angled_plane(ctx):
    doc, design, root = new(ctx, "Probe26_E4")
    out = {}
    pi = root.constructionPlanes.createInput()
    pi.setByAngle(root.xConstructionAxis, VI.createByString("30 deg"), root.xYConstructionPlane)
    plane = root.constructionPlanes.add(pi)
    g = plane.geometry
    out["plane_normal"] = vec(g.normal)
    out["plane_u_v"] = [vec(g.uDirection), vec(g.vDirection)]
    sk = root.sketches.add(plane)
    out["sketch_x_y"] = [vec(sk.xDirection), vec(sk.yDirection)]
    out["sketch_origin"] = vec(sk.origin)
    c = sk.sketchCurves.sketchCircles.addByCenterRadius(P(cm(10), cm(20), 0), cm(5))
    out["circle_center_model"] = vec(sk.sketchToModelSpace(c.centerSketchPoint.geometry))
    angle_param = plane.definition.angle
    out["angle_expr"] = angle_param.expression
    angle_param.expression = "45 deg"
    design.computeAll()
    out["after_45"] = {"normal": vec(plane.geometry.normal), "sketch_x_y": [vec(sk.xDirection), vec(sk.yDirection)],
                       "circle_center_model": vec(sk.sketchToModelSpace(c.centerSketchPoint.geometry))}
    # same with the Y axis and the YZ / XZ planes (frame of the rotated sketch)
    for axis_name, axis, base_name, base in (("Y", root.yConstructionAxis, "XY", root.xYConstructionPlane),
                                             ("Z", root.zConstructionAxis, "XZ", root.xZConstructionPlane),
                                             ("X", root.xConstructionAxis, "XZ", root.xZConstructionPlane),
                                             ("Y", root.yConstructionAxis, "YZ", root.yZConstructionPlane)):
        try:
            q = root.constructionPlanes.createInput()
            q.setByAngle(axis, VI.createByString("30 deg"), base)
            pl = root.constructionPlanes.add(q)
            s2 = root.sketches.add(pl)
            out[f"{base_name}_about_{axis_name}"] = {"normal": vec(pl.geometry.normal),
                                                     "sketch_x_y": [vec(s2.xDirection), vec(s2.yDirection)]}
        except Exception as e:
            out[f"{base_name}_about_{axis_name}"] = f"{type(e).__name__}: {e}"
    return out


def e5_to_face(ctx):
    doc, design, root = new(ctx, "Probe26_E5")
    out = {}
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(20))
    cyl = root.features.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString("100 mm"),
                                                  adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    pi = root.constructionPlanes.createInput()
    pi.setByOffset(root.yZConstructionPlane, VI.createByString("100 mm"))
    plane = root.constructionPlanes.add(pi)
    s2 = root.sketches.add(plane)
    centre = s2.modelToSketchSpace(P(cm(100), 0, cm(50)))
    s2.sketchCurves.sketchCircles.addByCenterRadius(centre, cm(5))
    face = root.findBRepUsingPoint(P(cm(20), 0, cm(50)), adsk.fusion.BRepEntityTypes.BRepFaceEntityType,
                                   units.mm_to_cm(0.01), True)
    out["faces_at_point"] = face.count
    out["face_type"] = session.enum_name(adsk.core.SurfaceTypes, face.item(0).geometry.surfaceType)
    ei = root.features.extrudeFeatures.createInput(s2.profiles.item(0), adsk.fusion.FeatureOperations.JoinFeatureOperation)
    for direction in (adsk.fusion.ExtentDirections.NegativeExtentDirection,
                      adsk.fusion.ExtentDirections.PositiveExtentDirection):
        try:
            ei.setOneSideExtent(adsk.fusion.ToEntityExtentDefinition.create(face.item(0), False), direction)
            ext = root.features.extrudeFeatures.add(ei)
            b = root.bRepBodies.item(0)
            out["direction"] = session.enum_name(adsk.fusion.ExtentDirections, direction)
            out.update({"health": session.enum_name(adsk.fusion.FeatureHealthStates, ext.healthState),
                        "bodies": root.bRepBodies.count, "volume": round(measure.volume_mm3(b), 3),
                        "bbox": measure.bbox_mm(b)["span"],
                        "cyl_only": round(math.pi * 400 * 100, 3)})
            break
        except Exception as e:
            out.setdefault("errors", []).append(f"{session.enum_name(adsk.fusion.ExtentDirections, direction)}: "
                                                f"{type(e).__name__}: {str(e)[:150]}")
    return out


def run_job(ctx):
    docs_before = ctx.app.documents.count
    res = {}
    only = ctx.args.get("only")
    for name, fn in (("E1", e1_rounded_rect), ("E2", e2_profile), ("E3", e3_open_shell),
                     ("E4", e4_angled_plane), ("E5", e5_to_face), ("E2V", e2_variants), ("E2P", e2_perturbed)):
        if only and name not in only.split(","):
            continue
        try:
            res[name] = fn(ctx)
        except Exception:
            res[name] = {"error": traceback.format_exc()[-800:]}
    for key in [k for k in ctx.state["owned_docs"] if k.startswith("Probe26_")]:
        session.close_owned(ctx, key)
    res["docs_before_after"] = [docs_before, ctx.app.documents.count]
    return res
