"""Probe 25 (Faz 9.2): why fuselage sections are slow and which constraint scheme is faster.

The real Builder builds a synthetic spec of N superellipse sections (no loft) once per variant, each in its own
owned document (isolated experiments); only SketchBuilder.section is swapped inside this job:
  A  current: every fit point dimensioned from the centre anchor (2 dims), expression bound at creation
  B  as A, but all dimensions are created first and their expressions bound afterwards
  C  left-right symmetry: axis + right-half points dimensioned, left-half points get a symmetry constraint about
     a construction line anchor -> top point (24 points: 24 dims + 11 symmetries instead of 46 dims)
  D  C + B
Measured per variant: per-section seconds (trend with the section index), dimension count, fully constrained,
width edit -> area ratio (must equal the width ratio), section areas vs A (same spline?).
args: variants (default A,B,C,D), sections (12), points (24), n (superellipse exponent, 3.0)
"""
import time

import adsk.core
import adsk.fusion

from fusion import builder
from fusion import sketcher
from fusion import units
from specs import sections as sec

ORIG = sketcher.SketchBuilder.section
ACC = adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy


def _deferred(fn):
    """Run fn(self, ent) with dimensions created now and their expressions bound at the end."""
    def section(self, ent):
        pending = []

        def dimension(p1, p2, axis, expression):
            d = self.dims.addDistanceDimension(p1, p2, sketcher.H if axis == "x" else sketcher.V,
                                               self._text_point(p1, p2, axis))
            pending.append((d, expression))
            self.stats["dimensions"] += 1
            return d
        self.dimension = dimension          # instance attribute shadows the method for this sketch only
        try:
            fn(self, ent)
        finally:
            del self.dimension
        for d, expression in pending:
            d.parameter.expression = expression
    return section


def _symmetric(self, ent):
    unit = sec.resolve(ent["profile"], self.fixed.get("sections", {}))
    cu_e, cv_e = ent["center"]
    w_e, h_e = ent["width"], ent["height"]
    cu, cv, w, h = (self.evaluate(e) for e in (cu_e, cv_e, w_e, h_e))
    coll = adsk.core.ObjectCollection.create()
    for kx, ky in unit:
        coll.add(self.sk_point(cu + w * kx, cv + h * ky))
    coll.add(self.sk_point(cu + w * unit[0][0], cv + h * unit[0][1]))
    spline = self.sketch.sketchCurves.sketchFittedSplines.add(coll)
    fit = spline.fitPoints
    anchor = self.sketch.sketchPoints.add(self.sk_point(cu, cv))
    self.place(anchor, "u", cu_e, cu)
    self.place(anchor, "v", cv_e, cv)
    mirror = {}
    for i, (kx, ky) in enumerate(unit):
        if kx < -1e-12:
            mirror[i] = next(j for j, (x, y) in enumerate(unit) if abs(x + kx) < 1e-9 and abs(y - ky) < 1e-9)
    for i, (kx, ky) in enumerate(unit):
        if i in mirror:
            continue
        p = fit.item(i)
        self.place(p, "u", sketcher._scaled("0", 0.0, w_e, kx), w * kx, base=anchor)
        self.place(p, "v", sketcher._scaled("0", 0.0, h_e, ky), h * ky, base=anchor)
    top = fit.item(next(i for i, (kx, ky) in enumerate(unit) if abs(kx) <= 1e-12 and ky > 0))
    axis = self.lines.addByTwoPoints(anchor, top)
    axis.isConstruction = True
    for i, j in mirror.items():
        self.gc.addSymmetry(fit.item(i), fit.item(j), axis)
    self.stats["spline_points"] += len(unit)
    self.stats["symmetries"] = self.stats.get("symmetries", 0) + len(mirror)


def _quarter(self, ent):
    """E: left-right and top-bottom symmetry; only the upper-right quarter is dimensioned (24 points: 13 dims)."""
    unit = sec.resolve(ent["profile"], self.fixed.get("sections", {}))
    cu_e, cv_e = ent["center"]
    w_e, h_e = ent["width"], ent["height"]
    cu, cv, w, h = (self.evaluate(e) for e in (cu_e, cv_e, w_e, h_e))
    coll = adsk.core.ObjectCollection.create()
    for kx, ky in unit:
        coll.add(self.sk_point(cu + w * kx, cv + h * ky))
    coll.add(self.sk_point(cu + w * unit[0][0], cv + h * unit[0][1]))
    spline = self.sketch.sketchCurves.sketchFittedSplines.add(coll)
    fit = spline.fitPoints
    anchor = self.sketch.sketchPoints.add(self.sk_point(cu, cv))
    self.place(anchor, "u", cu_e, cu)
    self.place(anchor, "v", cv_e, cv)
    find = lambda x, y: next(j for j, (a, b) in enumerate(unit) if abs(a - x) < 1e-9 and abs(b - y) < 1e-9)  # noqa: E731
    source = {}   # point -> (mirror axis 'v' | 'h', point it mirrors)
    for i, (kx, ky) in enumerate(unit):
        if kx < -1e-12:
            source[i] = ("v", find(-kx, ky))
        elif ky < -1e-12:
            source[i] = ("h", find(kx, -ky))
    for i, (kx, ky) in enumerate(unit):
        if i in source:
            continue
        p = fit.item(i)
        self.place(p, "u", sketcher._scaled("0", 0.0, w_e, kx), w * kx, base=anchor)
        self.place(p, "v", sketcher._scaled("0", 0.0, h_e, ky), h * ky, base=anchor)
    top = fit.item(next(i for i, (kx, ky) in enumerate(unit) if abs(kx) <= 1e-12 and ky > 0))
    right = fit.item(next(i for i, (kx, ky) in enumerate(unit) if abs(ky) <= 1e-12 and kx > 0))
    axes = {"v": self.lines.addByTwoPoints(anchor, top), "h": self.lines.addByTwoPoints(anchor, right)}
    for line in axes.values():
        line.isConstruction = True
    for i, (axis, j) in source.items():
        self.gc.addSymmetry(fit.item(i), fit.item(j), axes[axis])
    self.stats["spline_points"] += len(unit)
    self.stats["symmetries"] = self.stats.get("symmetries", 0) + len(source)


