"""Step 0.4 — Fusion API discovery probe. Runs inside Fusion via CadAgentBridge.

Reads: versions, preferences (read only), which API members exist + docstrings, enum values.
Experiment: in a TEMPORARY document created by this job (closed without saving at the end):
rectangle auto-constraints, sketch axis mapping per plane, dimension -> parameter binding,
extrude by expression, volume / bounding box APIs, parameter edit, timeline health, viewport image.
Never touches user documents or preferences.
"""
import sys

import adsk
import adsk.core
import adsk.fusion

API_CHECKS = [
    ("core", "Application", ["version", "fireCustomEvent", "measureManager", "activeViewport", "preferences"]),
    ("core", "Documents", ["add"]),
    ("core", "Document", ["close", "activate", "isModified", "name", "products"]),
    ("core", "GeneralPreferences", ["userLanguage", "defaultModelingOrientation"]),
    ("core", "MeasureManager", ["getOrientedBoundingBox"]),
    ("core", "Viewport", ["saveAsImageFile", "fit", "camera", "refresh"]),
    ("core", "Camera", ["viewOrientation", "isFitView", "isSmoothTransition"]),
    ("fusion", "Design", ["designType", "computeAll", "fusionUnitsManager", "userParameters",
                          "timeline", "exportManager", "allParameters", "rootComponent"]),
    ("fusion", "UserParameters", ["add", "itemByName"]),
    ("fusion", "Parameter", ["expression", "value", "unit", "name", "dependentParameters"]),
    ("fusion", "Sketch", ["isFullyConstrained", "originPoint", "xDirection", "yDirection",
                          "modelToSketchSpace", "sketchToModelSpace", "profiles", "name"]),
    ("fusion", "SketchLines", ["addTwoPointRectangle", "addCenterPointRectangle", "addByTwoPoints"]),
    ("fusion", "SketchDimensions", ["addDistanceDimension"]),
    ("fusion", "GeometricConstraints", ["addMidPoint", "addCoincident"]),
    ("fusion", "ExtrudeFeatures", ["addSimple", "createInput"]),
    ("fusion", "BRepBody", ["volume", "boundingBox", "getPhysicalProperties", "physicalProperties",
                            "orientedMinimumBoundingBox", "name"]),
    ("fusion", "ExportManager", ["createSTEPExportOptions", "createFusionArchiveExportOptions", "execute"]),
    ("fusion", "TimelineObject", ["name", "healthState", "errorOrWarningMessage", "entity"]),
]

DOC_DETAIL = {
    "Documents.add", "Document.close", "MeasureManager.getOrientedBoundingBox", "Viewport.saveAsImageFile",
    "UserParameters.add", "Sketch.isFullyConstrained", "SketchLines.addTwoPointRectangle",
    "SketchLines.addByTwoPoints", "SketchDimensions.addDistanceDimension", "GeometricConstraints.addMidPoint",
    "ExtrudeFeatures.addSimple", "BRepBody.boundingBox", "BRepBody.getPhysicalProperties",
    "BRepBody.orientedMinimumBoundingBox", "ExportManager.createSTEPExportOptions",
    "ExportManager.createFusionArchiveExportOptions", "GeneralPreferences.defaultModelingOrientation",
}

ENUMS = [
    ("core", "ViewOrientations"), ("core", "UserLanguages"), ("core", "DefaultModelingOrientations"),
    ("core", "DocumentTypes"), ("fusion", "FeatureHealthStates"), ("fusion", "DesignTypes"),
    ("fusion", "DistanceUnits"), ("fusion", "DimensionOrientations"), ("fusion", "CalculationAccuracy"),
    ("fusion", "FeatureOperations"),
]


def _mod(key):
    return adsk.core if key == "core" else adsk.fusion


def _try(fn):
    try:
        return fn()
    except Exception as e:
        return f"ERROR {type(e).__name__}: {e}"


def _doc(obj, max_len=800):
    return " ".join((getattr(obj, "__doc__", None) or "").split())[:max_len]


def _enum_members(enum_cls):
    return {k: getattr(enum_cls, k) for k in dir(enum_cls)
            if not k.startswith("_") and isinstance(getattr(enum_cls, k), int)}


def _enum_name(enum_cls, value):
    for k, v in _enum_members(enum_cls).items():
        if v == value:
            return k
    return value


def _vec(v):
    return [round(v.x, 9), round(v.y, 9), round(v.z, 9)]


def _obb(b):
    return {"length": b.length, "width": b.width, "height": b.height, "center": _vec(b.centerPoint)}


def _api_checks(ev):
    found, missing, docs = {}, [], {}
    for mod_key, cls_name, members in API_CHECKS:
        cls = getattr(_mod(mod_key), cls_name, None)
        if cls is None:
            missing.append(cls_name)
            continue
        for m in members:
            key = f"{cls_name}.{m}"
            if hasattr(cls, m):
                found[key] = True
                if key in DOC_DETAIL:
                    docs[key] = _doc(getattr(cls, m))
            else:
                missing.append(key)
    ev["api_missing"] = missing
    ev["api_found_count"] = len(found)
    ev["api_docs"] = docs
    enums = {}
    for mod_key, name in ENUMS:
        cls = getattr(_mod(mod_key), name, None)
        enums[name] = _enum_members(cls) if cls is not None else "MISSING"
    ev["enums"] = enums


