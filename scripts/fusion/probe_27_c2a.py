"""Faz 10 C.2a.1 probe (Fusion): thin features, blind / counterbore holes, angled revolve and circular pattern sense.
Independent experiments, each in its own owned document (closed unsaved at the end). Read-only on everything else.

E1 thin extrude of a closed 60x40 rectangle (corner at the origin), 2 mm, each ThinExtrudeWallLocation ->
   volume / bbox -> which location is inside / outside / centre; same for a right triangle (corner joins: does
   the outside bbox show a mitred or a rounded corner?) and a circle.
E2 thin extrude of an open L chain (0,0)->(40,0)->(40,30) (createOpenProfile) with each location -> which side is
   left / right of the drawing direction; the same chain drawn in the reverse order.
E3 thin revolve: which thin members does RevolveFeatureInput have? If any: open L chain revolved about Y.
E4 blind holes on the top face of a 60x40x30 box: simple Ø10 depth 20 with tipAngle 118 / 180, counterbore Ø18 x 5;
   direction (bbox of the removed volume via volume) and the hole input members about direction.
E5 angled revolve: 10x10 square at x 10..20 in the XZ plane, about Z, +90 deg and -90 deg -> centre of mass sign.
E6 angled circular pattern: box seed at x 30..40, about Z, 3 copies over 90 deg -> where the copies are.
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
OP = adsk.fusion.FeatureOperations
LOC = adsk.fusion.ThinExtrudeWallLocation


def cm(mm):
    return units.mm_to_cm(mm)


def new(ctx, key):
    doc, design = session.new_owned_design(ctx, key)
    return doc, design, design.rootComponent


def members(obj, word):
    return sorted(n for n in dir(obj) if word.lower() in n.lower() and not n.startswith("_"))


def body_info(root):
    out = {"bodies": root.bRepBodies.count}
    if root.bRepBodies.count:
        b = root.bRepBodies.item(0)
        bb = measure.bbox_mm(b)
        cog = b.physicalProperties.centerOfMass
        out.update({"volume": round(measure.volume_mm3(b), 4), "min": [round(c, 4) for c in bb["min"]],
                    "max": [round(c, 4) for c in bb["max"]],
                    "cog": [round(units.cm_to_mm(c), 4) for c in (cog.x, cog.y, cog.z)],
                    "faces": [session.enum_name(adsk.core.SurfaceTypes, b.faces.item(i).geometry.surfaceType)
                              for i in range(b.faces.count)]})
    return out


def polyline(sk, pts, close):
    L = sk.sketchCurves.sketchLines
    out = []
    for i in range(len(pts) - (0 if close else 1)):
        a = out[-1].endSketchPoint if out else P(cm(pts[0][0]), cm(pts[0][1]), 0)
        j = (i + 1) % len(pts)
        b = out[0].startSketchPoint if close and j == 0 else P(cm(pts[j][0]), cm(pts[j][1]), 0)
        out.append(L.addByTwoPoints(a, b))
    return out


def thin_extrude(ctx, key, draw, loc, open_chain=False):
    doc, design, root = new(ctx, key)
    sk = root.sketches.add(root.xYConstructionPlane)
    curves = draw(sk)
    try:
        prof = root.createOpenProfile(curves[0], True) if open_chain else sk.profiles.item(0)
        ei = root.features.extrudeFeatures.createInput(prof, OP.NewBodyFeatureOperation)
        ei.setDistanceExtent(False, VI.createByString("30 mm"))
        ei.setThinExtrude(loc, VI.createByString("2 mm"))
        ext = root.features.extrudeFeatures.add(ei)
        out = body_info(root)
        out["health"] = session.enum_name(adsk.fusion.FeatureHealthStates, ext.healthState)
        try:
            out["thickness_expr"] = ext.thinExtrudeWallThicknessOne.expression
        except Exception as e:  # noqa: BLE001
            out["thickness_expr"] = f"{type(e).__name__}: {str(e)[:80]}"
        return out
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {str(e)[:200]}"}


LOCS = (("Side1", LOC.Side1), ("Side2", LOC.Side2), ("Center", LOC.Center))


def e1_thin_closed(ctx):
    out = {"members_extrude_input": None}
    shapes = {"rect": lambda sk: polyline(sk, [(0, 0), (60, 0), (60, 40), (0, 40)], True),
              "triangle": lambda sk: polyline(sk, [(0, 0), (60, 0), (0, 40)], True),
              "circle": lambda sk: [sk.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(20))]}
    for name, draw in shapes.items():
        for lname, loc in LOCS:
            out[f"{name}_{lname}"] = thin_extrude(ctx, f"Probe27_E1_{name}_{lname}", draw, loc)
    doc, design, root = new(ctx, "Probe27_E1_members")
    sk = root.sketches.add(root.xYConstructionPlane)
    polyline(sk, [(0, 0), (60, 0), (60, 40), (0, 40)], True)
    ei = root.features.extrudeFeatures.createInput(sk.profiles.item(0), OP.NewBodyFeatureOperation)
    out["members_extrude_input"] = members(ei, "thin")
    out["expected"] = {"rect_inside": 2 * (60 + 40 - 4) * 2 * 30 + 0.0, "rect_outside_mitred": (64 * 44 - 60 * 40) * 30,
                       "rect_outside_round": (60 * 40 + 2 * 2 * (60 + 40) + math.pi * 4 - 60 * 40) * 30,
                       "rect_center": ((62 * 42) - (58 * 38)) * 30}
    return out


def e2_thin_open(ctx):
    out = {}
    fwd = [(0, 0), (40, 0), (40, 30)]
    for order, pts in (("forward", fwd), ("reverse", fwd[::-1])):
        for lname, loc in LOCS:
            out[f"{order}_{lname}"] = thin_extrude(ctx, f"Probe27_E2_{order}_{lname}",
                                                   lambda sk, p=pts: polyline(sk, p, False), loc, open_chain=True)
    out["note"] = "forward: (0,0)->(40,0)->(40,30); left of travel = +y side of the first segment (inside the L)"
    return out


def e3_thin_revolve(ctx):
    doc, design, root = new(ctx, "Probe27_E3")
    sk = root.sketches.add(root.xYConstructionPlane)
    curves = polyline(sk, [(10, 0), (40, 0), (40, 30)], False)
    out = {}
    prof = root.createOpenProfile(curves[0], True)
    ri = root.features.revolveFeatures.createInput(prof, root.yConstructionAxis, OP.NewBodyFeatureOperation)
    out["members_revolve_input"] = members(ri, "thin")
    out["members_revolve_features"] = members(root.features.revolveFeatures, "thin")
    for name in out["members_revolve_input"]:
        out.setdefault("doc", {})[name] = (getattr(type(ri), name).__doc__ or "")[:300]
    return out


def e3b_thin_revolve_try(ctx):
    """Tries the thin revolve members found in E3 (names from the API; only set ones that exist)."""
    out = {}
    for lname, loc in LOCS:
        doc, design, root = new(ctx, f"Probe27_E3B_{lname}")
        sk = root.sketches.add(root.xYConstructionPlane)
        curves = polyline(sk, [(10, 0), (40, 0), (40, 30)], False)
        try:
            prof = root.createOpenProfile(curves[0], True)
            ri = root.features.revolveFeatures.createInput(prof, root.yConstructionAxis, OP.NewBodyFeatureOperation)
            ri.setAngleExtent(False, VI.createByString("360 deg"))
            if hasattr(ri, "setThinRevolve"):
                ri.setThinRevolve(loc, VI.createByString("2 mm"))
            elif hasattr(ri, "isThinRevolve"):
                ri.isThinRevolve = True
                ri.thinRevolveWallLocationOne = loc
                ri.thinRevolveWallThicknessOne = VI.createByString("2 mm")
            else:
                out[lname] = "no thin revolve member"
                continue
            rev = root.features.revolveFeatures.add(ri)
            out[lname] = dict(body_info(root), health=session.enum_name(adsk.fusion.FeatureHealthStates, rev.healthState))
        except Exception as e:  # noqa: BLE001
            out[lname] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
    # analytic: L = disc ring r 10..40 at y 0 + cylinder r 40 height 30; 2 mm thick, which side?
    return out


def box(root, w, d, h):
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(0, 0, 0), P(cm(w), cm(d), 0))
    return root.features.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString(f"{h} mm"),
                                                   OP.NewBodyFeatureOperation)


def blind_hole(ctx, key, kind, tip, plane_at_top=True):
    doc, design, root = new(ctx, key)
    box(root, 60, 40, 30)
    pi = root.constructionPlanes.createInput()
    pi.setByOffset(root.xYConstructionPlane, VI.createByString("30 mm" if plane_at_top else "0 mm"))
    plane = root.constructionPlanes.add(pi)
    sk = root.sketches.add(plane)
    pt = sk.sketchPoints.add(sk.modelToSketchSpace(P(cm(30), cm(20), cm(30 if plane_at_top else 0))))
    hf = root.features.holeFeatures
    hi = hf.createCounterboreInput(VI.createByString("10 mm"), VI.createByString("18 mm"), VI.createByString("5 mm")) \
        if kind == "counterbore" else hf.createSimpleInput(VI.createByString("10 mm"))
    coll = adsk.core.ObjectCollection.create()
    coll.add(pt)
    hi.setPositionBySketchPoints(coll)
    out = {"members_hole_input": members(hi, "direction") + members(hi, "tip") + members(hi, "extent")}
    try:
        hi.setDistanceExtent(VI.createByString("20 mm"))
        if tip is not None:
            hi.tipAngle = VI.createByString(f"{tip} deg")
        h = hf.add(hi)
        out.update(body_info(root))
        out["health"] = session.enum_name(adsk.fusion.FeatureHealthStates, h.healthState)
        out["tip_expr"] = h.tipAngle.expression if h.tipAngle else None
        out["depth_expr"] = h.extentDefinition.distance.expression if hasattr(h.extentDefinition, "distance") else None
        out["cones"] = measure.cone_groups(root.bRepBodies.item(0))
        out["cylinders"] = measure.cylinder_groups(root.bRepBodies.item(0))
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    return out


def e4_holes(ctx):
    r = 5.0
    cone = lambda a: math.pi * r * r * (r / math.tan(math.radians(a / 2))) / 3  # noqa: E731
    return {"simple_118": blind_hole(ctx, "Probe27_E4_s118", "simple", 118),
            "simple_180": blind_hole(ctx, "Probe27_E4_s180", "simple", 180),
            "simple_default": blind_hole(ctx, "Probe27_E4_sdef", "simple", None),
            "counterbore_118": blind_hole(ctx, "Probe27_E4_cb", "counterbore", 118),
            "plane_at_bottom": blind_hole(ctx, "Probe27_E4_bottom", "simple", 180, plane_at_top=False),
            "expected": {"box": 72000.0, "simple_flat": 72000 - math.pi * 25 * 20,
                         "simple_118": 72000 - math.pi * 25 * 20 - cone(118),
                         "cb_118": 72000 - math.pi * 25 * 15 - math.pi * 81 * 5 - cone(118),
                         "cb_118_depth_to_shoulder": 72000 - math.pi * 25 * 20 - math.pi * (81 - 25) * 5 - cone(118)}}


def e5_angled_revolve(ctx):
    out = {}
    for name, ang in (("plus90", "90 deg"), ("minus90", "-90 deg")):
        doc, design, root = new(ctx, f"Probe27_E5_{name}")
        sk = root.sketches.add(root.xZConstructionPlane)
        a, b = sk.modelToSketchSpace(P(cm(10), 0, 0)), sk.modelToSketchSpace(P(cm(20), 0, cm(10)))
        sk.sketchCurves.sketchLines.addTwoPointRectangle(a, b)
        try:
            ri = root.features.revolveFeatures.createInput(sk.profiles.item(0), root.zConstructionAxis,
                                                           OP.NewBodyFeatureOperation)
            ri.setAngleExtent(False, VI.createByString(ang))
            rev = root.features.revolveFeatures.add(ri)
            out[name] = dict(body_info(root), health=session.enum_name(adsk.fusion.FeatureHealthStates, rev.healthState),
                             sketch_x_y=[[round(v.x, 4), round(v.y, 4), round(v.z, 4)] for v in (sk.xDirection, sk.yDirection)])
        except Exception as e:  # noqa: BLE001
            out[name] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
    out["note"] = "right-hand about +Z from +X: positive angle -> centre of mass at y > 0"
    return out


def e6_angled_pattern(ctx):
    doc, design, root = new(ctx, "Probe27_E6")
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(cm(30), cm(-5), 0), P(cm(40), cm(5), 0))
    seed = root.features.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString("10 mm"),
                                                   OP.NewBodyFeatureOperation)
    coll = adsk.core.ObjectCollection.create()
    coll.add(seed)
    ci = root.features.circularPatternFeatures.createInput(coll, root.zConstructionAxis)
    ci.quantity = VI.createByString("3")
    ci.totalAngle = VI.createByString("90 deg")
    ci.isSymmetric = False
    pat = root.features.circularPatternFeatures.add(ci)
    out = {"health": session.enum_name(adsk.fusion.FeatureHealthStates, pat.healthState), "bodies": []}
    for i in range(root.bRepBodies.count):
        b = root.bRepBodies.item(i)
        cog = b.physicalProperties.centerOfMass
        out["bodies"].append([round(units.cm_to_mm(c), 3) for c in (cog.x, cog.y, cog.z)])
    out["note"] = "right-hand about +Z: copies at 45 and 90 deg -> y > 0"
    return out


def e4b_reverse_hole(ctx):
    """Hole sketched on the bottom plane (z = 0) going up into the body: isDefaultDirection = False."""
    doc, design, root = new(ctx, "Probe27_E4B")
    box(root, 60, 40, 30)
    sk = root.sketches.add(root.xYConstructionPlane)
    pt = sk.sketchPoints.add(sk.modelToSketchSpace(P(cm(30), cm(20), 0)))
    hi = root.features.holeFeatures.createSimpleInput(VI.createByString("10 mm"))
    coll = adsk.core.ObjectCollection.create()
    coll.add(pt)
    hi.setPositionBySketchPoints(coll)
    hi.setDistanceExtent(VI.createByString("20 mm"))
    hi.tipAngle = VI.createByString("180 deg")
    hi.isDefaultDirection = False
    try:
        h = root.features.holeFeatures.add(hi)
        b = root.bRepBodies.item(0)
        return dict(body_info(root), cylinders=measure.cylinder_groups(b), health=session.enum_name(
            adsk.fusion.FeatureHealthStates, h.healthState))
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {str(e)[:200]}"}


def e7_offset_constraint(ctx):
    """Thin revolve without a thin option: offset the open chain in the sketch (parametric offset), close the ends,
    revolve the closed profile. Which offset API exists, is the distance a parameter, is the sketch fully defined?"""
    doc, design, root = new(ctx, "Probe27_E7")
    sk = root.sketches.add(root.xYConstructionPlane)
    curves = polyline(sk, [(10, 0), (40, 0), (40, 30)], False)
    gc = sk.geometricConstraints
    out = {"members_gc": members(gc, "offset"), "members_sketch": members(sk, "offset")}
    coll = adsk.core.ObjectCollection.create()
    for c in curves:
        coll.add(c)
    dims_before = sk.sketchDimensions.count
    try:
        if hasattr(gc, "createOffsetInput"):
            oi = gc.createOffsetInput(list(curves), VI.createByString("2 mm"))   # a list, not an ObjectCollection
            out["members_offset_input"] = members(oi, "")
            con = gc.addOffset2(oi)
            out["offset_curves"] = len(list(con.childCurves))
            out["constraint_members"] = members(con, "")
            dist = con.dimension.parameter if con.dimension else None   # con.distance is a float (cm)
            out["distance_expr"] = dist.expression if dist else None
            kids = list(con.childCurves)
            out["child_points"] = [[[round(units.cm_to_mm(c), 4) for c in (q.geometry.x, q.geometry.y)]
                                    for q in (k.startSketchPoint, k.endSketchPoint)] for k in kids]
            # close the ends: original start <-> nearest child end, original end <-> nearest child end
            L = sk.sketchCurves.sketchLines
            ends = [q for k in kids for q in (k.startSketchPoint, k.endSketchPoint)]
            for orig in (curves[0].startSketchPoint, curves[-1].endSketchPoint):
                near = min(ends, key=lambda q: q.geometry.distanceTo(orig.geometry))
                L.addByTwoPoints(orig, near)
            out["profiles_closed"] = sk.profiles.count
            out["fully_closed"] = sk.isFullyConstrained
            ri = root.features.revolveFeatures.createInput(sk.profiles.item(0), root.yConstructionAxis,
                                                           OP.NewBodyFeatureOperation)
            ri.setAngleExtent(False, VI.createByString("360 deg"))
            root.features.revolveFeatures.add(ri)
            out["revolve"] = body_info(root)
            if dist:
                dist.expression = "3 mm"
                design.computeAll()
                out["after_3mm"] = body_info(root)
        else:
            new_curves = sk.offset(coll, P(cm(20), cm(10), 0), cm(2))
            out["offset_curves"] = new_curves.count
        out["dims_before_after"] = [dims_before, sk.sketchDimensions.count]
        out["profiles"] = sk.profiles.count
        out["fully"] = sk.isFullyConstrained
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    return out


def e8_surface_thicken(ctx):
    """Thin revolve as revolve (surface) + thicken. Side from the sign of the thickness?"""
    out = {}
    for name, t, sym in (("plus", "2 mm", False), ("minus", "-2 mm", False), ("sym", "2 mm", True)):
        doc, design, root = new(ctx, f"Probe27_E8_{name}")
        sk = root.sketches.add(root.xYConstructionPlane)
        curves = polyline(sk, [(10, 0), (40, 0), (40, 30)], False)
        try:
            prof = root.createOpenProfile(curves[0], True)
            ri = root.features.revolveFeatures.createInput(prof, root.yConstructionAxis, OP.NewBodyFeatureOperation)
            ri.setAngleExtent(False, VI.createByString("360 deg"))
            ri.isSolid = False
            rev = root.features.revolveFeatures.add(ri)
            faces = adsk.core.ObjectCollection.create()
            for i in range(rev.faces.count):
                faces.add(rev.faces.item(i))
            ti = root.features.thickenFeatures.createInput(faces, VI.createByString(t), sym, OP.NewBodyFeatureOperation, True)
            th = root.features.thickenFeatures.add(ti)
            solids = [root.bRepBodies.item(i) for i in range(root.bRepBodies.count) if root.bRepBodies.item(i).isSolid]
            out[name] = {"bodies_all": root.bRepBodies.count, "solids": len(solids),
                         "health": session.enum_name(adsk.fusion.FeatureHealthStates, th.healthState),
                         "volume": round(measure.volume_mm3(solids[0]), 4) if solids else None,
                         "bbox": measure.bbox_mm(solids[0]) if solids else None,
                         "surface_visible": [root.bRepBodies.item(i).isVisible for i in range(root.bRepBodies.count)]}
        except Exception as e:  # noqa: BLE001
            out[name] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    # outside (+x / +y of the L, i.e. right of travel (10,0)->(40,0)->(40,30) in the XY sketch)
    out["expected_ring_r10_40_t2_plus_cyl_r40_h30"] = "see doc"
    return out


def e9_containment(ctx):
    """Side check for an open-profile thin extrude: is a point t/2 left of the first segment's midpoint inside?"""
    out = {}
    for lname, loc in LOCS[:2]:
        doc, design, root = new(ctx, f"Probe27_E9_{lname}")
        sk = root.sketches.add(root.xYConstructionPlane)
        curves = polyline(sk, [(0, 0), (40, 0), (40, 30)], False)
        prof = root.createOpenProfile(curves[0], True)
        ei = root.features.extrudeFeatures.createInput(prof, OP.NewBodyFeatureOperation)
        ei.setDistanceExtent(False, VI.createByString("30 mm"))
        ei.setThinExtrude(loc, VI.createByString("2 mm"))
        ext = root.features.extrudeFeatures.add(ei)
        b = root.bRepBodies.item(0)
        pc = adsk.fusion.PointContainment
        out[lname] = {"left_(20,1,15)": session.enum_name(pc, b.pointContainment(P(cm(20), cm(1), cm(15)))),
                      "right_(20,-1,15)": session.enum_name(pc, b.pointContainment(P(cm(20), cm(-1), cm(15))))}
        # flip the location on the built feature
        try:
            ext.thinExtrudeWallLocationOne = LOC.Side2 if loc == LOC.Side1 else LOC.Side1
            b = root.bRepBodies.item(0)
            out[lname]["after_flip_left"] = session.enum_name(pc, b.pointContainment(P(cm(20), cm(1), cm(15))))
        except Exception as e:  # noqa: BLE001
            out[lname]["flip_error"] = f"{type(e).__name__}: {str(e)[:200]}"
    return out


def run_job(ctx):
    docs_before = ctx.app.documents.count
    res = {}
    only = ctx.args.get("only")
    for name, fn in (("E1", e1_thin_closed), ("E2", e2_thin_open), ("E3", e3_thin_revolve),
                     ("E3B", e3b_thin_revolve_try), ("E4", e4_holes), ("E5", e5_angled_revolve),
                     ("E6", e6_angled_pattern), ("E4B", e4b_reverse_hole), ("E7", e7_offset_constraint),
                     ("E8", e8_surface_thicken), ("E9", e9_containment)):
        if only and name not in only.split(","):
            continue
        try:
            res[name] = fn(ctx)
        except Exception:
            res[name] = {"error": traceback.format_exc()[-800:]}
    for key in [k for k in ctx.state["owned_docs"] if k.startswith("Probe27_")]:
        session.close_owned(ctx, key)
    res["docs_before_after"] = [docs_before, ctx.app.documents.count]
    return res
