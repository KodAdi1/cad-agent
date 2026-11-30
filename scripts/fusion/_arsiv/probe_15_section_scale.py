"""Step 7.4 diagnosis — the FVS60 tip section built by the builder is 0.23 % larger than root x (185/322)^2,
the NACA test sections scale exactly. Which factor breaks similarity? TEMPORARY document, closed unsaved.

Draws the profile of a spec (fixed_geometry.profiles) with the builder's own SketchBuilder.airfoil in variants:
  A  XY plane, chord 322, LE (0, 0)          (= Kok_Kesit)
  B  XY plane, chord 185, LE (0, 0)          scale only
  C  XY plane, chord 185, LE (38, 0)         + leading-edge shift
  D  offset XY 762, chord 185, LE (0, 0)     + offset plane
  E  offset XY 762, chord 185, LE (38, 0)    (= Uc_Kesit)
  F  as E, then the fit points are read back: distance of every fit point from where the profile says it should be
Each variant reports profile area, area / (A x (c/322)^2), fully constrained, spline fit point count.

args: spec = spec path relative to the project root, profile = profile name (default MH45)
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


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    spec = json.loads((root_dir / ctx.args["spec"]).read_text(encoding="utf-8"))
    name = ctx.args.get("profile", "MH45")
    fixed = spec["fixed_geometry"]
    out = {}
    docs_before = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Kesit_Olcek"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        values = {"P_Kok": 322.0, "P_Uc": 185.0, "P_Aciklik": 762.0, "P_Kayma": 38.0}
        for k, v in values.items():
            design.userParameters.add(k, VI.createByString(f"{v} mm"), "mm", "")
        evaluate = lambda e: sx.evaluate(e, values)  # noqa: E731

        def draw(tag, plane, chord, le_u):
            pf = frames.resolve_plane(root, None, plane, evaluate, f"{tag}_Duzlem")
            sk = frames.new_sketch(root, pf)
            sb = sketcher.SketchBuilder(root, sk, pf, evaluate, fixed)
            sb.airfoil({"type": "airfoil", "profile": name, "chord": chord, "leading_edge": [le_u, "0"]})
            area = units.cm2_to_mm2(sk.profiles.item(0).areaProperties(
                adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy).area) if sk.profiles.count else None
            return sk, sb, pf, {"area_mm2": area, "fully_constrained": sk.isFullyConstrained,
                                "profiles": sk.profiles.count, "axes": sb.axes, "stats": dict(sb.stats)}

        xy = {"ref": "XY"}
        off = {"ref": "offset", "base": "XY", "distance": "P_Aciklik"}
        _, _, _, a = draw("A", xy, "P_Kok", "0")
        out["A_xy_322"] = a
        base = a["area_mm2"]
        for tag, plane, chord, le in (("B_xy_185", xy, "P_Uc", "0"), ("C_xy_185_le38", xy, "P_Uc", "P_Kayma"),
                                      ("D_off_185", off, "P_Uc", "0"), ("E_off_185_le38", off, "P_Uc", "P_Kayma")):
            sk, sb, pf, info = draw(tag[:1], plane, chord, le)
            info["ratio_to_scaled_A"] = round(info["area_mm2"] / (base * (185.0 / 322.0) ** 2), 6) if info["area_mm2"] else None
            out[tag] = info
            if tag.startswith("E"):
                pts = af.profile_points(fixed["profiles"][name])
                spline = next(sk.sketchCurves.item(i) for i in range(sk.sketchCurves.count)
                              if sk.sketchCurves.item(i).objectType.endswith("SketchFittedSpline"))
                spline = adsk.fusion.SketchFittedSpline.cast(spline)
                devs = []
                for i in range(spline.fitPoints.count):
                    g = spline.fitPoints.item(i).worldGeometry
                    want = pf.model_point(38.0 + 185.0 * pts[i][0], 185.0 * pts[i][1])
                    devs.append(round(units.cm_to_mm(g.distanceTo(want)), 6))
                out["F_fit_point_deviation_mm"] = {"max": max(devs), "worst": sorted(range(len(devs)), key=lambda i: -devs[i])[:5],
                                                   "values_worst": sorted(devs, reverse=True)[:5], "n": len(devs)}
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
