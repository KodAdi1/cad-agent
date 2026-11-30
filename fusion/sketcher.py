"""Draws spec sketch entities fully constrained. Runs inside Fusion.

- Every position is dimensioned from the projected model origin (project2, linked) along the sketch
  axis that carries the spec coordinate; a zero coordinate gets a point alignment instead.
- A negative coordinate is drawn on the negative side and dimensioned with the negated expression.
- Lines get explicit horizontal/vertical constraints: the API adds none (probe_01).
- Dimension expressions refer to user parameters; there are no bare numbers.
- part_spec 1.1 fixed geometry (fixed_loop, fixed points) has no dimensions at all: every curve / point is
  fixed in place (isFixed), which Fusion counts as fully constrained (probe_06).
- 1.4 arcs (probe_26): rounded rectangle = dimensioned rectangle + addFillet at the corners (the corner
  dimensions stay on the virtual sharps) + equal + one radius dimension; slot = two lines + two arcs, tangent,
  length between the arc centres, diameter, centre by a midpoint; profile = curves drawn slightly off the target
  (away from zero, so no coordinate changes sign), constraints and dimensions added on that geometry, the
  expressions written last (Fusion reports two dimensions to points with the same coordinate as over-constrained).
"""
import adsk.core
import adsk.fusion

from fusion import expr as fx
from fusion import frames
from fusion import units
from specs import airfoil as af
from specs import loops as lp
from specs import profiles as pfl
from specs import sections as sec

H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
V = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation
ON_AXIS_TOL_CM = 1e-7
TEXT_OFFSET_CM = 0.3  # where dimension text goes; any value works


def _scaled(base_e, base_value, chord_e, k):
    """Spec expression of base + chord * k (k a profile coordinate). A zero base is left out."""
    term = (chord_e if chord_e.strip().isidentifier() else f"({chord_e})") + f" * {abs(k):.8f}"
    if abs(k) <= 1e-12:
        return base_e
    if abs(base_value) <= fx.ZERO_MM and base_e.strip() == "0":
        return term if k > 0 else f"-{term}"
    return f"{base_e} + {term}" if k > 0 else f"{base_e} - {term}"


def _toward(p, q, k):
    """Point k of the way from Point3D p to q."""
    return adsk.core.Point3D.create(p.x + (q.x - p.x) * k, p.y + (q.y - p.y) * k, 0)


def _other_end(curve, point):
    """The end sketch point of curve that is not `point` (arcs may come back reversed, probe_06)."""
    a, b = curve.startSketchPoint, curve.endSketchPoint
    return b if a.geometry.distanceTo(point.geometry) <= b.geometry.distanceTo(point.geometry) else a