def _preferences(app, ev):
    prefs = app.preferences
    gp = prefs.generalPreferences
    ev["prefs"] = {
        "userLanguage": _try(lambda: _enum_name(adsk.core.UserLanguages, gp.userLanguage)),
        "defaultModelingOrientation": _try(
            lambda: _enum_name(adsk.core.DefaultModelingOrientations, gp.defaultModelingOrientation)),
        "defaultUnits.Design": _try(lambda: _enum_name(
            adsk.fusion.DistanceUnits,
            adsk.fusion.FusionDefaultUnitsPreferences.cast(
                prefs.defaultUnitsPreferences.itemByName("Design")).distanceDisplayUnits)),
        "generalPreferences_attrs": [a for a in dir(gp) if not a.startswith("_")],
    }


def _experiment(app, ctx, ev):
    x = ev["experiment"] = {"steps": []}
    x["docs_before"] = app.documents.count
    doc = None
    try:
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        x["steps"].append("doc_added")
        x["doc_name"] = doc.name
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        x["design_type_initial"] = _enum_name(adsk.fusion.DesignTypes, design.designType)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        um = design.fusionUnitsManager
        x["distance_units_initial"] = _enum_name(adsk.fusion.DistanceUnits, um.distanceDisplayUnits)
        um.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        x["distance_units_set"] = _enum_name(adsk.fusion.DistanceUnits, um.distanceDisplayUnits)
        x["steps"].append("design_setup")

        root = design.rootComponent
        planes = {}
        for attr in ("xYConstructionPlane", "xZConstructionPlane", "yZConstructionPlane"):
            pl = getattr(root, attr)
            planes[attr] = {"name": pl.name, "normal": _vec(pl.geometry.normal)}
        x["planes"] = planes

        vi = adsk.core.ValueInput
        p_en = design.userParameters.add("Probe_En", vi.createByString("20 mm"), "mm", "probe")
        p_boy = design.userParameters.add("Probe_Boy", vi.createByString("30 mm"), "mm", "probe")
        p_yuk = design.userParameters.add("Probe_Yukseklik", vi.createByString("10 mm"), "mm", "probe")
        x["param_Probe_En"] = {"value_internal": p_en.value, "expression": p_en.expression, "unit": p_en.unit}
        x["steps"].append("user_params")

        # Sketch axis mapping for each origin plane
        sketches = {}
        for attr in planes:
            sk = root.sketches.add(getattr(root, attr))
            sketches[attr] = sk
            planes[attr]["sketch_auto_name"] = sk.name
            planes[attr]["sketch_xDirection"] = _vec(sk.xDirection)
            planes[attr]["sketch_yDirection"] = _vec(sk.yDirection)
        x["steps"].append("sketch_axes")

        orient = ev.get("prefs", {}).get("defaultModelingOrientation")
        ground_attr = "xYConstructionPlane" if orient == "ZUpModelingOrientation" else "xZConstructionPlane"
        x["ground_plane_used"] = ground_attr
        sk = sketches[ground_attr]

        lines = sk.sketchCurves.sketchLines
        rect = lines.addTwoPointRectangle(adsk.core.Point3D.create(-1, -1.5, 0), adsk.core.Point3D.create(1, 1.5, 0))
        rect_lines = [rect.item(i) for i in range(rect.count)]
        x["rect_lines_count"] = rect.count
        x["rect_lines"] = [{"start": _vec(l.startSketchPoint.geometry), "end": _vec(l.endSketchPoint.geometry)}
                           for l in rect_lines]
        gc = sk.geometricConstraints
        x["constraints_after_rect"] = [gc.item(i).objectType for i in range(gc.count)]
        x["sketch_points_after_rect"] = sk.sketchPoints.count
        x["fully_constrained_after_rect"] = sk.isFullyConstrained
        x["steps"].append("rectangle")

        pts = [p for l in rect_lines for p in (l.startSketchPoint, l.endSketchPoint)]
        p_min = min(pts, key=lambda p: p.geometry.x + p.geometry.y)
        p_max = max(pts, key=lambda p: p.geometry.x + p.geometry.y)
        diag = lines.addByTwoPoints(p_min, p_max)
        diag.isConstruction = True
        gc.addMidPoint(sk.originPoint, diag)
        x["fully_constrained_after_midpoint"] = sk.isFullyConstrained
        x["steps"].append("diagonal_midpoint")

        horiz = next(l for l in rect_lines
                     if abs(l.startSketchPoint.geometry.y - l.endSketchPoint.geometry.y) < 1e-9)
        vert = next(l for l in rect_lines
                    if abs(l.startSketchPoint.geometry.x - l.endSketchPoint.geometry.x) < 1e-9)
        dims = sk.sketchDimensions
        do = adsk.fusion.DimensionOrientations
        d_w = dims.addDistanceDimension(horiz.startSketchPoint, horiz.endSketchPoint,
                                        do.HorizontalDimensionOrientation, adsk.core.Point3D.create(0, -2.5, 0))
        d_h = dims.addDistanceDimension(vert.startSketchPoint, vert.endSketchPoint,
                                        do.VerticalDimensionOrientation, adsk.core.Point3D.create(2.5, 0, 0))
        x["dim_auto_names"] = [d_w.parameter.name, d_h.parameter.name]
        x["dim_values_before_bind_internal"] = [d_w.parameter.value, d_h.parameter.value]
        d_w.parameter.expression = "Probe_En"
        d_h.parameter.expression = "Probe_Boy"
        x["dim_expressions"] = [d_w.parameter.expression, d_h.parameter.expression]
        x["dim_values_after_bind_internal"] = [d_w.parameter.value, d_h.parameter.value]
        x["fully_constrained_final"] = sk.isFullyConstrained
        x["steps"].append("dimensions_bound")

        x["profiles_count"] = sk.profiles.count
        ext = root.features.extrudeFeatures.addSimple(
            sk.profiles.item(0), vi.createByString("Probe_Yukseklik"),
            adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        x["extrude_auto_name"] = ext.name
        x["extrude_distance_expression"] = _try(
            lambda: adsk.fusion.DistanceExtentDefinition.cast(ext.extentOne).distance.expression)
        x["dependents"] = {p.name: p.dependentParameters.count for p in (p_en, p_boy, p_yuk)}
        body = ext.bodies.item(0)
        x["body_auto_name"] = body.name
        x["volume_internal"] = body.volume
        x["phys_volume_veryhigh_internal"] = _try(lambda: body.getPhysicalProperties(
            adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy).volume)
        bb = body.boundingBox
        x["bbox_internal"] = {"min": _vec(bb.minPoint), "max": _vec(bb.maxPoint)}
        x["oriented_bbox_internal"] = _try(lambda: _obb(app.measureManager.getOrientedBoundingBox(
            body, adsk.core.Vector3D.create(1, 0, 0), adsk.core.Vector3D.create(0, 1, 0))))
        x["min_bbox_internal"] = _try(lambda: _obb(body.orientedMinimumBoundingBox))
        x["steps"].append("extrude_measure")

        sk.name = "Probe_Sketch"
        ext.name = "Probe_Extrude"
        body.name = "Probe_Govde"
        design.computeAll()
        tl = design.timeline
        x["timeline"] = [{"name": tl.item(i).name,
                          "health": _try(lambda i=i: _enum_name(adsk.fusion.FeatureHealthStates, tl.item(i).healthState)),
                          "message": _try(lambda i=i: tl.item(i).errorOrWarningMessage)}
                         for i in range(tl.count)]
        x["steps"].append("rename_timeline")

        p_en.expression = "25 mm"
        x["body_valid_after_edit"] = body.isValid
        x["volume_after_edit_internal"] = root.bRepBodies.item(0).volume
        p_en.expression = "20 mm"
        x["volume_after_restore_internal"] = root.bRepBodies.item(0).volume
        x["steps"].append("param_edit")

        out_dir = ctx.project_root / "outputs" / "_bridge" / "probe"
        out_dir.mkdir(parents=True, exist_ok=True)
        img = out_dir / f"probe_iso_{ctx.job_id}.png"
        vp = app.activeViewport
        cam = vp.camera
        cam.viewOrientation = adsk.core.ViewOrientations.IsoTopRightViewOrientation
        cam.isFitView = True
        cam.isSmoothTransition = False
        vp.camera = cam
        adsk.doEvents()
        x["image_saved"] = _try(lambda: vp.saveAsImageFile(str(img), 640, 480))
        x["image_path"] = str(img)
        x["image_exists"] = img.exists()
        x["steps"].append("image")
    finally:
        if doc is not None:
            x["close_result"] = _try(lambda: doc.close(False))
        x["docs_after"] = app.documents.count


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    ev["app_version"] = app.version
    ev["fusion_python"] = sys.version
    ev["documents_open"] = app.documents.count
    _preferences(app, ev)
    _api_checks(ev)
    _experiment(app, ctx, ev)
    x = ev["experiment"]
    return {
        "app_version": ev["app_version"],
        "fusion_python": sys.version.split()[0],
        "language": ev["prefs"]["userLanguage"],
        "orientation": ev["prefs"]["defaultModelingOrientation"],
        "api_missing": ev["api_missing"],
        "fully_constrained_final": x.get("fully_constrained_final"),
        "volume_internal": x.get("volume_internal"),
        "docs_before_after": [x.get("docs_before"), x.get("docs_after")],
        "steps": x["steps"],
    }
