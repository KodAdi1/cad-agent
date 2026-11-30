"""Local export (never to the cloud). Runs inside Fusion. Existing files are never overwritten."""
import adsk
import adsk.core

ORIENT = adsk.core.ViewOrientations
STYLE = adsk.core.VisualStyles
# probe_05_views: WireframeWithHiddenEdges draws visible edges solid and hidden real edges dashed (closest to a
# technical drawing); cylinder silhouettes are not edges, so a hole shows only in the view along its axis.
VIEWS = [  # (file name, orientation, visual style)
    ("front", ORIENT.FrontViewOrientation, STYLE.ShadedWithVisibleEdgesOnlyVisualStyle),
    ("top", ORIENT.TopViewOrientation, STYLE.ShadedWithVisibleEdgesOnlyVisualStyle),
    ("right", ORIENT.RightViewOrientation, STYLE.ShadedWithVisibleEdgesOnlyVisualStyle),
    ("iso", ORIENT.IsoTopRightViewOrientation, STYLE.ShadedWithVisibleEdgesOnlyVisualStyle),
    ("front_cizim", ORIENT.FrontViewOrientation, STYLE.WireframeWithHiddenEdgesVisualStyle),
    ("top_cizim", ORIENT.TopViewOrientation, STYLE.WireframeWithHiddenEdgesVisualStyle),
    ("right_cizim", ORIENT.RightViewOrientation, STYLE.WireframeWithHiddenEdgesVisualStyle),
]


def next_free_suffix(paths_for_suffix):
    """First suffix ('', '_v2', '_v3', ...) for which none of paths_for_suffix(suffix) exists,
    so one export set (f3d + step + views) always shares the same version."""
    n = 1
    while True:
        suffix = "" if n == 1 else f"_v{n}"
        if not any(p.exists() for p in paths_for_suffix(suffix)):
            return suffix
        n += 1


def _file_info(path, executed):
    return {"path": str(path), "executed": executed, "exists": path.exists(),
            "size": path.stat().st_size if path.exists() else 0}


def export_f3d(design, path):
    em = design.exportManager
    return _file_info(path, em.execute(em.createFusionArchiveExportOptions(str(path))))


def export_step(design, path):
    em = design.exportManager
    return _file_info(path, em.execute(em.createSTEPExportOptions(str(path))))


def save_views(app, doc, views_dir, width=1024, height=768):
    """Shaded views + drawing-style (hidden edges) orthographic views. The viewport's visual style and camera
    type are restored afterwards (probe_05_views: the user's view settings read back unchanged)."""
    doc.activate()  # the viewport belongs to the active document; doc must be ours
    vp = app.activeViewport
    original_style, original_type = vp.visualStyle, vp.camera.cameraType
    # Sketches consumed by a loft or a scale stay visible (fit points as dots in the views); hide the sketch
    # folder of our document while the pictures are taken and restore it afterwards.
    root = doc.products.itemByProductType("DesignProductType").rootComponent
    sketches_on = root.isSketchFolderLightBulbOn
    root.isSketchFolderLightBulbOn = False
    out = {}
    try:
        for name, orientation, style in VIEWS:
            vp.visualStyle = style
            cam = vp.camera
            cam.viewOrientation = orientation
            cam.cameraType = adsk.core.CameraTypes.OrthographicCameraType
            cam.isFitView = True
            cam.isSmoothTransition = False
            vp.camera = cam
            adsk.doEvents()
            path = views_dir / f"{name}.png"
            out[name] = _file_info(path, vp.saveAsImageFile(str(path), width, height))
    finally:
        root.isSketchFolderLightBulbOn = sketches_on
        vp.visualStyle = original_style
        cam = vp.camera
        cam.cameraType = original_type
        cam.isSmoothTransition = False
        vp.camera = cam
        adsk.doEvents()
    return out
