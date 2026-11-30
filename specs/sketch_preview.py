"""Offline preview of a part spec for the approval gate (11-29): a three-view wireframe of the features with every
dimension the CAD will get placed where it measures; the UI shows a dimension (orange) while its value is hovered in
the gate table. Pure Python + Pillow (PNG only); no CAD. Drawing labels are English (UI text); notes as written.

Dimension rule = what the builders do (fusion/sketcher.py SketchBuilder.place, same in sw/sketcher.py): a positioned
point gets a horizontal (u) and a vertical (v) distance from the sketch origin, except a zero coordinate (alignment
constraint, no dimension); a negative coordinate is dimensioned by its magnitude (expressions.negate). Sizes: circle
diameter, rectangle width + height (+ corner radius), slot width (diameter) + length, profile arc radius,
polyline_closed: each line's constant coordinate. Sections and airfoils are shown with their overall width / height
(chord); the builders dimension their fit points instead (not counted, see Dim.counted). User decision 11-29: no
separate sketch drawings, only the overview.

build(spec, overrides) -> Preview; to_json(preview) for the UI, write_png(preview, folder) for the CLI.
"""
import math
import re
from xml.sax.saxutils import escape, quoteattr

from specs import airfoil as af
from specs import expressions as sx
from specs import geometry as g
from specs import loops as lp
from specs import profiles as pf
from specs import sections as sec

ZERO = 1e-9          # same as the builders' zero coordinate (no dimension, alignment)
FONT = 12            # px
ARROW = 7            # px
VIEW_SIZE = 250      # px, largest extent of the overview's views
VIEW_TOP = 58        # px from the view title to its drawing (room for the labels above it)
LABEL_GAP = 12       # px between a view's drawing and a dimension label outside it
ROW = FONT + 4       # px between label rows: labels that can light together never overlap (11-29, "12550")
MARK_R = 5           # px, ring around an edge / face point (fillet, chamfer, draft)
CHAR_W = 0.6 * FONT  # estimated text width per character (layout only)
COLOURS = {"geo": "#1f2937", "aux": "#9ca3af", "dim": "#2563eb", "ext": "#93c5fd", "text": "#1e3a8a",
           "head": "#111827", "body": "#1f2937", "cut": "#dc2626", "hole": "#7c3aed", "path": "#059669",
           "note": "#6b7280", "odim": "#ea580c"}
VIEW_AXES = {"XY": ("+X", "+Y"), "XZ": ("+X", "-Z"), "YZ": ("-Z", "+Y")}
OVERVIEW = (("Front (XY)", "XY"), ("Top (XZ)", "XZ"), ("Right (YZ)", "YZ"))


def fmt(x):
    s = f"{x:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "", "-") else s


def short(expr, limit=26):
    e = str(expr).strip()
    return e if len(e) <= limit else e[:limit - 3] + "..."


def label(expr, value, unit="mm"):
    """'Kol_Kalinlik = 15' (a bare number: just the value); degrees get a degree sign."""
    e = str(expr).strip()
    v = fmt(value) + ("°" if unit == "deg" else "")
    try:
        bare = sx.is_bare_number(e)
    except sx.ExprError:
        bare = False
    return v if bare else f"{short(e)} = {v}"


def magnitude_label(expr, value, unit="mm"):
    """label() by magnitude, as the builders dimension a negative coordinate (expressions.negate):
    '-Sirt_Egim' at -5 deg -> 'Sirt_Egim = 5°' (11-29, user)."""
    e = str(expr).strip()
    return label(sx.negate(e), -value, unit) if value < 0 else label(e, value, unit)


class Context:
    """Variable values (with the gate's overrides), dependencies and notes."""

    def __init__(self, spec, overrides):
        variables = []
        for v in spec["variables"]:
            if v["name"] in overrides and "value" in v:
                v = dict(v, value=float(overrides[v["name"]]))
            variables.append(v)
        self.values, errors = sx.resolve_variables(variables)
        self.problems = [f"{getattr(e, 'name', '?')}: {e}" for e in errors]
        self.derived = {v["name"]: v["expr"] for v in spec["variables"] if "expr" in v}
        self.notes = {v["name"]: v.get("note") or "" for v in spec["variables"]}
        self.fixed = spec.get("fixed_geometry", {})

    def ev(self, expr):
        return sx.evaluate(str(expr), self.values)

    def names(self, expr):
        try:
            return {n for n in sx.names(str(expr)) if n in self.values or n in self.derived}
        except sx.ExprError:
            return set()

    def deps(self, *exprs):
        """Variables an expression depends on, derived ones expanded down to the given values (hovering a value
        highlights every dimension it moves)."""
        out, todo = set(), []
        for e in exprs:
            todo += list(self.names(e))
        while todo:
            n = todo.pop()
            if n in out:
                continue
            out.add(n)
            if n in self.derived:
                todo += list(self.names(self.derived[n]))
        return sorted(out)

    def title(self, what, expr, value, unit="mm"):
        lines = [what, f"{str(expr).strip()} = {fmt(value)}{'°' if unit == 'deg' else (' mm' if unit == 'mm' else '')}"]
        for n in sorted(self.names(expr)):
            if self.notes.get(n):
                lines.append(f"{n}: {self.notes[n]}")
        return "\n".join(lines)


class Dim:
    """kind 'h' / 'v': linear, a -> b (sketch mm); 'dia' / 'rad': a = centre, b = point on the curve (leader start)."""

    def __init__(self, kind, a, b, expr, value, what, ctx, counted=True, unit="mm"):
        self.kind, self.a, self.b = kind, tuple(a), tuple(b)
        self.value = value
        self.expr = str(expr).strip()
        prefix = {"dia": "Ø ", "rad": "R "}.get(kind, "")
        self.label = prefix + label(self.expr, value, unit)
        self.title = ctx.title(what, self.expr, value, unit)
        self.vars = sorted(ctx.names(self.expr))   # only the names written in it (11-29: no derived chains)
        self.counted = counted   # True: the builders put exactly this dimension in the sketch


class ODim:
    """A dimension of the overview, shown (orange) while one of its variables is hovered: 3D polylines + label;
    marks: 3D points drawn as small rings (the edges of a fillet / chamfer, the faces of a draft)."""

    def __init__(self, vars_, label_, title, lines, arrows=True, marks=()):
        self.vars, self.label, self.title = sorted(vars_), label_, title
        self.lines = [[tuple(p) for p in line] for line in lines]
        self.arrows = arrows
        self.marks = [tuple(p) for p in marks]