VARIANTS = {"A": ORIG, "B": _deferred(ORIG), "C": _symmetric, "D": _deferred(_symmetric), "E": _quarter}


def _spec(name, count, points, n):
    variables, features = [], []
    for i in range(1, count + 1):
        k = f"S{i:02d}"
        variables += [{"name": f"{k}_Z", "value": 20 * i, "unit": "mm", "source": "verildi"},
                      {"name": f"{k}_En", "value": 40 + i, "unit": "mm", "source": "verildi"},
                      {"name": f"{k}_Yuk", "value": 60 + 2 * i, "unit": "mm", "source": "verildi"},
                      {"name": f"{k}_Y", "value": 30, "unit": "mm", "source": "verildi"}]
        features.append({"id": f"{k}_Kesit", "type": "sketch",
                         "plane": {"ref": "offset", "base": "XY", "distance": f"{k}_Z"},
                         "entities": [{"type": "section", "profile": {"superellipse": n, "points": points},
                                       "center": ["0", f"{k}_Y"], "width": f"{k}_En", "height": f"{k}_Yuk"}]})
    return {"spec_version": "1.3", "part": {"name": name}, "variables": variables, "features": features}


def _area(sk):
    return units.cm2_to_mm2(sk.profiles.item(0).areaProperties(ACC).area)


def run_job(ctx):
    names = [v.strip() for v in ctx.args.get("variants", "A,B,C,D").split(",")]
    count, points = int(ctx.args.get("sections", 12)), int(ctx.args.get("points", 24))
    n = float(ctx.args.get("n", 3.0))
    out, ref_areas = {}, None
    try:
        for v in names:
            sketcher.SketchBuilder.section = VARIANTS[v]
            b = builder.Builder(ctx, _spec(f"Probe25_{v}", count, points, n))
            t0 = time.perf_counter()
            try:
                b.run()
            except builder.BuildError as e:
                out[v] = {"error": e.to_dict()}
                ctx.evidence[v] = out[v]
                continue
            total = time.perf_counter() - t0
            steps = [s for s in b.steps if s["step"].endswith("_Kesit")]
            secs = [s["t_s"] for s in steps]
            areas = [s["profile_areas_mm2"][0] for s in steps]
            ref_areas = ref_areas or (areas if v == "A" else None)
            # editability: widen the middle section by 10 %, the area must follow exactly, then restore
            mid = f"S{count // 2:02d}"
            sk = b.sketches[f"{mid}_Kesit"][0]
            param = b.design.userParameters.itemByName(f"{mid}_En")
            old = param.expression
            a0 = _area(sk)
            t1 = time.perf_counter()
            param.expression = f"{(40 + count // 2) * 1.1} mm"
            a1 = _area(sk)
            edit_s = time.perf_counter() - t1
            param.expression = old
            out[v] = {
                "total_s": round(total, 2), "section_s": [round(t, 2) for t in secs],
                "first3_mean_s": round(sum(secs[:3]) / 3, 2), "last3_mean_s": round(sum(secs[-3:]) / 3, 2),
                "dimensions": sum(s.get("dimensions", 0) for s in steps),
                "symmetries": sum(s.get("symmetries", 0) for s in steps),
                "fully_constrained": all(s.get("fully_constrained") for s in steps),
                "edit_area_ratio_err": round(a1 / a0 / 1.1 - 1, 9), "edit_s": round(edit_s, 2),
                "restored_area_err": round(_area(sk) / a0 - 1, 9),
                "max_area_diff_vs_A": None if ref_areas is None else
                round(max(abs(x / y - 1) for x, y in zip(areas, ref_areas)), 9),
            }
            ctx.evidence[v] = out[v]
    finally:
        sketcher.SketchBuilder.section = ORIG
    return out