class SketchError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class SketchBuilder:
    def __init__(self, root, sketch, pf, evaluate, fixed=None):
        self.root = root
        self.sketch = sketch
        self.pf = pf
        self.evaluate = evaluate  # spec expression -> number (mm)
        self.fixed = fixed or {}  # spec["fixed_geometry"] (part_spec 1.1)
        self.fixed_loops = 0      # fixed loops drawn in this sketch = profiles an extrude must find
        self.scales = []          # (base sketch point, factor expression): ScaleFeatures the builder adds afterwards
        self.loft_point = None    # 1.3: the sketch point of a `point` entity (a loft end)
        self.native_ellipse = False   # 11-29: {"superellipse": 2} as a sketch ellipse (the builder: not in a loft)
        self.axes = frames.sketch_axes(sketch, pf)                 # sketch axis -> spec coordinate
        self.axis_of = {self.axes["x"]: "x", self.axes["y"]: "y"}  # spec coordinate -> sketch axis
        projected = sketch.project2([root.originConstructionPoint], True)  # list in, SketchEntityVector out
        if len(projected) != 1:
            raise SketchError("E_SKETCH_ORIGIN", f"model orijini projekte edilemedi ({len(projected)} öğe)")
        self.origin = adsk.fusion.SketchPoint.cast(projected[0])
        self.gc = sketch.geometricConstraints
        self.dims = sketch.sketchDimensions
        self.lines = sketch.sketchCurves.sketchLines
        self.stats = {"dimensions": 0, "alignments": 0, "hv_constraints": 0, "midpoints": 0,
                      "fixed_curves": 0, "fixed_points": 0, "spline_points": 0, "symmetries": 0}

    # -- geometry helpers ------------------------------------------------------------------------
    def sk_point(self, u, v):
        """(u, v) mm in the spec frame -> Point3D in sketch space (cm)."""
        p = self.sketch.modelToSketchSpace(self.pf.model_point(u, v))
        if abs(p.z) > ON_AXIS_TOL_CM:
            raise SketchError("E_SKETCH_OFF_PLANE", f"(u, v)=({u}, {v}) mm sketch düzleminde değil (z={p.z} cm)")
        return p

    def _text_point(self, p1, p2, axis):
        a, b = p1.geometry, p2.geometry
        dx, dy = (0.0, TEXT_OFFSET_CM) if axis == "x" else (TEXT_OFFSET_CM, 0.0)
        return adsk.core.Point3D.create((a.x + b.x) / 2 + dx, (a.y + b.y) / 2 + dy, 0)

    def dimension(self, p1, p2, axis, expression, defer=None):
        """Distance between two sketch points measured along sketch axis 'x' or 'y', bound to expression (or, with
        a defer list, the expression is appended there and written later)."""
        d = self.dims.addDistanceDimension(p1, p2, H if axis == "x" else V, self._text_point(p1, p2, axis))
        if defer is None:
            d.parameter.expression = expression
        else:
            defer.append((d, expression))
        self.stats["dimensions"] += 1
        return d

    def place(self, pt, coord, expr, value, base=None, defer=None):
        """Fix spec coordinate coord ('u' or 'v') of sketch point pt at expr (value in mm) from the origin, or from
        the sketch point base (value then relative to it)."""
        axis = self.axis_of[coord]
        base = base or self.origin
        if abs(value) <= fx.ZERO_MM:
            if axis == "x":
                self.gc.addVerticalPoints(base, pt)    # same sketch x
            else:
                self.gc.addHorizontalPoints(base, pt)  # same sketch y
            self.stats["alignments"] += 1
            return
        self.dimension(base, pt, axis, fx.magnitude(expr, value), defer)

    def _line_axis(self, line):
        a, b = line.startSketchPoint.geometry, line.endSketchPoint.geometry
        if abs(a.y - b.y) <= ON_AXIS_TOL_CM:
            return "x"
        if abs(a.x - b.x) <= ON_AXIS_TOL_CM:
            return "y"
        raise SketchError("E_SKETCH_NOT_ORTHO", "çizgi sketch eksenlerine paralel değil")

    def closed_loop(self, uv_values):
        """Connected closed polyline through (u, v) points in mm; lines[i] runs from point i to point i+1.
        Each line gets a horizontal or vertical constraint."""
        pts = [self.sk_point(u, v) for u, v in uv_values]
        lines = []
        for i in range(len(pts)):
            start = lines[-1].endSketchPoint if lines else pts[0]
            end = lines[0].startSketchPoint if i == len(pts) - 1 else pts[i + 1]
            lines.append(self.lines.addByTwoPoints(start, end))
        for ln in lines:
            if self._line_axis(ln) == "x":
                self.gc.addHorizontal(ln)
            else:
                self.gc.addVertical(ln)
            self.stats["hv_constraints"] += 1
        return lines

    # -- entities ------------------------------------------------------------------------------------
    def rectangle(self, ent):
        w_e, h_e = ent["width"], ent["height"]
        w, h = self.evaluate(w_e), self.evaluate(h_e)
        ref_key = "center" if ent["type"] == "rectangle_center" else "corner"
        ru_e, rv_e = ent[ref_key]
        ru, rv = self.evaluate(ru_e), self.evaluate(rv_e)
        u0, v0 = (ru - w / 2, rv - h / 2) if ref_key == "center" else (ru, rv)
        lines = self.closed_loop([(u0, v0), (u0 + w, v0), (u0 + w, v0 + h), (u0, v0 + h)])
        # lines[0]: corner0 -> corner1 runs along u, lines[1]: corner1 -> corner2 runs along v
        self.dimension(lines[0].startSketchPoint, lines[0].endSketchPoint, self.axis_of["u"], fx.to_fusion(w_e))
        self.dimension(lines[1].startSketchPoint, lines[1].endSketchPoint, self.axis_of["v"], fx.to_fusion(h_e))
        if ref_key == "center":
            diag = self.lines.addByTwoPoints(lines[0].startSketchPoint, lines[2].startSketchPoint)
            diag.isConstruction = True
            ref = self.sketch.sketchPoints.add(self.sk_point(ru, rv))
            self.gc.addMidPoint(ref, diag)
            self.stats["midpoints"] += 1
        else:
            ref = lines[0].startSketchPoint
        self.place(ref, "u", ru_e, ru)
        self.place(ref, "v", rv_e, rv)
        if "corner_radius" in ent:
            self.round_corners(lines, ent["corner_radius"])

    def round_corners(self, lines, radius_e):
        """1.4: sketch fillets at the four corners of a closed 4-line loop; equal radii, one radius dimension."""
        r_cm = units.mm_to_cm(self.evaluate(radius_e))
        arcs = self.sketch.sketchCurves.sketchArcs
        made = []
        for k in range(4):
            a, b = lines[k - 1], lines[k]          # a ends at the corner where b starts
            corner = b.startSketchPoint.geometry
            pa = _toward(corner, a.startSketchPoint.geometry, 0.25)
            pb = _toward(corner, b.endSketchPoint.geometry, 0.25)
            arc = arcs.addFillet(a, pa, b, pb, r_cm)
            if arc is None:
                raise SketchError("E_SKETCH_ENTITY", f"köşe yuvarlatılamadı (köşe {k})")
            made.append(arc)
        for arc in made[1:]:
            self.gc.addEqual(made[0], arc)
        g = made[0].centerSketchPoint.geometry
        d = self.dims.addRadialDimension(made[0], adsk.core.Point3D.create(g.x + r_cm, g.y + r_cm, 0))
        d.parameter.expression = fx.to_fusion(radius_e)
        self.stats["dimensions"] += 1
        self.stats["arcs"] = self.stats.get("arcs", 0) + 4

    def slot(self, ent):
        """1.4 slot: bottom / top lines along the orientation, two end arcs tangent to both, diameter = width,
        distance between the arc centres = length, centre point (midpoint of the centre line) placed at `center`."""
        cu_e, cv_e = ent["center"]
        cu, cv = self.evaluate(cu_e), self.evaluate(cv_e)
        length, width = self.evaluate(ent["length"]), self.evaluate(ent["width"])
        o = ent.get("orientation", "u")
        r = width / 2
        a = (1, 0) if o == "u" else (0, 1)
        n = (-a[1], a[0])

        def uv(c, s, t):
            return (c[0] + (s * a[0] + t * n[0]) * r, c[1] + (s * a[1] + t * n[1]) * r)
        c1 = (cu - a[0] * length / 2, cv - a[1] * length / 2)
        c2 = (cu + a[0] * length / 2, cv + a[1] * length / 2)
        arcs = self.sketch.sketchCurves.sketchArcs
        low = self.lines.addByTwoPoints(self.sk_point(*uv(c1, 0, -1)), self.sk_point(*uv(c2, 0, -1)))
        right = arcs.addByThreePoints(low.endSketchPoint, self.sk_point(*uv(c2, 1, 0)), self.sk_point(*uv(c2, 0, 1)))
        right_end = _other_end(right, low.endSketchPoint)
        high = self.lines.addByTwoPoints(right_end, self.sk_point(*uv(c1, 0, 1)))
        left = arcs.addByThreePoints(high.endSketchPoint, self.sk_point(*uv(c1, -1, 0)), low.startSketchPoint)
        for c1_, c2_ in ((low, right), (right, high), (high, left), (left, low)):
            self.gc.addTangent(c1_, c2_)
        along = self.axis_of[o]
        for ln in (low, high):
            (self.gc.addHorizontal if along == "x" else self.gc.addVertical)(ln)
            self.stats["hv_constraints"] += 1
        g = right.centerSketchPoint.geometry
        d = self.dims.addDiameterDimension(right, adsk.core.Point3D.create(g.x + 0.3, g.y + 0.3, 0))
        d.parameter.expression = fx.to_fusion(ent["width"])
        self.stats["dimensions"] += 1
        self.dimension(left.centerSketchPoint, right.centerSketchPoint, along, fx.to_fusion(ent["length"]))
        axis_line = self.lines.addByTwoPoints(left.centerSketchPoint, right.centerSketchPoint)
        axis_line.isConstruction = True
        ref = self.sketch.sketchPoints.add(self.sk_point(cu, cv))
        self.gc.addMidPoint(ref, axis_line)
        self.stats["midpoints"] += 1
        self.place(ref, "u", cu_e, cu)
        self.place(ref, "v", cv_e, cv)
        self.stats["arcs"] = self.stats.get("arcs", 0) + 2

    def profile(self, ent):
        """1.4 profile: lines / arcs (radius dimension) / tangent arcs (tangent constraint); every vertex placed from
        the origin. Drawn off target, expressions written last (see the module notes)."""
        loop, problems = pfl.entity_loop(ent, self.evaluate)
        if loop is None:
            raise SketchError("E_SKETCH_ENTITY", f"profil kurulamıyor: {problems}")
        is_open = pfl.is_open(ent)   # 1.5: the last end is a point of its own, placed like the vertices
        edges = lp.edges(loop)
        verts = pfl.drawn_vertices(loop, closed=not is_open)
        arcs = self.sketch.sketchCurves.sketchArcs
        curves, first, prev_end = [], None, None
        for k, (p0, p1, bulge) in enumerate(edges):
            q0, q1 = verts[k], verts[(k + 1) % len(verts)]
            start_geo = self.sk_point(*q0)
            start = prev_end if prev_end is not None else start_geo
            end = first if k == len(edges) - 1 and not is_open else self.sk_point(*q1)
            if bulge:
                curve = arcs.addByThreePoints(start, self.sk_point(*lp.arc_mid(q0, q1, bulge)), end)
            else:
                curve = self.lines.addByTwoPoints(start, end)
            a, b = curve.startSketchPoint, curve.endSketchPoint   # arcs are stored CCW (probe_06)
            own_start, own_end = (a, b) if a.geometry.distanceTo(start_geo) <= b.geometry.distanceTo(start_geo) else (b, a)
            if first is None:
                first = own_start
            prev_end = own_end
            curves.append((curve, own_start))
        segs = ent["segments"]
        for k, s in enumerate(segs):
            if s[0] == "tangent_arc":
                self.gc.addTangent(curves[k - 1][0], curves[k][0])
        defer = []
        exprs = [ent["start"]] + [s[1:3] for s in segs[:-1]]
        for k, (curve, own_start) in enumerate(curves):
            (u0, v0) = edges[k][0]
            self.place(own_start, "u", exprs[k][0], u0, defer=defer)
            self.place(own_start, "v", exprs[k][1], v0, defer=defer)
        if is_open:
            (u1, v1) = edges[-1][1]
            self.place(prev_end, "u", segs[-1][1], u1, defer=defer)
            self.place(prev_end, "v", segs[-1][2], v1, defer=defer)
        for k, s in enumerate(segs):
            if s[0] == "arc":
                arc = curves[k][0]
                g = arc.centerSketchPoint.geometry
                d = self.dims.addRadialDimension(arc, adsk.core.Point3D.create(g.x + 0.3, g.y + 0.3, 0))
                defer.append((d, fx.to_fusion(s[3])))
                self.stats["dimensions"] += 1
        for d, expression in defer:
            d.parameter.expression = expression
        self.stats["arcs"] = self.stats.get("arcs", 0) + sum(1 for s in segs if s[0] != "line")
        self.chain = [c for c, _ in curves]   # 1.5 thin features: the curves in travel order

    def thin_wall(self, loop, closed, thickness_e, side):
        """1.5 thin revolve (Fusion's revolve has no thin option, probe_27 E7): the wall as a closed profile in this
        sketch. The chain is offset by the thickness (offset constraint, dimension bound to the spec expression;
        both sides by half for mid, the chain then becomes construction) and, for an open chain, the ends are
        closed by lines. Which side an offset went is checked on its geometry, never assumed. Returns the profile."""
        t = self.evaluate(thickness_e)
        if side == "mid":   # (side: +1 = left of travel, -1 = right)
            wants = [(1, f"({thickness_e}) / 2"), (-1, f"({thickness_e}) / 2")]
        else:
            ccw = lp.signed_area(loop) > 0 if closed else True
            wants = [({"left": 1, "right": -1, "outside": -1 if ccw else 1, "inside": 1 if ccw else -1}[side], thickness_e)]
        wall = t / 2 if side == "mid" else t
        offsets = [self._offset_to(pfl.side_point(loop, s * wall / 2), expr, wall, -s) for s, expr in wants]
        if side == "mid":
            for c in self.chain:
                c.isConstruction = True
        if not closed:
            # Cap both ends like a CAD thin wall: square to the chain's end curve (perpendicular to a line end, through
            # the centre of an arc end). An offset chain's open ends slide along the offset curves otherwise; a mid
            # cap also passes through the chain's own end point.
            a, b = offsets if side == "mid" else (self.chain, offsets[0])
            ends_b = [q for c in b for q in (c.startSketchPoint, c.endSketchPoint)]
            for which in (0, -1):
                pa = self._chain_end(a, which)
                near = min(ends_b, key=lambda q, p=pa: q.geometry.distanceTo(p.geometry))
                cap = self.lines.addByTwoPoints(pa, near)
                end_curve = self.chain[which]
                if isinstance(end_curve, adsk.fusion.SketchLine):
                    self.gc.addPerpendicular(cap, end_curve)
                else:
                    self.gc.addCoincident(end_curve.centerSketchPoint, cap)
                if side == "mid":
                    self.gc.addCoincident(self._chain_end(self.chain, which), cap)
        rings = [self.sketch.profiles.item(i) for i in range(self.sketch.profiles.count)
                 if closed is False or self.sketch.profiles.item(i).profileLoops.count == 2]
        if len(rings) != 1:
            raise SketchError("E_PROFILE_COUNT", f"ince cidar profili tek olmalı, {len(rings)} bulundu")
        self.stats["offsets"] = len(offsets)
        return rings[0]

    def _offset_to(self, target_uv, expression, t, first_sign):
        """Offset the chain by t toward target_uv (a point half a wall away from the chain's first edge); returns the
        new curves. first_sign: the offset sign expected to land there (probe_27 E7: positive = right of travel);
        the other sign is tried only if the geometry says otherwise, and the wrong curves and points are deleted."""
        target = self.sk_point(*target_uv)
        seen = []
        for sign in (first_sign, -first_sign):
            oi = self.gc.createOffsetInput(list(self.chain), adsk.core.ValueInput.createByString(
                fx.to_fusion(expression) if sign > 0 else f"-({fx.to_fusion(expression)})"))
            con = self.gc.addOffset2(oi)
            kids = list(con.childCurves)
            seen.append({"sign": sign, "kids": len(kids), "ends_cm": [
                [round(c, 4) for q in (k.startSketchPoint.geometry, k.endSketchPoint.geometry) for c in (q.x, q.y)]
                for k in kids]})
            # the offset of the first edge passes half a wall from the target, on the wrong side 1.5 walls: decide at
            # one wall (exact line / arc distances; a mitred corner trims the edge, so its midpoint moves)
            nearest = min(self._distance(k, target) for k in kids)
            if nearest <= units.mm_to_cm(t):
                self.stats["offset_retry"] = sign != first_sign
                return kids
            points = [q for k in kids for q in (k.startSketchPoint, k.endSketchPoint)]
            for obj in [con] + kids + points:   # a deleted curve leaves its end points behind (free points)
                if obj.isValid:
                    obj.deleteMe()
        raise SketchError("E_THIN_SIDE", f"offset istenen tarafa yerleştirilemedi: hedef (sketch cm) "
                                         f"({target.x:.4f}, {target.y:.4f}); denenen {seen}")

    @staticmethod
    def _distance(curve, p):
        """Distance (cm) from sketch point p to a sketch line (segment) or arc (its circle)."""
        g = curve.geometry
        if isinstance(curve, adsk.fusion.SketchLine):
            a, b = g.startPoint, g.endPoint
            dx, dy = b.x - a.x, b.y - a.y
            L2 = dx * dx + dy * dy
            s = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p.x - a.x) * dx + (p.y - a.y) * dy) / L2))
            return ((p.x - a.x - s * dx) ** 2 + (p.y - a.y - s * dy) ** 2) ** 0.5
        return abs(g.center.distanceTo(p) - g.radius)

    @staticmethod
    def _chain_end(curves, which):
        """Start point of a chain (which=0) or its end point (which=-1); arcs may be stored reversed."""
        if len(curves) == 1:
            c = curves[0]
            return c.startSketchPoint if which == 0 else c.endSketchPoint
        if which == 0:
            c, nxt = curves[0], curves[1]
        else:
            c, nxt = curves[-1], curves[-2]
        ends = (c.startSketchPoint, c.endSketchPoint)   # the end farther from the neighbour (positions, not identity)
        others = (nxt.startSketchPoint.geometry, nxt.endSketchPoint.geometry)
        return max(ends, key=lambda q: min(q.geometry.distanceTo(o) for o in others))

    def circle(self, ent):
        cu_e, cv_e = ent["center"]
        cu, cv = self.evaluate(cu_e), self.evaluate(cv_e)
        r_cm = units.mm_to_cm(self.evaluate(ent["diameter"]) / 2)
        c = self.sketch.sketchCurves.sketchCircles.addByCenterRadius(self.sk_point(cu, cv), r_cm)
        centre = c.centerSketchPoint
        self.place(centre, "u", cu_e, cu)
        self.place(centre, "v", cv_e, cv)
        g = centre.geometry
        d = self.dims.addDiameterDimension(c, adsk.core.Point3D.create(g.x + r_cm, g.y + r_cm, 0))
        d.parameter.expression = fx.to_fusion(ent["diameter"])
        self.stats["dimensions"] += 1

    def polyline_closed(self, ent):
        exprs = ent["points"]
        vals = [(self.evaluate(u), self.evaluate(v)) for u, v in exprs]
        lines = self.closed_loop(vals)
        # A line along one sketch axis has a constant coordinate on the other axis: dimension that one,
        # from the line's start point. n lines -> n position constraints (plus n H/V) = fully defined.
        for i, ln in enumerate(lines):
            constant_axis = "y" if self._line_axis(ln) == "x" else "x"
            coord = self.axes[constant_axis]
            k = 0 if coord == "u" else 1
            self.place(ln.startSketchPoint, coord, exprs[i][k], vals[i][k])

    def fixed_loop(self, ent):
        """A closed loop of lines and arcs from fixed_geometry.loops, drawn where the numbers say and fixed.
        Consecutive pieces share their end points (one profile per loop). Arcs go through start, middle and
        end points, so the sketch's handedness does not matter."""
        name = ent["loop"]
        if name not in self.fixed.get("loops", {}):
            raise SketchError("E_SKETCH_ENTITY", f"fixed_geometry.loops içinde {name!r} yok")
        arcs = self.sketch.sketchCurves.sketchArcs
        edges = lp.edges(self.fixed["loops"][name])
        curves = []
        first = prev_end = None
        for i, (p0, p1, bulge) in enumerate(edges):
            start_geo = self.sk_point(*p0)
            start = prev_end if prev_end is not None else start_geo
            end = first if i == len(edges) - 1 else self.sk_point(*p1)
            if bulge:
                curve = arcs.addByThreePoints(start, self.sk_point(*lp.arc_mid(p0, p1, bulge)), end)
            else:
                curve = self.lines.addByTwoPoints(start, end)
            # Fusion stores arcs counter-clockwise: its start/end points can be the other way round (probe_06)
            a, b = curve.startSketchPoint, curve.endSketchPoint
            if a.geometry.distanceTo(start_geo) <= b.geometry.distanceTo(start_geo):
                own_start, own_end = a, b
            else:
                own_start, own_end = b, a
            if first is None:
                first = own_start
            prev_end = own_end
            curves.append(curve)
        # Fixing a line does not fix its end points: where two pieces lie on the same straight line their shared
        # point can still slide and the sketch is not fully constrained (probe_07, alpaca arm). Fix the points too.
        for curve in curves:
            curve.isFixed = True
            curve.startSketchPoint.isFixed = True
            curve.endSketchPoint.isFixed = True
        self.stats["fixed_curves"] += len(curves)
        self.fixed_loops += 1

    def fixed_points(self, name):
        """Sketch points at fixed_geometry.points[name], fixed in place (hole positions)."""
        if name not in self.fixed.get("points", {}):
            raise SketchError("E_SKETCH_ENTITY", f"fixed_geometry.points içinde {name!r} yok")
        out = []
        for u, v in self.fixed["points"][name]:
            p = self.sketch.sketchPoints.add(self.sk_point(float(u), float(v)))
            p.isFixed = True
            out.append(p)
        self.stats["fixed_points"] += len(out)
        return out

    def polygon(self, ent):
        """Closed polygon with free edge directions; every corner placed by two dimensions. Lines are drawn
        before the dimensions: a line added between already dimensioned points stays "not fully constrained"
        (probe_14)."""
        exprs = ent["points"]
        vals = [(self.evaluate(u), self.evaluate(v)) for u, v in exprs]
        # drawn slightly off the target, values written last: two corners with the same coordinate (a symmetric
        # gear tooth, 11-25) are otherwise reported as over-constrained (probe_26, same as profile)
        loop = {"start": list(vals[0]), "segments": [["line", *q] for q in vals[1:] + vals[:1]]}
        pts = [self.sk_point(u, v) for u, v in pfl.drawn_vertices(loop)]
        lines = []
        for i in range(len(pts)):
            start = lines[-1].endSketchPoint if lines else pts[0]
            end = lines[0].startSketchPoint if i == len(pts) - 1 else pts[i + 1]
            lines.append(self.lines.addByTwoPoints(start, end))
        defer = []
        for i, ln in enumerate(lines):
            self.place(ln.startSketchPoint, "u", exprs[i][0], vals[i][0], defer=defer)
            self.place(ln.startSketchPoint, "v", exprs[i][1], vals[i][1], defer=defer)
        for d, expression in defer:
            d.parameter.expression = expression

    def airfoil(self, ent):
        """Profile section drawn at the reference chord and scaled afterwards (probe_18).
        Fusion fits a spline anew at every size, so a section dimensioned 'Chord * k' is not an exact scaled copy
        (probe_15/16: +0.23 % area at 185 vs 322 mm). Here: a leading-edge anchor point placed at leading_edge; the
        fitted spline through fixed_geometry.profiles[name] at reference_chord, every fit point dimensioned FROM THE
        ANCHOR by 'Reference * k'; trailing edge closed by a line (curves first, dimensions afterwards; probe_14).
        The builder then scales the sketch about the anchor by chord / reference_chord (self.scales)."""
        name = ent["profile"]
        if name not in self.fixed.get("profiles", {}):
            raise SketchError("E_SKETCH_ENTITY", f"fixed_geometry.profiles içinde {name!r} yok")
        pts = af.profile_points(self.fixed["profiles"][name])
        ref_e = ent["reference_chord"]
        lu_e, lv_e = ent["leading_edge"]
        ref, lu, lv = self.evaluate(ref_e), self.evaluate(lu_e), self.evaluate(lv_e)
        coll = adsk.core.ObjectCollection.create()
        for x, y in pts:
            coll.add(self.sk_point(lu + ref * x, lv + ref * y))
        spline = self.sketch.sketchCurves.sketchFittedSplines.add(coll)
        fit = spline.fitPoints
        if fit.count != len(pts):
            raise SketchError("E_SKETCH_ENTITY", f"{name}: spline {fit.count} fit noktası verdi, {len(pts)} bekleniyor")
        self.lines.addByTwoPoints(spline.startSketchPoint, spline.endSketchPoint)
        anchor = self.sketch.sketchPoints.add(self.sk_point(lu, lv))
        self.place(anchor, "u", lu_e, lu)
        self.place(anchor, "v", lv_e, lv)
        for i, (x, y) in enumerate(pts):
            p = fit.item(i)
            self.place(p, "u", _scaled("0", 0.0, ref_e, x), ref * x, base=anchor)
            self.place(p, "v", _scaled("0", 0.0, ref_e, y), ref * y, base=anchor)
        self.stats["spline_points"] += len(pts)
        chord_e = ent["chord"]
        wrap = lambda e: e if e.strip().isidentifier() else f"({e})"  # noqa: E731
        self.scales.append((anchor, f"{wrap(chord_e)} / {wrap(ref_e)}"))

    def section(self, ent):
        """1.3 closed section (fuselage station): a closed fitted spline through the unit profile scaled by width
        (u) and height (v) around a centre anchor. The anchor is placed at `center`; fit points are dimensioned
        FROM THE ANCHOR by 'width * k' / 'height * k' (or aligned with it where k = 0), curves first, dimensions
        afterwards (probe_14). probe_21: fully constrained, width/height edits scale the area exactly.
        Mirror-symmetric profiles (superellipse): only the upper-right quarter is dimensioned, the other points get a
        symmetry constraint about construction lines anchor -> top / anchor -> right point (probe_25: 24 points
        13 dimensions instead of 45, sections 55 % faster, same spline, same edits). Measured profiles that are
        not exactly symmetric keep a dimension pair on every point. {"superellipse": 2} outside a loft: ellipse()."""
        if self.native_ellipse and sec.is_ellipse(ent["profile"]):
            return self.ellipse(ent)
        try:
            unit = sec.resolve(ent["profile"], self.fixed.get("sections", {}))
        except KeyError:
            raise SketchError("E_SKETCH_ENTITY", f"fixed_geometry.sections içinde {ent['profile']!r} yok")
        cu_e, cv_e = ent["center"]
        w_e, h_e = ent["width"], ent["height"]
        cu, cv, w, h = self.evaluate(cu_e), self.evaluate(cv_e), self.evaluate(w_e), self.evaluate(h_e)
        coll = adsk.core.ObjectCollection.create()
        for kx, ky in unit:
            coll.add(self.sk_point(cu + w * kx, cv + h * ky))
        coll.add(self.sk_point(cu + w * unit[0][0], cv + h * unit[0][1]))   # first point again: closed spline
        spline = self.sketch.sketchCurves.sketchFittedSplines.add(coll)
        fit = spline.fitPoints
        if not spline.isClosed or fit.count != len(unit):
            raise SketchError("E_SKETCH_ENTITY", f"kesit spline'ı kapalı değil ya da {fit.count} fit noktası "
                                                 f"(beklenen {len(unit)})")
        anchor = self.sketch.sketchPoints.add(self.sk_point(cu, cv))
        self.place(anchor, "u", cu_e, cu)
        self.place(anchor, "v", cv_e, cv)
        source = sec.mirror_sources(unit)   # point -> ("v" | "h" axis, point it mirrors)
        for i, (kx, ky) in enumerate(unit):
            if i in source:
                continue
            p = fit.item(i)
            self.place(p, "u", _scaled("0", 0.0, w_e, kx), w * kx, base=anchor)
            self.place(p, "v", _scaled("0", 0.0, h_e, ky), h * ky, base=anchor)
        axes = {}
        for axis in sorted({a for a, _ in source.values()}):
            end = sec.axis_point(unit, axis)
            axes[axis] = self.lines.addByTwoPoints(anchor, fit.item(end))
            axes[axis].isConstruction = True
        for i, (axis, j) in source.items():
            self.gc.addSymmetry(fit.item(i), fit.item(j), axes[axis])
        self.stats["spline_points"] += len(unit)
        self.stats["symmetries"] += len(source)

    def ellipse(self, ent):
        """11-29 (probe_33): a {"superellipse": 2} section as the CAD's own ellipse. Centre placed like a sketch point;
        the major axis along u (along v when height > width at build time) held horizontal / vertical; major and
        minor radius dimensions '(width) / 2', '(height) / 2': fully constrained, 3-4 dimensions, exact volume. An
        edit that makes the minor radius the longer one rebuilds fine (probe_33 D2)."""
        cu_e, cv_e = ent["center"]
        w_e, h_e = ent["width"], ent["height"]
        cu, cv, w, h = self.evaluate(cu_e), self.evaluate(cv_e), self.evaluate(w_e), self.evaluate(h_e)
        along_u = w >= h
        pu, pv = self.sk_point(cu + w / 2, cv), self.sk_point(cu, cv + h / 2)
        major, minor = (pu, pv) if along_u else (pv, pu)
        el = self.sketch.sketchCurves.sketchEllipses.add(self.sk_point(cu, cv), major, minor)
        if el is None:
            raise SketchError("E_SKETCH_ENTITY", f"elips çizilemedi: {ent}")
        centre = el.centerSketchPoint
        self.place(centre, "u", cu_e, cu)
        self.place(centre, "v", cv_e, cv)
        axis = self.axis_of["u" if along_u else "v"]   # sketch axis of the major direction
        (self.gc.addHorizontal if axis == "x" else self.gc.addVertical)(el.majorAxisLine)
        self.stats["hv_constraints"] += 1
        maj_e, min_e = (w_e, h_e) if along_u else (h_e, w_e)
        g = centre.geometry
        for add, e in ((self.dims.addEllipseMajorRadiusDimension, maj_e), (self.dims.addEllipseMinorRadiusDimension, min_e)):
            d = add(el, adsk.core.Point3D.create(g.x + TEXT_OFFSET_CM, g.y + TEXT_OFFSET_CM, 0))
            d.parameter.expression = fx.to_fusion(f"({e}) / 2")
            self.stats["dimensions"] += 1
        self.stats["ellipses"] = self.stats.get("ellipses", 0) + 1

    def inner_offset(self, outer_sketch, center, thickness_e):
        """1.3 shell by inner loft: the outer section's closed spline projected into this sketch (associative,
        made construction) and offset inward by thickness_e; the offset dimension is bound to the expression
        (probe_24: fully constrained, one profile, area = outer - perimeter * t + pi t^2, edits follow)."""
        splines = outer_sketch.sketchCurves.sketchFittedSplines
        if splines.count != 1:
            raise SketchError("E_SKETCH_ENTITY", f"{outer_sketch.name}: tek kesit spline'ı bekleniyor ({splines.count})")
        proj = self.sketch.project(splines.item(0))
        coll = adsk.core.ObjectCollection.create()
        for i in range(proj.count):
            curve = proj.item(i)
            curve.isConstruction = True
            coll.add(curve)
        cu, cv = self.evaluate(center[0]), self.evaluate(center[1])
        before = self.dims.count
        self.sketch.offset(coll, self.sk_point(cu, cv), units.mm_to_cm(self.evaluate(thickness_e)))
        new = [self.dims.item(i) for i in range(before, self.dims.count)]
        if len(new) != 1:
            raise SketchError("E_SKETCH_ENTITY", f"öteleme {len(new)} ölçü verdi (1 bekleniyor)")
        new[0].parameter.expression = fx.to_fusion(thickness_e)
        self.stats["dimensions"] += 1

    def point(self, u_e, v_e):
        """A fully placed sketch point (hole positions)."""
        u, v = self.evaluate(u_e), self.evaluate(v_e)
        p = self.sketch.sketchPoints.add(self.sk_point(u, v))
        self.place(p, "u", u_e, u)
        self.place(p, "v", v_e, v)
        return p

    def entity(self, ent):
        kind = ent["type"]
        if kind in ("rectangle_center", "rectangle_corner"):
            self.rectangle(ent)
        elif kind == "circle":
            self.circle(ent)
        elif kind == "polyline_closed":
            self.polyline_closed(ent)
        elif kind == "fixed_loop":
            self.fixed_loop(ent)
        elif kind == "airfoil":
            self.airfoil(ent)
        elif kind == "polygon":
            self.polygon(ent)
        elif kind == "section":
            self.section(ent)
        elif kind == "point":
            self.loft_point = self.point(*ent["at"])
        elif kind == "slot":
            self.slot(ent)
        elif kind == "profile":
            self.profile(ent)
        else:
            raise SketchError("E_SKETCH_ENTITY", f"desteklenmeyen entity: {kind}")

    def require_fully_constrained(self):
        if not self.sketch.isFullyConstrained:
            raise SketchError("E_SKETCH_UNDERDEFINED", f"sketch tam tanımlı değil ({self.stats}); serbest: {self.free_entities()}")

    def free_entities(self, limit=12):
        """Curves and points that are not fully constrained (sketch cm -> mm), for the error message (lessons 11-12)."""
        def mm(p):
            return [round(units.cm_to_mm(p.x), 3), round(units.cm_to_mm(p.y), 3)]
        out = []
        for i in range(self.sketch.sketchCurves.count):
            c = self.sketch.sketchCurves.item(i)
            if not c.isFullyConstrained and not c.isConstruction:
                out.append(f"{c.objectType.split('::')[-1]} {mm(c.startSketchPoint.geometry)}->{mm(c.endSketchPoint.geometry)}"
                           if hasattr(c, "startSketchPoint") else c.objectType.split("::")[-1])
        for i in range(self.sketch.sketchPoints.count):
            q = self.sketch.sketchPoints.item(i)
            if not q.isFullyConstrained:
                out.append(f"nokta {mm(q.geometry)}")
        return out[:limit]
