"""Step 7.4 — The full parametric design of an exactly-scaled airfoil section, before it goes into the builder.
TEMPORARY document, closed unsaved.

Per section sketch:
  - a leading-edge anchor point, dimensioned from the projected origin (u = LE expression, v aligned)
  - the spline drawn at the reference chord P_Ref; every fit point dimensioned FROM THE ANCHOR by 'P_Ref * k'
    (curves first, dimensions afterwards; probe_14) -> the shape is fixed at the reference chord and moves
    with the anchor
  - ScaleFeature on the sketch about the anchor, factor 'Chord / P_Ref' (probe_17: sketches can be scaled)
Then a loft between the two scaled profiles.
Checks: fully constrained, tip/root area ratio / (185/322)^2 (1 = exact copies), unbound model parameters,
edits P_Uc 200, P_Kayma 50, P_Kok 300 (areas and loft follow), restore.
args: spec, profile (default MH45), ref (default 100)
"""
import json
import time
import traceback
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import units
from specs import airfoil as af

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create
H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation
VH = adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy
NEW_BODY = adsk.fusion.FeatureOperations.NewBodyFeatureOperation


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    spec = json.loads((root_dir / ctx.args["spec"]).read_text(encoding="utf-8"))
    pts = af.profile_points(spec["fixed_geometry"]["profiles"][ctx.args.get("profile", "MH45")])
    ref = float(ctx.args.get("ref", "100"))
    out = {}
    docs_before = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Parametrik_Kesit"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        feats = root.features
        params = design.userParameters
        for k, v in (("P_Ref", ref), ("P_Kok", 322.0), ("P_Uc", 185.0), ("P_Aciklik", 762.0), ("P_Kayma", 38.0)):
            params.add(k, VI.createByString(f"{v} mm"), "mm", "")

        def section(plane, z, le_expr, le_mm, chord_expr):
            t0 = time.perf_counter()
            sk = root.sketches.add(plane)
            origin = adsk.fusion.SketchPoint.cast(sk.project2([root.originConstructionPoint], True)[0])
            to_sk = lambda u, v: sk.modelToSketchSpace(P3(units.mm_to_cm(u), units.mm_to_cm(v), units.mm_to_cm(z)))  # noqa: E731
            coll = adsk.core.ObjectCollection.create()
            for x, y in pts:
                coll.add(to_sk(le_mm + ref * x, ref * y))
            sp = sk.sketchCurves.sketchFittedSplines.add(coll)
            sk.sketchCurves.sketchLines.addByTwoPoints(sp.startSketchPoint, sp.endSketchPoint)
            anchor = sk.sketchPoints.add(to_sk(le_mm, 0.0))
            dims, gc = sk.sketchDimensions, sk.geometricConstraints

            def dim(a, b, axis, expr):
                g = b.geometry
                d = dims.addDistanceDimension(a, b, H if axis == "x" else V, P3(g.x + 0.2, g.y + 0.2, 0))
                d.parameter.expression = expr

            if le_expr:
                dim(origin, anchor, "x", le_expr)
            else:
                gc.addVerticalPoints(origin, anchor)
            gc.addHorizontalPoints(origin, anchor)
            for i, (x, y) in enumerate(pts):
                p = sp.fitPoints.item(i)
                for axis, k in (("x", x), ("y", y)):
                    if abs(k) < 1e-12:
                        (gc.addVerticalPoints if axis == "x" else gc.addHorizontalPoints)(anchor, p)
                    else:
                        dim(anchor, p, axis, f"P_Ref * {abs(k):.8f}")
            fc_before = sk.isFullyConstrained
            coll = adsk.core.ObjectCollection.create()
            coll.add(sk)
            sc = feats.scaleFeatures.add(feats.scaleFeatures.createInput(coll, anchor, VI.createByString(f"{chord_expr} / P_Ref")))
            factor_before = sc.scaleFactor.expression if sc.scaleFactor else None
            sc.scaleFactor.expression = f"{chord_expr} / P_Ref"   # createByString kept only the value (run 1)
            design.computeAll()
            area = units.cm2_to_mm2(sk.profiles.item(0).areaProperties(VH).area)
            return sk, sc, {"fully_constrained_before_scale": fc_before, "fully_constrained_after": sk.isFullyConstrained,
                            "scale_health": sc.healthState, "profiles": sk.profiles.count, "area": round(area, 6),
                            "factor_expression_before": factor_before, "factor_expression": sc.scaleFactor.expression,
                            "seconds": round(time.perf_counter() - t0, 2)}

        try:
            sk_r, sc_r, out["root"] = section(root.xYConstructionPlane, 0.0, None, 0.0, "P_Kok")
            pi = root.constructionPlanes.createInput()
            pi.setByOffset(root.xYConstructionPlane, VI.createByString("P_Aciklik"))
            sk_t, sc_t, out["tip"] = section(root.constructionPlanes.add(pi), 762.0, "P_Kayma", 38.0, "P_Uc")
            out["tip_root_ratio_over_similar"] = round(out["tip"]["area"] / out["root"]["area"] / (185 / 322) ** 2, 9)
            li = feats.loftFeatures.createInput(NEW_BODY)
            li.loftSections.add(sk_r.profiles.item(0))
            li.loftSections.add(sk_t.profiles.item(0))
            loft = feats.loftFeatures.add(li)
            body = loft.bodies.item(0)

            def snap():
                design.computeAll()
                bb = body.boundingBox
                return {"volume": round(units.cm3_to_mm3(body.getPhysicalProperties(VH).volume), 3),
                        "root_area": round(units.cm2_to_mm2(sk_r.profiles.item(0).areaProperties(VH).area), 6),
                        "tip_area": round(units.cm2_to_mm2(sk_t.profiles.item(0).areaProperties(VH).area), 6),
                        "bbox_min": [round(units.cm_to_mm(v), 4) for v in (bb.minPoint.x, bb.minPoint.y, bb.minPoint.z)],
                        "bbox_max": [round(units.cm_to_mm(v), 4) for v in (bb.maxPoint.x, bb.maxPoint.y, bb.maxPoint.z)],
                        "healthy": all(design.timeline.item(i).healthState == 0 for i in range(design.timeline.count)),
                        "fully_constrained": [sk_r.isFullyConstrained, sk_t.isFullyConstrained]}
            out["loft"] = dict(snap(), health=loft.healthState)
            for name, expr in (("P_Uc", "200 mm"), ("P_Kayma", "50 mm"), ("P_Kok", "300 mm")):
                p = params.itemByName(name)
                old = p.expression
                p.expression = expr
                out[f"edit_{name}"] = snap()
                p.expression = old
            out["restored"] = snap()
            mp = design.rootComponent.modelParameters
            user = {params.item(i).name for i in range(params.count)}
            out["unbound_model_parameters"] = [
                {"name": q.name, "role": q.role, "expression": q.expression}
                for q in (mp.item(i) for i in range(mp.count))
                if not any(u in q.expression for u in user) and abs(q.value) > 1e-12][:10]
        except Exception as e:
            out["error"] = f"{type(e).__name__}: {e}"
            out["traceback"] = traceback.format_exc()[-1200:]
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
