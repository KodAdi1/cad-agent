"""Spec sketch planes and fully constrained sketch entities in SolidWorks (probe_06/09, 11-22).

- Planes: origin planes by RefPlane order; offset planes are InsertRefPlane features (<sketch>_Duzlem, D1 bound);
  faces are found through the body (planar, outward normal = spec normal, plane through the spec point; the face
  that contains the point, else the largest coplanar one).
- Sketch axes are not assumed: spec (u, v) -> model point (specs.geometry) -> sketch coordinates through
  ModelToSketchTransform; the sketch axis that carries u / v and the sketch normal sign are measured.
- Geometry is drawn with AddToDB (no inference; shared end points merge, probe_06), then relations, then
  dimensions. Every position is measured from the model origin point along the sketch axis that carries the
  spec coordinate; a zero coordinate gets an alignment relation instead. Dimensions are bound to equations
  AFTER the sketch is closed and renamed (equation names use the final sketch name): self.dims.
- 1.4 (probe_13): angled plane = InsertRefPlane(Angle, |a|, Coincident) on base plane + reference axis (mark 1),
  OptionFlip when the axis feature points against +axis or the angle is negative; rounded rectangle = rectangle +
  CreateFillet on the 4 corner points (SolidWorks adds the equal relations and ONE radius dimension itself:
  self.auto_dims, bound by value); slot / profile drawn with CreateArc, arc direction measured in sketch
  coordinates (the sketch frame may be the mirror of the spec frame); profiles start off target like Fusion's.
"""
import math

import pythoncom
from win32com.client import VARIANT

from specs import airfoil as af
from specs import geometry
from specs import loops as lp
from specs import profiles as pfl
from specs import sections as sec
from specs.geometry import AXIS_VEC, FRAMES
from sw import com, constants, session, units
from sw import expr as swx

M = units.mm_to_m
DIR_TOL = 1e-6
ON_PLANE_TOL_MM = 1e-6
TEXT_OFFSET_M = M(3)   # where dimension text goes; any value works


class SketchError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Plane:
    """A resolved spec plane: SolidWorks entity to sketch on + spec frame + offset along the frame normal."""

    def __init__(self, frame_name, offset_mm, entity, spec_normal, kind, method=None, outward_sign=1):
        self.frame_name, self.offset_mm, self.entity = frame_name, offset_mm, entity
        self.spec_normal, self.kind, self.face_method = spec_normal, kind, method
        self.outward_sign = outward_sign   # face: +1 if its outward normal is the spec normal, -1 if opposite

    def model_mm(self, u, v):
        return geometry.model_mm(self.frame_name, self.offset_mm, u, v)

    def select(self, model, append=False, mark=0):
        model.ClearSelection2(True) if not append else None
        if self.kind == "face":
            return session.select(self.entity, append, mark, model)
        return self.entity.Select2(append, mark)

    def describe(self):
        return {"kind": self.kind, "frame": geometry.frame_label(self.frame_name), "offset_mm": self.offset_mm,
                "spec_normal": list(self.spec_normal), "entity": getattr(self.entity, "Name", "face")}


def _faces_on(body, normal, point_mm):
    out = []
    for face in com.flag(body, "GetFaces").GetFaces() or []:
        f = com.flag(face, "GetSurface", "GetArea", "GetClosestPointOn", "Select4")
        s = com.flag(f.GetSurface(), "IsPlane")
        if not s.IsPlane():
            continue
        n = list(f.Normal)            # outward normal (property)
        if geometry.dot(n, normal) < 1 - DIR_TOL:
            continue
        root = [units.m_to_mm(c) for c in s.PlaneParams[3:6]]   # PlaneParams is a property: [normal, root]
        if abs(geometry.dot([p - r for p, r in zip(point_mm, root)], normal)) <= ON_PLANE_TOL_MM:
            out.append(f)
    return out


def find_face(body, point_mm, normal_key):
    """Planar face for a spec `face` plane: the one containing the point, else the largest coplanar one."""
    normal = AXIS_VEC[normal_key]
    candidates = _faces_on(body, normal, point_mm)
    if not candidates:
        raise SketchError("E_FACE_NOT_FOUND", f"nokta {point_mm} mm ve normal {normal_key} ile düzlem yüz bulunamadı")
    for f in candidates:
        q = f.GetClosestPointOn(*(M(c) for c in point_mm))
        if q and math.dist([units.m_to_mm(c) for c in q[:3]], point_mm) <= ON_PLANE_TOL_MM:
            return f, "contains_point"
    return max(candidates, key=lambda f: f.GetArea()), "largest_coplanar"


def faces_at(body, point_mm, normal_key=None):
    """Faces of the body that contain the point (any surface type; with normal_key only planar faces with that
    outward normal). Used where exactly one face must be meant (shell remove_faces, to_face): no fallback."""
    out = []
    for face in com.flag(body, "GetFaces").GetFaces() or []:
        f = com.flag(face, "GetSurface", "GetClosestPointOn", "Select4")
        q = f.GetClosestPointOn(*(M(c) for c in point_mm))
        if not q or math.dist([units.m_to_mm(c) for c in q[:3]], point_mm) > ON_PLANE_TOL_MM * 1000:
            continue
        if normal_key is not None:
            s = com.flag(f.GetSurface(), "IsPlane")
            if not s.IsPlane() or geometry.dot(list(f.Normal), AXIS_VEC[normal_key]) < 1 - DIR_TOL:
                continue
        out.append(f)
    return out