def circle_pts(cu, cv, r, n=64):
    return [(cu + r * math.cos(2 * math.pi * k / n), cv + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _smooth(pts, closed, n=6):
    """Catmull-Rom through fit points (how a fitted spline looks)."""
    m = len(pts)
    if m < 3:
        return list(pts)
    out = []
    for i in range(m if closed else m - 1):
        p0 = pts[(i - 1) % m] if closed else pts[max(i - 1, 0)]
        p1, p2 = pts[i], pts[(i + 1) % m]
        p3 = pts[(i + 2) % m] if closed else pts[min(i + 2, m - 1)]
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * (2 * p1[j] + (p2[j] - p0[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                                    + (3 * p1[j] - p0[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in range(2)))
    if not closed:
        out.append(pts[-1])
    return out


def _extremes(pts):
    return [min(pts, key=lambda p: p[0]), max(pts, key=lambda p: p[0]),
            min(pts, key=lambda p: p[1]), max(pts, key=lambda p: p[1])]


class SketchGeo:
    def __init__(self):
        self.polys = []   # (points mm, closed, key points for the wireframe)
        self.marks = []   # points drawn as small crosses
        self.dims = []
        self.notes = []
        self.native_ellipse = False   # 11-29: the sketch is no loft section ({"superellipse": 2} -> CAD ellipse)


def entity(ent, ctx, out):
    """Geometry and dimensions of one sketch entity into out (SketchGeo)."""
    t = ent["type"]
    ev = ctx.ev

    def place(p, coord, expr, value, what, counted=True):
        if abs(value) <= ZERO:
            return
        e = sx.negate(str(expr)) if value < 0 else str(expr)
        axis = "horizontal" if coord == "u" else "vertical"
        out.dims.append(Dim("h" if coord == "u" else "v", (0.0, 0.0), p, e, abs(value),
                            f"{what}: {axis} distance from the sketch origin", ctx, counted))

    if t == "circle":
        cu, cv, d = ev(ent["center"][0]), ev(ent["center"][1]), ev(ent["diameter"])
        r = d / 2
        out.polys.append((circle_pts(cu, cv, r), True, [(cu - r, cv), (cu + r, cv), (cu, cv - r), (cu, cv + r)]))
        place((cu, cv), "u", ent["center"][0], cu, "circle centre")
        place((cu, cv), "v", ent["center"][1], cv, "circle centre")
        out.dims.append(Dim("dia", (cu, cv), (cu + r * 0.7071, cv + r * 0.7071), ent["diameter"], d, "circle diameter", ctx))
    elif t in ("rectangle_center", "rectangle_corner"):
        w, h = ev(ent["width"]), ev(ent["height"])
        key = "center" if t == "rectangle_center" else "corner"
        ru, rv = ev(ent[key][0]), ev(ent[key][1])
        u0, v0 = (ru - w / 2, rv - h / 2) if key == "center" else (ru, rv)
        loop = pf.entity_loop(ent, ev)[0] if "corner_radius" in ent else pf.closed_loop(ent, ev)
        corners = [(u0, v0), (u0 + w, v0), (u0 + w, v0 + h), (u0, v0 + h)]
        out.polys.append((lp.flatten(loop, 0.02), True, corners))
        out.dims.append(Dim("h", (u0, v0), (u0 + w, v0), ent["width"], w, "rectangle width (along u)", ctx))
        out.dims.append(Dim("v", (u0 + w, v0), (u0 + w, v0 + h), ent["height"], h, "rectangle height (along v)", ctx))
        if key == "center":
            out.marks.append((ru, rv))
        place((ru, rv), "u", ent[key][0], ru, f"rectangle {key}")
        place((ru, rv), "v", ent[key][1], rv, f"rectangle {key}")
        if "corner_radius" in ent:
            r = ev(ent["corner_radius"])
            c = (u0 + r, v0 + r)
            out.dims.append(Dim("rad", c, (c[0] - r * 0.7071, c[1] - r * 0.7071), ent["corner_radius"], r,
                                "corner radius (all four corners)", ctx))
    elif t == "slot":
        cu, cv = ev(ent["center"][0]), ev(ent["center"][1])
        length, width = ev(ent["length"]), ev(ent["width"])
        o = ent.get("orientation", "u")
        loop, problems = pf.entity_loop(ent, ev)
        if loop is None:
            raise ValueError(f"slot: {problems}")
        a = (1, 0) if o == "u" else (0, 1)
        c1 = (cu - a[0] * length / 2, cv - a[1] * length / 2)
        c2 = (cu + a[0] * length / 2, cv + a[1] * length / 2)
        out.polys.append((lp.flatten(loop, 0.02), True, [p0 for p0, _, _ in lp.edges(loop)]))
        out.marks += [c1, c2]
        out.dims.append(Dim("h" if o == "u" else "v", c1, c2, ent["length"], length, "slot length (centre to centre)", ctx))
        r = width / 2
        out.dims.append(Dim("dia", c2, (c2[0] + r * 0.7071, c2[1] + r * 0.7071), ent["width"], width,
                            "slot width (end arc diameter)", ctx))
        place((cu, cv), "u", ent["center"][0], cu, "slot centre")
        place((cu, cv), "v", ent["center"][1], cv, "slot centre")
    elif t == "profile":
        loop, problems = pf.entity_loop(ent, ev)
        if loop is None:
            raise ValueError(f"profile: {problems}")
        is_open = pf.is_open(ent)
        es = lp.edges(loop)
        pts = lp.flatten(loop, 0.02)
        if is_open:
            pts.append(es[-1][1])
        out.polys.append((pts, not is_open, [p0 for p0, _, _ in es] + ([es[-1][1]] if is_open else [])))
        segs = ent["segments"]
        exprs = [ent["start"]] + [s[1:3] for s in segs[:-1]]
        for k, (p0, _, _) in enumerate(es):
            place(p0, "u", exprs[k][0], p0[0], f"profile point {k}")
            place(p0, "v", exprs[k][1], p0[1], f"profile point {k}")
        if is_open:
            p1 = es[-1][1]
            place(p1, "u", segs[-1][1], p1[0], f"profile end point {len(es)}")
            place(p1, "v", segs[-1][2], p1[1], f"profile end point {len(es)}")
        for k, s in enumerate(segs):
            if s[0] == "arc":
                p0, p1, bulge = es[k]
                c, r, _, _ = lp.arc_geometry(p0, p1, bulge)
                out.dims.append(Dim("rad", c, lp.arc_mid(p0, p1, bulge), s[3], r, f"arc radius (segment {k})", ctx))
    elif t == "polyline_closed":
        exprs = ent["points"]
        vals = [(ev(u), ev(v)) for u, v in exprs]
        out.polys.append((vals, True, vals))
        n = len(vals)
        for i in range(n):
            a, b = vals[i], vals[(i + 1) % n]
            if abs(a[1] - b[1]) <= 1e-9:   # along u: its v is the constant coordinate
                place(a, "v", exprs[i][1], a[1], f"line {i} (along u)")
            else:
                place(a, "u", exprs[i][0], a[0], f"line {i} (along v)")
    elif t == "polygon":
        exprs = ent["points"]
        vals = [(ev(u), ev(v)) for u, v in exprs]
        out.polys.append((vals, True, vals))
        for i, (u, v) in enumerate(vals):
            place((u, v), "u", exprs[i][0], u, f"corner {i}")
            place((u, v), "v", exprs[i][1], v, f"corner {i}")
    elif t == "section":
        unit = sec.resolve(ent["profile"], ctx.fixed.get("sections", {}))
        cu, cv = ev(ent["center"][0]), ev(ent["center"][1])
        w, h = ev(ent["width"]), ev(ent["height"])
        pts = [(cu + w * kx, cv + h * ky) for kx, ky in unit]
        ext = [(cu - w / 2, cv), (cu + w / 2, cv), (cu, cv - h / 2), (cu, cv + h / 2)]
        out.polys.append((_smooth(pts, True), True, ext))
        out.marks.append((cu, cv))
        # 11-29: an ellipse outside a loft is the CAD's own ellipse (centre + two half-axis dimensions: counted);
        # other sections are splines whose fit points the builders dimension (not counted)
        native = out.native_ellipse and sec.is_ellipse(ent["profile"])
        place((cu, cv), "u", ent["center"][0], cu, "section centre", counted=native)
        place((cu, cv), "v", ent["center"][1], cv, "section centre", counted=native)
        out.dims.append(Dim("h", ext[0], ext[1], ent["width"], w, "section width (along u)", ctx, counted=native))
        out.dims.append(Dim("v", ext[2], ext[3], ent["height"], h, "section height (along v)", ctx, counted=native))
    elif t == "airfoil":
        unit = af.profile_points(ctx.fixed["profiles"][ent["profile"]])
        chord = ev(ent["chord"])
        lu, lv = ev(ent["leading_edge"][0]), ev(ent["leading_edge"][1])
        pts = [(lu + chord * x, lv + chord * y) for x, y in unit]
        out.polys.append((_smooth(pts, False), True, _extremes(pts)))
        place((lu, lv), "u", ent["leading_edge"][0], lu, "leading edge", counted=False)
        place((lu, lv), "v", ent["leading_edge"][1], lv, "leading edge", counted=False)
        out.dims.append(Dim("h", (lu, lv), (lu + chord, lv), ent["chord"], chord, "chord (leading to trailing edge)",
                            ctx, counted=False))
    elif t == "point":
        u, v = ev(ent["at"][0]), ev(ent["at"][1])
        out.marks.append((u, v))
        place((u, v), "u", ent["at"][0], u, "point")
        place((u, v), "v", ent["at"][1], v, "point")
    elif t == "fixed_loop":
        loop = ctx.fixed["loops"][ent["loop"]]
        out.polys.append((lp.flatten(loop, 0.02), True, [p0 for p0, _, _ in lp.edges(loop)]))
        out.notes.append(f"{ent['loop']}: fixed geometry from a drawing file (no dimensions)")
    else:
        raise ValueError(f"unknown entity type {t!r}")


def hole_geometry(f, ctx, out):
    """Hole positions as the hole's own sketch (the builders place each point like a sketch point)."""
    d = ctx.ev(f["diameter"])
    if isinstance(f["positions"], dict):
        uv = [(float(u), float(v)) for u, v in ctx.fixed["points"][f["positions"]["fixed_points"]]]
        out.notes.append(f"{f['positions']['fixed_points']}: fixed hole positions from a drawing file (no dimensions)")
        exprs = None
    else:
        exprs = f["positions"]
        uv = [(ctx.ev(u), ctx.ev(v)) for u, v in exprs]
    for k, (u, v) in enumerate(uv):
        out.polys.append((circle_pts(u, v, d / 2), True, [(u, v)]))
        out.marks.append((u, v))
        if exprs is not None:
            for coord, i in (("u", 0), ("v", 1)):
                value = (u, v)[i]
                if abs(value) > ZERO:
                    e = sx.negate(str(exprs[k][i])) if value < 0 else str(exprs[k][i])
                    axis = "horizontal" if coord == "u" else "vertical"
                    out.dims.append(Dim("h" if coord == "u" else "v", (0.0, 0.0), (u, v), e, abs(value),
                                        f"hole position {k}: {axis} distance from the sketch origin", ctx))
    if uv:
        u, v = uv[0]
        r = d / 2
        out.dims.append(Dim("dia", (u, v), (u + r * 0.7071, v + r * 0.7071), f["diameter"], d,
                            "hole diameter (a hole feature parameter)", ctx, counted=False))


# -- text of planes and features ----------------------------------------------------------------------------------
def _extent_text(f, ctx):
    ext = f.get("extent") or {}
    t = ext.get("type", "distance")
    if t == "distance":
        out = f"distance {label(ext['distance'], ctx.ev(ext['distance']))}"
        return out + (" (reversed)" if ext.get("direction") == "reverse" else "")
    if t == "symmetric":
        return f"symmetric, total {label(ext['distance'], ctx.ev(ext['distance']))}"
    if t == "two_sides":
        return (f"{label(ext['distance'], ctx.ev(ext['distance']))} along the normal, "
                f"{label(ext['distance2'], ctx.ev(ext['distance2']))} against it")
    if t == "to_face":
        return "up to the face through (" + ", ".join(fmt(ctx.ev(e)) for e in ext["face"]["point"]) + ")"
    if t == "through_all":
        return "through all"
    return t


def feature_text(f, ctx):
    """One line about a feature and its numbers (English), or None for sketches."""
    t, fid = f["type"], f["id"]
    op = f.get("operation", "")
    ev = ctx.ev
    if t == "sketch":
        return None
    if t == "extrude":
        out = f"{fid}: extrude {op} of {f['sketch']}, {_extent_text(f, ctx)}"
        if "taper_angle" in f:
            out += f", taper {label(f['taper_angle'], ev(f['taper_angle']), 'deg')}"
        if "thin" in f:
            out += f", thin wall {label(f['thin']['thickness'], ev(f['thin']['thickness']))} ({f['thin'].get('side', '')})"
        return out
    if t == "revolve":
        angle = f", angle {label(f['angle'], ev(f['angle']), 'deg')}" if "angle" in f else ", full turn"
        thin = (f", thin wall {label(f['thin']['thickness'], ev(f['thin']['thickness']))}" if "thin" in f else "")
        return f"{fid}: revolve {op} of {f['sketch']} about {f['axis']}{angle}{thin}"
    if t == "pattern_circular":
        angle = f", angle {label(f['angle'], ev(f['angle']), 'deg')}" if "angle" in f else ""
        return (f"{fid}: circular pattern of {', '.join(f['features'])} about {f['axis']}, "
                f"count {label(f['count'], ev(f['count']), '')}{angle}")
    if t == "pattern_rectangular":
        parts = [f"{f[k]['axis']}: count {label(f[k]['count'], ev(f[k]['count']), '')}, "
                 f"spacing {label(f[k]['spacing'], ev(f[k]['spacing']))}" for k in ("dir1", "dir2") if k in f]
        return f"{fid}: rectangular pattern of {', '.join(f['features'])}; " + "; ".join(parts)
    if t == "mirror":
        return f"{fid}: mirror of {', '.join(f['features'])} about plane {f['plane']}"
    if t == "hole":
        out = f"{fid}: hole Ø {label(f['diameter'], ev(f['diameter']))}"
        depth = f.get("depth") or {}
        if depth.get("type") == "blind":
            out += f", depth {label(depth['depth'], ev(depth['depth']))}"
            if "tip_angle" in depth:
                out += f", tip {label(depth['tip_angle'], ev(depth['tip_angle']), 'deg')}"
        else:
            out += ", through all"
        if "countersink" in f:
            cs = f["countersink"]
            out += (f", countersink Ø {label(cs['diameter'], ev(cs['diameter']))} "
                    f"{label(cs['angle'], ev(cs['angle']), 'deg')}")
        if "counterbore" in f:
            cb = f["counterbore"]
            out += (f", counterbore Ø {label(cb['diameter'], ev(cb['diameter']))} "
                    f"depth {label(cb['depth'], ev(cb['depth']))}")
        n = len(f["positions"]) if isinstance(f["positions"], list) else "fixed"
        return out + f"; positions: {n} (sketch {fid}_Sketch)"
    if t == "fillet":
        return f"{fid}: fillet R {label(f['radius'], ev(f['radius']))}"
    if t == "chamfer":
        return f"{fid}: chamfer {label(f['distance'], ev(f['distance']))}"
    if t == "shell":
        return f"{fid}: shell, wall {label(f['thickness'], ev(f['thickness']))}"
    if t == "draft":
        return f"{fid}: draft {label(f['angle'], ev(f['angle']), 'deg')}"
    if t == "rib":
        return f"{fid}: rib, thickness {label(f['thickness'], ev(f['thickness']))}"
    if t == "loft":
        return f"{fid}: loft {op} through {', '.join(f['sections'])}"
    if t == "sweep":
        return f"{fid}: sweep {op} of {f['profile']} along {f['path']}"
    return f"{fid}: {t}"


# -- layout (pixels, y down) --------------------------------------------------------------------------------------
class Page:
    """One picture: groups of primitives in pixels. group: {"cls", "vars", "feature", "title", "prims"}.
    prim: ("line", points, colour key, width, dashed, closed) | ("tri", points, colour key) |
          ("text", x, y, text, colour key, anchor, rotate, size, bold)."""

    def __init__(self, name, title):
        self.name, self.title = name, title
        self.groups = []
        self.width = self.height = 0

    def group(self, cls, prims, vars_=(), title=None, feature=None):
        self.groups.append({"cls": cls, "vars": list(vars_), "title": title, "feature": feature, "prims": prims})

    def fit(self, pad=10):
        """Shift everything to start at (pad, pad) and set the page size."""
        xs, ys = self._extent()
        if not xs:
            self.width, self.height = 2 * pad, 2 * pad
            return
        dx, dy = pad - min(xs), pad - min(ys)

        def mv(q):
            return (q[0] + dx, q[1] + dy)
        for gr in self.groups:
            new = []
            for p in gr["prims"]:
                if p[0] == "line":
                    new.append((p[0], [mv(q) for q in p[1]], *p[2:]))
                elif p[0] == "tri":
                    new.append((p[0], [mv(q) for q in p[1]], p[2]))
                else:
                    new.append((p[0], p[1] + dx, p[2] + dy, *p[3:]))
            gr["prims"] = new
        self.width = int(math.ceil(max(xs) + dx + pad))
        self.height = int(math.ceil(max(ys) + dy + pad))

    def _extent(self):
        xs, ys = [], []
        for gr in self.groups:
            for p in gr["prims"]:
                if p[0] in ("line", "tri"):
                    xs += [q[0] for q in p[1]]
                    ys += [q[1] for q in p[1]]
                else:
                    _, x, y, text, _, anchor, rot, size, _ = p
                    w = len(text) * CHAR_W * size / FONT
                    lo = {"start": 0, "middle": -w / 2, "end": -w}[anchor]
                    if rot:
                        xs += [x - size, x + 2]
                        ys += [y - lo - w, y - lo]
                    else:
                        xs += [x + lo, x + lo + w]
                        ys += [y - size, y + 3]
        return xs, ys


def _line(pts, colour, width=1.0, dashed=False, closed=False):
    return ("line", [tuple(p) for p in pts], colour, width, dashed, closed)


def _text(x, y, text, colour="text", anchor="start", rotate=0, size=FONT, bold=False):
    return ("text", x, y, text, colour, anchor, rotate, size, bold)


def _arrow(tip, direction, colour="dim"):
    """Filled arrow head at tip pointing along direction (unit vector, pixels)."""
    dx, dy = direction
    bx, by = tip[0] - dx * ARROW, tip[1] - dy * ARROW
    nx, ny = -dy * ARROW * 0.35, dx * ARROW * 0.35
    return ("tri", [tip, (bx + nx, by + ny), (bx - nx, by - ny)], colour)


def _head_lines(page, lines, vars_=(), x=0.0, y=0.0):
    prims = [_text(x, y + i * 18, s, "head" if i == 0 else "note", bold=(i == 0), size=FONT + (1 if i == 0 else 0))
             for i, s in enumerate(lines)]
    page.group("head", prims, vars_)
    return len(lines) * 18 + 10


def sketch_odims(sid, geo, frame, off, plane, ctx):
    """The overview dimensions of one sketch: every dimension the CAD gets, placed in 3D where it measures:
    a horizontal (u) one from the sketch's v axis (or its other end) to the point at the point's height, a vertical
    (v) one likewise, a diameter as its circle with a line across, a radius from the centre. Plane numbers too:
    an offset as a line along the normal from the origin, an angle as the sketch's own geometry."""
    to3 = lambda u, v: tuple(g.model_mm(frame, off, u, v))   # noqa: E731
    out = []
    for d in geo.dims:
        if d.kind == "h":
            lines, arrows = [[to3(d.a[0], d.b[1]), to3(d.b[0], d.b[1])]], True
        elif d.kind == "v":
            lines, arrows = [[to3(d.b[0], d.a[1]), to3(d.b[0], d.b[1])]], True
        elif d.kind == "dia":
            (cu, cv), (bu, bv) = d.a, d.b
            r = math.hypot(bu - cu, bv - cv) or 1e-9
            ku, kv = (bu - cu) / r, (bv - cv) / r
            ring = [to3(u, v) for u, v in circle_pts(cu, cv, r, 48)]
            lines = [ring + ring[:1], [to3(cu - ku * r, cv - kv * r), to3(cu + ku * r, cv + kv * r)]]
            arrows = False
        else:
            lines, arrows = [[to3(*d.a), to3(*d.b)]], False
        out.append(ODim(d.vars, d.label, f"{sid}: {d.title}", lines, arrows))
    ref = plane["ref"]
    if ref == "offset":
        dist = ctx.ev(plane["distance"])
        out.append(ODim(ctx.names(plane["distance"]), magnitude_label(plane["distance"], dist),
                        f"{sid}: plane offset from {plane['base']}", [[(0.0, 0.0, 0.0), to3(0.0, 0.0)]]))
    elif ref == "angled":
        rings = [[to3(u, v) for u, v in pts] + ([to3(*pts[0])] if closed else []) for pts, closed, _ in geo.polys]
        if rings:
            out.append(ODim(ctx.names(plane["angle"]), magnitude_label(plane["angle"], ctx.ev(plane["angle"]), "deg"),
                            f"{sid}: sketch plane {plane['base']} turned about {plane['axis']}", rings, False))
    return out


# -- overview: three-view wireframe ------------------------------------------------------------------------------
def _shift(p, n, t):
    return tuple(a + t * b for a, b in zip(p, n))


def _to3(frame, offset, pts):
    return [tuple(g.model_mm(frame, offset, u, v)) for u, v in pts]


def _rot(p, axis, deg):
    return tuple(g.rotate(p, axis, deg))


def _reflect(p, plane):
    k = {"XY": 2, "XZ": 1, "YZ": 0}[plane]
    return tuple(-c if i == k else c for i, c in enumerate(p))


def _centre3(frame, off, pts):
    return tuple(g.model_mm(frame, off, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)))


def wires(spec, ctx, geos, problems, odims):
    """feature id -> [(3D points, closed, colour key)]; feature lengths (extrude, blind depth, pattern spacing) are
    appended to odims as dimensions."""
    sketches = {f["id"]: f for f in spec["features"] if f["type"] == "sketch"}
    made = {}

    def through_all(frame, off, n, reverse):
        """A through-all cut drawn across the body made so far (along the spec normal from the sketch plane)."""
        origin = g.model_mm(frame, off, 0.0, 0.0)
        vals = [g.dot([a - b for a, b in zip(q, origin)], n)
                for ws in made.values() for w in ws if w[2] == "body" for q in w[0]]
        if not vals:
            return (-10.0, 0.0) if reverse else (0.0, 10.0)
        lo, hi = min(vals), max(vals)
        ts = (min(lo, 0.0), 0.0) if reverse else (0.0, max(hi, 0.0))
        return ts if abs(ts[1] - ts[0]) > 1e-9 else (lo, hi)

    def frame_of(sid):
        return g.plane_frame(sketches[sid]["plane"], ctx.ev)

    for f in spec["features"]:
        t, fid = f["type"], f["id"]
        out = []
        try:
            cls = "cut" if f.get("operation") == "cut" else "body"
            if t == "extrude":
                frame, off, n = frame_of(f["sketch"])
                ext = f.get("extent") or {}
                kind = ext.get("type", "distance")
                rev = ext.get("direction") == "reverse"
                if kind == "distance":
                    d = ctx.ev(ext["distance"])
                    ts = (-d, 0.0) if rev else (0.0, d)
                elif kind == "symmetric":
                    d = ctx.ev(ext["distance"])
                    ts = (-d / 2, d / 2)
                elif kind == "two_sides":
                    ts = (-ctx.ev(ext["distance2"]), ctx.ev(ext["distance"]))
                elif kind == "to_face":
                    origin = g.model_mm(frame, off, 0.0, 0.0)
                    point = [ctx.ev(e) for e in ext["face"]["point"]]
                    ts = (0.0, g.dot([a - b for a, b in zip(point, origin)], n))
                else:   # through_all
                    ts = through_all(frame, off, n, rev)
                polys = geos[f["sketch"]].polys
                if polys and kind in ("distance", "symmetric", "two_sides"):
                    c3 = _centre3(frame, off, polys[0][0])
                    parts = ([(ext["distance"], 0.0, ts[1]), (ext["distance2"], ts[0], 0.0)] if kind == "two_sides"
                             else [(ext["distance"], ts[0], ts[1])])
                    for expr, t0, t1 in parts:
                        odims.append(ODim(ctx.names(expr), label(expr, ctx.ev(expr)), f"{fid}: extrude length ({kind})",
                                          [[_shift(c3, n, t0), _shift(c3, n, t1)]]))
                for pts, closed, keys in polys:
                    base, kb = _to3(frame, off, pts), _to3(frame, off, keys)
                    for tt in ts:
                        out.append(([_shift(p, n, tt) for p in base], closed, cls))
                    for k in kb:
                        out.append(([_shift(k, n, ts[0]), _shift(k, n, ts[1])], False, cls))
            elif t == "revolve":
                frame, off, _ = frame_of(f["sketch"])
                axis = f["axis"]
                angle = ctx.ev(f["angle"]) if "angle" in f else 360.0
                full = abs(abs(angle) - 360) < 1e-9
                copies = (0, 90, 180, 270) if full else (0, angle)
                for pts, closed, keys in geos[f["sketch"]].polys:
                    base = _to3(frame, off, pts)
                    for a in copies:
                        out.append(([_rot(p, axis, a) for p in base], closed, cls))
                    for k in _to3(frame, off, keys):
                        out.append(([_rot(k, axis, angle * i / 48) for i in range(49)], False, cls))
            elif t == "hole":
                frame, off, n = g.plane_frame(f["plane"], ctx.ev)
                depth = f.get("depth") or {}
                geo = geos[f"{fid}_Sketch"]
                for pts, closed, _ in geo.polys:
                    base = _to3(frame, off, pts)
                    out.append((base, True, "hole"))
                    if depth.get("type") == "blind":
                        dd = ctx.ev(depth["depth"])
                        out.append(([_shift(p, n, -dd) for p in base], True, "hole"))
                if depth.get("type") == "blind" and geo.marks:
                    c3 = tuple(g.model_mm(frame, off, *geo.marks[0]))
                    odims.append(ODim(ctx.names(depth["depth"]), label(depth["depth"], ctx.ev(depth["depth"])),
                                      f"{fid}: hole depth", [[c3, _shift(c3, n, -ctx.ev(depth["depth"]))]]))
            elif t == "pattern_rectangular":
                dirs = []
                for key in ("dir1", "dir2"):
                    if key in f:
                        n_ = int(round(ctx.ev(f[key]["count"])))
                        dirs.append((n_, ctx.ev(f[key]["spacing"]), g.AXIS_VEC[f[key]["axis"]]))
                n2, s2, d2 = dirs[1] if len(dirs) > 1 else (1, 0.0, (0, 0, 0))
                n1, s1, d1 = dirs[0]
                offsets = [[i * s1 * a + j * s2 * b for a, b in zip(d1, d2)]
                           for i in range(n1) for j in range(n2) if (i, j) != (0, 0)]
                seed = next((w[0] for sid in f["features"] for w in made.get(sid, [])), None)
                if seed:
                    c3 = tuple(sum(p[i] for p in seed) / len(seed) for i in range(3))
                    for key in ("dir1", "dir2"):
                        if key in f:
                            sp_e = f[key]["spacing"]
                            step = [ctx.ev(sp_e) * c for c in g.AXIS_VEC[f[key]["axis"]]]
                            odims.append(ODim(ctx.names(sp_e), label(sp_e, ctx.ev(sp_e)), f"{fid}: pattern spacing",
                                              [[c3, tuple(a + b for a, b in zip(c3, step))]]))
                for sid in f["features"]:
                    for pts, closed, c in made.get(sid, []):
                        for o in offsets:
                            out.append(([tuple(p[i] + o[i] for i in range(3)) for p in pts], closed, c))
            elif t == "pattern_circular":
                n_ = int(round(ctx.ev(f["count"])))
                angle = ctx.ev(f["angle"]) if "angle" in f else 360.0
                step = 360.0 / n_ if abs(angle - 360) <= 1e-9 else (angle / (n_ - 1) if n_ > 1 else 0.0)
                for sid in f["features"]:
                    for pts, closed, c in made.get(sid, []):
                        for k in range(1, n_):
                            out.append(([_rot(p, f["axis"], step * k) for p in pts], closed, c))
            elif t == "mirror":
                for sid in f["features"]:
                    for pts, closed, c in made.get(sid, []):
                        out.append(([_reflect(p, f["plane"]) for p in pts], closed, c))
            elif t == "loft":
                rings = []
                for sid in f["sections"]:
                    frame, off, _ = frame_of(sid)
                    geo = geos[sid]
                    for pts, closed, _ in geo.polys:
                        out.append((_to3(frame, off, pts), closed, cls))
                    if geo.polys:
                        rings.append(_to3(frame, off, _extremes(geo.polys[0][0])))
                    elif geo.marks:
                        rings.append(_to3(frame, off, [geo.marks[0]] * 4))
                for r0, r1 in zip(rings, rings[1:]):
                    out += [([a, b], False, cls) for a, b in zip(r0, r1)]
            elif t == "sweep":
                frame, off, _ = frame_of(f["path"])
                for pts, closed, _ in geos[f["path"]].polys:
                    out.append((_to3(frame, off, pts), closed, "path"))
                frame, off, _ = frame_of(f["profile"])
                for pts, closed, _ in geos[f["profile"]].polys:
                    out.append((_to3(frame, off, pts), closed, cls))
            elif t in ("fillet", "chamfer", "draft"):
                # 11-29 (user: "Sirt_Radius does not show"): no edge geometry here, so the spec's edge / face points
                # are marked with rings where the value acts
                if t == "draft":
                    points, what, expr, unit = [fc["point"] for fc in f["faces"]], "faces", f["angle"], "deg"
                else:
                    points, what = f["edges"]["points"], "edges"
                    expr, unit = (f["radius"] if t == "fillet" else f["distance"]), "mm"
                marks = [tuple(ctx.ev(c) for c in p) for p in points]
                text = (("R " if t == "fillet" else "") + magnitude_label(expr, ctx.ev(expr), unit)
                        + f" ({len(marks)} {what})")
                odims.append(ODim(ctx.names(expr), text, f"{fid}: {t} on {len(marks)} {what}", [], False, marks))
        except (KeyError, ValueError, TypeError, ZeroDivisionError, sx.ExprError) as e:
            problems.append(f"{fid}: not drawn in the overview ({type(e).__name__}: {e})")
        made[fid] = out
    return made


def _odim_shape(od, P):
    """Pixel primitives of one overview dimension in one view without its label, and the label's anchor point;
    None if nothing of it is seen (lines shorter than 3 px: seen end-on)."""
    prims, anchor = [], None
    paths = [[P(q) for q in line] for line in od.lines]
    seen = [pp for pp in paths if sum(math.dist(a, b) for a, b in zip(pp, pp[1:])) >= 3.0]
    if seen:
        prims += [_line(pp, "odim", 2.0) for pp in seen]
        longest = max(seen, key=lambda pp: math.dist(pp[0], pp[-1]))
        a, b = longest[0], longest[-1]
        length = math.dist(a, b)
        if od.arrows and length > 2 * ARROW + 2:
            ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            prims += [_arrow(a, (-ux, -uy), "odim"), _arrow(b, (ux, uy), "odim")]
        if len(seen) == 1 and len(longest) > 2:           # a ring (angle of a sketch plane): from its top point
            anchor = min(longest, key=lambda q: q[1])
        else:
            anchor = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    if od.marks:
        pts = list(dict.fromkeys((round(x, 1), round(y, 1)) for x, y in (P(q) for q in od.marks)))
        prims += [_line([(x + MARK_R * math.cos(math.pi * k / 8), y + MARK_R * math.sin(math.pi * k / 8))
                         for k in range(16)], "odim", 1.6, closed=True) for x, y in pts]
        anchor = anchor or min(pts, key=lambda q: q[1])
    return (prims, anchor) if prims else None


def _label_spot(lbl, anchor, box):
    """(side, x, half width) of a label: above or below the view (whichever edge is nearer the anchor), x at the
    anchor but inside the view's width."""
    mx, my = anchor
    bx0, by0, bx1, by1 = box
    half = len(lbl) * CHAR_W * 0.55                        # bold text, half its width
    tx = min(max(mx, bx0 + half), bx1 - half) if bx1 - bx0 > 2 * half else (bx0 + bx1) / 2
    return ("above" if my - by0 <= by1 - my else "below"), tx, half


def _label_rows(spots, together):
    """spots: [(od, side, x, half)] -> (side, row) per spot: the first row where no label that can light together
    with it (together(od1, od2)) overlaps it; rows count away from the view. A label goes to the other side of the
    view when a nearer row is free there (fewer rows: less empty space around the views)."""
    placed, out = [], []

    def free_row(od, side, x, half):
        row = 0
        while any(s == side and r == row and abs(x - px) < half + ph + 6 and together(od, o)
                  for o, s, px, ph, r in placed):
            row += 1
        return row
    for od, side, x, half in spots:
        other = "below" if side == "above" else "above"
        row, alt = free_row(od, side, x, half), free_row(od, other, x, half)
        if alt < row:
            side, row = other, alt
        placed.append((od, side, x, half, row))
        out.append((side, row))
    return out


def _odim_label(lbl, anchor, box, side, x, row):
    """11-29 (user): the label stands in the free space outside the view, joined to its anchor by a thin dashed
    leader; it never covers the wireframe. Row k sits k * ROW further from the view."""
    mx, my = anchor
    _, by0, _, by1 = box
    if side == "above":
        ty, ly = by0 - LABEL_GAP - 2 - row * ROW, by0 - LABEL_GAP + 3 - row * ROW
    else:
        ty, ly = by1 + LABEL_GAP + FONT + row * ROW, by1 + LABEL_GAP + row * ROW
    leader = [(mx, my), (mx, ly), (x, ly)] if abs(x - mx) > 1 else [(mx, my), (mx, ly)]
    return [_line(leader, "odim", 0.8, dashed=True), _text(x, ty, lbl, "odim", anchor="middle", bold=True)]


def layout_overview(spec, made, texts, wvars, tvars, odims, links=None):
    """Three views, one scale. Wires of each feature (hover: its own non-length parameters, e.g. a pattern count);
    every dimension as a hidden group shown while its value is hovered (UI); the feature lines below.
    links: the UI's hover sets (variable -> names lit); dimensions that can light together get separate label rows."""
    hover_sets = [set(v) for v in (links or {}).values()] + [set(od.vars) for od in odims] \
        + [set(v) for v in list(wvars.values()) + list(tvars.values())]
    keys = {id(od): {i for i, hs in enumerate(hover_sets) if hs & set(od.vars)} for od in odims}

    def together(a, b):
        return bool(keys[id(a)] & keys[id(b)])

    def view_dims(P, box):
        shapes = [(od, sh) for od in odims for sh in [_odim_shape(od, P)] if sh]
        spots = [(od, *_label_spot(od.label, sh[1], box)) for od, sh in shapes]
        return shapes, spots, _label_rows(spots, together)
    page = Page("overview", "Overview")
    top = _head_lines(page, ["Overview: hover a value in the table to see what it measures (orange). "
                             "Cuts dashed red, holes violet."])
    projected = []
    for title, name in OVERVIEW:
        fu, fv, _ = g.FRAMES[name]
        per = {fid: [([(g.dot(p, fu), g.dot(p, fv)) for p in pts], closed, c) for pts, closed, c in ws]
               for fid, ws in made.items() if ws}
        projected.append((title, name, per))
    extents = []
    for _, _, per in projected:   # one scale for all three views (they are compared with each other)
        pts = [q for ws in per.values() for w in ws for q in w[0]]
        if pts:
            extents.append(max(max(p[0] for p in pts) - min(p[0] for p in pts),
                               max(p[1] for p in pts) - min(p[1] for p in pts)))
    size = max(extents) if extents else 0.0
    s = VIEW_SIZE / size if size > 1e-9 else 1.0

    def frame(name, per, x0, y0):
        fu, fv, _ = g.FRAMES[name]
        pts = [q for ws in per.values() for w in ws for q in w[0]] or [(0.0, 0.0)]
        u0, u1 = min(p[0] for p in pts), max(p[0] for p in pts)
        v0, v1 = min(p[1] for p in pts), max(p[1] for p in pts)
        X = lambda u: x0 + (u - u0) * s      # noqa: E731
        Y = lambda v: y0 + (v1 - v) * s      # noqa: E731
        P = lambda q: (X(g.dot(q, fu)), Y(g.dot(q, fv)))   # noqa: E731
        return X, Y, P, (X(u0), Y(v1), X(u1), Y(v0)), (u0, u1, v0, v1)

    rows_above = rows_below = 0   # first pass: label rows (they do not depend on where a view is drawn)
    for _, name, per in projected:
        _, _, P, box, _ = frame(name, per, 0.0, 0.0)
        _, _, rows = view_dims(P, box)
        rows_above = max([rows_above] + [r for side, r in rows if side == "above"])
        rows_below = max([rows_below] + [r for side, r in rows if side == "below"])
    x0 = 0.0
    bottom = top
    hidden = []   # dimension groups last: drawn over the wires
    for title, name, per in projected:
        X, Y, P, box, (u0, u1, v0, v1) = frame(name, per, x0, top + VIEW_TOP + rows_above * ROW)
        right, up = VIEW_AXES[name]
        page.group("head", [_text(x0, top, title, "head", bold=True),
                            _text(x0, top + 15, f"right {right}, up {up}", "note", size=FONT - 1)])
        for fid, ws in per.items():
            prims = [_line([(X(p[0]), Y(p[1])) for p in pts], c, 1.2, dashed=(c == "cut"), closed=closed)
                     for pts, closed, c in ws]
            page.group("wire", prims, wvars.get(fid, []), texts.get(fid), fid)
        if 0.0 >= u0 - 1e-9 and 0.0 <= u1 + 1e-9 and 0.0 >= v0 - 1e-9 and 0.0 <= v1 + 1e-9:
            ox, oy = X(0.0), Y(0.0)
            page.group("aux", [_line([(ox - 5, oy), (ox + 5, oy)], "aux"), _line([(ox, oy - 5), (ox, oy + 5)], "aux")])
        shapes, spots, rows = view_dims(P, box)
        for (od, (prims, anchor)), (_, _, x, _), (side, row) in zip(shapes, spots, rows):
            hidden.append((prims + _odim_label(od.label, anchor, box, side, x, row), od))
        x0 += max((u1 - u0) * s, 120) + 60
        bottom = max(bottom, box[3])
    y = bottom + LABEL_GAP + FONT + 30 + rows_below * ROW   # room for the labels below the views
    for f in spec["features"]:
        if f["id"] not in texts:
            continue
        page.group("feat", [_text(0, y, "• " + texts[f["id"]], "text")], tvars.get(f["id"], []), texts[f["id"]], f["id"])
        y += 17
    for prims, od in hidden:
        page.group("odim", prims, od.vars, od.title)
    page.fit()
    return page


WIRE_PARAMS = {   # 11-29: feature parameters that are not drawn as a length; hovering them lights the feature's wires
    "extrude": (("taper_angle",), ("thin", "thickness")), "revolve": (("angle",), ("thin", "thickness")),
    "pattern_circular": (("count",), ("angle",)), "pattern_rectangular": (("dir1", "count"), ("dir2", "count")),
    "hole": (("diameter",), ("depth", "tip_angle"), ("countersink", "diameter"), ("countersink", "angle"),
             ("counterbore", "diameter"), ("counterbore", "depth")),
}


def _param(f, path):
    o = f
    for k in path:
        if not isinstance(o, dict) or k not in o:
            return None
        o = o[k]
    return o if isinstance(o, (str, int, float)) and not isinstance(o, bool) else None


# -- the whole preview --------------------------------------------------------------------------------------------
class Preview:
    def __init__(self):
        self.geos = {}          # sketch id (hole sketches: <hole>_Sketch) -> SketchGeo (geometry + CAD dimensions)
        self.overview = None    # Page
        self.values = {}
        self.problems = []
        self.features = []      # [{"id", "text", "vars"}]
        self.links = {}         # variable -> names to light up when it is hovered


def build(spec, overrides=None):
    """Spec (+ fixed-value overrides from the gate table) -> Preview. Never raises for a drawing problem: what cannot
    be drawn is listed in problems."""
    ctx = Context(spec, overrides or {})
    pv = Preview()
    pv.values = dict(ctx.values)
    pv.problems = list(ctx.problems)
    texts, wvars, tvars, odims = {}, {}, {}, []
    lofts = sec.loft_sketches(spec)
    for f in spec["features"]:
        try:
            text = feature_text(f, ctx)
        except (KeyError, ValueError, TypeError, ZeroDivisionError, sx.ExprError) as e:
            text = f"{f['id']}: {f['type']} ({type(e).__name__}: {e})"
        if text:
            texts[f["id"]] = text
        # the feature's line lights for the values written in it (not for its sketch's or positions' values)
        tvars[f["id"]] = sorted({w for w in re.findall(r"[A-Za-z_]\w*", text or "")
                                 if w in ctx.values or w in ctx.derived})
        wvars[f["id"]] = sorted({n for path in WIRE_PARAMS.get(f["type"], ())
                                 for n in ctx.names(_param(f, path) or "")})
    for f in spec["features"]:
        if f["type"] not in ("sketch", "hole"):
            continue
        sid = f["id"] if f["type"] == "sketch" else f"{f['id']}_Sketch"
        geo = SketchGeo()
        geo.native_ellipse = sid not in lofts
        try:
            if f["type"] == "sketch":
                for ent in f["entities"]:
                    try:
                        entity(ent, ctx, geo)
                    except (KeyError, ValueError, TypeError, ZeroDivisionError, sx.ExprError) as e:
                        pv.problems.append(f"{sid}: {ent.get('type')} not drawn ({type(e).__name__}: {e})")
            else:
                hole_geometry(f, ctx, geo)
            frame, off, _ = g.plane_frame(f["plane"], ctx.ev)
            odims += sketch_odims(sid, geo, frame, off, f["plane"] if f["type"] == "sketch" else {"ref": "-"}, ctx)
        except (KeyError, ValueError, TypeError, ZeroDivisionError, sx.ExprError) as e:
            pv.problems.append(f"{sid}: not drawn ({type(e).__name__}: {e})")
            continue
        pv.geos[sid] = geo
    made = wires(spec, ctx, pv.geos, pv.problems, odims)
    pv.features = [{"id": fid, "text": texts[fid], "vars": tvars.get(fid, [])} for fid in texts]
    used = {n for od in odims for n in od.vars} | {n for vs in list(wvars.values()) + list(tvars.values()) for n in vs}

    def nearest_users(name):
        """A value no dimension uses directly: the closest derived values that are used (one step, else two ...)."""
        level, seen = {name}, {name}
        while level:
            nxt = {d for d, e in ctx.derived.items() if d not in seen and ctx.names(e) & level}
            if nxt & used:
                return sorted(nxt & used)
            seen |= nxt
            level = nxt
        return []
    pv.links = {v["name"]: [v["name"]] if v["name"] in used else nearest_users(v["name"]) for v in spec["variables"]}
    pv.overview = layout_overview(spec, made, texts, wvars, tvars, odims, pv.links)
    return pv


# -- output -------------------------------------------------------------------------------------------------------
def to_svg(page):
    """Standalone SVG (presentation attributes; the UI adds classes for highlighting, its CSP forbids inline style)."""
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" class="skp" width="{page.width}" height="{page.height}" '
           f'viewBox="0 0 {page.width} {page.height}" font-family="sans-serif" font-size="{FONT}">',
           f'<rect class="skp-bg" x="0" y="0" width="{page.width}" height="{page.height}" fill="#ffffff"/>']
    for gr in page.groups:
        attrs = f' class="skp-{gr["cls"]}"'
        if gr["cls"] == "odim":   # shown by the UI's CSS while hovered (CSS beats this attribute)
            attrs += ' display="none"'
        if gr["vars"]:
            attrs += f' data-vars={quoteattr(" ".join(gr["vars"]))}'
        if gr["feature"]:
            attrs += f' data-feature={quoteattr(gr["feature"])}'
        out.append(f"<g{attrs}>")
        if gr["title"]:
            out.append(f"<title>{escape(gr['title'])}</title>")
        for p in gr["prims"]:
            if p[0] == "line":
                _, pts, colour, width, dashed, closed = p
                tag = "polygon" if closed else "polyline"
                dash = ' stroke-dasharray="6 4"' if dashed else ""
                out.append(f'<{tag} points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in pts)}" fill="none" '
                           f'stroke="{COLOURS[colour]}" stroke-width="{width}"{dash} class="k-{colour}"/>')
            elif p[0] == "tri":
                out.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in p[1])}" '
                           f'fill="{COLOURS[p[2]]}" class="k-{p[2]}f"/>')
            else:
                _, x, y, text, colour, anchor, rot, size, bold = p
                extra = f' transform="rotate({rot} {x:.1f} {y:.1f})"' if rot else ""
                extra += ' font-weight="bold"' if bold else ""
                if colour == "odim":   # white halo: readable over the wires
                    extra += ' stroke="#ffffff" stroke-width="3" paint-order="stroke"'
                out.append(f'<text x="{x:.1f}" y="{y:.1f}" fill="{COLOURS[colour]}" text-anchor="{anchor}" '
                           f'font-size="{size}" class="k-{colour}t"{extra}>{escape(text)}</text>')
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)


