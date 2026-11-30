"""Step 2.1b — follow-up to probe_02. Runs inside Fusion via CadAgentBridge.

probe_02 left these open (its 'A' and 'N' parameters were rejected as names, so the trig and
unitless experiments never ran, and its chamfer edge was made non-manifold by a tangent pattern hole):
  1 which parameter names Fusion rejects (unit symbols?)
  2 expressions with unitless (adet) and deg parameters, bare numbers inside trig / angle / count expressions,
    checked against specs.expressions.evaluate (the spec semantics)
  3 Sketch.project2 (project is retired), sketches.add(face) vs addWithoutEdges(face)
  4 face sketch frames for every box face: is the sketch normal always the outward face normal?
  5 join extrude on a face sketch with PositiveExtentDirection
  6 hole on the YZ origin plane with NegativeExtentDirection; blind hole and tipAngle
  7 rectangular / circular patterns with a unitless parameter as quantity
  8 chamfer on a clean straight edge and on a circular edge
Everything happens in a TEMPORARY owned document that is closed unsaved at the end.
Geometry literals below are in Fusion's internal cm; parameter values are converted with fusion.units.
"""
import math

import adsk
import adsk.core
import adsk.fusion

from fusion import units
from specs import expressions as sx

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create

NAME_CANDIDATES = ["A", "N", "M", "G", "S", "K", "C", "F", "L", "T", "W", "V", "J", "E", "R", "X",
                   "Pa", "Hz", "In", "Ft", "Mm", "Cm", "Deg", "Rad", "PI",
                   "Aci", "Adet", "Pah", "Kalinlik", "Delik_Sayisi", "Cap_1", "Boy_1"]

# (fusion unit, spec expression, fusion expression); P = 20 mm, Aci = 30 deg, Adet = 3
EXPRESSIONS = [
    ("mm", "P * Adet", "P * Adet"),
    ("mm", "P * (Adet - 1)", "P * (Adet - 1)"),
    ("mm", "P / (Adet - 1)", "P / (Adet - 1)"),
    ("mm", "P * Adet - 10", "P * Adet - 10"),
    ("mm", "Adet * 10", "Adet * 10"),
    ("mm", "P * cos(Aci)", "P * cos(Aci)"),
    ("mm", "P * sin(Aci / 2)", "P * sin(Aci / 2)"),
    ("mm", "P * cos(Aci + 30)", "P * cos(Aci + 30)"),
    ("mm", "P * cos(30)", "P * cos(30)"),
    ("mm", "P * cos(30)", "P * cos(30 deg)"),
    ("mm", "pi * P / 4", "PI * P / 4"),
    ("mm", "sqrt(P * P + P * P)", "sqrt(P * P + P * P)"),
    ("mm", "P / 2 - 10 / 4", "P / 2 - 10 / 4"),
    ("deg", "360 / Adet", "360 / Adet"),
    ("deg", "Aci * 2", "Aci * 2"),
    ("deg", "Aci + 15", "Aci + 15"),
    ("deg", "90 - Aci", "90 - Aci"),
    ("", "Adet - 1", "Adet - 1"),
    ("", "Adet * 2", "Adet * 2"),
    ("", "Adet + 1", "Adet + 1"),
]
SPEC_VALUES = {"P": 20.0, "Aci": 30.0, "Adet": 3.0}


def _vec(v):
    return [round(v.x, 9), round(v.y, 9), round(v.z, 9)]


def _bbox(body):
    bb = body.boundingBox
    return {"min": _vec(bb.minPoint), "max": _vec(bb.maxPoint)}


def _coll(*items):
    c = adsk.core.ObjectCollection.create()
    for it in items:
        c.add(it)
    return c


