"""What a correct build must look like, derived from the spec alone (CAD-independent), plus the optional
spec `checks` and the tests' expected.json. Pure Python; all lengths in mm.

Derived from the spec:
- holes: `hole` features and the circles of `cut` extrudes, copied by rectangular / full-turn circular
  patterns and mirrors (chains included). A hole = (axis, position across the axis, diameter).
- bbox upper bound: union of the boxes of material-adding features (new_body / join extrudes and revolves,
  and their pattern / mirror copies). Cuts, fillets and chamfers cannot put material outside it.
- holes_complete is False where the derivation cannot be exact (revolve cut, pattern that tilts a hole axis,
  cut circle on an angled plane); then extra holes are not judged.
- 1.5: thin walls (box of the offset profile, tube bore as a hole), blind hole depth and drill tip cone, counterbore
  as a second hole on the same line, angled revolve box and angled circular pattern copies (positive angle =
  right-hand about +axis in both CADs, probe_27 / probe_14).
"""
import math

from specs import expressions as sx
from specs import airfoil as af
from specs import geometry as g
from specs import loops as lp
from specs import profiles as pf
from specs import sections as sec

TOL = 1e-6  # mm, for de-duplicating derived holes
MASS_TOL_REL = 0.005   # spec checks.mass default: a drawing's mass is rounded (CSWA accepts 1 %)


def _hole(axis, point, diameter, source, countersink=None, depth=None, tip=None):
    """countersink: {"diameter", "angle"} in mm / deg. It opens where the hole starts: `point` lies on the hole's
    start plane, so point[axis] is the coordinate of the countersink's large end (probe_09).
    depth (1.5): length of this hole's cylinder (blind holes); tip: drill tip cone angle (deg) at its bottom."""
    k = g.AXES.index(axis)
    out = {"axis": axis, "point": list(point), "diameter": diameter, "source": source,
           "at": {g.AXES[i].lower(): round(point[i], 9) + 0.0 for i in range(3) if i != k}}  # + 0.0: no -0.0
    if countersink:
        out["countersink"] = dict(countersink, opening=round(point[k], 9) + 0.0)
    if depth is not None:
        out["depth"] = depth
    if tip is not None:
        out["tip"] = tip
    return out


def _copy(h, axis, point, source):
    """A pattern / mirror copy of a derived hole: same diameter, countersink, depth and tip."""
    return _hole(axis, point, h["diameter"], source, h.get("countersink"), h.get("depth"), h.get("tip"))


PERP = {"X": (1, 2), "Y": (2, 0), "Z": (0, 1)}   # (a, b): rotation about the axis turns +a toward +b (right-hand)


def _swept(points, axis, angle):
    """Points bounding the solid swept by rotating `points` (one half-plane of a revolve profile) by `angle` deg
    right-hand about the origin axis: each point at its start and end angle and at every axis direction in between."""
    a, b = PERP[axis]
    out = []
    for q in points:
        rho = math.hypot(q[a], q[b])
        phi0 = math.atan2(q[b], q[a])
        sweep = math.radians(angle)
        angles = [phi0, phi0 + sweep] + [k * math.pi / 2 for k in range(4)
                                         if lp.angle_in_sweep(k * math.pi / 2, phi0, sweep)]
        for phi in angles:
            r = list(q)
            r[a], r[b] = rho * math.cos(phi), rho * math.sin(phi)
            out.append(r)
    return out


