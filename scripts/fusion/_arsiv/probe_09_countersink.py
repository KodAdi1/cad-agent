"""Step 5B.2a — Countersunk holes. Runs inside Fusion via CadAgentBridge, in a TEMPORARY document that is
closed unsaved at the end.

Answers:
  1 which hole inputs exist (holeFeatures.create*)
  2 createCountersinkInput(hole diameter, countersink diameter, angle): do string expressions with user
    parameters work, is the volume what the formula says, which model parameters does Fusion create?
  3 on which face does the countersink open (the sketch plane's face?) for a hole into the body from the
    bottom plane and for a hole from an offset plane on top
  4 edit of the countersink diameter and of the angle: volume follows; restore
  5 countersink depth equal to the plate thickness (PodRacer DXF: Ø2 hole, Ø5 circle, 90 deg, 1.5 mm plate)
  6 countersink deeper than the plate
Every experiment has its own plate (40 x 30 mm), placed 100 mm apart. Lengths in mm, converted with fusion.units.
"""
import math
import time

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import units

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create
NEW_BODY = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
POSITIVE = adsk.fusion.ExtentDirections.PositiveExtentDirection
NEGATIVE = adsk.fusion.ExtentDirections.NegativeExtentDirection
W, H = 40.0, 30.0


def removed_volume(d, cd, angle_deg, t):
    """Material removed by a through hole Ø d with a countersink Ø cd of included angle angle_deg in a plate t thick."""
    r, big = d / 2.0, cd / 2.0
    k = math.tan(math.radians(angle_deg) / 2.0)
    depth = (big - r) / k
    if depth <= t:
        return math.pi * depth / 3.0 * (big * big + big * r + r * r) + math.pi * r * r * (t - depth)
    small = big - t * k   # the cone leaves the plate before it reaches the hole diameter
    return math.pi * t / 3.0 * (big * big + big * small + small * small)


def _pt(x, y):
    return P3(units.mm_to_cm(x), units.mm_to_cm(y), 0)


