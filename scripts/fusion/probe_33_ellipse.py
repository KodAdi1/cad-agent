"""Fusion probe 33 (11-29, elips kesit): a native sketch ellipse for a {"superellipse": 2} section (SolidWorks:
probe_26). Independent experiments, each in its own owned document, closed unsaved at the end.
E1 XY sketch: sketchEllipses.add(centre, major axis point, point on the ellipse) for 40 x 20 at (10, 5); which
   members does SketchEllipse have (axis lines, radii); centre dimensioned from the projected origin (H, V); the
   major axis held horizontal; major / minor radius dimensions; isFullyConstrained; extrude 30 -> volume vs
   pi*a*b*L; side face surface type; edit major 20 -> 25, then minor 10 -> 30 (minor > major): health, volume.
E2 angled plane (XZ turned 30 deg about X): 35 x 15 at sketch (0, 7): centre aligned with the origin on one
   axis, isFullyConstrained, extrude 20 -> volume.
Usage: .venv/Scripts/python.exe scripts/fusion_run.py probe_33_ellipse [--arg only=E1]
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
H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation


def cm(mm):
    return units.mm_to_cm(mm)


def members(obj, words):
    return sorted(n for n in dir(obj) if not n.startswith("_") and any(w in n.lower() for w in words))


def ellipse_in(sk, root, cx, cy, a, b, log):
    """Ellipse in sketch coordinates (mm): centre (cx, cy), half axes a along sketch x, b along y."""
    origin = adsk.fusion.SketchPoint.cast(sk.project2([root.originConstructionPoint], True)[0])
    el = sk.sketchCurves.sketchEllipses.add(P(cm(cx), cm(cy), 0), P(cm(cx + a), cm(cy), 0), P(cm(cx), cm(cy + b), 0))
    log["members"] = members(el, ("axis", "radius", "center", "centre"))
    log["radii_mm"] = [round(units.cm_to_mm(el.majorAxisRadius), 6), round(units.cm_to_mm(el.minorAxisRadius), 6)]
    c = el.centerSketchPoint
    dims, gc = sk.sketchDimensions, sk.geometricConstraints
    out = {}
    if abs(cx) > 1e-9:
        out["cx"] = dims.addDistanceDimension(origin, c, H, P(cm(cx / 2), cm(cy - 3), 0))
    else:
        gc.addVerticalPoints(origin, c)
    if abs(cy) > 1e-9:
        out["cy"] = dims.addDistanceDimension(origin, c, V, P(cm(cx - 3), cm(cy / 2), 0))
    else:
        gc.addHorizontalPoints(origin, c)
    log["after_centre"] = sk.isFullyConstrained
    axis_line = getattr(el, "majorAxisLine", None)
    log["major_axis_line"] = axis_line is not None
    if axis_line is not None:
        gc.addHorizontal(axis_line)
    log["after_axis"] = sk.isFullyConstrained
    out["major"] = dims.addEllipseMajorRadiusDimension(el, P(cm(cx + a + 3), cm(cy + 3), 0))
    log["after_major"] = sk.isFullyConstrained
    out["minor"] = dims.addEllipseMinorRadiusDimension(el, P(cm(cx + 3), cm(cy + b + 3), 0))
    log["after_minor"] = sk.isFullyConstrained
    log["dims"] = {k: round(units.cm_to_mm(d.parameter.value), 6) for k, d in out.items()}
    log["profiles"] = sk.profiles.count
    return out


def extrude(root, sk, length_mm):
    ei = root.features.extrudeFeatures.createInput(sk.profiles.item(0), OP.NewBodyFeatureOperation)
    ei.setDistanceExtent(False, VI.createByString(f"{length_mm} mm"))
    return root.features.extrudeFeatures.add(ei)


def body_report(root, ext, a, b, length, log, key):
    body = root.bRepBodies.item(root.bRepBodies.count - 1)
    vol = measure.volume_mm3(body)
    exact = math.pi * a * b * length
    log[f"{key}.health"] = session.enum_name(adsk.fusion.FeatureHealthStates, ext.healthState)
    log[f"{key}.volume_mm3"] = round(vol, 6)
    log[f"{key}.exact_mm3"] = round(exact, 6)
    log[f"{key}.rel_pct"] = round((vol - exact) / exact * 100, 7)
    log[f"{key}.faces"] = [session.enum_name(adsk.core.SurfaceTypes, body.faces.item(i).geometry.surfaceType)
                           for i in range(body.faces.count)]


def e1(ctx):
    log = {}
    doc, design = session.new_owned_design(ctx, "Probe33_E1")
    root = design.rootComponent
    sk = root.sketches.add(root.xYConstructionPlane)
    dims = ellipse_in(sk, root, 10.0, 5.0, 20.0, 10.0, log)
    ext = extrude(root, sk, 30)
    body_report(root, ext, 20, 10, 30, log, "X1")
    dims["major"].parameter.expression = "25 mm"
    design.computeAll()
    body_report(root, ext, 25, 10, 30, log, "D1")
    log["D1.sketch_full"] = sk.isFullyConstrained
    try:
        dims["minor"].parameter.expression = "30 mm"
        design.computeAll()
        body_report(root, ext, 25, 30, 30, log, "D2")
        log["D2.radii_mm"] = [round(units.cm_to_mm(sk.sketchCurves.sketchEllipses.item(0).majorAxisRadius), 6),
                              round(units.cm_to_mm(sk.sketchCurves.sketchEllipses.item(0).minorAxisRadius), 6)]
    except Exception as e:  # noqa: BLE001
        log["D2.error"] = f"{type(e).__name__}: {str(e)[:300]}"
    return log


def e2(ctx):
    log = {}
    doc, design = session.new_owned_design(ctx, "Probe33_E2")
    root = design.rootComponent
    pi = root.constructionPlanes.createInput()
    pi.setByAngle(root.xConstructionAxis, VI.createByString("30 deg"), root.xZConstructionPlane)
    plane = root.constructionPlanes.add(pi)
    sk = root.sketches.add(plane)
    ellipse_in(sk, root, 0.0, 7.0, 17.5, 7.5, log)
    ext = extrude(root, sk, 20)
    body_report(root, ext, 17.5, 7.5, 20, log, "X2")
    return log


def run_job(ctx):
    docs_before = ctx.app.documents.count
    res = {}
    only = ctx.args.get("only")
    for name, fn in (("E1", e1), ("E2", e2)):
        if only and name not in only.split(","):
            continue
        try:
            res[name] = fn(ctx)
        except Exception:
            res[name] = {"error": traceback.format_exc()[-1200:]}
    for key in [k for k in ctx.state["owned_docs"] if k.startswith("Probe33_")]:
        session.close_owned(ctx, key)
    res["docs_before_after"] = [docs_before, ctx.app.documents.count]
    return res