def _dashes(pts, on=6.0, off=4.0):
    out = []
    for a, b in zip(pts, pts[1:]):
        length = math.dist(a, b)
        t = 0.0
        while t < length:
            t1 = min(t + on, length)
            out.append([(a[0] + (b[0] - a[0]) * t / length, a[1] + (b[1] - a[1]) * t / length),
                        (a[0] + (b[0] - a[0]) * t1 / length, a[1] + (b[1] - a[1]) * t1 / length)])
            t = t1 + off
    return out


def to_png(page, path, show=()):
    """show: variable names whose dimensions are drawn (a still picture cannot hover)."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (max(page.width, 1), max(page.height, 1)), "white")
    draw = ImageDraw.Draw(img)
    fonts = {}

    def font(size):
        if size not in fonts:
            fonts[size] = ImageFont.load_default(size=size)
        return fonts[size]
    for gr in page.groups:
        if gr["cls"] == "odim" and not set(gr["vars"]) & set(show):
            continue
        for p in gr["prims"]:
            if p[0] == "line":
                _, pts, colour, width, dashed, closed = p
                pts = list(pts) + ([pts[0]] if closed and pts else [])
                w = max(1, int(round(width)))
                for part in (_dashes(pts) if dashed else [pts]):
                    if len(part) >= 2:
                        draw.line(part, fill=COLOURS[colour], width=w)
            elif p[0] == "tri":
                draw.polygon(p[1], fill=COLOURS[p[2]])
            else:
                _, x, y, text, colour, anchor, rot, size, bold = p
                text = text.replace("Ø ", "dia ").replace("Ø", "dia ").replace("• ", "- ")   # not in Pillow's font
                f = font(size)
                if not rot:
                    halo = {"stroke_width": 2, "stroke_fill": "white"} if colour == "odim" else {}
                    draw.text((x, y), text, fill=COLOURS[colour], font=f, anchor={"start": "ls", "middle": "ms", "end": "rs"}[anchor], **halo)
                    if bold:
                        draw.text((x + 0.6, y), text, fill=COLOURS[colour], font=f, anchor={"start": "ls", "middle": "ms", "end": "rs"}[anchor])
                    continue
                tw = int(math.ceil(f.getlength(text))) + 4
                timg = Image.new("RGBA", (tw, size + 6), (255, 255, 255, 0))
                ImageDraw.Draw(timg).text((2, size + 2), text, fill=COLOURS[colour], font=f, anchor="ls")
                r = timg.rotate(90, expand=True)   # reads bottom to top, baseline on the right edge
                lo = {"start": 0, "middle": tw / 2, "end": tw}[anchor]
                img.paste(r, (int(x - size - 2), int(y - tw + lo)), r)
    img.save(path)


def write_png(pv, folder, show=()):
    """The overview as PNG into folder (created); with show (variable names): one more picture per name with its
    dimensions drawn (what the UI shows on hover). Returns the paths."""
    from pathlib import Path
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = [folder / "overview.png"]
    to_png(pv.overview, paths[0])
    for name in show:
        paths.append(folder / f"overview_{name}.png")
        to_png(pv.overview, paths[-1], pv.links.get(name) or [name])
    return paths


def to_json(pv):
    """What the UI gets: the overview SVG, evaluated values, which names a hovered value lights, feature lines,
    problems."""
    return {"overview": {"svg": to_svg(pv.overview)}, "features": pv.features, "values": pv.values,
            "links": pv.links, "problems": pv.problems}
