"""part_spec 1.4 parametric arc entities -> closed loops (specs/loops.py format) in mm. Pure Python.

Shared by the validator, the verifier and both builders, so every one of them sees the same geometry:
- rectangle (center / corner) with corner_radius: four lines + four tangent quarter arcs (CCW);
- slot: centre, length (centre to centre), width, orientation u | v: two lines + two half circles (CCW);
- profile: start + segments ["line", u, v] | ["arc", u, v, radius, "ccw" | "cw"] (minor arc) |
  ["tangent_arc", u, v] (tangent to the previous segment at its start); 1.5 `closed: false` = open chain (thin
  features only).
1.5 thin walls: `closed_loop` (any closed entity as a loop) and `thin_bbox` (box of a wall of thickness t inside /
outside / mid of a closed loop, or left / right / mid of an open chain; mitred corners as both CADs build them,
probe_27 / probe_14).
Each function takes already evaluated numbers and returns (loop, problems) where problems is a list of
(code, segment index or None, message); the loop is None when it cannot be built.
"""
import math

from specs import loops as lp

EPS = 1e-9
FLATTEN_MM = 1e-3


def _arc_bulge(p0, p1, radius, ccw):
    """Bulge of the minor arc p0 -> p1 with the given radius, or None if the radius is shorter than chord / 2."""
    chord = math.dist(p0, p1)
    if radius < chord / 2 - EPS:
        return None
    sweep = 2 * math.asin(min(1.0, chord / (2 * radius)))
    return math.tan(sweep / 4) * (1 if ccw else -1)


def _end_tangent(p0, p1, bulge):
    """Unit direction of travel at the end of an edge."""
    if not bulge:
        d = (p1[0] - p0[0], p1[1] - p0[1])
    else:
        (cx, cy), _, _, sweep = lp.arc_geometry(p0, p1, bulge)
        rx, ry = p1[0] - cx, p1[1] - cy
        d = (-ry, rx) if sweep > 0 else (ry, -rx)
    n = math.hypot(*d)
    return d[0] / n, d[1] / n


def _tangent_bulge(prev_edge, p0, p1):
    """Bulge of the arc from p0 to p1 that leaves p0 tangent to the previous edge; None if p1 lies on that
    tangent line (it would be a straight line)."""
    tx, ty = _end_tangent(*prev_edge)
    cx_, cy_ = p1[0] - p0[0], p1[1] - p0[1]
    theta = math.atan2(tx * cy_ - ty * cx_, tx * cx_ + ty * cy_)   # signed angle tangent -> chord
    if abs(theta) <= EPS or abs(abs(theta) - math.pi) <= EPS:
        return None
    return math.tan(2 * theta / 4)                                  # sweep = 2 * theta


def rounded_rectangle(u0, v0, w, h, r):
    """Loop of a w x h rectangle with min corner (u0, v0) and corner radius r (0 < r < min(w, h) / 2)."""
    problems = []
    if r >= min(w, h) / 2 - EPS:
        problems.append(("E_CORNER_RADIUS", None, f"köşe yarıçapı ({r:g}) en ve boyun yarısından küçük olmalı "
                                                    f"({min(w, h) / 2:g})"))
        return None, problems
    b = math.tan(math.pi / 8)   # quarter circle, CCW
    u1, v1 = u0 + w, v0 + h
    loop = {"start": [u0 + r, v0], "segments": [
        ["line", u1 - r, v0], ["arc", u1, v0 + r, b],
        ["line", u1, v1 - r], ["arc", u1 - r, v1, b],
        ["line", u0 + r, v1], ["arc", u0, v1 - r, b],
        ["line", u0, v0 + r], ["arc", u0 + r, v0, b]]}
    return loop, problems


def slot(cu, cv, length, width, orientation):
    """Obround: arc centres length apart along u (or v) through (cu, cv), width = 2 * end radius."""
    r = width / 2
    a = (1, 0) if orientation == "u" else (0, 1)
    n = (-a[1], a[0])
    c1 = (cu - a[0] * length / 2, cv - a[1] * length / 2)
    c2 = (cu + a[0] * length / 2, cv + a[1] * length / 2)

    def at(c, s, t):
        return [c[0] + s * a[0] * r + t * n[0] * r, c[1] + s * a[1] * r + t * n[1] * r]

    start = at(c1, 0, -1)
    loop = {"start": start, "segments": [["line", *at(c2, 0, -1)], ["arc", *at(c2, 0, 1), 1.0],
                                         ["line", *at(c1, 0, 1)], ["arc", *start, 1.0]]}
    return loop, []


