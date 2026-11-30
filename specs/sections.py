"""part_spec 1.3 closed section profiles (fuselage stations). Pure Python, stdlib only (also runs inside Fusion).

A profile is a closed outline of unit size: x and y in -0.5..0.5 (x along the section width, y along its height),
counter-clockwise, starting at the top centre (x = 0, y > 0), no repeated closing point, 8..64 points.
The `section` sketch entity scales it by its own width and height around its centre. Starting every section at the
top centre keeps a loft through them from twisting (probe_21).
Sources: fixed_geometry.sections (points; e.g. normalized from a measured outline) or {"superellipse": n}.
"""
import math

MIN_POINTS, MAX_POINTS = 8, 64
DEFAULT_POINTS = 24
EXTENT_TOL = 1e-3       # the profile must reach +-0.5 on both axes
COORD_TOL = 1e-6


def superellipse(n, count=DEFAULT_POINTS):
    """|2x|^n + |2y|^n = 1 sampled at equal parameter steps from the top centre, counter-clockwise.
    n = 2: ellipse; larger n: boxier; 1 <= n < 2: diamond-like."""
    if n < 1:
        raise ValueError(f"süperelips üssü 1 veya büyük olmalı: {n}")
    pts = []
    for i in range(count):
        t = math.pi / 2 + 2 * math.pi * i / count
        c, s = math.cos(t), math.sin(t)
        c, s = (0.0 if abs(c) < 1e-12 else c), (0.0 if abs(s) < 1e-12 else s)   # cos(pi/2) = 6e-17, not 0
        x = 0.5 * math.copysign(abs(c) ** (2.0 / n), c)
        y = 0.5 * math.copysign(abs(s) ** (2.0 / n), s)
        pts.append([0.0 if abs(x) < 1e-12 else round(x, 10), 0.0 if abs(y) < 1e-12 else round(y, 10)])
    return pts


def is_ellipse(profile):
    """{"superellipse": 2} (11-29): an exact ellipse. Outside a loft the builders draw the CAD's own ellipse
    (centre + two half axes: 3-4 dimensions; probe_26 / probe_33) instead of the fitted spline. A fixed profile name
    stays a spline even if its points are elliptic."""
    return isinstance(profile, dict) and float(profile.get("superellipse", 0)) == 2.0


def loft_sketches(spec):
    """Sketch ids used as loft sections: their sections stay splines (start point at the top centre against
    twisting, probe_21; Fusion's inner_loft offsets the section spline)."""
    return {sid for f in spec["features"] if f["type"] == "loft" for sid in f["sections"]}


def superellipse_area(width, height, n):
    """Exact area of the superellipse with these extents."""
    return width * height * math.gamma(1 + 1 / n) ** 2 / math.gamma(1 + 2 / n)


def area(points):
    """Signed polygon area (positive = counter-clockwise)."""
    n = len(points)
    return 0.5 * sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1] for i in range(n))


def _segments_cross(p1, p2, q1, q2):
    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2 = orient(q1, q2, p1), orient(q1, q2, p2)
    d3, d4 = orient(p1, p2, q1), orient(p1, p2, q2)
    return (d1 > 0) != (d2 > 0) and (d3 > 0) != (d4 > 0) and min(abs(d1), abs(d2), abs(d3), abs(d4)) > 1e-14


def problems(points):
    """[(code, message)] for a profile; empty if it is usable."""
    out = []
    n = len(points)
    if not MIN_POINTS <= n <= MAX_POINTS:
        return [("E_PROFILE", f"{n} nokta; {MIN_POINTS}..{MAX_POINTS} olmalı")]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    if min(xs) < -0.5 - COORD_TOL or max(xs) > 0.5 + COORD_TOL or min(ys) < -0.5 - COORD_TOL or max(ys) > 0.5 + COORD_TOL:
        out.append(("E_PROFILE", "koordinatlar -0.5..0.5 aralığında olmalı"))
    if max(xs) - min(xs) < 1 - EXTENT_TOL or max(ys) - min(ys) < 1 - EXTENT_TOL:
        out.append(("E_PROFILE", "profil iki eksende de -0.5..0.5'e uzanmalı (birim boyut)"))
    if abs(points[0][0]) > COORD_TOL or points[0][1] <= 0:
        out.append(("E_PROFILE", "ilk nokta üst ortada olmalı (x = 0, y > 0); loft burulmasın"))
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        if abs(a[0] - b[0]) <= COORD_TOL and abs(a[1] - b[1]) <= COORD_TOL:
            out.append(("E_PROFILE", f"{i}. ve {(i + 1) % n}. nokta çakışıyor (kapanış noktası tekrarlanmaz)"))
            return out
    if area(points) <= 0:
        out.append(("E_PROFILE", "saat yönünün tersine olmalı (alan pozitif)"))
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _segments_cross(points[i], points[(i + 1) % n], points[j], points[(j + 1) % n]):
                out.append(("E_PROFILE", f"kenarlar kesişiyor ({i} ve {j})"))
                return out
    return out


