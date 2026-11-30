"""Step 8.5b — Shell by an inner loft (user decision 2026-11-15: Fusion's shell fails on the 27-section fuselage).
Can an inner section be made cheaply and parametrically by projecting the outer section's spline into a new sketch
(construction) and offsetting it inward by a parameter? Runs inside Fusion via CadAgentBridge in a TEMPORARY
document closed unsaved.

Experiments (one body):
  a  outer: two closed-spline sections (z = 0 and 40, 24 fit points dimensioned like the builder), loft new body
  b  inner sketch on the offset plane z = Probe_T: project the first outer spline, make the projection construction,
     offset it inward by Probe_T (sketch.offset), bind the offset dimension to 'Probe_T'
     -> fully constrained? one profile? area vs outer area - perimeter * t?
  c  inner sketch on the plane z = 40 (same as the outer), same steps
  d  loft cut through the two inner profiles: health, volume = outer - inner
  e  edits: Probe_T 0.5 -> 0.8, outer width 50 -> 55: does everything follow (projection is associative)?
Lengths in mm, converted with fusion.units.
"""
import math
import time

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import units

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create
H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation


def superellipse(n, count):
    pts = []
    for i in range(count):
        t = math.pi / 2 + 2 * math.pi * i / count
        c, s = math.cos(t), math.sin(t)
        c, s = (0.0 if abs(c) < 1e-12 else c), (0.0 if abs(s) < 1e-12 else s)
        pts.append((0.5 * math.copysign(abs(c) ** (2.0 / n), c), 0.5 * math.copysign(abs(s) ** (2.0 / n), s)))
    return pts


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    x = ev["exp"] = {}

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
    st = {}
    try:
        doc.name = "Probe_Ic_Kabuk"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        params = design.userParameters
        feats = root.features
        for name, expr in (("Probe_W", "50 mm"), ("Probe_H", "80 mm"), ("Probe_T", "0.5 mm")):
            params.add(name, VI.createByString(expr), "mm", "")

        def plane_at(expr):
            pi = root.constructionPlanes.createInput()
            pi.setByOffset(root.xYConstructionPlane, VI.createByString(expr))
            return root.constructionPlanes.add(pi)

        def area(sk):
            return round(units.cm2_to_mm2(sk.profiles.item(0).areaProperties(
                adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy).area), 4) if sk.profiles.count else None

        def outer(plane, z_mm, w_e, h_e):
            sk = root.sketches.add(plane)
            w = units.cm_to_mm(design.unitsManager.evaluateExpression(w_e, "mm"))
            h = units.cm_to_mm(design.unitsManager.evaluateExpression(h_e, "mm"))
            to_sk = lambda u, v: sk.modelToSketchSpace(P3(units.mm_to_cm(u), units.mm_to_cm(v), units.mm_to_cm(z_mm)))  # noqa: E731
            anchor = sk.sketchPoints.add(to_sk(0, 0))
            anchor.isFixed = True
            unit = superellipse(2.5, 24)
            coll = adsk.core.ObjectCollection.create()
            for kx, ky in unit:
                coll.add(to_sk(w * kx, h * ky))
            coll.add(to_sk(w * unit[0][0], h * unit[0][1]))
            spline = sk.sketchCurves.sketchFittedSplines.add(coll)
            gc, dims = sk.geometricConstraints, sk.sketchDimensions
            for i, (kx, ky) in enumerate(unit):
                p = spline.fitPoints.item(i)
                g = p.geometry
                if abs(kx) < 1e-12:
                    gc.addVerticalPoints(anchor, p)
                else:
                    dims.addDistanceDimension(anchor, p, H, P3(g.x, g.y + 0.3, 0)).parameter.expression = f"{w_e} * {abs(kx):.8f}"
                if abs(ky) < 1e-12:
                    gc.addHorizontalPoints(anchor, p)
                else:
                    dims.addDistanceDimension(anchor, p, V, P3(g.x + 0.3, g.y, 0)).parameter.expression = f"{h_e} * {abs(ky):.8f}"
            return sk, spline

        def exp_a():
            p0, p40 = root.xYConstructionPlane, plane_at("40 mm")
            sk0, sp0 = outer(p0, 0, "Probe_W", "Probe_H")
            sk40, sp40 = outer(p40, 40, "Probe_W * 0.8", "Probe_H * 0.7")
            li = feats.loftFeatures.createInput(adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
            li.loftSections.add(sk0.profiles.item(0))
            li.loftSections.add(sk40.profiles.item(0))
            loft = feats.loftFeatures.add(li)
            st.update(sk0=sk0, sp0=sp0, sk40=sk40, sp40=sp40, p40=p40, body=loft.bodies.item(0))
            e = sp0.geometry.evaluator     # a SketchFittedSpline has no evaluator itself (run 1)
            ok, p_lo, p_hi = e.getParameterExtents()
            ok, length = e.getLengthAtParameter(p_lo, p_hi)
            st["perimeter0_mm"] = units.cm_to_mm(length)
            return {"outer_areas": [area(sk0), area(sk40)], "fully": [sk0.isFullyConstrained, sk40.isFullyConstrained],
                    "loft_health": loft.healthState, "volume_mm3": round(measure.volume_mm3(loft.bodies.item(0)), 3),
                    "perimeter0_mm": round(st["perimeter0_mm"], 4)}
        step("a_outer_loft", exp_a)

        def inner(plane, spline, inside_pt_model):
            sk = root.sketches.add(plane)
            proj = sk.project(spline)                       # ObjectCollection of projected entities
            curves = [proj.item(i) for i in range(proj.count)]
            info = {"projected": [c.objectType.split("::")[-1] for c in curves],
                    "projection_linked": [getattr(c, "isLinked", None) for c in curves],
                    "reference": [getattr(c, "isReference", None) for c in curves]}
            for c in curves:
                try:
                    c.isConstruction = True
                except Exception as e:
                    info["construction_error"] = f"{type(e).__name__}: {e}"
            coll = adsk.core.ObjectCollection.create()
            for c in curves:
                coll.add(c)
            dims_before = sk.sketchDimensions.count
            off = sk.offset(coll, sk.modelToSketchSpace(inside_pt_model), units.mm_to_cm(0.5))
            info["offset_entities"] = [off.item(i).objectType.split("::")[-1] for i in range(off.count)] \
                if hasattr(off, "count") else [type(off).__name__]
            new_dims = [sk.sketchDimensions.item(i) for i in range(dims_before, sk.sketchDimensions.count)]
            info["new_dimensions"] = [d.objectType.split("::")[-1] for d in new_dims]
            for d in new_dims:
                d.parameter.expression = "Probe_T"
            info["dimension_expressions"] = [d.parameter.expression for d in new_dims]
            info.update({"fully_constrained": sk.isFullyConstrained, "profiles": sk.profiles.count, "area": area(sk)})
            return sk, info

        def exp_b():
            sk, info = inner(plane_at("Probe_T"), st["sp0"], P3(0, 0, units.mm_to_cm(0.5)))
            st["in0"] = sk
            outer_area = area(st["sk0"])
            info["outer_area"] = outer_area
            info["outer_minus_perimeter_t"] = round(outer_area - st["perimeter0_mm"] * 0.5 + math.pi * 0.25, 3)
            return info
        step("b_inner_first_offset_plane", exp_b)

        def exp_c():
            sk, info = inner(st["p40"], st["sp40"], P3(0, 0, units.mm_to_cm(40)))
            st["in40"] = sk
            return info
        step("c_inner_same_plane", exp_c)

        def exp_d():
            li = feats.loftFeatures.createInput(adsk.fusion.FeatureOperations.CutFeatureOperation)
            li.loftSections.add(st["in0"].profiles.item(0))
            li.loftSections.add(st["in40"].profiles.item(0))
            cut = feats.loftFeatures.add(li)
            body = st["body"]
            st["cut"] = cut
            return {"health": cut.healthState, "message": cut.errorOrWarningMessage, "bodies": root.bRepBodies.count,
                    "volume_mm3": round(measure.volume_mm3(root.bRepBodies.item(0)), 3),
                    "faces": root.bRepBodies.item(0).faces.count}
        step("d_inner_loft_cut", exp_d)

        def exp_e():
            out = {}
            for name, expr in (("Probe_T", "0.8 mm"), ("Probe_W", "55 mm")):
                p = params.itemByName(name)
                old = p.expression
                p.expression = expr
                design.computeAll()
                out[f"{name}={expr}"] = {"inner_areas": [area(st["in0"]), area(st["in40"])],
                                         "outer_area0": area(st["sk0"]),
                                         "fully": [st["in0"].isFullyConstrained, st["in40"].isFullyConstrained],
                                         "volume_mm3": round(measure.volume_mm3(root.bRepBodies.item(0)), 3),
                                         "cut_health": st["cut"].healthState}
                p.expression = old
                design.computeAll()
            out["restored_volume_mm3"] = round(measure.volume_mm3(root.bRepBodies.item(0)), 3)
            return out
        step("e_edits", exp_e)
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count
    failed = sorted(k for k, v in x.items() if not v["ok"])
    return {"failed_experiments": failed, "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