def row(name, measured, expected):
    tol = measure.VOLUME_REL_TOL * expected
    return {"quantity": name, "measured": round(measured, 6), "expected": round(expected, 6),
            "ok": abs(measured - expected) <= tol}


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    x = ev["exp"] = {}
    rows = ev["rows"] = []

    def step(name, fn):
        t0 = time.perf_counter()
        try:
            x[name] = {"ok": True, "value": fn()}
        except Exception as e:
            x[name] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        x[name]["seconds"] = round(time.perf_counter() - t0, 3)
        return x[name].get("value")

    ev["docs_before"] = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Havsa"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        feats = root.features
        params = design.userParameters

        def plate(index, thickness_expr):
            """40 x 30 plate on the XZ plane at x = index * 100, extruded along the sketch normal."""
            sk = root.sketches.add(root.xZConstructionPlane)
            cx = index * 100.0
            sk.sketchCurves.sketchLines.addTwoPointRectangle(_pt(cx - W / 2, -H / 2), _pt(cx + W / 2, H / 2))
            ei = feats.extrudeFeatures.createInput(sk.profiles.item(0), NEW_BODY)
            ei.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString(thickness_expr)), POSITIVE)
            return feats.extrudeFeatures.add(ei).bodies.item(0), cx

        def countersunk(sketch, point, d_expr, cd_expr, a_expr, direction):
            hi = feats.holeFeatures.createCountersinkInput(VI.createByString(d_expr), VI.createByString(cd_expr),
                                                           VI.createByString(a_expr))
            coll = adsk.core.ObjectCollection.create()
            coll.add(point)
            hi.setPositionBySketchPoints(coll)
            hi.setAllExtent(direction)
            return feats.holeFeatures.add(hi)

        def describe(body, feat):
            cyl = [(c["axis"], c["diameter"], c["concave"], c["coverage"], c["length_mm"])
                   for c in measure.cylinder_groups(body) if c["concave"] is True]
            cones = [{k: c[k] for k in ("axis", "angle_deg", "max_diameter", "min_diameter", "range_mm", "concave")}
                     for c in measure.cone_groups(body)]
            mp = [{"name": p.name, "role": p.role, "expression": p.expression}
                  for p in (feat.parameters.item(i) for i in range(feat.parameters.count))] if hasattr(feat, "parameters") else None
            return {"health": feat.healthState, "message": feat.errorOrWarningMessage, "bbox": measure.bbox_mm(body),
                    "concave_cylinders": cyl, "cones": cones, "feature_parameters": mp}

        step("1_inputs", lambda: sorted(k for k in dir(feats.holeFeatures) if k.startswith("create")))

        def make_params():
            for name, expr, unit in (("Probe_T", "3 mm", "mm"), ("Probe_D", "3 mm", "mm"), ("Probe_CD", "6 mm", "mm"),
                                     ("Probe_A", "90 deg", "deg"), ("Probe_T2", "1.5 mm", "mm")):
                params.add(name, VI.createByString(expr), unit, "")
            return params.count
        step("0_parameters", make_params)

        # 2-4 -- from the bottom plane, parameters, edits -------------------------------------------------
        state = {}

        def from_bottom():
            body, cx = plate(0, "Probe_T")
            sk = root.sketches.add(root.xZConstructionPlane)
            pt = sk.sketchPoints.add(_pt(cx, 0))
            feat = countersunk(sk, pt, "Probe_D", "Probe_CD", "Probe_A", NEGATIVE)
            state.update(body=body, feat=feat)
            rows.append(row("2_bottom_volume_mm3", measure.volume_mm3(body), W * H * 3 - removed_volume(3, 6, 90, 3)))
            return describe(body, feat)
        step("2_from_bottom_plane", from_bottom)

        def edits():
            body = state["body"]
            out = {}
            for name, expr, d, cd, a in (("Probe_CD", "5 mm", 3, 5, 90), ("Probe_A", "82 deg", 3, 6, 82),
                                         ("Probe_D", "2 mm", 2, 6, 90)):
                p = params.itemByName(name)
                old = p.expression
                p.expression = expr
                design.computeAll()
                rows.append(row(f"4_edit_{name}_{expr.split()[0]}", measure.volume_mm3(body),
                                W * H * 3 - removed_volume(d, cd, a, 3)))
                out[name] = [{k: c[k] for k in ("angle_deg", "max_diameter", "min_diameter", "range_mm")}
                             for c in measure.cone_groups(body)]
                p.expression = old
                design.computeAll()
            rows.append(row("4_restored_volume_mm3", measure.volume_mm3(body), W * H * 3 - removed_volume(3, 6, 90, 3)))
            return out
        step("4_edits", edits)

        # 3 -- from an offset plane on the top face ------------------------------------------------------
        def from_top():
            body, cx = plate(1, "Probe_T")
            pi = root.constructionPlanes.createInput()
            pi.setByOffset(root.xZConstructionPlane, VI.createByString("Probe_T"))
            plane = root.constructionPlanes.add(pi)
            sk = root.sketches.add(plane)
            pt = sk.sketchPoints.add(sk.modelToSketchSpace(P3(units.mm_to_cm(cx), units.mm_to_cm(3.0), 0)))
            feat = countersunk(sk, pt, "Probe_D", "Probe_CD", "Probe_A", POSITIVE)
            rows.append(row("3_top_volume_mm3", measure.volume_mm3(body), W * H * 3 - removed_volume(3, 6, 90, 3)))
            return describe(body, feat)
        step("3_from_top_offset_plane", from_top)

        # 5 -- countersink depth = plate thickness -------------------------------------------------------
        def depth_equals_thickness():
            body, cx = plate(2, "Probe_T2")
            sk = root.sketches.add(root.xZConstructionPlane)
            pt = sk.sketchPoints.add(_pt(cx, 0))
            feat = countersunk(sk, pt, "2 mm", "5 mm", "90 deg", NEGATIVE)
            rows.append(row("5_depth_equals_thickness_mm3", measure.volume_mm3(body),
                            W * H * 1.5 - removed_volume(2, 5, 90, 1.5)))
            return describe(body, feat)
        step("5_depth_equals_thickness", depth_equals_thickness)

        # 6 -- countersink deeper than the plate ---------------------------------------------------------
        def deeper_than_plate():
            body, cx = plate(3, "Probe_T2")
            sk = root.sketches.add(root.xZConstructionPlane)
            pt = sk.sketchPoints.add(_pt(cx, 0))
            feat = countersunk(sk, pt, "2 mm", "6 mm", "90 deg", NEGATIVE)
            info = describe(body, feat)
            info["volume_mm3"] = round(measure.volume_mm3(body), 6)
            info["formula_truncated_cone_mm3"] = round(W * H * 1.5 - removed_volume(2, 6, 90, 1.5), 6)
            return info
        step("6_deeper_than_plate", deeper_than_plate)

        # the STEP's real countersink: Ø2 hole, Ø4, 90 deg in 1.5 mm
        def like_the_step():
            body, cx = plate(4, "Probe_T2")
            sk = root.sketches.add(root.xZConstructionPlane)
            pt = sk.sketchPoints.add(_pt(cx, 0))
            feat = countersunk(sk, pt, "2 mm", "4 mm", "90 deg", NEGATIVE)
            rows.append(row("7_like_step_mm3", measure.volume_mm3(body), W * H * 1.5 - removed_volume(2, 4, 90, 1.5)))
            return describe(body, feat)
        step("7_like_the_step", like_the_step)

        step("unbound", lambda: [{"name": p.name, "role": p.role, "expression": p.expression}
                                 for p in (design.rootComponent.modelParameters.item(i)
                                           for i in range(design.rootComponent.modelParameters.count))
                                 if p.role not in ("AlongDistance",) and "Probe_" not in p.expression])
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count

    failed = sorted(k for k, v in x.items() if not v["ok"])
    return {"failed_experiments": failed, "rows_ok": all(r["ok"] for r in rows) and bool(rows), "rows": rows,
            "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