def single_face(body, point_mm, normal_key, what):
    faces = faces_at(body, point_mm, normal_key)
    if len(faces) != 1:
        extra = f" ve normal {normal_key}" if normal_key else ""
        raise SketchError("E_FACE_NOT_FOUND", f"{what}: nokta {point_mm} mm{extra} ile {len(faces)} yüz bulundu, 1 bekleniyor")
    return faces[0]


def resolve_plane(model, body, plane_spec, evaluate, plane_name, bind, axis=None):
    """plane_spec -> Plane. Offset / angled planes become named reference planes whose distance / angle is bound
    through bind(feature, [(dimension short name prefix, rhs, expected[, unit])]). axis(letter) -> (reference axis
    feature, sign) for angled planes (sign +1 if the feature points along +letter)."""
    ref = plane_spec["ref"]
    if ref not in FRAMES and ref not in ("offset", "face", "angled"):
        raise SketchError("E_PLANE_REF", f"bilinmeyen düzlem: {ref}")
    frame_name, offset_mm, normal = geometry.plane_frame(plane_spec, evaluate)
    if ref in FRAMES:
        return Plane(frame_name, offset_mm, session.origin_plane(model, ref), normal, "origin")
    if ref == "angled":
        ax, sign = axis(plane_spec["axis"])      # created BEFORE selecting (it drops the selection, probe_10)
        angle = evaluate(plane_spec["angle"])
        model.ClearSelection2(True)
        session.origin_plane(model, plane_spec["base"]).Select2(False, 0)
        ax.Select2(True, 1)
        flags = constants.SW["swRefPlaneReferenceConstraint_Angle"]
        if angle * sign < 0:      # SolidWorks turns about the axis FEATURE's direction (probe_13)
            flags |= constants.SW["swRefPlaneReferenceConstraint_OptionFlip"]
        fm = com.flag(model.FeatureManager, "InsertRefPlane")
        plane = fm.InsertRefPlane(flags, units.deg_to_rad(abs(angle)), constants.SW["swRefPlaneReferenceConstraint_Coincident"],
                                  0, 0, 0)
        if plane is None:
            raise SketchError("E_PLANE_FAILED", f"eğik düzlem oluşturulamadı: {plane_spec}")
        plane = session.feature(plane)
        plane.Name = plane_name
        bind(plane, [("D1@", swx.magnitude(plane_spec["angle"], angle), abs(angle), "deg")])
        return Plane(frame_name, offset_mm, plane, normal, "angled")
    if ref == "offset" and abs(offset_mm) <= ON_PLANE_TOL_MM:
        # A.2 (govde_valid K2_Z = 0): a reference plane at distance 0 has no distance dimension to bind; the base
        # origin plane is used (editing that variable later does not move this sketch)
        return Plane(frame_name, 0.0, session.origin_plane(model, plane_spec["base"]), normal, "origin",
                     "offset_zero_base_plane")
    if ref == "offset":
        model.ClearSelection2(True)
        session.origin_plane(model, plane_spec["base"]).Select2(False, 0)
        flags = constants.SW["swRefPlaneReferenceConstraint_Distance"]
        if offset_mm < 0:
            flags |= constants.SW["swRefPlaneReferenceConstraint_OptionFlip"]
        fm = com.flag(model.FeatureManager, "InsertRefPlane")
        plane = fm.InsertRefPlane(flags, M(abs(offset_mm)), 0, 0, 0, 0)
        if plane is None:
            raise SketchError("E_PLANE_FAILED", f"offset düzlem oluşturulamadı: {plane_spec}")
        plane = session.feature(plane)
        plane.Name = plane_name
        bind(plane, [("D1@", swx.magnitude(plane_spec["distance"], offset_mm), abs(offset_mm))])
        return Plane(frame_name, offset_mm, plane, normal, "offset")
    if body is None:
        raise SketchError("E_FACE_NOT_FOUND", "face düzlemi için önce bir gövde olmalı")
    point = [evaluate(e) for e in plane_spec["point"]]
    face, method = find_face(body, point, plane_spec["normal"])
    return Plane(frame_name, offset_mm, face, normal, "face", method)