def from_outline(outline_uv, count=DEFAULT_POINTS):
    """A measured closed outline [(u, v), ...] (any start, any direction, densely sampled) ->
    (profile, center (u, v), width, height): unit profile resampled at equal arc length, counter-clockwise,
    starting at the top centre (where the outline crosses u = centre with the larger v)."""
    pts = [tuple(map(float, p)) for p in outline_uv]
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-9:
        pts = pts[:-1]
    if area(pts) < 0:
        pts.reverse()
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    cu, cv = (min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2
    w, h = max(us) - min(us), max(vs) - min(vs)
    unit = [((u - cu) / w, (v - cv) / h) for u, v in pts]
    n = len(unit)
    # start: the crossing of x = 0 on the upper side (y > 0)
    best = None
    for i in range(n):
        a, b = unit[i], unit[(i + 1) % n]
        if (a[0] - 0.0) * (b[0] - 0.0) <= 0 and a[0] != b[0] and (a[1] + b[1]) / 2 > 0:
            t = a[0] / (a[0] - b[0])
            y = a[1] + t * (b[1] - a[1])
            if best is None or y > best[2]:
                best = (i, t, y)
    if best is None:
        raise ValueError("çevre üst ortadan geçmiyor")
    i0, t0, y0 = best
    # start point, then the whole loop (ends at unit[i0], the vertex before the start), then back to the start
    ring = [(0.0, y0)] + [unit[(i0 + 1 + k) % n] for k in range(n)] + [(0.0, y0)]
    cum = [0.0]
    for k in range(len(ring) - 1):
        cum.append(cum[-1] + math.dist(ring[k], ring[k + 1]))
    total = cum[-1]
    spacing = total / count

    def at(s):
        k = max(0, min(len(cum) - 2, next((j for j in range(1, len(cum)) if cum[j] >= s), len(cum) - 1) - 1))
        seg_len = cum[k + 1] - cum[k]
        t = 0.0 if seg_len == 0 else (s - cum[k]) / seg_len
        x = ring[k][0] + t * (ring[k + 1][0] - ring[k][0])
        y = ring[k][1] + t * (ring[k + 1][1] - ring[k][1])
        return [0.0 if abs(x) < 1e-12 else round(x, 8), round(y, 8)]

    # The outline's extreme points (its width and height) are breakpoints: the ring is cut there and every piece is
    # sampled at equal arc length in proportion to its length. The extremes are then samples and the profile spans
    # exactly -0.5..0.5 with even spacing. (Stretching equal-arc-length samples to the extents instead widened
    # every section: golden spec v2 up to 1 mm too wide, area +1.3 %, Faz 8.5.)
    ext_idx = {max(range(1, len(ring) - 1), key=lambda j: ring[j][0]), min(range(1, len(ring) - 1), key=lambda j: ring[j][0]),
               max(range(1, len(ring) - 1), key=lambda j: ring[j][1]), min(range(1, len(ring) - 1), key=lambda j: ring[j][1])}
    breaks = [0.0]
    for s in sorted(cum[j] for j in ext_idx):
        if s - breaks[-1] >= 0.25 * spacing and total - s >= 0.25 * spacing:
            breaks.append(s)
    breaks.append(total)
    out = []
    for a, b in zip(breaks, breaks[1:]):
        pieces = max(1, int(round(count * (b - a) / total)))
        out += [at(a + (b - a) * m / pieces) for m in range(pieces)]
    top = max(range(1, len(ring) - 1), key=lambda j: ring[j][1])
    near_start = min(cum[top], total - cum[top]) < 0.25 * spacing
    out[0] = [0.0, round(max(y0, ring[top][1]) if near_start else y0, 8)]   # top centre (and the top extreme)
    return out, (cu, cv), w, h


MIRROR_TOL = 1e-9   # mirror pairs must be exact (superellipse); measured outlines are not, they keep every dimension


def _find(points, x, y):
    return next((j for j, (a, b) in enumerate(points) if abs(a - x) <= MIRROR_TOL and abs(b - y) <= MIRROR_TOL), None)


def axis_point(points, axis):
    """Index of the point on the symmetry axis the builder draws its mirror line to: 'v' the top point (x = 0,
    y > 0), 'h' the right point (y = 0, x > 0); None if there is none."""
    return next((i for i, (x, y) in enumerate(points)
                 if (axis == "v" and abs(x) <= MIRROR_TOL and y > 0) or (axis == "h" and abs(y) <= MIRROR_TOL and x > 0)),
                None)


def mirror_sources(points):
    """Symmetry plan of a unit profile (probe_25): {point index: (axis, index of the point it mirrors)}.
    'v' = mirror about the vertical axis (x -> -x) for the left half, 'h' = about the horizontal axis (y -> -y) for
    the lower half; each is used only if the whole half mirrors exactly and the axis point exists. Sources always
    lie to the right / above, so no point depends on itself. Points not in the plan are dimensioned."""
    plan = {}
    lr = axis_point(points, "v") is not None and all(
        _find(points, -x, y) is not None for x, y in points if x < -MIRROR_TOL)
    tb = axis_point(points, "h") is not None and all(
        _find(points, x, -y) is not None for x, y in points if y < -MIRROR_TOL)
    for i, (x, y) in enumerate(points):
        if lr and x < -MIRROR_TOL:
            plan[i] = ("v", _find(points, -x, y))
        elif tb and y < -MIRROR_TOL:
            plan[i] = ("h", _find(points, x, -y))
    return plan


def resolve(profile, fixed_sections):
    """Profile reference of a section entity -> unit points (raises KeyError / ValueError)."""
    if isinstance(profile, str):
        return fixed_sections[profile]
    return superellipse(float(profile["superellipse"]), int(profile.get("points", DEFAULT_POINTS)))