def _display_value(param, unit):
    if unit == "mm":
        return units.cm_to_mm(param.value)
    if unit == "deg":
        return units.rad_to_deg(param.value)
    return param.value


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    ev["docs_before"] = app.documents.count
    x = ev["exp"] = {}

    def step(name, fn):
        try:
            x[name] = {"ok": True, "value": fn()}
            return x[name]["value"]
        except Exception as e:
            x[name] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            return None

    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        design.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        um = design.unitsManager
        root = design.rootComponent
        up = design.userParameters
        feats = root.features

        # 1 parameter names ------------------------------------------------------------------------
        def try_name(name):
            p = up.add(name, VI.createByString("1 mm"), "mm", "")
            p.deleteMe()
            return "accepted"
        names = {n: step(f"name_{n}", lambda n=n: try_name(n)) for n in NAME_CANDIDATES}
        ev["names_rejected"] = sorted(n for n, v in names.items() if v is None)

        # 2 expressions ----------------------------------------------------------------------------
        step("param_P", lambda: up.add("P", VI.createByString("20 mm"), "mm", "").value)
        step("param_Aci", lambda: up.add("Aci", VI.createByString("30 deg"), "deg", "").value)
        step("param_Adet", lambda: (lambda p: {"value": p.value, "unit": p.unit, "expr": p.expression})(
            up.add("Adet", VI.createByString("3"), "", "")))
        mismatches = []
        for i, (unit, spec_expr, f_expr) in enumerate(EXPRESSIONS):
            def run_expr(i=i, unit=unit, spec_expr=spec_expr, f_expr=f_expr):
                expected = sx.evaluate(spec_expr, SPEC_VALUES)
                valid = um.isValidExpression(f_expr, unit) if hasattr(um, "isValidExpression") else "n/a"
                p = up.add(f"X{i}", VI.createByString(f_expr), unit, "")
                got = _display_value(p, unit)
                match = math.isclose(got, expected, rel_tol=1e-9, abs_tol=1e-9)
                if not match:
                    mismatches.append(f_expr)
                return {"unit": unit, "fusion_expr": f_expr, "spec_expr": spec_expr, "isValidExpression": valid,
                        "got": round(got, 9), "expected": round(expected, 9), "match": match}
            if step(f"expr_{i}", run_expr) is None:
                mismatches.append(f_expr)
        ev["expr_mismatches"] = mismatches

        # base box: 20 x 30 on XZ, centred; 10 mm up (+Y): x -1..1, y 0..1, z -1.5..1.5 (cm) ---------
        sk0 = root.sketches.add(root.xZConstructionPlane)
        sk0.sketchCurves.sketchLines.addTwoPointRectangle(P3(-1, -1.5, 0), P3(1, 1.5, 0))
        base = feats.extrudeFeatures.addSimple(sk0.profiles.item(0), VI.createByString("10 mm"),
                                               adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        body = base.bodies.item(0)
        step("base_volume_cm3", lambda: body.volume)

        def face_at(pt):
            found = root.findBRepUsingPoint(pt, adsk.fusion.BRepEntityTypes.BRepFaceEntityType, 0.001, True)
            return adsk.fusion.BRepFace.cast(found.item(0)) if found.count else None

        def edges_at(pt, tol=0.001):
            found = root.findBRepUsingPoint(pt, adsk.fusion.BRepEntityTypes.BRepEdgeEntityType, tol, True)
            return [adsk.fusion.BRepEdge.cast(found.item(i)) for i in range(found.count)]

        # 3 project2, add vs addWithoutEdges -------------------------------------------------------
        top = face_at(P3(0, 1, 0))

        def sketch_counts(sk):
            return {"curves": sk.sketchCurves.count, "points": sk.sketchPoints.count, "profiles": sk.profiles.count}
        step("face_sketch_add_counts", lambda: sketch_counts(root.sketches.add(top)))
        step("face_sketch_addWithoutEdges_counts", lambda: sketch_counts(root.sketches.addWithoutEdges(top)))

        def proj2():
            sk = root.sketches.addWithoutEdges(top)
            res = sk.project2([root.originConstructionPoint], True)  # SWIG: argument is std::vector<Base>, not one entity
            sp = adsk.fusion.SketchPoint.cast(res[0])  # returns SketchEntityVector (no .item / .count)
            return {"count": len(res), "result_type": type(res).__name__, "type": sp.objectType, "sketch": _vec(sp.geometry),
                    "world": _vec(sp.worldGeometry), "isReference": getattr(sp, "isReference", "n/a"),
                    "isLinked": getattr(sp, "isLinked", "n/a"), "isFixed": getattr(sp, "isFixed", "n/a"),
                    "isFullyConstrained": sp.isFullyConstrained}
        step("project2_origin_linked", proj2)

        # 4 face frames for every face --------------------------------------------------------------
        def frames():
            out = {}
            for label, pt in [("+Y", P3(0, 1, 0)), ("-Y", P3(0, 0, 0)), ("+X", P3(1, 0.5, 0)), ("-X", P3(-1, 0.5, 0)),
                              ("+Z", P3(0, 0.5, 1.5)), ("-Z", P3(0, 0.5, -1.5))]:
                f = face_at(pt)
                sk = root.sketches.addWithoutEdges(f)
                xd, yd = sk.xDirection, sk.yDirection
                n = xd.crossProduct(yd)
                ok, fn = f.evaluator.getNormalAtPoint(f.pointOnFace)  # outward normal
                out[label] = {"x": _vec(xd), "y": _vec(yd), "sketch_normal": _vec(n), "face_normal": _vec(fn),
                              "plane_normal": _vec(f.geometry.normal), "isParamReversed": f.isParamReversed,
                              "origin": _vec(sk.origin)}
            return out
        step("face_frames", frames)

        # 5 join extrude on the +X face, positive direction --------------------------------------
        def join_on_face():
            f = face_at(P3(1, 0.5, 0))
            sk = root.sketches.addWithoutEdges(f)
            a = sk.modelToSketchSpace(P3(1, 0.25, -0.25))
            b = sk.modelToSketchSpace(P3(1, 0.75, 0.25))
            sk.sketchCurves.sketchLines.addTwoPointRectangle(a, b)
            ei = feats.extrudeFeatures.createInput(sk.profiles.item(0), adsk.fusion.FeatureOperations.JoinFeatureOperation)
            ei.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("5 mm")),
                                adsk.fusion.ExtentDirections.PositiveExtentDirection)
            fe = feats.extrudeFeatures.add(ei)
            fe.name = "Probe_Cikinti"
            return {"name": fe.name, "bbox": _bbox(body)}
        step("join_extrude_on_plusX_face_positive", join_on_face)

        def cylinders(b):
            out = []
            for i in range(b.faces.count):
                g = b.faces.item(i).geometry
                if g.objectType == adsk.core.Cylinder.classType():
                    c = adsk.core.Cylinder.cast(g)
                    out.append({"origin": _vec(c.origin), "axis": _vec(c.axis), "radius": round(c.radius, 9)})
            return out

        # 6 holes -------------------------------------------------------------------------------------
        def hole_yz_negative():
            v0 = body.volume
            sk = root.sketches.add(root.yZConstructionPlane)
            sp = sk.sketchPoints.add(sk.modelToSketchSpace(P3(0, 0.5, 1.0)))
            hi = feats.holeFeatures.createSimpleInput(VI.createByString("3 mm"))
            hi.setPositionBySketchPoints(_coll(sp))
            hi.setAllExtent(adsk.fusion.ExtentDirections.NegativeExtentDirection)
            h = feats.holeFeatures.add(hi)
            r = units.mm_to_cm(1.5)
            return {"removed_cm3": v0 - body.volume, "length_cm": (v0 - body.volume) / (math.pi * r * r),
                    "cylinders": [c for c in cylinders(body) if abs(c["axis"][0]) > 0.9]}
        step("hole_YZ_negative_extent", hole_yz_negative)

        def blind_hole(pt, tip_deg):
            v0 = body.volume
            sk = root.sketches.addWithoutEdges(top)
            sp = sk.sketchPoints.add(sk.modelToSketchSpace(pt))
            hi = feats.holeFeatures.createSimpleInput(VI.createByString("4 mm"))
            hi.setPositionBySketchPoints(_coll(sp))
            hi.setDistanceExtent(VI.createByString("5 mm"))
            tip = getattr(hi, "tipAngle", None)
            # stringValue raises on a real ValueInput, so only read what valueType says is there
            default_tip = "n/a" if tip is None else {
                "valueType": tip.valueType,
                "deg": units.rad_to_deg(tip.realValue) if tip.valueType == adsk.core.ValueTypes.RealValueType else None,
                "string": tip.stringValue if tip.valueType == adsk.core.ValueTypes.StringValueType else None}
            if tip_deg is not None:
                hi.tipAngle = VI.createByString(f"{tip_deg} deg")
            h = feats.holeFeatures.add(hi)
            r = units.mm_to_cm(2.0)
            flat = math.pi * r * r * units.mm_to_cm(5.0)
            return {"default_tip_deg": default_tip, "removed_cm3": v0 - body.volume, "flat_cylinder_cm3": flat,
                    "tipAngle_after": units.rad_to_deg(h.tipAngle.value) if hasattr(h, "tipAngle") else "n/a"}
        step("blind_hole_default_tip", lambda: blind_hole(P3(-0.6, 1, -0.9), None))
        step("blind_hole_tip_180", lambda: blind_hole(P3(-0.6, 1, 0.9), 180))

        # 7 patterns with a unitless parameter as quantity --------------------------------------------
        def rect_pattern_param():
            sk = root.sketches.addWithoutEdges(top)
            sp = sk.sketchPoints.add(sk.modelToSketchSpace(P3(0.5, 1, 0.5)))
            hi = feats.holeFeatures.createSimpleInput(VI.createByString("2 mm"))
            hi.setPositionBySketchPoints(_coll(sp))
            hi.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
            seed = feats.holeFeatures.add(hi)
            n_before = len(cylinders(body))
            pi_ = feats.rectangularPatternFeatures.createInput(
                _coll(seed), root.xConstructionAxis, VI.createByString("Adet"), VI.createByString("-3 mm"),
                adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
            pi_.setDirectionTwo(root.zConstructionAxis, VI.createByString("Adet - 1"), VI.createByString("-4 mm"))
            f = feats.rectangularPatternFeatures.add(pi_)
            centres = sorted({(c["origin"][0], c["origin"][2]) for c in cylinders(body)
                              if abs(c["axis"][1]) > 0.9 and abs(c["radius"] - units.mm_to_cm(1.0)) < 1e-9})
            return {"name": f.name, "quantityOne": f.quantityOne.expression if hasattr(f, "quantityOne") else "n/a",
                    "quantityTwo": f.quantityTwo.expression if hasattr(f, "quantityTwo") else "n/a",
                    "cyl_faces_before": n_before, "r1mm_centres_xz": centres}
        step("rect_pattern_unitless_quantity", rect_pattern_param)

        # separate disc body above the box: r 30 mm, y 50..60 mm; circular pattern + circular chamfer
        def disc():
            cpi = root.constructionPlanes.createInput()
            cpi.setByOffset(root.xZConstructionPlane, VI.createByString("50 mm"))
            pl = root.constructionPlanes.add(cpi)
            sk = root.sketches.add(pl)
            sk.sketchCurves.sketchCircles.addByCenterRadius(P3(0, 0, 0), 3.0)
            ei = feats.extrudeFeatures.createInput(sk.profiles.item(0), adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
            ei.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("10 mm")),
                                adsk.fusion.ExtentDirections.PositiveExtentDirection)
            return feats.extrudeFeatures.add(ei).bodies.item(0)
        dbody = step("disc_body", lambda: disc())
        if dbody is not None:
            x["disc_body"]["value"] = {"bbox": _bbox(dbody), "volume_cm3": dbody.volume}

            def circ_pattern_param():
                f_top = face_at(P3(0, 6, 0))
                sk = root.sketches.addWithoutEdges(f_top)
                sp = sk.sketchPoints.add(sk.modelToSketchSpace(P3(2, 6, 0)))
                hi = feats.holeFeatures.createSimpleInput(VI.createByString("4 mm"))
                hi.setPositionBySketchPoints(_coll(sp))
                hi.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
                if hasattr(hi, "participantBodies"):
                    hi.participantBodies = [dbody]
                seed = feats.holeFeatures.add(hi)
                ci = feats.circularPatternFeatures.createInput(_coll(seed), root.yConstructionAxis)
                ci.quantity = VI.createByString("Adet")
                ci.totalAngle = VI.createByString("360 deg")
                ci.isSymmetric = False
                f = feats.circularPatternFeatures.add(ci)
                centres = sorted({(round(c["origin"][0], 6), round(c["origin"][2], 6)) for c in cylinders(dbody)
                                  if abs(c["radius"] - units.mm_to_cm(2.0)) < 1e-9})
                return {"name": f.name, "quantity": f.quantity.expression if hasattr(f, "quantity") else "n/a",
                        "hole_centres_xz": centres, "box_volume_cm3": body.volume}
            step("circular_pattern_unitless_quantity", circ_pattern_param)

            def chamfer_circular():
                v0 = dbody.volume
                edges = edges_at(P3(3, 6, 0))
                ci = feats.chamferFeatures.createInput2()
                ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(_coll(*edges), VI.createByString("1 mm"), True)
                f = feats.chamferFeatures.add(ci)
                d, R = units.mm_to_cm(1.0), 3.0
                return {"edges": len(edges), "removed_cm3": v0 - dbody.volume,
                        "expected_cm3": d * d / 2 * 2 * math.pi * (R - d / 3)}
            step("chamfer_circular_edge", chamfer_circular)

        # 8 chamfer on a clean straight edge of the box: bottom edge on the -Z face, length 20 mm --------
        def chamfer_straight():
            v0 = body.volume
            edges = edges_at(P3(0, 0, -1.5))
            ci = feats.chamferFeatures.createInput2()
            ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(_coll(*edges), VI.createByString("1 mm"), True)
            f = feats.chamferFeatures.add(ci)
            d = units.mm_to_cm(1.0)
            return {"edges": len(edges), "removed_cm3": v0 - body.volume, "expected_cm3": d * d / 2 * 2.0}
        step("chamfer_straight_edge", chamfer_straight)

        design.computeAll()
        tl = design.timeline
        step("timeline", lambda: [{"name": tl.item(i).name, "health": tl.item(i).healthState,
                                   "msg": tl.item(i).errorOrWarningMessage} for i in range(tl.count)])
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count
    failed = sorted(k for k, v in x.items() if not v["ok"] and not k.startswith("name_"))
    return {"names_rejected": ev["names_rejected"], "expr_mismatches": ev["expr_mismatches"],
            "failed_experiments": failed, "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