class SketchBuilder:
    """Draws spec entities into the ACTIVE sketch of model. dims: [(display dimension, rhs, expected mm)]."""

    def __init__(self, sw, model, sketch, plane, evaluate):
        self.sw, self.model, self.sketch, self.plane, self.evaluate = sw, model, sketch, plane, evaluate
        self.sm = com.flag(model.SketchManager, "CreateLine", "CreatePoint", "CreateCircleByRadius", "CreateArc",
                           "CreateFillet")
        self.origin = session.origin_point(model)
        self.fixed = {}   # spec fixed_geometry (1.1), set by the builder
        self.native_ellipse = False   # 11-29: {"superellipse": 2} as a sketch ellipse (the builder: not in a loft)
        self.dims = []
        self.auto_dims = []   # [(expected mm, rhs)]: dimensions SolidWorks adds itself (sketch fillet radius)
        self.stats = {"dimensions": 0, "alignments": 0, "hv_relations": 0, "midpoints": 0}
        p0 = session.to_sketch(sw, sketch, [M(c) for c in plane.model_mm(0, 0)])
        pu = session.to_sketch(sw, sketch, [M(c) for c in plane.model_mm(1, 0)])
        pv = session.to_sketch(sw, sketch, [M(c) for c in plane.model_mm(0, 1)])
        pn = session.to_sketch(sw, sketch, [M(c + n) for c, n in zip(plane.model_mm(0, 0), plane.spec_normal)])
        for name, q in (("orijin", p0), ("u", pu), ("v", pv)):   # a plane turned the wrong way fails here
            if abs(q[2]) > M(ON_PLANE_TOL_MM):
                raise SketchError("E_SKETCH_OFF_PLANE",
                                  f"spec düzlemi ({name}) sketch düzleminde değil (z={units.m_to_mm(q[2])} mm)")
        self.p0 = p0[:2]
        self.du = [(a - b) / M(1) for a, b in zip(pu[:2], p0[:2])]   # sketch vector of +1 mm along u
        self.dv = [(a - b) / M(1) for a, b in zip(pv[:2], p0[:2])]
        self.axes = {}
        for coord, d in (("u", self.du), ("v", self.dv)):
            if abs(abs(d[0]) - 1) <= DIR_TOL and abs(d[1]) <= DIR_TOL:
                self.axes[coord] = "x"
            elif abs(abs(d[1]) - 1) <= DIR_TOL and abs(d[0]) <= DIR_TOL:
                self.axes[coord] = "y"
            else:
                raise SketchError("E_SKETCH_AXES", f"sketch ekseni spec {coord} ile hizalı değil ({d})")
        if self.axes["u"] == self.axes["v"]:
            raise SketchError("E_SKETCH_AXES", f"u ve v aynı sketch eksenine düşüyor: {self.axes}")
        nz = (pn[2] - p0[2]) / M(1)
        if abs(abs(nz) - 1) > DIR_TOL:
            raise SketchError("E_SKETCH_AXES", f"sketch normali spec normaline paralel değil ({nz})")
        self.normal_sign = 1 if nz > 0 else -1
        # the sketch (x, y) frame is the mirror of the spec (u, v) frame: "right of travel" swaps (thin walls)
        self.mirrored = self.du[0] * self.dv[1] - self.du[1] * self.dv[0] < 0

    # -- geometry helpers ------------------------------------------------------------------------------
    def xy(self, u, v):
        """(u, v) mm -> sketch (x, y) m."""
        return (self.p0[0] + M(u * self.du[0] + v * self.dv[0]), self.p0[1] + M(u * self.du[1] + v * self.dv[1]))

    def _select(self, *objs):
        self.model.ClearSelection2(True)
        for o in objs:
            session.select(o)

    def relation(self, name, *objs):
        self._select(*objs)
        self.model.SketchAddConstraints(name)

    def dimension(self, kind, objs, rhs, expected_mm, text_xy):
        """kind: 'h' / 'v' (between two points along sketch x / y) or 'smart' (line length, circle diameter)."""
        self._select(*objs)
        add = {"h": self.model.AddHorizontalDimension2, "v": self.model.AddVerticalDimension2,
               "smart": self.model.AddDimension2}[kind]
        dd = add(text_xy[0], text_xy[1], 0)
        if dd is None:
            raise SketchError("E_SKETCH_DIMENSION", f"ölçü eklenemedi ({kind}, {rhs})")
        self.dims.append((dd, rhs, expected_mm))
        self.stats["dimensions"] += 1
        return dd

    def place(self, pt, coord, expr, value, base=None):
        """Fix spec coordinate coord ('u' / 'v') of sketch point pt at expr (value mm) from the model origin, or from
        sketch point `base` (A.2: spline fit points from their section's anchor)."""
        axis = self.axes[coord]
        ref = base if base is not None else self.origin
        if abs(value) <= swx.ZERO_MM:
            # same sketch x -> vertical points relation, same sketch y -> horizontal points relation
            self.relation("sgVERTICALPOINTS2D" if axis == "x" else "sgHORIZONTALPOINTS2D", ref, pt)
            self.stats["alignments"] += 1
            return
        x, y = com.flag(pt, "Select4").X, pt.Y
        self.dimension("h" if axis == "x" else "v", (ref, pt), swx.magnitude(expr, value), abs(value),
                       (x + TEXT_OFFSET_M, y + TEXT_OFFSET_M))

    def closed_loop(self, uv_values):
        """Closed polyline through (u, v) mm points; lines[i] runs from point i to point i+1, each with an H/V
        relation. Returns the line segments."""
        pts = [self.xy(u, v) for u, v in uv_values]
        lines = []
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            ln = self.sm.CreateLine(a[0], a[1], 0, b[0], b[1], 0)
            if ln is None:
                raise SketchError("E_SKETCH_ENTITY", f"çizgi çizilemedi: {uv_values[i]} -> {uv_values[(i + 1) % len(pts)]}")
            lines.append(com.flag(ln, "Select4", "GetStartPoint2", "GetEndPoint2"))
        for i, ln in enumerate(lines):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            if abs(a[1] - b[1]) <= M(ON_PLANE_TOL_MM):
                self.relation("sgHORIZONTAL2D", ln)
            elif abs(a[0] - b[0]) <= M(ON_PLANE_TOL_MM):
                self.relation("sgVERTICAL2D", ln)
            else:
                raise SketchError("E_SKETCH_NOT_ORTHO", "çizgi sketch eksenlerine paralel değil")
            self.stats["hv_relations"] += 1
        return lines

    def _line_axis(self, i, pts):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        return "x" if abs(a[1] - b[1]) <= M(ON_PLANE_TOL_MM) else "y"

    # -- entities ----------------------------------------------------------------------------------------
    def rectangle(self, ent):
        w_e, h_e = ent["width"], ent["height"]
        w, h = self.evaluate(w_e), self.evaluate(h_e)
        key = "center" if ent["type"] == "rectangle_center" else "corner"
        ru_e, rv_e = ent[key]
        ru, rv = self.evaluate(ru_e), self.evaluate(rv_e)
        u0, v0 = (ru - w / 2, rv - h / 2) if key == "center" else (ru, rv)
        corners = [(u0, v0), (u0 + w, v0), (u0 + w, v0 + h), (u0, v0 + h)]
        lines = self.closed_loop(corners)
        mid = self.xy(u0 + w / 2, v0 + h / 2)
        # lines[0] runs along u, lines[1] along v: their lengths are width and height
        self.dimension("smart", (lines[0],), swx.to_sw(w_e), w, (mid[0], mid[1]))
        self.dimension("smart", (lines[1],), swx.to_sw(h_e), h, (mid[0] + TEXT_OFFSET_M, mid[1]))
        if key == "center":
            a, c = self.xy(*corners[0]), self.xy(*corners[2])
            diag = com.flag(self.sm.CreateLine(a[0], a[1], 0, c[0], c[1], 0), "Select4")
            diag.ConstructionGeometry = True
            cen = self.xy(ru, rv)
            ref = com.flag(self.sm.CreatePoint(cen[0], cen[1], 0), "Select4")
            self.relation("sgATMIDDLE", ref, diag)
            self.stats["midpoints"] += 1
        else:
            ref = lines[0].GetStartPoint2()
        self.place(ref, "u", ru_e, ru)
        self.place(ref, "v", rv_e, rv)
        if "corner_radius" in ent:
            r = self.evaluate(ent["corner_radius"])
            self._select(*[ln.GetStartPoint2() for ln in lines])
            if self.sm.CreateFillet(M(r), constants.SW["swConstrainedCornerKeepGeometry"]) is None:
                raise SketchError("E_SKETCH_ENTITY", "köşeler yuvarlatılamadı (CreateFillet)")
            self.auto_dims.append((r, swx.to_sw(ent["corner_radius"])))
            self.stats["arcs"] = self.stats.get("arcs", 0) + 4

    # -- 1.4 arcs ----------------------------------------------------------------------------------------
    def _arc(self, c_uv, s_uv, e_uv, m_uv):
        """Arc centre c from s to e through m (all (u, v) mm); direction measured in sketch coordinates."""
        c, s, e, m = (self.xy(*q) for q in (c_uv, s_uv, e_uv, m_uv))
        cross = (s[0] - c[0]) * (m[1] - c[1]) - (s[1] - c[1]) * (m[0] - c[0])
        arc = self.sm.CreateArc(c[0], c[1], 0, s[0], s[1], 0, e[0], e[1], 0, 1 if cross > 0 else -1)
        if arc is None:
            raise SketchError("E_SKETCH_ENTITY", f"yay çizilemedi: {s_uv} -> {e_uv}")
        return com.flag(arc, "Select4", "GetStartPoint2", "GetEndPoint2", "GetCenterPoint2")

    def _line(self, a_uv, b_uv):
        a, b = self.xy(*a_uv), self.xy(*b_uv)
        ln = self.sm.CreateLine(a[0], a[1], 0, b[0], b[1], 0)
        if ln is None:
            raise SketchError("E_SKETCH_ENTITY", f"çizgi çizilemedi: {a_uv} -> {b_uv}")
        return com.flag(ln, "Select4", "GetStartPoint2", "GetEndPoint2")

    def slot(self, ent):
        """Two lines along the orientation (H/V), two end arcs tangent to both, radius = width / 2, distance between
        the arc centres = length, centre point (midpoint of a construction line between the centres) placed."""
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
        low = self._line(uv(c1, 0, -1), uv(c2, 0, -1))
        right = self._arc(c2, uv(c2, 0, -1), uv(c2, 0, 1), uv(c2, 1, 0))
        high = self._line(uv(c2, 0, 1), uv(c1, 0, 1))
        left = self._arc(c1, uv(c1, 0, 1), uv(c1, 0, -1), uv(c1, -1, 0))
        for x, y in ((low, right), (right, high), (high, left), (left, low)):
            self.relation("sgTANGENT", x, y)
        along = self.axes[o]
        for ln in (low, high):
            self.relation("sgHORIZONTAL2D" if along == "x" else "sgVERTICAL2D", ln)
            self.stats["hv_relations"] += 1
        g = self.xy(*uv(c2, 1, 0))
        self.dimension("smart", (right,), f"({swx.to_sw(ent['width'])}) / 2", r, (g[0] + TEXT_OFFSET_M, g[1]))
        self.dimension("h" if along == "x" else "v", (left.GetCenterPoint2(), right.GetCenterPoint2()),
                       swx.to_sw(ent["length"]), length, (self.xy(cu, cv)[0], self.xy(cu, cv)[1] + TEXT_OFFSET_M))
        p, q = self.xy(*c1), self.xy(*c2)
        axis_line = com.flag(self.sm.CreateLine(p[0], p[1], 0, q[0], q[1], 0), "Select4")
        axis_line.ConstructionGeometry = True
        cen = self.xy(cu, cv)
        ref = com.flag(self.sm.CreatePoint(cen[0], cen[1], 0), "Select4")
        self.relation("sgATMIDDLE", ref, axis_line)
        self.stats["midpoints"] += 1
        self.place(ref, "u", cu_e, cu)
        self.place(ref, "v", cv_e, cv)
        self.stats["arcs"] = self.stats.get("arcs", 0) + 2

    def profile(self, ent):
        """Lines / arcs (radius dimension) / tangent arcs (sgTANGENT); every vertex placed from the origin. Drawn off
        target (specs.profiles.drawn_vertices, as in Fusion); the equations bring it to the target when bound."""
        loop, problems = pfl.entity_loop(ent, self.evaluate)
        if loop is None:
            raise SketchError("E_SKETCH_ENTITY", f"profil kurulamıyor: {problems}")
        closed = not pfl.is_open(ent)   # 1.5: an open chain (thin features only) also places its last end point
        edges = lp.edges(loop)
        verts = pfl.drawn_vertices(loop, closed)
        curves = []
        for k, (p0, p1, bulge) in enumerate(edges):
            q0, q1 = verts[k], verts[(k + 1) % len(verts)]
            if bulge:
                centre, _, _, _ = lp.arc_geometry(q0, q1, bulge)
                curves.append(self._arc(centre, q0, q1, lp.arc_mid(q0, q1, bulge)))
            else:
                curves.append(self._line(q0, q1))
        segs = ent["segments"]
        for k, s in enumerate(segs):
            if s[0] == "tangent_arc":
                self.relation("sgTANGENT", curves[k - 1], curves[k])
        exprs = [ent["start"]] + [s[1:3] for s in segs[:-1]]
        for k, curve in enumerate(curves):
            u0, v0 = edges[k][0]
            self.place(curve.GetStartPoint2(), "u", exprs[k][0], u0)
            self.place(curve.GetStartPoint2(), "v", exprs[k][1], v0)
        if not closed:
            u1, v1 = edges[-1][1]
            self.place(curves[-1].GetEndPoint2(), "u", segs[-1][1], u1)
            self.place(curves[-1].GetEndPoint2(), "v", segs[-1][2], v1)
        for k, s in enumerate(segs):
            if s[0] == "arc":
                g = self.xy(*lp.arc_mid(verts[k], verts[(k + 1) % len(verts)], edges[k][2]))
                self.dimension("smart", (curves[k],), swx.to_sw(s[3]), self.evaluate(s[3]),
                               (g[0] + TEXT_OFFSET_M, g[1] + TEXT_OFFSET_M))
        self.stats["arcs"] = self.stats.get("arcs", 0) + sum(1 for s in segs if s[0] != "line")

    def circle(self, ent):
        cu_e, cv_e = ent["center"]
        cu, cv = self.evaluate(cu_e), self.evaluate(cv_e)
        d = self.evaluate(ent["diameter"])
        c = self.xy(cu, cv)
        circ = self.sm.CreateCircleByRadius(c[0], c[1], 0, M(d / 2))
        if circ is None:
            raise SketchError("E_SKETCH_ENTITY", f"daire çizilemedi: {ent}")
        circ = com.flag(circ, "Select4", "GetCenterPoint2")
        self.place(circ.GetCenterPoint2(), "u", cu_e, cu)
        self.place(circ.GetCenterPoint2(), "v", cv_e, cv)
        self.dimension("smart", (circ,), swx.to_sw(ent["diameter"]), d, (c[0] + M(d / 2), c[1] + M(d / 2)))

    def polyline_closed(self, ent):
        exprs = ent["points"]
        vals = [(self.evaluate(u), self.evaluate(v)) for u, v in exprs]
        lines = self.closed_loop(vals)
        pts = [self.xy(u, v) for u, v in vals]
        # a line along one sketch axis has a constant coordinate on the other: dimension that one, from the
        # line's start point (n lines -> n positions + n H/V = fully defined)
        for i, ln in enumerate(lines):
            constant_axis = "y" if self._line_axis(i, pts) == "x" else "x"
            coord = "u" if self.axes["u"] == constant_axis else "v"
            k = 0 if coord == "u" else 1
            self.place(ln.GetStartPoint2(), coord, exprs[i][k], vals[i][k])

    # -- 1.2 / 1.3 splines (A.2, probe_24) ---------------------------------------------------------------------
    def _spline(self, uv_points):
        data = [c for u, v in uv_points for c in (*self.xy(u, v), 0.0)]
        sp = com.flag(self.sm, "CreateSpline2").CreateSpline2(
            VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(c) for c in data]), True)
        if sp is None:
            raise SketchError("E_SKETCH_ENTITY", "spline çizilemedi")
        return com.flag(sp, "GetPoints2")

    def _anchor(self, u_e, v_e):
        u, v = self.evaluate(u_e), self.evaluate(v_e)
        x, y = self.xy(u, v)
        p = com.flag(self.sm.CreatePoint(x, y, 0), "Select4")
        self.place(p, "u", u_e, u)
        self.place(p, "v", v_e, v)
        return p

    @staticmethod
    def _scaled(size_e, k):
        """Spec text of size * k (k a profile coordinate, sign kept by `magnitude` in place())."""
        return (size_e if size_e.strip().isidentifier() else f"({size_e})") + f" * {k:.8f}"

    def airfoil(self, ent):
        """1.2 wing section: an open spline through the profile points at the chord from a leading-edge anchor,
        trailing edge closed by a line. Unlike Fusion (drawn at a reference chord and scaled, probe_18), every fit
        point is dimensioned from the anchor by 'Chord * k' (A.2): the spline follows the chord without a scale
        feature."""
        name = ent["profile"]
        if name not in (self.fixed or {}).get("profiles", {}):
            raise SketchError("E_SKETCH_ENTITY", f"fixed_geometry.profiles içinde {name!r} yok")
        pts = af.profile_points(self.fixed["profiles"][name])
        chord_e = ent["chord"]
        lu_e, lv_e = ent["leading_edge"]
        c, lu, lv = self.evaluate(chord_e), self.evaluate(lu_e), self.evaluate(lv_e)
        sp = self._spline([(lu + c * x, lv + c * y) for x, y in pts])
        fit = list(sp.GetPoints2() or [])
        if len(fit) != len(pts):
            raise SketchError("E_SKETCH_ENTITY", f"{name}: spline {len(fit)} fit noktası verdi, {len(pts)} bekleniyor")
        a, b = self.xy(lu + c * pts[0][0], lv + c * pts[0][1]), self.xy(lu + c * pts[-1][0], lv + c * pts[-1][1])
        te = self.sm.CreateLine(a[0], a[1], 0, b[0], b[1], 0)
        if te is None:
            raise SketchError("E_SKETCH_ENTITY", f"{name}: firar kenarı çizilemedi")
        te = com.flag(te, "GetStartPoint2", "GetEndPoint2")   # spline ends do not merge with line ends (probe_24b)
        self.relation("sgCOINCIDENT", com.flag(te.GetStartPoint2(), "Select4"), com.flag(fit[0], "Select4"))
        self.relation("sgCOINCIDENT", com.flag(te.GetEndPoint2(), "Select4"), com.flag(fit[-1], "Select4"))
        anchor = self._anchor(lu_e, lv_e)
        for p, (x, y) in zip(fit, pts):
            p = com.flag(p, "Select4")
            self.place(p, "u", self._scaled(chord_e, x), c * x, base=anchor)
            self.place(p, "v", self._scaled(chord_e, y), c * y, base=anchor)
        self.stats["spline_points"] = self.stats.get("spline_points", 0) + len(pts)

    def section(self, ent):
        """1.3 closed section: a closed spline through the unit profile scaled by width / height around a centre
        anchor; fit points dimensioned from the anchor by 'Width * k' / 'Height * k'. Mirror-symmetric profiles:
        only the source quarter is dimensioned, the rest get sgSYMMETRIC about construction lines anchor -> axis
        point (as fusion/sketcher.section, probe_25). {"superellipse": 2} outside a loft: ellipse()."""
        if self.native_ellipse and sec.is_ellipse(ent["profile"]):
            return self.ellipse(ent)
        try:
            unit = sec.resolve(ent["profile"], (self.fixed or {}).get("sections", {}))
        except KeyError:
            raise SketchError("E_SKETCH_ENTITY", f"fixed_geometry.sections içinde {ent['profile']!r} yok")
        cu_e, cv_e = ent["center"]
        w_e, h_e = ent["width"], ent["height"]
        cu, cv, w, h = self.evaluate(cu_e), self.evaluate(cv_e), self.evaluate(w_e), self.evaluate(h_e)
        sp = self._spline([(cu + w * kx, cv + h * ky) for kx, ky in unit] + [(cu + w * unit[0][0], cv + h * unit[0][1])])
        fit = list(sp.GetPoints2() or [])[:len(unit)]
        if len(fit) != len(unit):
            raise SketchError("E_SKETCH_ENTITY", f"kesit spline'ı {len(fit)} fit noktası verdi ({len(unit)} bekleniyor)")
        anchor = self._anchor(cu_e, cv_e)
        source = sec.mirror_sources(unit)
        for i, (kx, ky) in enumerate(unit):
            if i in source:
                continue
            p = com.flag(fit[i], "Select4")
            self.place(p, "u", self._scaled(w_e, kx), w * kx, base=anchor)
            self.place(p, "v", self._scaled(h_e, ky), h * ky, base=anchor)
        axes = {}
        for axis in sorted({a for a, _ in source.values()}):
            end = com.flag(fit[sec.axis_point(unit, axis)], "Select4")
            ln = self.sm.CreateLine(anchor.X, anchor.Y, 0, end.X, end.Y, 0)
            if ln is None:
                raise SketchError("E_SKETCH_ENTITY", "kesit simetri ekseni çizilemedi")
            ln.ConstructionGeometry = True
            ln = com.flag(ln, "Select4", "GetStartPoint2", "GetEndPoint2")
            # spline fit points (and the anchor) do not merge with new line ends (probe_24b: 27 points, not 25)
            self.relation("sgCOINCIDENT", com.flag(ln.GetStartPoint2(), "Select4"), anchor)
            self.relation("sgCOINCIDENT", com.flag(ln.GetEndPoint2(), "Select4"), end)
            axes[axis] = ln
        for i, (axis, j) in source.items():
            self.relation("sgSYMMETRIC", com.flag(fit[i], "Select4"), com.flag(fit[j], "Select4"), axes[axis])
        self.stats["spline_points"] = self.stats.get("spline_points", 0) + len(unit)
        self.stats["symmetries"] = self.stats.get("symmetries", 0) + len(source)

    def ellipse(self, ent):
        """11-29 (probe_26): a {"superellipse": 2} section as the CAD's own ellipse. Centre placed like a sketch
        point; the major axis along u (along v when height > width at build time) held by a horizontal / vertical
        points relation centre -> major point; half axes dimensioned centre -> major / minor point as
        '(width) / 2' and '(height) / 2': fully defined with 3-4 dimensions. An edit that makes the other axis longer
        rebuilds fine (probe_26 D2)."""
        cu_e, cv_e = ent["center"]
        w_e, h_e = ent["width"], ent["height"]
        cu, cv, w, h = self.evaluate(cu_e), self.evaluate(cv_e), self.evaluate(w_e), self.evaluate(h_e)
        along_u = w >= h
        c = self.xy(cu, cv)
        pu, pv = self.xy(cu + w / 2, cv), self.xy(cu, cv + h / 2)
        major, minor = (pu, pv) if along_u else (pv, pu)
        seg = com.flag(self.sm, "CreateEllipse").CreateEllipse(c[0], c[1], 0.0, major[0], major[1], 0.0,
                                                                 minor[0], minor[1], 0.0)
        if seg is None:
            raise SketchError("E_SKETCH_ENTITY", f"elips çizilemedi: {ent}")
        seg = com.flag(seg, "GetCenterPoint2", "GetMajorPoint2", "GetMinorPoint2")
        centre = com.flag(seg.GetCenterPoint2(), "Select4")
        p_major = com.flag(seg.GetMajorPoint2(), "Select4")
        p_minor = com.flag(seg.GetMinorPoint2(), "Select4")
        self.place(centre, "u", cu_e, cu)
        self.place(centre, "v", cv_e, cv)
        ax = self.axes["u" if along_u else "v"]   # sketch axis of the major direction
        self.relation("sgHORIZONTALPOINTS2D" if ax == "x" else "sgVERTICALPOINTS2D", centre, p_major)
        (maj_e, maj), (min_e, mn) = ((w_e, w), (h_e, h)) if along_u else ((h_e, h), (w_e, w))
        self.dimension("h" if ax == "x" else "v", (centre, p_major), swx.to_sw(f"({maj_e}) / 2"), maj / 2,
                       (major[0] + TEXT_OFFSET_M, major[1] + TEXT_OFFSET_M))
        self.dimension("v" if ax == "x" else "h", (centre, p_minor), swx.to_sw(f"({min_e}) / 2"), mn / 2,
                       (minor[0] + TEXT_OFFSET_M, minor[1] + TEXT_OFFSET_M))
        self.stats["ellipses"] = self.stats.get("ellipses", 0) + 1

    def point_entity(self, ent):
        """1.3 loft end: one placed sketch point."""
        self._anchor(*ent["at"])

    # -- 1.1 fixed geometry (DXF; A.1, 11-28) --------------------------------------------------------------------
    def _fix(self, *objs):
        self.relation("sgFIXED", *objs)

    def fixed_loop(self, ent):
        """A closed loop of lines and arcs from fixed_geometry.loops, drawn where the numbers say and fixed (no
        dimensions, like Fusion): every curve and its end points get a Fix relation. Shared end points merge
        (AddToDB, probe_06); arcs are drawn through their middle point, so the sketch's handedness does not matter."""
        name = ent["loop"]
        loops = (self.fixed or {}).get("loops", {})
        if name not in loops:
            raise SketchError("E_SKETCH_ENTITY", f"fixed_geometry.loops içinde {name!r} yok")
        curves = []
        for p0, p1, b in lp.edges(loops[name]):
            if b:
                centre, _, _, _ = lp.arc_geometry(p0, p1, b)
                curves.append(self._arc(centre, p0, p1, lp.arc_mid(p0, p1, b)))
            else:
                curves.append(self._line(p0, p1))
        for c in curves:
            self._fix(c)
            self._fix(c.GetStartPoint2(), c.GetEndPoint2())
        self.stats["fixed_curves"] = self.stats.get("fixed_curves", 0) + len(curves)

    @staticmethod
    def fixed_points_of(spec, name):
        return [(float(u), float(v)) for u, v in spec.get("fixed_geometry", {}).get("points", {}).get(name, [])]

    def fixed_point_list(self, name):
        pts = (self.fixed or {}).get("points", {})
        if name not in pts:
            raise SketchError("E_SKETCH_ENTITY", f"fixed_geometry.points içinde {name!r} yok")
        return [(float(u), float(v)) for u, v in pts[name]]

    def fixed_hole_points(self, existing, name):
        """Hole Wizard placement at fixed_geometry.points[name]: existing points moved, missing ones created, each
        fixed in place (no dimensions)."""
        out = []
        for i, (u, v) in enumerate(self.fixed_point_list(name)):
            x, y = self.xy(u, v)
            if i < len(existing):
                p = com.flag(existing[i], "SetCoords", "Select4")
                if not p.SetCoords(x, y, 0):
                    raise SketchError("E_SKETCH_ENTITY", f"delik noktası taşınamadı: {(u, v)}")
            else:
                p = self.sm.CreatePoint(x, y, 0)
                if p is None:
                    raise SketchError("E_SKETCH_ENTITY", f"delik noktası eklenemedi: {(u, v)}")
                p = com.flag(p, "Select4")
            self._fix(p)
            out.append(p)
        self.stats["fixed_points"] = self.stats.get("fixed_points", 0) + len(out)
        return out

    def fixed_circle(self, u, v, diameter_expr):
        """A circle with a fixed centre at (u, v) mm and its diameter bound to the spec expression (cut holes)."""
        d = self.evaluate(diameter_expr)
        c = self.xy(u, v)
        circ = self.sm.CreateCircleByRadius(c[0], c[1], 0, M(d / 2))
        if circ is None:
            raise SketchError("E_SKETCH_ENTITY", f"daire çizilemedi: {(u, v)}")
        circ = com.flag(circ, "Select4", "GetCenterPoint2")
        self._fix(circ.GetCenterPoint2())
        self.dimension("smart", (circ,), swx.to_sw(diameter_expr), d, (c[0] + M(d / 2), c[1] + M(d / 2)))

    def points(self, existing, positions):
        """Hole placement (Hole Wizard position sketch): existing sketch points are moved, missing ones created;
        each placed at its (u, v) expressions. Returns the sketch points."""
        out = []
        for i, (u_e, v_e) in enumerate(positions):
            u, v = self.evaluate(u_e), self.evaluate(v_e)
            x, y = self.xy(u, v)
            if i < len(existing):
                p = com.flag(existing[i], "SetCoords", "Select4")
                if not p.SetCoords(x, y, 0):
                    raise SketchError("E_SKETCH_ENTITY", f"delik noktası taşınamadı: {(u_e, v_e)}")
            else:
                p = self.sm.CreatePoint(x, y, 0)
                if p is None:
                    raise SketchError("E_SKETCH_ENTITY", f"delik noktası eklenemedi: {(u_e, v_e)}")
                p = com.flag(p, "Select4")
            out.append((p, (u_e, u), (v_e, v)))
        if len(existing) > len(positions):
            raise SketchError("E_SKETCH_ENTITY", f"Hole Wizard {len(existing)} nokta getirdi, {len(positions)} bekleniyor")
        return out

    def entity(self, ent):
        kind = ent["type"]
        if kind in ("rectangle_center", "rectangle_corner"):
            self.rectangle(ent)
        elif kind == "circle":
            self.circle(ent)
        elif kind == "polyline_closed":
            self.polyline_closed(ent)
        elif kind == "slot":
            self.slot(ent)
        elif kind == "profile":
            self.profile(ent)
        elif kind == "fixed_loop":
            self.fixed_loop(ent)
        elif kind == "airfoil":
            self.airfoil(ent)
        elif kind == "section":
            self.section(ent)
        elif kind == "point":
            self.point_entity(ent)
        elif kind == "polygon":   # 11-25: a closed chain of lines = a line-only profile (same placement rules)
            pts = ent["points"]
            self.profile({"type": "profile", "start": pts[0], "segments": [["line", *q] for q in pts[1:] + pts[:1]]})
        else:
            raise SketchError("E_NOT_IMPLEMENTED", f"SolidWorks builder'da henüz yok: sketch öğesi {kind}")

    def status(self):
        return com.flag(self.sketch, "GetConstrainedStatus").GetConstrainedStatus()