def _box_points(lo, hi):
    return [[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]


def _bounds(points):
    return [min(p[i] for p in points) for i in range(3)], [max(p[i] for p in points) for i in range(3)]


def _rotate(p, axis, deg):
    """Rotation about an origin axis (right-hand rule)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    x, y, z = p
    if axis == "X":
        return [x, y * c - z * s, y * s + z * c]
    if axis == "Y":
        return [x * c + z * s, y, -x * s + z * c]
    return [x * c - y * s, x * s + y * c, z]


def _reflect(p, plane):
    k = {"XY": 2, "XZ": 1, "YZ": 0}[plane]
    return [-c if i == k else c for i, c in enumerate(p)]


def _axis_after_rotation(axis, rot_axis, deg):
    """Axis letter of a hole axis after rotation, or None if it is no longer axis-aligned."""
    v = _rotate(g.UNIT[axis], rot_axis, deg)
    for i, c in enumerate(v):
        if abs(abs(c) - 1) < 1e-9:
            return g.AXES[i]
    return None


class _Deriver:
    def __init__(self, spec, values):
        self.spec = spec
        self.values = values
        self.sketches = {f["id"]: f for f in spec["features"] if f["type"] == "sketch"}
        self.fixed = spec.get("fixed_geometry", {})  # part_spec 1.1: plain numbers in mm, not expressions
        self.margin = 0.0   # how far splines may bulge beyond their fit points (airfoil sections), mm
        self.bbox_exact = True   # False: the bound is the sections' union, a smooth loft may bulge beyond it
        self.made = {}           # feature id -> {"holes": [...], "solids": [[points], ...]}
        self.notes = []
        self.holes_complete = True
        self.revolve_axes = []
        self.lofts = sec.loft_sketches(spec)   # 11-29: their sections stay splines

    def ev(self, expr):
        return sx.evaluate(expr, self.values)

    def count(self, expr, fid):
        n = self.ev(expr)
        if abs(n - round(n)) > 1e-9 or round(n) < 1:
            raise ValueError(f"{fid}: adet tam sayı ve ≥ 1 olmalı: {expr} = {n}")
        return int(round(n))

    # -- per feature ---------------------------------------------------------------------------------
    def run(self):
        for f in self.spec["features"]:
            handler = getattr(self, "_" + f["type"], None)
            self.made[f["id"]] = handler(f) if handler else {"holes": [], "solids": []}
        holes, solids = [], []
        for made in self.made.values():
            holes.extend(made["holes"])
            solids.extend(made["solids"])
        return _dedupe(holes), solids

    def _hole(self, f):
        frame, offset, _ = g.plane_frame(f["plane"], self.ev)
        axis = g.normal_axis(frame)
        d = self.ev(f["diameter"])
        if isinstance(f["positions"], dict):
            uv = [(float(u), float(v)) for u, v in self.fixed["points"][f["positions"]["fixed_points"]]]
        else:
            uv = [(self.ev(u), self.ev(v)) for u, v in f["positions"]]
        cs = None
        if "countersink" in f:
            cs = {"diameter": self.ev(f["countersink"]["diameter"]), "angle": self.ev(f["countersink"]["angle"])}
        depth = tip = None
        if f["depth"]["type"] == "blind":
            depth = self.ev(f["depth"]["depth"])
            tip = self.ev(f["depth"].get("tip_angle", "0")) or 118.0   # CAD default tip (probe_27)
            tip = None if abs(tip - 180) <= 1e-9 else tip                   # 180 = flat bottom, no cone
        cb = f.get("counterbore")
        cb_d = self.ev(cb["diameter"]) if cb else None
        cb_depth = self.ev(cb["depth"]) if cb else None
        holes = []
        for u, v in uv:
            point = g.model_mm(frame, offset, u, v)
            if cs is not None or depth is None:   # through, or countersunk: the cylinder's length is not checked
                holes.append(_hole(axis, point, d, f["id"], cs, tip=tip))
            else:
                holes.append(_hole(axis, point, d, f["id"], depth=depth - (cb_depth or 0.0), tip=tip))
            if cb:
                holes.append(_hole(axis, point, cb_d, f["id"], depth=cb_depth))
        return {"holes": holes, "solids": []}

    def _profile_points(self, sketch):
        """(u, v) points that bound every entity: rectangle corners, polyline vertices, and the four
        axis-extreme points of a circle (exact for boxes and for distances from an in-plane u/v axis)."""
        pts = []
        for e in sketch["entities"]:
            if e["type"] == "circle":
                cu, cv, r = self.ev(e["center"][0]), self.ev(e["center"][1]), self.ev(e["diameter"]) / 2
                pts += [(cu - r, cv), (cu + r, cv), (cu, cv - r), (cu, cv + r)]
            elif e["type"] == "polyline_closed":
                pts += [(self.ev(u), self.ev(v)) for u, v in e["points"]]
            elif e["type"] == "airfoil":   # fit points; the spline may bulge by spline_margin (bbox tolerance)
                chord = self.ev(e["chord"])
                u0, v0, u1, v1 = af.section_box(self.fixed["profiles"][e["profile"]], chord,
                                                self.ev(e["leading_edge"][0]), self.ev(e["leading_edge"][1]))
                pts += [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
                self.margin = max(self.margin, af.spline_margin(chord))
            elif e["type"] == "polygon":
                pts += [(self.ev(u), self.ev(v)) for u, v in e["points"]]
            elif e["type"] == "section":   # unit profile spans -0.5..0.5: centre +- width/2, height/2
                cu, cv = self.ev(e["center"][0]), self.ev(e["center"][1])
                w, h = self.ev(e["width"]), self.ev(e["height"])
                pts += [(cu - w / 2, cv - h / 2), (cu + w / 2, cv - h / 2), (cu + w / 2, cv + h / 2), (cu - w / 2, cv + h / 2)]
                if not (sec.is_ellipse(e["profile"]) and sketch["id"] not in self.lofts):   # an ellipse is exact
                    self.margin = max(self.margin, af.spline_margin(max(w, h)))
            elif e["type"] == "point":
                pts.append((self.ev(e["at"][0]), self.ev(e["at"][1])))
            elif e["type"] == "fixed_loop":  # exact extents, arcs included
                u0, v0, u1, v1 = lp.bbox(self.fixed["loops"][e["loop"]])
                pts += [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
            elif e["type"] in ("slot", "profile"):   # 1.4: exact extents of the shared loop, arcs included
                loop, _ = pf.entity_loop(e, self.ev)
                u0, v0, u1, v1 = lp.bbox(loop)
                pts += [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
            else:
                w, h = self.ev(e["width"]), self.ev(e["height"])
                key = "center" if e["type"] == "rectangle_center" else "corner"
                ru, rv = self.ev(e[key][0]), self.ev(e[key][1])
                u0, v0 = (ru - w / 2, rv - h / 2) if key == "center" else (ru, rv)
                pts += [(u0, v0), (u0 + w, v0), (u0 + w, v0 + h), (u0, v0 + h)]
        return pts

    def _uv_box(self, sketch):
        pts = self._profile_points(sketch)
        return min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)

    def _extrude(self, f):
        sk = self.sketches[f["sketch"]]
        frame, offset, normal = g.plane_frame(sk["plane"], self.ev)
        if f["operation"] == "cut" and "taper_angle" in f:   # 1.6: a tapered circular cut is a cone, not a hole
            if any(e["type"] == "circle" for e in sk["entities"]):
                self.holes_complete = False
                self.notes.append(f"{f['id']}: eğimli dairesel kesme → delik türetilmedi")
            return {"holes": [], "solids": []}
        if f["operation"] == "cut":
            axis = g.normal_axis(frame)
            circles = [e for e in sk["entities"] if e["type"] == "circle"]
            if axis is None:   # 1.4 angled plane: a tilted hole is not an axis-aligned hole line
                if circles:
                    self.holes_complete = False
                    self.notes.append(f"{f['id']}: eğik düzlemde dairesel kesme → delik türetilmedi")
                return {"holes": [], "solids": []}
            holes = [_hole(axis, g.model_mm(frame, offset, self.ev(e["center"][0]), self.ev(e["center"][1])),
                           self.ev(e["diameter"]), f["id"])
                     for e in circles]
            return {"holes": holes, "solids": []}
        ext = f["extent"]
        if ext["type"] == "to_face":
            # 1.4: the end is the face through the given point; its distance along the normal is exact only for
            # a face parallel to the sketch plane -> the box is an estimate, exceeding it is a warning
            origin = g.model_mm(frame, offset, 0.0, 0.0)
            point = [self.ev(e) for e in ext["face"]["point"]]
            ts = (0.0, g.dot([a - b for a, b in zip(point, origin)], normal))
            self.bbox_exact = False
            self.notes.append(f"{f['id']}: to_face → uzunluk yüz noktasından tahmin edildi; sınır kutusu kesin değil")
        else:
            d = self.ev(ext["distance"])
            if ext["type"] == "symmetric":
                ts = (-d / 2, d / 2)
            elif ext["type"] == "two_sides":   # 1.6: distance along the normal, distance2 against it
                ts = (-self.ev(ext["distance2"]), d)
            else:
                ts = (0.0, d) if ext.get("direction", "normal") == "normal" else (-d, 0.0)
        u0, u1, v0, v1 = self._thin_box(f, sk) if "thin" in f else self._uv_box(sk)
        boxes = {t: (u0, u1, v0, v1) for t in ts}
        if "taper_angle" in f:   # 1.6: the far end(s) grow by d·tan(a) (mitred); a shrinking end stays inside
            for t in ts:
                if abs(t) > 1e-12:
                    boxes[t] = self._taper_box(f, sk, abs(t) * math.tan(math.radians(self.ev(f["taper_angle"]))),
                                               (u0, u1, v0, v1))
        points = []
        for t in ts:
            bu0, bu1, bv0, bv1 = boxes[t]
            for u in (bu0, bu1):
                for v in (bv0, bv1):
                    base = g.model_mm(frame, offset, u, v)
                    points.append([b + t * n for b, n in zip(base, normal)])
        if "taper_angle" in f:   # the profile at the sketch plane
            points += [g.model_mm(frame, offset, u, v) for u in (u0, u1) for v in (v0, v1)]
        return {"holes": self._tube_bore(f, sk, frame, offset), "solids": [_box_points(*_bounds(points))]}

    def _taper_box(self, f, sk, grow, base):
        """(u0, u1, v0, v1) of the profile offset outward by `grow` (negative: inward). A shrinking end stays
        inside the base box; growing: exact for one closed entity (mitred offset), else the box grown."""
        if grow <= 0:
            return base
        ents = sk["entities"]
        loop = pf.closed_loop(ents[0], self.ev) if len(ents) == 1 else None
        if loop is None:
            self.bbox_exact = False
            self.notes.append(f"{f['id']}: eğimli extrude birden çok öğe → sınır kutusu kesin değil")
            u0, u1, v0, v1 = base
            return u0 - grow, u1 + grow, v0 - grow, v1 + grow
        u0, v0, u1, v1, exact = pf.thin_bbox(loop, grow, "outside", True)
        if not exact:
            self.bbox_exact = False
        return u0, u1, v0, v1

    def _sweep(self, f):
        """1.6: the box of a circle swept perpendicular along a planar path is exact: at each path station the
        circle reaches r·sqrt(1 - t_e²) along model axis e (t = path tangent); stations = vertices and arc
        extremes (specs/profiles.path_stations). Other profiles: their largest reach as the radius (a bound)."""
        prof, path = self.sketches[f["profile"]], self.sketches[f["path"]]
        if f["operation"] == "cut":   # a circle swept along a straight, axis-aligned stretch cuts a hole (bore)
            ents = prof["entities"]
            if len(ents) != 1 or ents[0]["type"] != "circle":
                return {"holes": [], "solids": []}
            fq, oq, _ = g.plane_frame(path["plane"], self.ev)
            loop, _ = pf.entity_loop(path["entities"][0], self.ev)
            holes = []
            for p0, p1, b in lp.edges(loop):
                a, c = g.model_mm(fq, oq, *p0), g.model_mm(fq, oq, *p1)
                d = [y - x for x, y in zip(a, c)]
                n = math.hypot(*d)
                axis = next((g.AXES[i] for i in range(3) if not b and n > 0 and abs(abs(d[i]) / n - 1) < 1e-9), None)
                if axis is not None:
                    holes.append(_hole(axis, a, self.ev(ents[0]["diameter"]), f["id"]))
            return {"holes": holes, "solids": []}
        fq, oq, _ = g.plane_frame(path["plane"], self.ev)
        loop, _ = pf.entity_loop(path["entities"][0], self.ev)
        start = g.model_mm(fq, oq, *pf.path_start(loop)[0])
        fp, op, _ = g.plane_frame(prof["plane"], self.ev)
        ents = prof["entities"]
        if len(ents) == 1 and ents[0]["type"] == "circle":
            c = g.model_mm(fp, op, self.ev(ents[0]["center"][0]), self.ev(ents[0]["center"][1]))
            r = self.ev(ents[0]["diameter"]) / 2
            exact = math.dist(c, start) <= 1e-9
        else:
            u0, u1, v0, v1 = self._uv_box(prof)
            r = max(math.dist(g.model_mm(fp, op, u, v), start) for u in (u0, u1) for v in (v0, v1))
            exact = False
        if not exact:
            self.bbox_exact = False
            self.notes.append(f"{f['id']}: sweep profili yolda ortalı daire değil → sınır kutusu kesin değil")
        o = g.model_mm(fq, oq, 0.0, 0.0)
        points = []
        for (u, v), (tu, tv) in pf.path_stations(loop):
            centre = g.model_mm(fq, oq, u, v)
            t = [a - b for a, b in zip(g.model_mm(fq, oq, tu, tv), o)]
            for k in range(3):
                reach = r * math.sqrt(max(0.0, 1 - t[k] ** 2))
                for sgn in (-1, 1):
                    q = list(centre)
                    q[k] += sgn * reach
                    points.append(q)
        return {"holes": [], "solids": [_box_points(*_bounds(points))]}

    def _draft(self, f):
        """1.6: drafted faces tilt about the neutral plane; the box may grow (negative angle on outer walls) or
        shrink -> not exact; the volume (spec checks / expected.json) decides."""
        self.bbox_exact = False
        self.notes.append(f"{f['id']}: draft yüzleri eğer → sınır kutusu kesin değil (hacimle denetlenir)")
        return {"holes": [], "solids": []}

    def _rib(self, f):
        """1.6: a rib fills a gap of the body up to its faces: it stays inside the body's box (not derived)."""
        return {"holes": [], "solids": []}

    def _thin_box(self, f, sk):
        """(u0, u1, v0, v1) of a 1.5 thin wall (the sketch has one entity)."""
        ent = sk["entities"][0]
        is_open = pf.is_open(ent)
        loop = pf.entity_loop(ent, self.ev)[0] if is_open else pf.closed_loop(ent, self.ev)
        u0, v0, u1, v1, exact = pf.thin_bbox(loop, self.ev(f["thin"]["thickness"]), f["thin"]["side"], not is_open)
        if not exact:
            self.bbox_exact = False
            self.notes.append(f"{f['id']}: ince cidarın yaylı köşesi → sınır kutusu kesin değil")
        return u0, u1, v0, v1

    def _tube_bore(self, f, sk, frame, offset):
        """A thin extrude of a circle is a tube: its bore is a hole (inner diameter by side)."""
        ent = sk["entities"][0] if "thin" in f else None
        axis = g.normal_axis(frame)
        if ent is None or ent["type"] != "circle" or axis is None:
            return []
        d, t = self.ev(ent["diameter"]), self.ev(f["thin"]["thickness"])
        inner = {"inside": d - 2 * t, "mid": d - t, "outside": d}[f["thin"]["side"]]
        point = g.model_mm(frame, offset, self.ev(ent["center"][0]), self.ev(ent["center"][1]))
        return [_hole(axis, point, inner, f["id"])]

    def _loft(self, f):
        """Two-section loft between parallel planes: every surface point moves linearly between the sections,
        so the extremes along any axis lie on the sections: the union of their boxes is exact.
        Three or more sections, or a point end (1.3): the loft is smooth and may bulge between the sections
        (probe_21: 2.65 mm), so the union is only a lower bound of the box -> bbox_exact False."""
        if f["operation"] == "cut":
            return {"holes": [], "solids": []}
        if len(f["sections"]) > 2 or any(e["type"] == "point" for sid in f["sections"]
                                         for e in self.sketches[sid]["entities"]):
            self.bbox_exact = False
            self.notes.append(f"{f['id']}: {len(f['sections'])} kesitli loft kesitlerin arasında şişebilir; "
                              "sınır kutusu kesitlerin kutularının birleşimi (alt sınır), aşılması uyarıdır")
        points = []
        for sid in f["sections"]:
            sk = self.sketches[sid]
            frame, offset, _ = g.plane_frame(sk["plane"], self.ev)
            u0, u1, v0, v1 = self._uv_box(sk)
            points += [g.model_mm(frame, offset, u, v) for u in (u0, u1) for v in (v0, v1)]
        return {"holes": [], "solids": [_box_points(*_bounds(points))]}

    def _revolve(self, f):
        sk = self.sketches[f["sketch"]]
        frame, offset, _ = g.plane_frame(sk["plane"], self.ev)
        axis = f["axis"]
        k = g.AXES.index(axis)
        if f["operation"] == "cut":
            self.holes_complete = False
            self.notes.append(f"{f['id']}: revolve kesme → delik türetmesi eksik")
            return {"holes": [], "solids": []}
        self.revolve_axes.append(axis)
        # The axis lies in the (origin) sketch plane, so it is the u or v direction: the corners of the profile's
        # (u, v) box give the exact axial range and the smallest / largest distance from the axis.
        u0, u1, v0, v1 = self._thin_box(f, sk) if "thin" in f else self._uv_box(sk)
        pts = [g.model_mm(frame, offset, u, v) for u in (u0, u1) for v in (v0, v1)]
        angle = self.ev(f["angle"]) if "angle" in f else 360.0
        if abs(angle - 360) > 1e-9:   # 1.5: exact box of the swept sector (right-hand about +axis)
            return {"holes": [], "solids": [_box_points(*_bounds(_swept(pts, axis, angle)))]}
        radius = max(math.sqrt(sum(p[i] ** 2 for i in range(3) if i != k)) for p in pts)
        lo, hi = [-radius] * 3, [radius] * 3
        lo[k], hi[k] = min(p[k] for p in pts), max(p[k] for p in pts)
        return {"holes": [], "solids": [_box_points(lo, hi)]}

    def _seeds(self, f):
        return [self.made[i] for i in f["features"] if i in self.made]

    def _pattern_rectangular(self, f):
        dirs = []
        for key in ("dir1", "dir2"):
            if key in f:
                vec = g.AXIS_VEC[f[key]["axis"]]
                dirs.append((self.count(f[key]["count"], f["id"]), self.ev(f[key]["spacing"]), vec))
        n2, s2, d2 = dirs[1] if len(dirs) > 1 else (1, 0.0, (0, 0, 0))
        n1, s1, d1 = dirs[0]
        offsets = [[i * s1 * a + j * s2 * b for a, b in zip(d1, d2)]
                   for i in range(n1) for j in range(n2) if (i, j) != (0, 0)]
        holes, solids = [], []
        for seed in self._seeds(f):
            for off in offsets:
                holes += [_copy(h, h["axis"], [p + o for p, o in zip(h["point"], off)], f["id"])
                          for h in seed["holes"]]
                solids += [[[p + o for p, o in zip(pt, off)] for pt in box] for box in seed["solids"]]
        return {"holes": holes, "solids": solids}

    def _pattern_circular(self, f):
        """Full turn: n copies 360/n apart. Angled (1.5): n copies spread evenly from 0 to the angle, right-hand
        about +axis (both CADs, probe_27 / probe_14)."""
        n = self.count(f["count"], f["id"])
        angle = self.ev(f["angle"]) if "angle" in f else 360.0
        step = 360.0 / n if abs(angle - 360) <= 1e-9 else (angle / (n - 1) if n > 1 else 0.0)
        holes, solids = [], []
        for seed in self._seeds(f):
            for k in range(1, n):
                deg = step * k
                for h in seed["holes"]:
                    axis = _axis_after_rotation(h["axis"], f["axis"], deg)
                    if axis is None:
                        self.holes_complete = False
                        self.notes.append(f"{f['id']}: desen delik eksenini eğiyor → türetilmedi")
                        continue
                    holes.append(_copy(h, axis, _rotate(h["point"], f["axis"], deg), f["id"]))
                solids += [[_rotate(p, f["axis"], deg) for p in box] for box in seed["solids"]]
        return {"holes": holes, "solids": solids}

    def _mirror(self, f):
        holes, solids = [], []
        for seed in self._seeds(f):
            holes += [_copy(h, h["axis"], _reflect(h["point"], f["plane"]), f["id"]) for h in seed["holes"]]
            solids += [[_reflect(p, f["plane"]) for p in box] for box in seed["solids"]]
        return {"holes": holes, "solids": solids}


def _dedupe(holes):
    """One entry per hole line. A countersunk copy that lands on a plain hole countersinks it."""
    out = []
    for h in holes:
        same = next((o for o in out if o["axis"] == h["axis"] and abs(o["diameter"] - h["diameter"]) <= TOL
                     and all(abs(o["at"][k] - h["at"][k]) <= TOL for k in h["at"])), None)
        if same is None:
            out.append(h)
        elif "countersink" in h and "countersink" not in same:
            same["countersink"] = h["countersink"]
    return out


def derive(spec, overrides=None):
    """Spec-derived expectations. overrides: {variable: new value} (edit test)."""
    variables = [dict(v, value=overrides[v["name"]]) if overrides and v["name"] in overrides else v
                 for v in spec["variables"]]
    values, errors = sx.resolve_variables(variables)
    if errors:
        raise ValueError(f"değişkenler çözülemedi: {[str(e) for e in errors]}")
    d = _Deriver(spec, values)
    holes, solids = d.run()
    lo, hi = _bounds([p for box in solids for p in box])
    if d.margin:
        d.notes.append(f"profil spline'ı fit noktalarının dışına taşabilir: sınır kutusu toleransı +{d.margin:.3f} mm")
    return {"values": values, "holes": holes, "holes_complete": d.holes_complete, "notes": d.notes,
            "bbox_margin": d.margin, "bbox_exact": d.bbox_exact,
            "revolve_axes": d.revolve_axes, "bbox_bound": {"min": lo, "max": hi},
            "order": [f["id"] for f in spec["features"]]}


def explicit(spec, expected_json, values, include_fixed=True):
    """Expectations written by a person: spec checks (always) and tests' expected.json (if given).
    include_fixed=False (edited state): leave out expected.json's bbox and holes, which are fixed numbers for the
    original values; formulas and spec check expressions are re-evaluated with `values`."""
    out = {"volume": [], "bbox": [], "holes": [], "mass": []}
    checks = spec.get("checks", {})
    if "volume" in checks:
        out["volume"].append({"source": "spec.checks", "formula": checks["volume"],
                              "value": sx.evaluate(checks["volume"], values)})
    # 1.5: expected mass (g). A plain number (a drawing's mass) holds only for the part as drawn, not when edited.
    if "mass" in checks and (include_fixed or sx.names(checks["mass"])):
        out["mass"].append({"source": "spec.checks", "formula": checks["mass"], "value": sx.evaluate(checks["mass"], values),
                            "tol_rel": float(checks.get("mass_tol_rel", MASS_TOL_REL))})
    if "bbox_min" in checks and "bbox_max" in checks:
        out["bbox"].append({"source": "spec.checks", "min": [sx.evaluate(e, values) for e in checks["bbox_min"]],
                            "max": [sx.evaluate(e, values) for e in checks["bbox_max"]]})
    for h in checks.get("holes", []):
        out["holes"].append(_hole(h["axis"], [sx.evaluate(e, values) for e in h["point"]],
                                  sx.evaluate(h["diameter"], values), "spec.checks"))
    if expected_json:
        vol = expected_json["volume_mm3"]
        out["volume"].append({"source": "expected.json", "formula": vol["formula"],
                              "value": sx.evaluate(vol["formula"], values)})
        if "mass_g" in expected_json:
            mg = expected_json["mass_g"]
            out["mass"].append({"source": "expected.json", "formula": mg["formula"],
                                "value": sx.evaluate(mg["formula"], values), "tol_rel": float(mg.get("tol_rel", 1e-4))})
        if not include_fixed:
            return out
        bb = expected_json["bbox_mm"]
        out["bbox"].append({"source": "expected.json", "min": [float(c) for c in bb["min"]],
                            "max": [float(c) for c in bb["max"]]})
        for h in expected_json.get("holes", []):
            k = g.AXES.index(h["axis"])
            point = [float(h["at"].get(g.AXES[i].lower(), 0.0)) if i != k else 0.0 for i in range(3)]
            out["holes"].append(_hole(h["axis"], point, float(h["diameter"]), "expected.json"))
    return out
