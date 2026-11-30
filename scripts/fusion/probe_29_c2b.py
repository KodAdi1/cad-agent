"""Faz 10 C.2b.1 probe (Fusion): taper / two-sides extrude, draft, sweep, rib. Independent experiments, each in its
own owned document (closed unsaved at the end).

E1 taper: 60x40 rectangle (corner at the origin) on XY, extrude 30 mm with taperAngle +5 / -5 deg -> which sign
   grows the profile; volume vs the prismatoid formula (mitred offset).
E2 two sides: same rectangle, setTwoSidesExtent(20 mm, 10 mm) -> which side goes along +Z.
E3 draft: 60x40x30 box (z 0..30); the 4 side faces, neutral plane = XY construction plane, 5 deg, direction not
   flipped / flipped -> volume and box (shrinks or grows going up?).
E4 sweep: circle r 5 on YZ at the origin; path on XY: line (0,0)->(50,0) + tangent arc to (80,30) (centre (50,30));
   createPath(chain) -> volume vs pi r^2 L (Pappus).
E5 rib: members of Features with rib / web; if ribFeatures exists: plate + wall corner, diagonal rib line on YZ,
   thickness 4 symmetric -> volume vs analytic.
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


def cm(mm):
    return units.mm_to_cm(mm)


def new(ctx, key):
    doc, design = session.new_owned_design(ctx, key)
    return design.rootComponent


def members(obj, word):
    return sorted(n for n in dir(obj) if word.lower() in n.lower() and not n.startswith("_"))


def info(root):
    out = {"bodies": root.bRepBodies.count}
    if root.bRepBodies.count:
        b = root.bRepBodies.item(0)
        bb = measure.bbox_mm(b)
        out.update({"volume": round(measure.volume_mm3(b), 4), "min": [round(c, 4) for c in bb["min"]],
                    "max": [round(c, 4) for c in bb["max"]]})
    return out


def rect_sketch(root, x0, y0, x1, y1, plane=None):
    sk = root.sketches.add(plane or root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(cm(x0), cm(y0), 0), P(cm(x1), cm(y1), 0))
    return sk


def box(root, x0, y0, x1, y1, h, plane=None, op=OP.NewBodyFeatureOperation):
    sk = rect_sketch(root, x0, y0, x1, y1, plane)
    return root.features.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString(f"{h} mm"), op)


def prismatoid(w, l, h, d):
    a1, a2, am = w * l, (w + 2 * d) * (l + 2 * d), (w + d) * (l + d)
    return round(h / 6 * (a1 + 4 * am + a2), 4)


def e1_taper(ctx):
    out = {}
    for deg in (5, -5):
        root = new(ctx, f"Probe29_E1_{deg}")
        sk = rect_sketch(root, 0, 0, 60, 40)
        ei = root.features.extrudeFeatures.createInput(sk.profiles.item(0), OP.NewBodyFeatureOperation)
        ext = adsk.fusion.DistanceExtentDefinition.create(VI.createByString("30 mm"))
        ei.setOneSideExtent(ext, adsk.fusion.ExtentDirections.PositiveExtentDirection, VI.createByString(f"{deg} deg"))
        f = root.features.extrudeFeatures.add(ei)
        out[f"taper_{deg}"] = dict(info(root), taper_expr=f.extentOne and f.taperAngleOne.expression)
    d = 30 * math.tan(math.radians(5))
    out["expected_grow"], out["expected_shrink"] = prismatoid(60, 40, 30, d), prismatoid(60, 40, 30, -d)
    return out


def e2_two_sides(ctx):
    root = new(ctx, "Probe29_E2")
    sk = rect_sketch(root, 0, 0, 60, 40)
    ei = root.features.extrudeFeatures.createInput(sk.profiles.item(0), OP.NewBodyFeatureOperation)
    ei.setTwoSidesExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("20 mm")),
                         adsk.fusion.DistanceExtentDefinition.create(VI.createByString("10 mm")))
    root.features.extrudeFeatures.add(ei)
    return dict(info(root), expected_volume=60 * 40 * 30)


def side_faces(body):
    out = []
    for i in range(body.faces.count):
        f = body.faces.item(i)
        g = f.geometry
        if isinstance(g, adsk.core.Plane) and abs(g.normal.z) < 1e-9:
            out.append(f)
    return out


def e3_draft(ctx):
    out = {"members": None}
    for flip in (False, True):
        root = new(ctx, f"Probe29_E3_{flip}")
        box(root, 0, 0, 60, 40, 30)
        faces = side_faces(root.bRepBodies.item(0))
        di = root.features.draftFeatures.createInput(faces, root.xYConstructionPlane, True)
        out["members"] = members(di, "")
        di.setSingleAngle(False, VI.createByString("5 deg"))
        di.isDirectionFlipped = flip
        root.features.draftFeatures.add(di)
        out[f"flip_{flip}"] = dict(info(root), side_faces=len(faces))
    d = 30 * math.tan(math.radians(5))
    out["expected_shrink_up"], out["expected_grow_up"] = prismatoid(60, 40, 30, -d), prismatoid(60, 40, 30, d)
    return out


def e4_sweep(ctx):
    root = new(ctx, "Probe29_E4")
    prof = root.sketches.add(root.yZConstructionPlane)
    prof.sketchCurves.sketchCircles.addByCenterRadius(P(0, 0, 0), cm(5))
    path_sk = root.sketches.add(root.xYConstructionPlane)
    line = path_sk.sketchCurves.sketchLines.addByTwoPoints(P(0, 0, 0), P(cm(50), 0, 0))
    path_sk.sketchCurves.sketchArcs.addByCenterStartSweep(P(cm(50), cm(30), 0), line.endSketchPoint,
                                                          math.radians(90))
    path = root.features.createPath(line, True)
    si = root.features.sweepFeatures.createInput(prof.profiles.item(0), path, OP.NewBodyFeatureOperation)
    out = {"members": members(si, "")}
    si.orientation = adsk.fusion.SweepOrientationTypes.PerpendicularOrientationType
    f = root.features.sweepFeatures.add(si)
    out.update(info(root))
    out["health"] = session.enum_name(adsk.fusion.FeatureHealthStates, f.healthState)
    out["path_curves"] = path.count
    out["expected"] = round(math.pi * 25 * (50 + math.pi / 2 * 30), 4)
    return out


def e5_rib(ctx):
    root = new(ctx, "Probe29_E5")
    out = {"features_rib": members(root.features, "rib"), "features_web": members(root.features, "web")}
    if not hasattr(root.features, "ribFeatures"):
        return out
    box(root, -50, 0, 50, 60, 10)                                                # plate z 0..10
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(cm(-50), 0, 0), P(cm(50), cm(10), 0))
    prof = min((sk.profiles.item(i) for i in range(sk.profiles.count)), key=lambda p: p.areaProperties().area)
    root.features.extrudeFeatures.addSimple(prof, VI.createByString("60 mm"), OP.JoinFeatureOperation)  # wall
    out["before"] = info(root)
    rs = root.sketches.add(root.yZConstructionPlane)
    a = rs.modelToSketchSpace(P(0, cm(10), cm(40)))
    b = rs.modelToSketchSpace(P(0, cm(40), cm(10)))
    line = rs.sketchCurves.sketchLines.addByTwoPoints(a, b)
    rf = root.features.ribFeatures
    out["rib_members"] = members(rf, "")
    out["create_input_doc"] = (rf.createInput.__doc__ or "")[:900]
    try:
        ri = rf.createInput([line], VI.createByString("4 mm"), root.bRepBodies.item(0))
        out["rib_input_members"] = members(ri, "")
        f = rf.add(ri)
        out["after"] = info(root)
        out["health"] = session.enum_name(adsk.fusion.FeatureHealthStates, f.healthState)
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    out["expected_after"] = 100 * 60 * 10 + 100 * 10 * 50 + 30 * 30 / 2 * 4
    return out


def run_job(ctx):
    docs_before = ctx.app.documents.count
    res = {}
    only = ctx.args.get("only")
    for name, fn in (("E1", e1_taper), ("E2", e2_two_sides), ("E3", e3_draft), ("E4", e4_sweep), ("E5", e5_rib)):
        if only and name not in only.split(","):
            continue
        try:
            res[name] = fn(ctx)
        except Exception:  # noqa: BLE001
            res[name] = {"error": traceback.format_exc()[-900:]}
    for key in [k for k in ctx.state["owned_docs"] if k.startswith("Probe29_")]:
        session.close_owned(ctx, key)
    res["docs_before_after"] = [docs_before, ctx.app.documents.count]
    return res