def profile(start, segments, closed=True):
    """segments: [("line", u, v) | ("arc", u, v, radius, "ccw"|"cw") | ("tangent_arc", u, v)] with numbers.
    closed=False (1.5): an open chain; the end need not meet the start."""
    problems = []
    out, p0, prev = [], tuple(start), None
    for i, seg in enumerate(segments):
        p1 = (seg[1], seg[2])
        if math.dist(p0, p1) <= EPS:
            problems.append(("E_POLYLINE_DEGENERATE", i, f"{i}. parçanın uzunluğu sıfır"))
            return None, problems
        if seg[0] == "line":
            bulge = 0.0
        elif seg[0] == "arc":
            bulge = _arc_bulge(p0, p1, seg[3], seg[4] == "ccw")
            if bulge is None:
                problems.append(("E_ARC_RADIUS", i, f"{i}. yayın yarıçapı ({seg[3]:g}) kirişin yarısından "
                                                    f"({math.dist(p0, p1) / 2:g}) küçük"))
                return None, problems
        else:
            if prev is None:
                problems.append(("E_ARC_RADIUS", i, "teğet yay ilk parça olamaz (teğet olacağı parça yok)"))
                return None, problems
            bulge = _tangent_bulge(prev, p0, p1)
            if bulge is None:
                problems.append(("E_ARC_RADIUS", i, f"{i}. teğet yay düz çizgi olur (bitiş noktası teğet doğrultusunda)"))
                return None, problems
        out.append(["arc", p1[0], p1[1], bulge] if bulge else ["line", p1[0], p1[1]])
        prev = (p0, p1, bulge)
        p0 = p1
    loop = {"start": list(start), "segments": out}
    if closed and lp.closing_gap(loop) > lp.CLOSE_TOL_MM:
        problems.append(("E_PROFILE_OPEN", len(segments) - 1,
                         f"profil kapanmıyor: son nokta başlangıçtan {lp.closing_gap(loop):.6g} mm uzakta"))
        return None, problems
    problems += self_intersections(loop, closed)
    return loop, problems


def _segments_cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return (o1 > EPS and o2 < -EPS or o1 < -EPS and o2 > EPS) and (o3 > EPS and o4 < -EPS or o3 < -EPS and o4 > EPS)


def self_intersections(loop, closed=True):
    """Proper crossings between non-adjacent pieces of the flattened loop (or open chain)."""
    pts = lp.flatten(loop, FLATTEN_MM)
    if not closed:
        pts.append(lp.edges(loop)[-1][1])
    n = len(pts)
    pieces = [(pts[i], pts[(i + 1) % n]) for i in range(n if closed else n - 1)]
    m = len(pieces)
    for i in range(m):
        a, b = pieces[i]
        for j in range(i + 2, m):
            if closed and i == 0 and j == m - 1:
                continue
            if _segments_cross(a, b, *pieces[j]):
                return [("E_PROFILE_SELF_INTERSECT", None, f"profil kendini kesiyor ({a[0]:.3g}, {a[1]:.3g}) yakınında")]
    return []


def drawn_vertices(loop, closed=True):
    """Where a builder first draws the loop's vertices: slightly off the target and away from zero, distinct for every
    vertex and coordinate. Fusion reports two dimensions to points with the same coordinate as over-constrained
    (probe_26); the dimensions are added on this geometry and the target values written afterwards. Moving away from
    zero keeps every coordinate's sign, so a dimension measured from the origin keeps its side. An open chain
    (closed=False) also gets its last end point."""
    es = lp.edges(loop)
    starts = [p0 for p0, _, _ in es] + ([] if closed else [es[-1][1]])
    size = max(1.0, max(abs(c) for p in starts for c in p))
    step = min(0.2, 0.004 * size)

    def off(k, value):
        d = step * (1 + 0.137 * k)
        return value + d if value >= 0 else value - d
    return [(off(2 * k, u), off(2 * k + 1, v)) for k, (u, v) in enumerate(starts)]


