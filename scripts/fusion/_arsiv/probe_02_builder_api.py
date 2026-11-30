"""Step 2.1 — Builder API discovery. Runs inside Fusion via CadAgentBridge.

Answers, in a TEMPORARY owned document that is closed unsaved at the end:
  1 expressions: unitless constants, PI/pi, trig with deg params, unitless (adet) params
  2 offset / face sketch frames and the projected model origin
  3 point alignment constraints, distance/diameter dimensions
  4 feature APIs: extrude variants, revolve, hole (face + origin plane), patterns, mirror, fillet, chamfer
  5 findBRepUsingPoint for edges/faces, Cylinder face geometry
Each experiment is isolated: a wrong signature is recorded as an error and the rest still runs.
"""
import adsk
import adsk.core
import adsk.fusion

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create

API_CHECKS = {
    "fusion.GeometricConstraints": ["addHorizontalPoints", "addVerticalPoints", "addCoincident", "addHorizontal",
                                    "addVertical", "addMidPoint"],
    "fusion.SketchDimensions": ["addDistanceDimension", "addDiameterDimension", "addRadialDimension"],
    "fusion.Sketch": ["project", "origin", "xDirection", "yDirection", "modelToSketchSpace", "sketchToModelSpace",
                      "isFullyConstrained", "sketchPoints", "referencePlane"],
    "fusion.SketchPoints": ["add"],
    "fusion.SketchCircles": ["addByCenterRadius"],
    "fusion.Component": ["findBRepUsingPoint", "originConstructionPoint", "xConstructionAxis", "yConstructionAxis",
                         "zConstructionAxis", "constructionPlanes"],
    "fusion.ConstructionPlaneInput": ["setByOffset"],
    "fusion.ExtrudeFeatures": ["createInput", "add", "addSimple"],
    "fusion.ExtrudeFeatureInput": ["setDistanceExtent", "setSymmetricExtent", "setOneSideExtent", "setTwoSidesExtent",
                                   "setAllExtent"],
    "fusion.DistanceExtentDefinition": ["create"],
    "fusion.ThroughAllExtentDefinition": ["create"],
    "fusion.RevolveFeatures": ["createInput", "add"],
    "fusion.RevolveFeatureInput": ["setAngleExtent"],
    "fusion.HoleFeatures": ["createSimpleInput", "add"],
    "fusion.HoleFeatureInput": ["setPositionBySketchPoints", "setPositionBySketchPoint", "setAllExtent",
                                "setDistanceExtent", "isDefaultDirection"],
    "fusion.RectangularPatternFeatures": ["createInput", "add"],
    "fusion.RectangularPatternFeatureInput": ["setDirectionTwo", "directionOneEntity", "quantityOne", "distanceOne",
                                              "isSymmetricInDirectionOne"],
    "fusion.CircularPatternFeatures": ["createInput", "add"],
    "fusion.CircularPatternFeatureInput": ["quantity", "totalAngle", "isSymmetric"],
    "fusion.MirrorFeatures": ["createInput", "add"],
    "fusion.FilletFeatures": ["createInput", "add"],
    "fusion.FilletFeatureInput": ["edgeSetInputs", "addConstantRadiusEdgeSet"],
    "fusion.FilletEdgeSetInputs": ["addConstantRadiusEdgeSet"],
    "fusion.ChamferFeatures": ["createInput", "createInput2", "add"],
    "fusion.ChamferFeatureInput": ["setToEqualDistance", "chamferEdgeSets"],
    "fusion.ChamferEdgeSets": ["addEqualDistanceChamferEdgeSet"],
    "fusion.UnitsManager": ["evaluateExpression", "isValidExpression"],
    "core.Cylinder": ["origin", "axis", "radius", "cast"],
    "fusion.BRepFace": ["geometry", "pointOnFace", "body"],
}
DOC_DETAIL = {
    "fusion.GeometricConstraints.addHorizontalPoints", "fusion.Sketch.project", "fusion.Sketch.origin",
    "fusion.Component.findBRepUsingPoint", "fusion.ExtrudeFeatureInput.setSymmetricExtent",
    "fusion.ExtrudeFeatureInput.setOneSideExtent", "fusion.ExtrudeFeatureInput.setDistanceExtent",
    "fusion.RevolveFeatureInput.setAngleExtent", "fusion.HoleFeatures.createSimpleInput",
    "fusion.HoleFeatureInput.setPositionBySketchPoints", "fusion.HoleFeatureInput.setAllExtent",
    "fusion.RectangularPatternFeatures.createInput", "fusion.RectangularPatternFeatureInput.setDirectionTwo",
    "fusion.CircularPatternFeatures.createInput", "fusion.MirrorFeatures.createInput",
    "fusion.FilletEdgeSetInputs.addConstantRadiusEdgeSet", "fusion.FilletFeatureInput.addConstantRadiusEdgeSet",
    "fusion.ChamferFeatures.createInput2", "fusion.ChamferEdgeSets.addEqualDistanceChamferEdgeSet",
    "fusion.UnitsManager.evaluateExpression", "fusion.SketchDimensions.addDiameterDimension",
}
ENUMS = ["fusion.ExtentDirections", "fusion.PatternDistanceType", "fusion.BRepEntityTypes", "fusion.PatternComputeOptions"]


