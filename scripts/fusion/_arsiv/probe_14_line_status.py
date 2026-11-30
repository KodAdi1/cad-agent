"""Step 7.2 diagnosis — a line between two fully constrained points reports isFullyConstrained = False (probe_12).
Which way of building it gives a fully constrained line? TEMPORARY document, closed unsaved.

Variants (each in its own sketch on the XY plane; points dimensioned from the projected origin by expressions):
  A  sketchPoints.add(p1), (p2) dimensioned, then lines.addByTwoPoints(p1, p2)
  B  lines.addByTwoPoints(Point3D, Point3D), then the line's own endpoints dimensioned
  C  as A, status read again after design.computeAll()
  D  as A, plus an explicit coincident constraint between each line end and its point
  E  fitted spline through 3 dimensioned fit points + closing line between spline start/end (the airfoil case)
Reports for every variant: line.isFullyConstrained, its endpoints' status, whether the endpoints are the
same objects as the dimensioned points, constraint types in the sketch, sketch.isFullyConstrained.
"""
import adsk.core
import adsk.fusion

from fusion import units

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create
H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation


def run_job(ctx):
    app = ctx.app
    out = {}
    docs_before = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Cizgi"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        design.userParameters.add("Probe_L", VI.createByString("10 mm"), "mm", "")

        def new_sketch():
            sk = root.sketches.add(root.xYConstructionPlane)
            origin = adsk.fusion.SketchPoint.cast(sk.project2([root.originConstructionPoint], True)[0])
            return sk, origin

        def dim(sk, origin, p, axis, expr):
            g = p.geometry
            d = sk.sketchDimensions.addDistanceDimension(origin, p, H if axis == "x" else V,
                                                         P3(g.x + 0.2, g.y + 0.2, 0))
            d.parameter.expression = expr

        def place(sk, origin, p, xe, ye):
            dim(sk, origin, p, "x", xe)
            dim(sk, origin, p, "y", ye)

        def report(sk, line, pts):
            return {"line_full": line.isFullyConstrained,
                    "line_ends_full": [line.startSketchPoint.isFullyConstrained, line.endSketchPoint.isFullyConstrained],
                    "ends_are_points": [line.startSketchPoint == pts[0], line.endSketchPoint == pts[1]],
                    "points_full": [q.isFullyConstrained for q in pts],
                    "constraints": sorted({sk.geometricConstraints.item(i).objectType.split("::")[-1]
                                           for i in range(sk.geometricConstraints.count)}),
                    "sketch_full": sk.isFullyConstrained, "sketch_points": sk.sketchPoints.count}

        def a(recompute=False, coincident=False):
            sk, o = new_sketch()
            p1 = sk.sketchPoints.add(P3(units.mm_to_cm(10), units.mm_to_cm(5), 0))
            p2 = sk.sketchPoints.add(P3(units.mm_to_cm(30), units.mm_to_cm(15), 0))
            place(sk, o, p1, "Probe_L", "Probe_L / 2")
            place(sk, o, p2, "Probe_L * 3", "Probe_L * 1.5")
            ln = sk.sketchCurves.sketchLines.addByTwoPoints(p1, p2)
            if coincident:
                for end, p in ((ln.startSketchPoint, p1), (ln.endSketchPoint, p2)):
                    if end != p:
                        sk.geometricConstraints.addCoincident(end, p)
            before = report(sk, ln, [p1, p2])
            if recompute:
                design.computeAll()
                return {"before": before, "after_computeAll": report(sk, ln, [p1, p2])}
            return before

        def b():
            sk, o = new_sketch()
            ln = sk.sketchCurves.sketchLines.addByTwoPoints(P3(units.mm_to_cm(10), units.mm_to_cm(5), 0),
                                                            P3(units.mm_to_cm(30), units.mm_to_cm(15), 0))
            place(sk, o, ln.startSketchPoint, "Probe_L", "Probe_L / 2")
            place(sk, o, ln.endSketchPoint, "Probe_L * 3", "Probe_L * 1.5")
            return report(sk, ln, [ln.startSketchPoint, ln.endSketchPoint])

        def e():
            sk, o = new_sketch()
            coll = adsk.core.ObjectCollection.create()
            for xv, yv in ((30, 1), (0, 5), (30, -1)):
                coll.add(P3(units.mm_to_cm(xv), units.mm_to_cm(yv), 0))
            sp = sk.sketchCurves.sketchFittedSplines.add(coll)
            fits = [sp.fitPoints.item(i) for i in range(sp.fitPoints.count)]
            place(sk, o, fits[0], "Probe_L * 3", "Probe_L / 10")
            dim(sk, o, fits[1], "y", "Probe_L / 2")
            sk.geometricConstraints.addVerticalPoints(o, fits[1])
            place(sk, o, fits[2], "Probe_L * 3", "Probe_L / 10")
            ln = sk.sketchCurves.sketchLines.addByTwoPoints(sp.startSketchPoint, sp.endSketchPoint)
            r = report(sk, ln, [sp.startSketchPoint, sp.endSketchPoint])
            r["spline_full"] = sp.isFullyConstrained
            r["profiles"] = sk.profiles.count
            design.computeAll()
            r["after_computeAll"] = {"line_full": ln.isFullyConstrained, "sketch_full": sk.isFullyConstrained}
            return r

        for name, fn in (("A_points_then_line", lambda: a()), ("B_line_then_dims", b),
                         ("C_points_then_line_recompute", lambda: a(recompute=True)),
                         ("D_points_line_coincident", lambda: a(coincident=True)), ("E_spline_closing_line", e)):
            try:
                out[name] = fn()
            except Exception as ex:
                out[name] = {"error": f"{type(ex).__name__}: {ex}"}
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
