"""Closed 2D loops made of lines and circular arcs, in mm. Pure Python (stdlib only).

Used by the DXF reader, the spec validator, the verifier and the Fusion builder (fixed geometry, part_spec 1.1).

A loop is {"start": [x, y], "segments": [["line", x, y], ["arc", x, y, bulge], ...]}:
each segment runs from the previous end point (the first one from "start") to its own (x, y); the last
segment ends on "start". An arc is stored the DXF way: end point + bulge, bulge = tan(sweep / 4),
positive = counter-clockwise. |bulge| = 1 is a half circle; a full circle cannot be one segment.
"""
import math

CLOSE_TOL_MM = 1e-6  # a loop is closed if its last end point is this close to "start"


def edges(loop):
    """[(p0, p1, bulge)] with bulge = 0.0 for lines; points are (x, y) tuples."""
    out = []
    p0 = (float(loop["start"][0]), float(loop["start"][1]))
    for seg in loop["segments"]:
        p1 = (float(seg[1]), float(seg[2]))
        out.append((p0, p1, float(seg[3]) if seg[0] == "arc" else 0.0))
        p0 = p1
    return out


def closing_gap(loop):
    """Distance between the last end point and the start point."""
    es = edges(loop)
    if not es:
        return math.inf
    (sx, sy), (ex, ey) = es[0][0], es[-1][1]
    return math.hypot(ex - sx, ey - sy)


def arc_geometry(p0, p1, bulge):
    """(centre, radius, start angle, sweep) of an arc edge; angles in radians, sweep signed (CCW positive)."""
    (x0, y0), (x1, y1) = p0, p1
    chord = math.hypot(x1 - x0, y1 - y0)
    sweep = 4.0 * math.atan(bulge)
    radius = chord / (2.0 * abs(math.sin(sweep / 2.0)))
    # centre = chord midpoint + d * left normal, d = (chord / 2) / tan(sweep / 2), signed
    d = (chord / 2.0) / math.tan(sweep / 2.0)
    nx, ny = -(y1 - y0) / chord, (x1 - x0) / chord
    cx, cy = (x0 + x1) / 2.0 + d * nx, (y0 + y1) / 2.0 + d * ny
    return (cx, cy), radius, math.atan2(y0 - cy, x0 - cx), sweep


def arc_mid(p0, p1, bulge):
    """The point halfway along an arc edge (for three-point arc construction)."""
    (x0, y0), (x1, y1) = p0, p1
    chord = math.hypot(x1 - x0, y1 - y0)
    sagitta = bulge * chord / 2.0
    rx, ry = (y1 - y0) / chord, -(x1 - x0) / chord  # right normal of p0 -> p1
    return ((x0 + x1) / 2.0 + sagitta * rx, (y0 + y1) / 2.0 + sagitta * ry)


def signed_area(loop):
    """Positive for a counter-clockwise loop. Exact for lines and circular arcs."""
    total = 0.0
    for p0, p1, bulge in edges(loop):
        total += (p0[0] * p1[1] - p1[0] * p0[1]) / 2.0
        if bulge:
            _, r, _, sweep = arc_geometry(p0, p1, bulge)
            total += r * r / 2.0 * (sweep - math.sin(sweep))  # circular segment between chord and arc
    return total


def area(loop):
    return abs(signed_area(loop))


def reversed_loop(loop):
    es = edges(loop)
    segments = []
    for p0, p1, bulge in reversed(es):
        segments.append(["arc", p0[0], p0[1], -bulge] if bulge else ["line", p0[0], p0[1]])
    return {"start": [es[-1][1][0], es[-1][1][1]], "segments": segments}


def counter_clockwise(loop):
    return loop if signed_area(loop) >= 0 else reversed_loop(loop)


def angle_in_sweep(angle, start, sweep):
    """True if `angle` lies on the arc that starts at `start` and turns by signed `sweep`."""
    delta = (angle - start) % (2.0 * math.pi)
    if sweep >= 0:
        return delta <= sweep + 1e-12
    return (2.0 * math.pi - delta) % (2.0 * math.pi) <= -sweep + 1e-12


def bbox(loop):
    """(min_x, min_y, max_x, max_y), arcs included exactly."""
    xs, ys = [], []
    for p0, p1, bulge in edges(loop):
        xs += [p0[0], p1[0]]
        ys += [p0[1], p1[1]]
        if bulge:
            (cx, cy), r, start, sweep = arc_geometry(p0, p1, bulge)
            for k, (dx, dy) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
                if angle_in_sweep(k * math.pi / 2.0, start, sweep):
                    xs.append(cx + r * dx)
                    ys.append(cy + r * dy)
    return min(xs), min(ys), max(xs), max(ys)


def flatten(loop, max_error=1e-3):
    """Closed polyline [(x, y), ...] (first point not repeated); arcs are split so that the chord error
    stays below max_error mm."""
    pts = []
    for p0, p1, bulge in edges(loop):
        pts.append(p0)
        if not bulge:
            continue
        (cx, cy), r, start, sweep = arc_geometry(p0, p1, bulge)
        step = 2.0 * math.acos(max(-1.0, 1.0 - max_error / r)) if r > max_error else math.pi / 2.0
        n = max(2, int(math.ceil(abs(sweep) / step)))
        for i in range(1, n):
            a = start + sweep * i / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def contains(polygon, point):
    """Ray casting on a flattened loop (see flatten). Points on the boundary are not reliable."""
    x, y = point
    inside = False
    n = len(polygon)
    for i in range(n):
        (x0, y0), (x1, y1) = polygon[i], polygon[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def distance_to(polygon, point):
    """Smallest distance from a point to the boundary of a flattened loop."""
    x, y = point
    best = math.inf
    n = len(polygon)
    for i in range(n):
        (x0, y0), (x1, y1) = polygon[i], polygon[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        length2 = dx * dx + dy * dy
        t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / length2))
        best = min(best, math.hypot(x - (x0 + t * dx), y - (y0 + t * dy)))
    return best


def problems(loop, min_length=1e-6):
    """Reasons a loop cannot be drawn: [] if it is fine. Each item is (kind, segment index, message)."""
    out = []
    segs = loop.get("segments", [])
    if len(segs) < 2:
        return [("too_few", 0, "en az 2 parça gerekli")]
    for i, (p0, p1, bulge) in enumerate(edges(loop)):
        if math.hypot(p1[0] - p0[0], p1[1] - p0[1]) <= min_length:
            out.append(("zero_length", i, f"{i}. parçanın uzunluğu sıfır"))
        elif bulge and not math.isfinite(bulge):
            out.append(("bad_bulge", i, f"{i}. parçanın bulge değeri geçersiz"))
    gap = closing_gap(loop)
    if gap > CLOSE_TOL_MM:
        out.append(("open", len(segs) - 1, f"hat kapanmıyor: son nokta başlangıçtan {gap:.6g} mm uzakta"))
    return out