def entity_loop(ent, ev):
    """1.4 entity -> (loop, problems); (None, []) for entities without a loop of their own."""
    t = ent["type"]
    if t in ("rectangle_center", "rectangle_corner") and "corner_radius" in ent:
        w, h, r = ev(ent["width"]), ev(ent["height"]), ev(ent["corner_radius"])
        key = "center" if t == "rectangle_center" else "corner"
        ru, rv = ev(ent[key][0]), ev(ent[key][1])
        u0, v0 = (ru - w / 2, rv - h / 2) if key == "center" else (ru, rv)
        return rounded_rectangle(u0, v0, w, h, r)
    if t == "slot":
        return slot(ev(ent["center"][0]), ev(ent["center"][1]), ev(ent["length"]), ev(ent["width"]),
                    ent.get("orientation", "u"))
    if t == "profile":
        segs = []
        for s in ent["segments"]:
            if s[0] == "arc":
                segs.append(("arc", ev(s[1]), ev(s[2]), ev(s[3]), s[4]))
            else:
                segs.append((s[0], ev(s[1]), ev(s[2])))
        return profile((ev(ent["start"][0]), ev(ent["start"][1])), segs, ent.get("closed", True))
    return None, []


def is_open(ent):
    return ent["type"] == "profile" and ent.get("closed", True) is False


def closed_loop(ent, ev):
    """Any closed sketch entity a thin feature can use -> loop (rectangle, circle, polygon, polyline_closed, slot,
    closed profile); None for the others (airfoil, section, point, fixed_loop, open profile)."""
    t = ent["type"]
    if t == "circle":
        cu, cv, r = ev(ent["center"][0]), ev(ent["center"][1]), ev(ent["diameter"]) / 2
        return {"start": [cu + r, cv], "segments": [["arc", cu - r, cv, 1.0], ["arc", cu + r, cv, 1.0]]}
    if t in ("rectangle_center", "rectangle_corner") and "corner_radius" not in ent:
        w, h = ev(ent["width"]), ev(ent["height"])
        key = "center" if t == "rectangle_center" else "corner"
        ru, rv = ev(ent[key][0]), ev(ent[key][1])
        u0, v0 = (ru - w / 2, rv - h / 2) if key == "center" else (ru, rv)
        return {"start": [u0, v0], "segments": [["line", u0 + w, v0], ["line", u0 + w, v0 + h], ["line", u0, v0 + h],
                                                ["line", u0, v0]]}
    if t in ("polygon", "polyline_closed"):
        pts = [(ev(u), ev(v)) for u, v in ent["points"]]
        return {"start": list(pts[0]), "segments": [["line", *q] for q in pts[1:] + pts[:1]]}
    if is_open(ent) or t not in ("rectangle_center", "rectangle_corner", "slot", "profile"):
        return None
    loop, _ = entity_loop(ent, ev)
    return loop


def _start_tangent(p0, p1, bulge):
    tx, ty = _end_tangent(p1, p0, -bulge)
    return -tx, -ty


def _line_cross(p, dp, q, dq):
    """Intersection of the lines p + s dp and q + r dq; None if parallel."""
    den = dp[0] * dq[1] - dp[1] * dq[0]
    if abs(den) <= EPS:
        return None
    s = ((q[0] - p[0]) * dq[1] - (q[1] - p[1]) * dq[0]) / den
    return (p[0] + s * dp[0], p[1] + s * dp[1])


def offset_points(loop, d, closed):
    """Points that bound the chain moved by d to the left of travel (d < 0: right), corners mitred (both CADs,
    probe_27 / probe_14): line ends, arc extremes, miter points. Returns (points, exact); exact is False where a
    non-tangent corner touches an arc (its miter is taken between the tangent lines) or an arc collapses."""
    es = lp.edges(loop)
    off, exact = [], True
    for p0, p1, b in es:
        if not b:
            tx, ty = _start_tangent(p0, p1, 0.0)
            n = (-ty, tx)
            off.append({"q0": (p0[0] + d * n[0], p0[1] + d * n[1]), "q1": (p1[0] + d * n[0], p1[1] + d * n[1]),
                        "arc": None})
            continue
        (cx, cy), r, a0, sweep = lp.arc_geometry(p0, p1, b)
        r2 = r - d if sweep > 0 else r + d          # left of a counter-clockwise arc is its centre
        if r2 <= EPS:
            exact = False
            r2 = EPS
        a1 = a0 + sweep
        off.append({"q0": (cx + r2 * math.cos(a0), cy + r2 * math.sin(a0)),
                    "q1": (cx + r2 * math.cos(a1), cy + r2 * math.sin(a1)), "arc": ((cx, cy), r2, a0, sweep)})
    miters = []
    for k in (range(len(off)) if closed else range(1, len(off))):
        prev, cur = off[k - 1], off[k]
        if math.dist(prev["q1"], cur["q0"]) <= 1e-9:
            continue
        m = _line_cross(prev["q1"], _end_tangent(*es[k - 1]), cur["q0"], _start_tangent(*es[k]))
        if m is None:
            continue
        if prev["arc"] or cur["arc"]:
            exact = False
        if not prev["arc"]:
            prev["q1"] = m
        if not cur["arc"]:
            cur["q0"] = m
        miters.append(m)
    pts = list(miters)
    for e in off:
        pts += [e["q0"], e["q1"]]
        if e["arc"]:
            (cx, cy), r2, a0, sweep = e["arc"]
            for j, (dx, dy) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
                if lp.angle_in_sweep(j * math.pi / 2.0, a0, sweep):
                    pts.append((cx + r2 * dx, cy + r2 * dy))
    return pts, exact


