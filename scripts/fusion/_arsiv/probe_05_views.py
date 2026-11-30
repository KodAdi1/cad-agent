"""Step 3.4 — Drawing-style views: visual style + orthographic camera, and restoring the user's settings.
Runs inside Fusion via CadAgentBridge, in a TEMPORARY document that is closed unsaved at the end.

Answers:
  1 which VisualStyles / CameraTypes exist; how Viewport.visualStyle and Camera.cameraType are read and set
  2 is the visual style per viewport or global? (style of the user's active viewport before / after)
  3 does restoring work (style and camera type read back equal to the originals)?
  4 what the candidate styles look like on a part with hidden edges (box with a through hole):
    images go to outputs/_probe_views/run<sfx>/ for inspection
"""
from pathlib import Path

import adsk
import adsk.core
import adsk.fusion

from fusion import export
from fusion import session

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create
CANDIDATES = ["WireframeWithHiddenEdgesVisualStyle", "WireframeWithVisibleEdgesOnlyVisualStyle",
              "WireframeVisualStyle", "ShadedWithHiddenEdgesVisualStyle"]


def _members(enum_cls):
    return {k: getattr(enum_cls, k) for k in dir(enum_cls) if not k.startswith("_") and isinstance(getattr(enum_cls, k), int)}


def _state(app):
    vp = app.activeViewport
    cam = vp.camera
    return {"visualStyle": session.enum_name(adsk.core.VisualStyles, vp.visualStyle),
            "cameraType": session.enum_name(adsk.core.CameraTypes, cam.cameraType),
            "active_document": app.activeDocument.name if app.activeDocument else None}


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    x = ev["exp"] = {}

    def step(name, fn):
        try:
            x[name] = {"ok": True, "value": fn()}
            return x[name]["value"]
        except Exception as e:
            x[name] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            return None

    step("enums", lambda: {"VisualStyles": _members(adsk.core.VisualStyles),
                           "CameraTypes": _members(adsk.core.CameraTypes)})
    ev["docs_before"] = app.documents.count
    ev["user_view_before"] = step("user_view_before", lambda: _state(app))

    out = Path(ctx.project_root) / "outputs" / "_probe_views"
    out.mkdir(parents=True, exist_ok=True)
    sfx = export.next_free_suffix(lambda s: [out / f"run{s}"])
    run_dir = out / f"run{sfx}"
    run_dir.mkdir()
    ev["folder"] = str(run_dir)

    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Gorunum"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        feats = root.features
        # box 40 x 30 (XZ) x 20 high, through hole Ø8 from the top: hidden edges in the front view
        sk = root.sketches.add(root.xZConstructionPlane)
        sk.sketchCurves.sketchLines.addTwoPointRectangle(P3(-2, -1.5, 0), P3(2, 1.5, 0))
        body = feats.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString("20 mm"),
                                               adsk.fusion.FeatureOperations.NewBodyFeatureOperation).bodies.item(0)
        top = root.findBRepUsingPoint(P3(0, 2, 0), adsk.fusion.BRepEntityTypes.BRepFaceEntityType, 0.001, True).item(0)
        hs = root.sketches.addWithoutEdges(adsk.fusion.BRepFace.cast(top))
        pt = hs.sketchPoints.add(hs.modelToSketchSpace(P3(0.8, 2, 0)))
        coll = adsk.core.ObjectCollection.create()
        coll.add(pt)
        hi = feats.holeFeatures.createSimpleInput(VI.createByString("8 mm"))
        hi.setPositionBySketchPoints(coll)
        hi.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
        feats.holeFeatures.add(hi)
        # run 1 showed no hidden lines: a vertical hole's real edges (top/bottom circles) coincide with the
        # outline in the front view, and silhouettes are not edges. A pocket from the top has real hidden
        # edges (its floor at y = 10 mm) behind the front face.
        ps = root.sketches.addWithoutEdges(adsk.fusion.BRepFace.cast(top))
        ps.sketchCurves.sketchLines.addTwoPointRectangle(ps.modelToSketchSpace(P3(-1.5, 2, -1.0)),
                                                         ps.modelToSketchSpace(P3(-0.5, 2, 0.5)))
        ci = feats.extrudeFeatures.createInput(ps.profiles.item(0), adsk.fusion.FeatureOperations.CutFeatureOperation)
        ci.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("10 mm")),
                            adsk.fusion.ExtentDirections.NegativeExtentDirection)
        feats.extrudeFeatures.add(ci)
        step("body_volume_cm3", lambda: body.volume)  # 24 - 1.0053 (hole) - 1.5 (pocket) = 21.4947

        doc.activate()
        vp = app.activeViewport
        original = step("temp_view_original", lambda: _state(app))
        orig_style, orig_type = vp.visualStyle, vp.camera.cameraType

        def set_view(style_name, ortho):
            vp.visualStyle = getattr(adsk.core.VisualStyles, style_name)
            cam = vp.camera
            cam.viewOrientation = adsk.core.ViewOrientations.FrontViewOrientation
            if ortho:
                cam.cameraType = adsk.core.CameraTypes.OrthographicCameraType
            cam.isFitView = True
            cam.isSmoothTransition = False
            vp.camera = cam
            adsk.doEvents()
            return _state(app)

        for name in CANDIDATES:
            def shot(name=name):
                state = set_view(name, True)
                path = run_dir / f"front_{name}.png"
                return {"state_after_set": state, "saved": vp.saveAsImageFile(str(path), 1024, 768),
                        "size": path.stat().st_size if path.exists() else 0}
            step(f"shot_{name}", shot)

        def restore():
            vp.visualStyle = orig_style
            cam = vp.camera
            cam.cameraType = orig_type
            cam.isSmoothTransition = False
            vp.camera = cam
            adsk.doEvents()
            return _state(app)
        restored = step("temp_view_restored", restore)
        step("restore_equal", lambda: {k: restored[k] == original[k] for k in ("visualStyle", "cameraType")})
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count
    ev["user_view_after"] = step("user_view_after", lambda: _state(app))
    failed = sorted(k for k, v in x.items() if not v["ok"])
    before, after = ev.get("user_view_before") or {}, ev.get("user_view_after") or {}
    return {"failed_experiments": failed, "docs_before_after": [ev["docs_before"], ev["docs_after"]],
            "user_view_unchanged": {k: before.get(k) == after.get(k) for k in ("visualStyle", "cameraType", "active_document")},
            "folder": str(run_dir)}
