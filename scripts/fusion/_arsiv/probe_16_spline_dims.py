"""Step 7.4 diagnosis (continued) — probe_15: with the builder's dimensioned fit points the section area is not
similar under scaling (185 vs 322 chord: +0.233 %) although every fit point is exactly in place. Does the
dimensioning change the spline, or is a plain fitted spline not similar either? TEMPORARY document.

Variants on the XY plane (profile from a spec, closing line at the trailing edge):
  plain_322 / plain_185      spline + line, no dimensions
  dims_322 / dims_185        the builder's SketchBuilder.airfoil (dimensioned, fully constrained)
Reports area, area ratio 185 / (322 x (185/322)^2), and for every variant the spline's start / end tangent
direction (unit) to see whether the dimensioning re-solves the end conditions.
args: spec, profile (default MH45)
"""
import json
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import frames
from fusion import sketcher
from fusion import units
from specs import airfoil as af
from specs import expressions as sx

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    spec = json.loads((root_dir / ctx.args["spec"]).read_text(encoding="utf-8"))
    name = ctx.args.get("profile", "MH45")
    fixed = spec["fixed_geometry"]
    pts = af.profile_points(fixed["profiles"][name])
    out = {}
    docs_before = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Spline_Olcu"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        values = {"P_Kok": 322.0, "P_Uc": 185.0}
        for k, v in values.items():
            design.userParameters.add(k, VI.createByString(f"{v} mm"), "mm", "")
        evaluate = lambda e: sx.evaluate(e, values)  # noqa: E731

        def area(sk):
            return units.cm2_to_mm2(sk.profiles.item(0).areaProperties(
                adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy).area) if sk.profiles.count else None

        def tangents(sk):
            sp = next(adsk.fusion.SketchFittedSpline.cast(sk.sketchCurves.item(i)) for i in range(sk.sketchCurves.count)
                      if sk.sketchCurves.item(i).objectType.endswith("SketchFittedSpline"))
            ev = sp.geometry.evaluator
            ok, p0, p1 = ev.getParameterExtents()
            res = []
            for t in (p0, p1):
                ok, v = ev.getTangent(t)
                v.normalize()
                res.append([round(v.x, 6), round(v.y, 6)])
            return res

        def plain(chord, dx):
            sk = root.sketches.add(root.xYConstructionPlane)
            coll = adsk.core.ObjectCollection.create()
            for x, y in pts:
                coll.add(P3(units.mm_to_cm(dx + chord * x), units.mm_to_cm(chord * y), 0))
            sp = sk.sketchCurves.sketchFittedSplines.add(coll)
            sk.sketchCurves.sketchLines.addByTwoPoints(sp.startSketchPoint, sp.endSketchPoint)
            return {"area_mm2": area(sk), "tangents": tangents(sk)}

        def dims(param, offset_param):
            pf = frames.resolve_plane(root, None, {"ref": "XY"}, evaluate, "D_Duzlem")
            sk = frames.new_sketch(root, pf)
            sb = sketcher.SketchBuilder(root, sk, pf, evaluate, fixed)
            sb.airfoil({"type": "airfoil", "profile": name, "chord": param, "leading_edge": ["0", "0"]})
            return {"area_mm2": area(sk), "tangents": tangents(sk), "fully_constrained": sk.isFullyConstrained}

        out["plain_322"] = plain(322.0, 0.0)
        out["plain_185"] = plain(185.0, 400.0)
        out["dims_322"] = dims("P_Kok", None)
        out["dims_185"] = dims("P_Uc", None)
        s = (185.0 / 322.0) ** 2
        out["ratio_plain"] = round(out["plain_185"]["area_mm2"] / (out["plain_322"]["area_mm2"] * s), 6)
        out["ratio_dims"] = round(out["dims_185"]["area_mm2"] / (out["dims_322"]["area_mm2"] * s), 6)
        out["truth"] = {"root_322": 6318.666, "tip_185": 2085.605}
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