def side_point(loop, d):
    """(u, v) at distance d to the left of travel (d < 0: right) from the middle of the first edge: a point inside a
    thin wall built on that side, used by builders to check which side a CAD option put the wall on."""
    p0, p1, b = lp.edges(loop)[0]
    if not b:
        m = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        tx, ty = _start_tangent(p0, p1, 0.0)
    else:
        (cx, cy), r, a0, sweep = lp.arc_geometry(p0, p1, b)
        a = a0 + sweep / 2
        m = (cx + r * math.cos(a), cy + r * math.sin(a))
        s = 1 if sweep > 0 else -1
        tx, ty = -s * math.sin(a), s * math.cos(a)
    return (m[0] - d * ty, m[1] + d * tx)


def thin_bbox(loop, t, side, closed):
    """(u0, v0, u1, v1, exact) of a thin wall: closed loop inside / outside / mid; open chain left / right / mid of
    the travel direction."""
    if closed:
        out = {"inside": 0.0, "outside": t, "mid": t / 2}[side]
        if out == 0.0:
            return (*lp.bbox(loop), True)
        offsets = [-out if lp.signed_area(loop) > 0 else out]   # outward = right of a counter-clockwise loop
    else:
        offsets = {"left": [0.0, t], "right": [0.0, -t], "mid": [t / 2, -t / 2]}[side]
    pts, exact = [], True
    for d in offsets:
        if d == 0.0:
            u0, v0, u1, v1 = lp.bbox(loop)
            pts += [(u0, v0), (u1, v1)]
            continue
        q, ok = offset_points(loop, d, closed)
        pts += q
        exact &= ok
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts), exact)


# -- 1.6 sweep paths (open profile chains) ------------------------------------------------------------------
def _tangent_at(p0, p1, bulge, angle=None):
    """Unit travel direction on an edge: a line everywhere; an arc at polar angle `angle` (default: its start)."""
    if not bulge:
        d = (p1[0] - p0[0], p1[1] - p0[1])
        n = math.hypot(*d)
        return d[0] / n, d[1] / n
    (cx, cy), _, a0, sweep = lp.arc_geometry(p0, p1, bulge)
    a = a0 if angle is None else angle
    return (-math.sin(a), math.cos(a)) if sweep > 0 else (math.sin(a), -math.cos(a))


def path_start(loop):
    """(start point, unit start tangent) of an open chain."""
    p0, p1, b = lp.edges(loop)[0]
    return tuple(p0), _tangent_at(p0, p1, b)


def path_length(loop):
    total = 0.0
    for p0, p1, b in lp.edges(loop):
        if b:
            _, r, _, sweep = lp.arc_geometry(p0, p1, b)
            total += r * abs(sweep)
        else:
            total += math.dist(p0, p1)
    return total


def min_arc_radius(loop):
    radii = [lp.arc_geometry(p0, p1, b)[1] for p0, p1, b in lp.edges(loop) if b]
    return min(radii) if radii else None


def path_stations(loop):
    """[(point, unit tangent)] where a swept circle can reach its extremes along u or v: every vertex (with the
    tangent of each edge meeting there) and every axis-extreme point of an arc (with the arc's tangent there)."""
    out = []
    for p0, p1, b in lp.edges(loop):
        out.append((tuple(p0), _tangent_at(p0, p1, b)))
        if b:
            (cx, cy), r, a0, sweep = lp.arc_geometry(p0, p1, b)
            for k in range(4):
                a = k * math.pi / 2
                if lp.angle_in_sweep(a, a0, sweep):
                    out.append(((cx + r * math.cos(a), cy + r * math.sin(a)), _tangent_at(p0, p1, b, a)))
            out.append((tuple(p1), _tangent_at(p0, p1, b, a0 + sweep)))
        else:
            out.append((tuple(p1), _tangent_at(p0, p1, b)))
    return out
