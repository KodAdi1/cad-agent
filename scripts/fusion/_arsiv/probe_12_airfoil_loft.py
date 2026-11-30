"""Step 7.2 — Airfoil sections and loft. Runs inside Fusion via CadAgentBridge, in a TEMPORARY document that is
closed unsaved at the end. The profile is a NACA 4-digit section computed here (no file needed).

Answers:
  1 fitted spline through the profile points, every fit point placed by distance dimensions whose expressions
    are "Probe_Kok * k" (k = x/c or y/c): is the sketch fully constrained? how long does it take?
    open trailing edge (NACA 2410, finite TE thickness) closed by a line
  2 sharp trailing edge (closed TE formula): spline whose first and last fit point coincide (coincident
    constraint): one profile? fully constrained?
  3 profile area vs the dense polygon of the points; edit Probe_Kok x1.5 -> area x2.25 (similar section)
  4 a second section on an offset plane, leading edge shifted (sweep), smaller chord; loft new body:
    healthy? volume vs A_unit * L * (cr^2 + cr*ct + ct^2) / 3 (similar sections, linear interpolation)
  5 polygon with slanted edges, corners placed by dimensions: fully constrained? symmetric cut through the loft
Every experiment has its own sketches and bodies (x offsets 400 mm). Lengths in mm via fusion.units.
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
NEW_BODY = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
CUT = adsk.fusion.FeatureOperations.CutFeatureOperation
VERY_HIGH = adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy


def naca4(code="2410", n=30, closed=False):
    """Selig order: TE upper -> LE -> TE lower, unit chord, cosine spacing; LE point (0, 0) once."""
    m, p, t = int(code[0]) / 100.0, int(code[1]) / 10.0, int(code[2:]) / 100.0
    a4 = -0.1036 if closed else -0.1015
    xs = [(1 - math.cos(math.pi * i / n)) / 2 for i in range(n + 1)]   # 0 .. 1
    upper, lower = [], []
    for x in xs:
        yt = 5 * t * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 + a4 * x ** 4)
        if m and x < p:
            yc, dy = m / p ** 2 * (2 * p * x - x * x), 2 * m / p ** 2 * (p - x)
        elif m:
            yc, dy = m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x * x), 2 * m / (1 - p) ** 2 * (p - x)
        else:
            yc, dy = 0.0, 0.0
        th = math.atan(dy)
        upper.append((x - yt * math.sin(th), yc + yt * math.cos(th)))
        lower.append((x + yt * math.sin(th), yc - yt * math.cos(th)))
    pts = list(reversed(upper)) + lower[1:]
    if closed:
        pts[-1] = pts[0]   # exactly the same TE point
    return pts


def poly_area(pts):
    ring = pts if pts[0] != pts[-1] else pts[:-1]
    return abs(sum(ring[i][0] * ring[(i + 1) % len(ring)][1] - ring[(i + 1) % len(ring)][0] * ring[i][1]
                   for i in range(len(ring)))) / 2


def row(name, measured, expected, rel=measure.VOLUME_REL_TOL):
    return {"quantity": name, "measured": round(measured, 6), "expected": round(expected, 6),
            "rel_diff": round((measured - expected) / expected, 8), "ok": abs(measured - expected) <= rel * abs(expected)}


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
            import traceback
            x[name] = {"ok": False, "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-1200:]}
        x[name]["seconds"] = round(time.perf_counter() - t0, 3)
        return x[name].get("value")

    ev["docs_before"] = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Profil_Loft"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        feats = root.features
        params = design.userParameters
        for name, expr in (("Probe_Kok", "200 mm"), ("Probe_Uc", "120 mm"), ("Probe_Aciklik", "500 mm"),
                           ("Probe_Kayma", "40 mm"), ("Probe_Kesme", "30 mm")):
            params.add(name, VI.createByString(expr), "mm", "")

        def section(plane, profile_pts, chord_param, chord_mm, le_param=None, le_mm=0.0, dx=0.0, sharp=False, z_mm=0.0, defer=True):
            """Airfoil sketch: spline through scaled points, every fit point dimensioned from the projected
            origin with expressions; TE closed by a line (open TE) or a coincident constraint (sharp TE)."""
            sk = root.sketches.add(plane)
            origin = adsk.fusion.SketchPoint.cast(sk.project2([root.originConstructionPoint], True)[0])
            dims, gc = sk.sketchDimensions, sk.geometricConstraints
            pts_list = profile_pts[:-1] if sharp else profile_pts
            coll = adsk.core.ObjectCollection.create()
            for u, v in pts_list:
                coll.add(sk.modelToSketchSpace(P3(units.mm_to_cm(dx + le_mm + u * chord_mm), units.mm_to_cm(v * chord_mm), units.mm_to_cm(z_mm))))
            if sharp:
                coll.add(sk.modelToSketchSpace(P3(units.mm_to_cm(dx + le_mm + pts_list[0][0] * chord_mm),
                                                  units.mm_to_cm(pts_list[0][1] * chord_mm), units.mm_to_cm(z_mm))))
            t0 = time.perf_counter()
            spline = sk.sketchCurves.sketchFittedSplines.add(coll)
            t_spline = time.perf_counter() - t0
            fit = spline.fitPoints
            n_fit = fit.count
            if not sharp:
                sk.sketchCurves.sketchLines.addByTwoPoints(spline.startSketchPoint, spline.endSketchPoint)
            stats = {"dims": 0, "align": 0}
            t1 = time.perf_counter()
            if defer:
                sk.isComputeDeferred = True
            last = n_fit - 1 if sharp else n_fit
            for i in range(last):
                p = fit.item(i)
                u, v = pts_list[i]
                g = p.geometry
                for axis, coef in (("x", u), ("y", v)):
                    base = []
                    if axis == "x" and dx:
                        base.append(f"{dx} mm")
                    if axis == "x" and le_param:
                        base.append(le_param)
                    scaled = f"{chord_param} * {abs(coef):.8f}" if abs(coef) > 1e-12 else None
                    if not base and scaled is None:
                        (gc.addVerticalPoints if axis == "x" else gc.addHorizontalPoints)(origin, p)
                        stats["align"] += 1
                        continue
                    if not base:
                        expr = scaled            # unsigned distance; the point already lies on its side
                    elif scaled is None:
                        expr = " + ".join(base)
                    else:
                        expr = " + ".join(base) + (" + " if coef > 0 else " - ") + scaled
                    text = P3(g.x + (0.3 if axis == "y" else 0), g.y + (0.3 if axis == "x" else 0), 0)
                    d = dims.addDistanceDimension(origin, p, H if axis == "x" else V, text)
                    d.parameter.expression = expr
                    stats["dims"] += 1
            if sharp:
                gc.addCoincident(fit.item(n_fit - 1), fit.item(0))
            if defer:
                sk.isComputeDeferred = False
            t_dims = time.perf_counter() - t1
            area = units.cm2_to_mm2(sk.profiles.item(0).areaProperties(VERY_HIGH).area) if sk.profiles.count else None
            loose_curves = [{"i": k, "type": sk.sketchCurves.item(k).objectType.split("::")[-1]}
                            for k in range(sk.sketchCurves.count) if not sk.sketchCurves.item(k).isFullyConstrained]
            loose_points = []
            for k in range(sk.sketchPoints.count):
                q = sk.sketchPoints.item(k)
                if not q.isFullyConstrained:
                    gq = q.geometry
                    loose_points.append({"i": k, "at_mm": [round(units.cm_to_mm(gq.x), 4), round(units.cm_to_mm(gq.y), 4)],
                                         "is_spline_start": q == spline.startSketchPoint, "is_spline_end": q == spline.endSketchPoint,
                                         "is_fit0": q == fit.item(0), "is_fit_last": q == fit.item(n_fit - 1)})
            return sk, {"fit_points": n_fit, "profiles": sk.profiles.count, "fully_constrained": sk.isFullyConstrained,
                        "spline_fully_constrained": spline.isFullyConstrained, "dims": stats, "area_mm2": area,
                        "seconds_spline": round(t_spline, 3), "seconds_dims": round(t_dims, 3),
                        "closed_flag": spline.isClosed, "loose_curves": loose_curves, "loose_points": loose_points[:8],
                        "start_is_fit0": spline.startSketchPoint == fit.item(0)}

        open_pts = naca4("2410", 30, closed=False)
        sharp_pts = naca4("2410", 30, closed=True)
        xy = root.xYConstructionPlane
        state = {}

        def exp1():
            sk, info = section(xy, open_pts, "Probe_Kok", 200.0)
            state["root_sk"] = sk
            unit_poly = poly_area(open_pts)
            info["poly_area_mm2"] = round(unit_poly * 200.0 ** 2, 4)
            if info["area_mm2"]:
                rows.append(row("1_area_vs_dense_polygon (bilgi)", info["area_mm2"], unit_poly * 200 ** 2, rel=5e-3))
            state["root_area"] = info["area_mm2"]
            return info
        step("1_open_te_section", exp1)

        def exp2():
            # sharp TE handled like an open one: the duplicate closing point is dropped, a line closes the TE
            sk, info = section(xy, sharp_pts[:-1], "Probe_Kok", 200.0, dx=400.0)
            return info
        step("2_sharp_te_section", exp2)

        def exp3():
            p = params.itemByName("Probe_Kok")
            p.expression = "300 mm"
            design.computeAll()
            sk = state["root_sk"]
            a = units.cm2_to_mm2(sk.profiles.item(0).areaProperties(VERY_HIGH).area)
            rows.append(row("3_area_after_chord_x1.5", a, state["root_area"] * 2.25))
            info = {"fully_constrained_after": sk.isFullyConstrained, "area_mm2": a}
            p.expression = "200 mm"
            design.computeAll()
            rows.append(row("3_area_restored", units.cm2_to_mm2(sk.profiles.item(0).areaProperties(VERY_HIGH).area), state["root_area"]))
            return info
        step("3_chord_edit", exp3)

        def exp4():
            pi = root.constructionPlanes.createInput()
            pi.setByOffset(xy, VI.createByString("Probe_Aciklik"))
            tip_plane = root.constructionPlanes.add(pi)
            sk_tip, info = section(tip_plane, open_pts, "Probe_Uc", 120.0, le_param="Probe_Kayma", le_mm=40.0, z_mm=500.0)
            li = feats.loftFeatures.createInput(NEW_BODY)
            li.loftSections.add(state["root_sk"].profiles.item(0))
            li.loftSections.add(sk_tip.profiles.item(0))
            loft = feats.loftFeatures.add(li)
            body = loft.bodies.item(0)
            state["loft_body"] = body
            a_unit = state["root_area"] / 200.0 ** 2
            want = a_unit * 500.0 * (200 ** 2 + 200 * 120 + 120 ** 2) / 3
            rows.append(row("4_loft_volume_vs_similar_sections", measure.volume_mm3(body), want))
            info.update(loft_health=loft.healthState, loft_message=loft.errorOrWarningMessage,
                        bbox=measure.bbox_mm(body), faces=body.faces.count,
                        model_params=[{"name": q.name, "role": q.role, "expression": q.expression}
                                      for q in (loft.parameters.item(i) for i in range(loft.parameters.count))]
                        if hasattr(loft, "parameters") else None)
            # edit the tip chord: loft follows
            p = params.itemByName("Probe_Uc")
            p.expression = "150 mm"
            design.computeAll()
            want2 = a_unit * 500.0 * (200 ** 2 + 200 * 150 + 150 ** 2) / 3
            rows.append(row("4_loft_volume_tip_150", measure.volume_mm3(body), want2))
            p.expression = "120 mm"
            design.computeAll()
            info["tip_fully_constrained_after_edit"] = sk_tip.isFullyConstrained
            return info
        step("4_loft", exp4)

        def exp5():
            body = state["loft_body"]
            v0 = measure.volume_mm3(body)
            sk = root.sketches.add(root.xZConstructionPlane)   # top view: sketch x = +X, model z = -sketch y
            origin = adsk.fusion.SketchPoint.cast(sk.project2([root.originConstructionPoint], True)[0])
            corners = [("Probe_Kok - Probe_Kesme", 170.0, 0.0, None), ("Probe_Kok * 2", 400.0, 0.0, None),
                       ("Probe_Kok * 2", 400.0, 500.0, "Probe_Aciklik"),
                       ("Probe_Kayma + Probe_Uc - Probe_Kesme", 130.0, 500.0, "Probe_Aciklik")]
            lines = []
            geo = [sk.modelToSketchSpace(P3(units.mm_to_cm(xv), 0, units.mm_to_cm(zv))) for _, xv, zv, _ in corners]
            for i in range(4):
                start = lines[-1].endSketchPoint if lines else geo[0]
                end = lines[0].startSketchPoint if i == 3 else geo[i + 1]
                lines.append(sk.sketchCurves.sketchLines.addByTwoPoints(start, end))
            pts = []
            for k, (xe, xv, zv, ze) in enumerate(corners):
                sp = lines[k].startSketchPoint
                g = sp.geometry
                d = sk.sketchDimensions.addDistanceDimension(origin, sp, H, P3(g.x, g.y + 0.3, 0))
                d.parameter.expression = xe
                if ze:
                    d = sk.sketchDimensions.addDistanceDimension(origin, sp, V, P3(g.x + 0.3, g.y, 0))
                    d.parameter.expression = ze
                else:
                    sk.geometricConstraints.addHorizontalPoints(origin, sp)
                pts.append(sp)
            info = {"fully_constrained": sk.isFullyConstrained, "profiles": sk.profiles.count}
            ci = feats.extrudeFeatures.createInput(sk.profiles.item(0), CUT)
            ci.setSymmetricExtent(VI.createByString("Probe_Kok"), True)
            cut = feats.extrudeFeatures.add(ci)
            info.update(cut_health=cut.healthState, volume_before=round(v0, 3),
                        volume_after=round(measure.volume_mm3(body), 3), bbox_after=measure.bbox_mm(body))
            return info
        step("5_slanted_polygon_cut", exp5)
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count

    failed = sorted(k for k, v in x.items() if not v["ok"])
    return {"failed_experiments": failed, "rows": rows, "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
