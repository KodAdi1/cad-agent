"""Step 8.2 — Fuselage building blocks: closed spline sections with dimensioned fit points, N-section loft, point
ends, shell, plane sections. Runs inside Fusion via CadAgentBridge in a TEMPORARY document closed unsaved.

Experiments (each its own bodies, placed apart along X; one failing does not feed the next):
  a  closed fitted spline through a superellipse (n=2, ellipse), 24 fit points, each dimensioned from a fixed centre
     anchor by 'W * kx' / 'H * ky': fully constrained? one profile? area vs pi*W*H/4; edit W 50->60 (area x1.2?)
  b  superellipse n=3: area vs the analytic superellipse area
  c  loft through 5 sections (offset planes from XY), then 12 sections: health, volume, time
  d  point start (nose): sharp and point-tangent end condition; health, bbox reaches the point
  e  shell (inside, no face removed) of the 5-section loft body: health, volume
  f  plane sections of the 5-section body at the section planes: area vs the sketch profile area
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
NEW_BODY = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation


def superellipse(n, count):
    """Unit section (x, y in -0.5..0.5), counter-clockwise from the top centre, no repeated closing point."""
    pts = []
    for i in range(count):
        t = math.pi / 2 + 2 * math.pi * i / count
        c, s = math.cos(t), math.sin(t)
        x = 0.5 * math.copysign(abs(c) ** (2.0 / n), c)
        y = 0.5 * math.copysign(abs(s) ** (2.0 / n), s)
        pts.append((0.0 if abs(x) < 1e-12 else x, 0.0 if abs(y) < 1e-12 else y))
    return pts


def superellipse_area(w, h, n):
    a, b = w / 2, h / 2
    return 4 * a * b * math.gamma(1 + 1 / n) ** 2 / math.gamma(1 + 2 / n)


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
    try:
        doc.name = "Probe_Govde"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        params = design.userParameters
        feats = root.features

        def plane_at(z):
            if abs(z) < 1e-9:
                return root.xYConstructionPlane
            pi = root.constructionPlanes.createInput()
            pi.setByOffset(root.xYConstructionPlane, VI.createByString(f"{z} mm"))
            return root.constructionPlanes.add(pi)

        def section(z, cx, cy, w_e, h_e, n=2.0, count=24):
            """Closed spline section on the plane z; fit points dimensioned from a fixed centre anchor."""
            w, h = design.unitsManager.evaluateExpression(w_e, "mm"), design.unitsManager.evaluateExpression(h_e, "mm")
            w, h = units.cm_to_mm(w), units.cm_to_mm(h)
            sk = root.sketches.add(plane_at(z))
            to_sk = lambda u, v: sk.modelToSketchSpace(P3(units.mm_to_cm(u), units.mm_to_cm(v), units.mm_to_cm(z)))  # noqa: E731
            anchor = sk.sketchPoints.add(to_sk(cx, cy))
            anchor.isFixed = True
            unit = superellipse(n, count)
            coll = adsk.core.ObjectCollection.create()
            for kx, ky in unit:
                coll.add(to_sk(cx + w * kx, cy + h * ky))
            coll.add(to_sk(cx + w * unit[0][0], cy + h * unit[0][1]))   # first point again -> closed spline
            spline = sk.sketchCurves.sketchFittedSplines.add(coll)
            fit = spline.fitPoints
            gc, dims = sk.geometricConstraints, sk.sketchDimensions
            # curves first, dimensions afterwards (probe_14); sketch x/y = model X/Y on XY offset planes (checked below)
            for i, (kx, ky) in enumerate(unit):
                p = fit.item(i)
                g = p.geometry
                if abs(kx) < 1e-12:
                    gc.addVerticalPoints(anchor, p)
                else:
                    d = dims.addDistanceDimension(anchor, p, H, P3(g.x, g.y + 0.3, 0))
                    d.parameter.expression = f"{w_e} * {abs(kx):.8f}"
                if abs(ky) < 1e-12:
                    gc.addHorizontalPoints(anchor, p)
                else:
                    d = dims.addDistanceDimension(anchor, p, V, P3(g.x + 0.3, g.y, 0))
                    d.parameter.expression = f"{h_e} * {abs(ky):.8f}"
            xd = sk.xDirection
            return sk, {"fit_points": fit.count, "is_closed": spline.isClosed,
                        "fully_constrained": sk.isFullyConstrained, "profiles": sk.profiles.count,
                        "sketch_x_dir": [round(xd.x, 6), round(xd.y, 6), round(xd.z, 6)],
                        "area_mm2": round(units.cm2_to_mm2(sk.profiles.item(0).areaProperties(
                            adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy).area), 4) if sk.profiles.count else None}

        def loft(sections, solid=True):
            li = feats.loftFeatures.createInput(NEW_BODY)
            for s in sections:
                li.loftSections.add(s)
            li.isSolid = solid
            return feats.loftFeatures.add(li)

        def body_info(feat):
            b = feat.bodies.item(0)
            bb = measure.bbox_mm(b)
            return {"health": feat.healthState, "message": feat.errorOrWarningMessage, "faces": b.faces.count,
                    "volume_mm3": round(measure.volume_mm3(b), 3),
                    "bbox_min": [round(v, 3) for v in bb["min"]], "bbox_max": [round(v, 3) for v in bb["max"]]}

        for name, expr in (("Probe_W", "50 mm"), ("Probe_H", "80 mm")):
            params.add(name, VI.createByString(expr), "mm", "")

        # a -- one closed ellipse section, edit W ----------------------------------------------------------------
        def exp_a():
            sk, info = section(0, -300, 0, "Probe_W", "Probe_H", 2.0, 24)
            info["ellipse_area_mm2"] = round(math.pi * 50 * 80 / 4, 4)
            p = params.itemByName("Probe_W")
            p.expression = "60 mm"
            design.computeAll()
            a60 = units.cm2_to_mm2(sk.profiles.item(0).areaProperties(adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy).area)
            info["edit_W60_area_ratio"] = round(a60 / info["area_mm2"], 7)
            info["edit_fully_constrained"] = sk.isFullyConstrained
            p.expression = "50 mm"
            design.computeAll()
            return info
        step("a_ellipse_section", exp_a)

        # b -- superellipse n = 3 ----------------------------------------------------------------------------------
        def exp_b():
            sk, info = section(0, -200, 0, "50 mm", "80 mm", 3.0, 24)
            info["superellipse_area_mm2"] = round(superellipse_area(50, 80, 3.0), 4)
            info["ratio"] = round(info["area_mm2"] / info["superellipse_area_mm2"], 6)
            return info
        step("b_superellipse_n3", exp_b)

        # c -- loft through 5, then 12 sections ------------------------------------------------------------------
        stations5 = [(0, 30, 40, 10), (40, 50, 80, 0), (80, 58, 100, -5), (120, 52, 90, -10), (160, 35, 50, 0)]
        state = {}

        def exp_c5():
            sks, infos = [], []
            t0 = time.perf_counter()
            for z, w, h, cy in stations5:
                sk, info = section(z, 0, cy, f"{w} mm", f"{h} mm", 2.5, 24)
                sks.append(sk)
                infos.append({k: info[k] for k in ("fully_constrained", "profiles", "area_mm2", "is_closed", "fit_points")})
            t_sk = time.perf_counter() - t0
            t1 = time.perf_counter()
            f = loft([s.profiles.item(0) for s in sks])
            out = body_info(f)
            out.update({"sections": infos, "sketch_seconds": round(t_sk, 2), "loft_seconds": round(time.perf_counter() - t1, 2)})
            state["c5"] = (f, sks)
            return out
        step("c_loft_5_sections", exp_c5)

        def exp_c12():
            sks = []
            t0 = time.perf_counter()
            for i in range(12):
                z = i * 25.0
                w = 20 + 38 * math.sin(math.pi * (i + 0.5) / 12)
                h = 30 + 75 * math.sin(math.pi * (i + 0.5) / 12)
                sk, info = section(z, 300, -0.2 * z, f"{w:.3f} mm", f"{h:.3f} mm", 2.5, 24)
                sks.append(sk)
            t_sk = time.perf_counter() - t0
            t1 = time.perf_counter()
            f = loft([s.profiles.item(0) for s in sks])
            out = body_info(f)
            out.update({"all_fully_constrained": all(s.isFullyConstrained for s in sks),
                        "sketch_seconds": round(t_sk, 2), "loft_seconds": round(time.perf_counter() - t1, 2)})
            return out
        step("c_loft_12_sections", exp_c12)

        # d -- point start (nose) ----------------------------------------------------------------------------------
        def exp_d(cond):
            def run():
                x0 = 600 if cond == "sharp" else 800
                tip = root.sketches.add(plane_at(-30))
                pt = tip.sketchPoints.add(tip.modelToSketchSpace(P3(units.mm_to_cm(x0), 0, units.mm_to_cm(-30))))
                pt.isFixed = True
                sks = [section(z, x0, 0, f"{w} mm", f"{h} mm", 2.0, 24)[0] for z, w, h in ((0, 30, 40), (40, 50, 70))]
                li = feats.loftFeatures.createInput(NEW_BODY)
                first = li.loftSections.add(pt)
                for s in sks:
                    li.loftSections.add(s.profiles.item(0))
                info = {"loft_section_members": sorted(k for k in dir(first) if k.startswith("set"))}
                if cond == "tangent":
                    first.setPointTangentEndCondition(VI.createByReal(1.0))
                li.isSolid = True
                f = feats.loftFeatures.add(li)
                info.update(body_info(f))
                return info
            return run
        step("d_point_start_sharp", exp_d("sharp"))
        step("d_point_start_tangent", exp_d("tangent"))

        # e -- shell of the 5-section loft ----------------------------------------------------------------------------
        def exp_e():
            f, _ = state["c5"]
            body = f.bodies.item(0)
            v0 = measure.volume_mm3(body)
            coll = adsk.core.ObjectCollection.create()
            coll.add(body)
            si = feats.shellFeatures.createInput(coll, False)
            si.insideThickness = VI.createByString("1.2 mm")
            sh = feats.shellFeatures.add(si)
            b = sh.bodies.item(0) if sh.bodies.count else body
            return {"health": sh.healthState, "message": sh.errorOrWarningMessage, "volume_before": round(v0, 3),
                    "volume_after": round(measure.volume_mm3(b), 3), "faces": b.faces.count, "bodies": sh.bodies.count}
        step("e_shell", exp_e)

        # f -- plane sections at the section planes (before the shell was added the body was solid; measure the
        #      loft's own body: shell made it hollow, so use the 12-section body instead? keep it simple: new loft) --
        def exp_f():
            sks = [section(z, 1000, cy, f"{w} mm", f"{h} mm", 2.5, 24)[0] for z, w, h, cy in stations5]
            f = loft([s.profiles.item(0) for s in sks])
            body = f.bodies.item(0)
            tbm = adsk.fusion.TemporaryBRepManager.get()
            rows = []
            for (z, w, h, cy), sk in zip(stations5, sks):
                for dz in (0.0, 20.0):
                    zz = z + dz
                    if zz > stations5[-1][0]:
                        continue
                    wire = tbm.planeIntersection(body, adsk.core.Plane.create(P3(0, 0, units.mm_to_cm(zz)),
                                                                              adsk.core.Vector3D.create(0, 0, 1)))
                    face = tbm.createFaceFromPlanarWires([wire])
                    area = units.cm2_to_mm2(sum(face.faces.item(i).area for i in range(face.faces.count)))
                    row = {"z": zz, "plane_area_mm2": round(area, 4)}
                    if dz == 0.0:
                        sk_area = units.cm2_to_mm2(sk.profiles.item(0).areaProperties(
                            adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy).area)
                        row["sketch_area_mm2"] = round(sk_area, 4)
                        row["rel_diff"] = round(area / sk_area - 1, 7)
                    rows.append(row)
            return rows
        step("f_plane_sections", exp_f)
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count

    failed = sorted(k for k, v in x.items() if not v["ok"])
    return {"failed_experiments": failed, "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