def _mod(key):
    return adsk.core if key == "core" else adsk.fusion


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


def _api(ev):
    found, missing, docs = 0, [], {}
    for key, members in API_CHECKS.items():
        mod, cls_name = key.split(".")
        cls = getattr(_mod(mod), cls_name, None)
        if cls is None:
            missing.append(key)
            continue
        for m in members:
            full = f"{key}.{m}"
            if hasattr(cls, m):
                found += 1
                if full in DOC_DETAIL:
                    docs[full] = " ".join((getattr(cls, m).__doc__ or "").split())[:900]
            else:
                missing.append(full)
    ev["api_found"] = found
    ev["api_missing"] = missing
    ev["api_docs"] = docs
    enums = {}
    for key in ENUMS:
        mod, name = key.split(".")
        cls = getattr(_mod(mod), name, None)
        enums[name] = "MISSING" if cls is None else {
            k: getattr(cls, k) for k in dir(cls) if not k.startswith("_") and isinstance(getattr(cls, k), int)}
    ev["enums"] = enums


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    ev["docs_before"] = app.documents.count
    _api(ev)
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
        root = design.rootComponent
        up = design.userParameters
        feats = root.features

        # 1 expressions ---------------------------------------------------------------------
        step("param_P", lambda: up.add("P", VI.createByString("20 mm"), "mm", "").value)
        step("param_A", lambda: up.add("A", VI.createByString("30 deg"), "deg", "").value)
        step("param_N_unitless", lambda: (lambda p: {"value": p.value, "unit": p.unit, "expr": p.expression})(
            up.add("N", VI.createByString("2"), "", "")))
        for name, expr in [("T_minus_unitless", "P - 10"), ("T_div", "P / 2"), ("T_PI", "PI * P"),
                           ("T_pi_lower", "pi * P"), ("T_cos_deg", "P * cos(A)"), ("T_times_N", "P * N"),
                           ("T_sqrt", "sqrt(P * P)"), ("T_paren_neg", "-(P / 4)")]:
            step(f"expr_{name}", lambda n=name, e=expr: {"expr": e, "value_cm": up.add(n, VI.createByString(e), "mm", "").value})
        step("units_evaluate_P_minus_10", lambda: design.unitsManager.evaluateExpression("P - 10", "mm"))

        # base box: 20 x 30 (XZ, centred), 10 mm up (+Y) ---------------------------------------
        sk0 = root.sketches.add(root.xZConstructionPlane)
        sk0.sketchCurves.sketchLines.addTwoPointRectangle(P3(-1, -1.5, 0), P3(1, 1.5, 0))
        base = feats.extrudeFeatures.addSimple(sk0.profiles.item(0), VI.createByString("10 mm"),
                                               adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        body = base.bodies.item(0)
        step("base_bbox", lambda: _bbox(body))

        # 2 frames: offset plane, face, projected origin ------------------------------------
        def frame(sk):
            proj = sk.project(root.originConstructionPoint)
            sp = adsk.fusion.SketchPoint.cast(proj.item(0))
            return {"origin": _vec(sk.origin), "x": _vec(sk.xDirection), "y": _vec(sk.yDirection),
                    "proj_origin_sketch": _vec(sp.geometry), "proj_origin_world": _vec(sp.worldGeometry),
                    "model_(1,1,-1)_in_sketch": _vec(sk.modelToSketchSpace(P3(1, 1, -1)))}

        def offset_plane():
            cpi = root.constructionPlanes.createInput()
            cpi.setByOffset(root.xZConstructionPlane, VI.createByString("P"))
            pl = root.constructionPlanes.add(cpi)
            pl.name = "Probe_Duzlem"
            return pl
        opl = step("offset_plane", lambda: offset_plane() and "created")
        if opl:
            pl = root.constructionPlanes.itemByName("Probe_Duzlem") if hasattr(root.constructionPlanes, "itemByName") else None
            step("offset_plane_frame", lambda: frame(root.sketches.add(pl or root.constructionPlanes.item(0))))

        def top_face():
            found = root.findBRepUsingPoint(P3(0, 1, 0), adsk.fusion.BRepEntityTypes.BRepFaceEntityType, 0.001, True)
            return [adsk.fusion.BRepFace.cast(found.item(i)) for i in range(found.count)]
        faces = step("find_top_face", lambda: [{"normal": _vec(f.geometry.normal)} for f in top_face()])
        face = top_face()[0] if faces else None
        if face is not None:
            sk_face = root.sketches.add(face)
            step("face_frame", lambda: frame(sk_face))

            # 3 constraints and dimensions on the face sketch ----------------------------------
            proj = adsk.fusion.SketchPoint.cast(sk_face.project(root.originConstructionPoint).item(0))
            pt_u = sk_face.sketchPoints.add(P3(-0.5, 0, 0))
            step("addHorizontalPoints", lambda: sk_face.geometricConstraints.addHorizontalPoints(proj, pt_u).objectType)
            dim = step("dim_horizontal_negative_side", lambda: sk_face.sketchDimensions.addDistanceDimension(
                proj, pt_u, adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation, P3(-0.25, -0.5, 0)))
            if dim:
                step("dim_value_cm", lambda: dim.parameter.value)
                step("dim_set_expr_P_div_4", lambda: (setattr(dim.parameter, "expression", "P / 4"), _vec(pt_u.geometry))[1])
            step("point_fully_constrained_after", lambda: pt_u.isFullyConstrained if hasattr(pt_u, "isFullyConstrained") else "n/a")
            pt_v = sk_face.sketchPoints.add(P3(0, 0.7, 0))
            step("addVerticalPoints", lambda: sk_face.geometricConstraints.addVerticalPoints(proj, pt_v).objectType)
            circ = sk_face.sketchCurves.sketchCircles.addByCenterRadius(P3(0.3, 0.3, 0), 0.2)
            step("addDiameterDimension", lambda: sk_face.sketchDimensions.addDiameterDimension(circ, P3(0.6, 0.6, 0)).parameter.value)

        # 5 edges by point --------------------------------------------------------------------
        def edges_at(pt, tol=0.001):
            found = root.findBRepUsingPoint(pt, adsk.fusion.BRepEntityTypes.BRepEdgeEntityType, tol, True)
            return [adsk.fusion.BRepEdge.cast(found.item(i)) for i in range(found.count)]
        step("edges_on_vertical_corner", lambda: [e.geometry.objectType for e in edges_at(P3(1, 0.5, 1.5))])
        step("edges_mid_top_edge", lambda: [e.geometry.objectType for e in edges_at(P3(0, 1, 1.5))])
        step("edges_tolerance_0_1mm_offset_point", lambda: len(edges_at(P3(1.005, 0.5, 1.5), 0.01)))

        # 4 holes ---------------------------------------------------------------------------------
        hole_face = None
        if face is not None:
            def hole_on_face():
                sk = root.sketches.add(face)
                sp = sk.sketchPoints.add(sk.modelToSketchSpace(P3(0.5, 1, 0.5)))
                hi = feats.holeFeatures.createSimpleInput(VI.createByString("4 mm"))
                hi.setPositionBySketchPoints(_coll(sp))
                hi.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
                h = feats.holeFeatures.add(hi)
                return h
            hole_face = step("hole_on_face_allextent_positive", hole_on_face)
            if hole_face is not None:
                x["hole_on_face_allextent_positive"]["value"] = {"name": hole_face.name, "volume_cm3": body.volume}

        def hole_on_origin_plane():
            sk = root.sketches.add(root.yZConstructionPlane)
            sp = sk.sketchPoints.add(sk.modelToSketchSpace(P3(0, 0.5, -1.0)))
            hi = feats.holeFeatures.createSimpleInput(VI.createByString("3 mm"))
            hi.setPositionBySketchPoints(_coll(sp))
            hi.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
            return feats.holeFeatures.add(hi)
        h2 = step("hole_on_origin_plane_YZ", hole_on_origin_plane)
        if h2 is not None:
            x["hole_on_origin_plane_YZ"]["value"] = {"name": h2.name, "volume_cm3": body.volume}

        # cylinder faces (hole check) --------------------------------------------------------------
        def cylinders():
            out = []
            for i in range(body.faces.count):
                g = body.faces.item(i).geometry
                if g.objectType == adsk.core.Cylinder.classType():
                    c = adsk.core.Cylinder.cast(g)
                    out.append({"origin": _vec(c.origin), "axis": _vec(c.axis), "radius": c.radius})
            return out
        step("cylinders_after_holes", cylinders)

        # patterns & mirror on the face hole ------------------------------------------------------
        if hole_face is not None:
            def rect_pattern():
                pi_ = feats.rectangularPatternFeatures.createInput(
                    _coll(hole_face), root.xConstructionAxis, VI.createByString("2"), VI.createByString("-5 mm"),
                    adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
                pi_.setDirectionTwo(root.zConstructionAxis, VI.createByString("N"), VI.createByString("-6 mm"))
                f = feats.rectangularPatternFeatures.add(pi_)
                return {"name": f.name, "volume_cm3": body.volume}
            step("rect_pattern_negative_spacing", rect_pattern)

            def circ_pattern():
                ci = feats.circularPatternFeatures.createInput(_coll(hole_face), root.yConstructionAxis)
                ci.quantity = VI.createByString("3")
                ci.totalAngle = VI.createByString("360 deg")
                ci.isSymmetric = False
                f = feats.circularPatternFeatures.add(ci)
                return {"name": f.name, "volume_cm3": body.volume}
            step("circular_pattern", circ_pattern)

            def mirror():
                mi = feats.mirrorFeatures.createInput(_coll(hole_face), root.xYConstructionPlane)
                f = feats.mirrorFeatures.add(mi)
                return {"name": f.name, "volume_cm3": body.volume}
            step("mirror", mirror)
        step("cylinders_after_patterns", cylinders)

        # extrude variants (separate new bodies, away from the base box) ---------------------------
        def new_profile(cx):
            sk = root.sketches.add(root.xYConstructionPlane)
            sk.sketchCurves.sketchLines.addTwoPointRectangle(P3(cx, 0, 0), P3(cx + 1, 1, 0))
            return sk.profiles.item(0)

        def ext_symmetric():
            ei = feats.extrudeFeatures.createInput(new_profile(5), adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
            ei.setSymmetricExtent(VI.createByString("40 mm"), True)
            f = feats.extrudeFeatures.add(ei)
            return {"name": f.name, "bbox": _bbox(f.bodies.item(0))}
        step("extrude_symmetric_full_length_true", ext_symmetric)

        def ext_reverse():
            ei = feats.extrudeFeatures.createInput(new_profile(8), adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
            ei.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("10 mm")),
                                adsk.fusion.ExtentDirections.NegativeExtentDirection)
            f = feats.extrudeFeatures.add(ei)
            return {"name": f.name, "bbox": _bbox(f.bodies.item(0))}
        step("extrude_one_side_negative", ext_reverse)

        def ext_through_all_cut():
            sk = root.sketches.add(root.xZConstructionPlane)
            sk.sketchCurves.sketchCircles.addByCenterRadius(P3(-0.5, 0.5, 0), 0.2)
            ei = feats.extrudeFeatures.createInput(sk.profiles.item(0), adsk.fusion.FeatureOperations.CutFeatureOperation)
            ei.setOneSideExtent(adsk.fusion.ThroughAllExtentDefinition.create(),
                                adsk.fusion.ExtentDirections.PositiveExtentDirection)
            ei.participantBodies = [body]
            f = feats.extrudeFeatures.add(ei)
            return {"name": f.name, "volume_cm3": body.volume}
        step("extrude_through_all_cut", ext_through_all_cut)

        # revolve -----------------------------------------------------------------------------------
        def revolve():
            sk = root.sketches.add(root.xYConstructionPlane)
            sk.sketchCurves.sketchLines.addTwoPointRectangle(P3(12, 0, 0), P3(14, 1, 0))
            ri = feats.revolveFeatures.createInput(sk.profiles.item(0), root.xConstructionAxis,
                                                   adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
            ri.setAngleExtent(False, VI.createByString("360 deg"))
            f = feats.revolveFeatures.add(ri)
            b = f.bodies.item(0)
            return {"name": f.name, "volume_cm3": b.volume, "bbox": _bbox(b)}
        step("revolve_about_x_axis", revolve)

        # fillet & chamfer on the base box --------------------------------------------------------------
        def fillet():
            edges = _coll(*edges_at(P3(-1, 0.5, 1.5)))
            fi = feats.filletFeatures.createInput()
            if hasattr(fi, "edgeSetInputs"):
                fi.edgeSetInputs.addConstantRadiusEdgeSet(edges, VI.createByString("2 mm"), True)
                api = "edgeSetInputs.addConstantRadiusEdgeSet"
            else:
                fi.addConstantRadiusEdgeSet(edges, VI.createByString("2 mm"), True)
                api = "addConstantRadiusEdgeSet"
            f = feats.filletFeatures.add(fi)
            return {"api": api, "name": f.name, "volume_cm3": body.volume}
        step("fillet_vertical_edge", fillet)

        def chamfer():
            edges = _coll(*edges_at(P3(0, 0, -1.5)))
            ci = feats.chamferFeatures.createInput2()
            ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, VI.createByString("1 mm"), True)
            f = feats.chamferFeatures.add(ci)
            return {"api": "createInput2 + addEqualDistanceChamferEdgeSet", "name": f.name, "volume_cm3": body.volume}
        step("chamfer_bottom_edge", chamfer)

        design.computeAll()
        tl = design.timeline
        step("timeline", lambda: [{"name": tl.item(i).name, "health": tl.item(i).healthState,
                                   "msg": tl.item(i).errorOrWarningMessage} for i in range(tl.count)])
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count
    failed = sorted(k for k, v in x.items() if not v["ok"])
    return {"api_missing": ev["api_missing"], "failed_experiments": failed,
            "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
