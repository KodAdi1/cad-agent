"""Airfoil coordinate files (.dat) -> unit-chord profile points. Pure Python (stdlib only).

Formats:
  Selig     name line, then "x y" lines from the trailing edge over the upper surface to the leading edge and
            back along the lower surface to the trailing edge.
  Lednicer  name line, a line with the two point counts ("61. 61."), then the upper surface and the lower
            surface, each from the leading edge to the trailing edge (blank lines between).
profile_points() returns the points in Selig order at unit chord (see normalize).
A sharp trailing edge (first point == last point) loses its closing point: the builder closes every profile
with a short line from the last point to the first (probe_12: a closed spline loops at a sharp edge).
"""
import hashlib
import os

MIN_POINTS = 10
SAME = 1e-9


class AirfoilError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _numbers(line):
    parts = line.replace(",", " ").split()
    if len(parts) != 2:
        return None
    try:
        return float(parts[0]), float(parts[1])
    except ValueError:
        return None


def parse_dat(text):
    """Returns {"name", "format", "points"} with points as read (Selig order)."""
    lines = [l.strip() for l in text.splitlines()]
    while lines and not lines[0]:
        lines.pop(0)
    if not lines:
        raise AirfoilError("E_AIRFOIL_PARSE", "dosya boş")
    name = lines[0] if _numbers(lines[0]) is None else ""
    rows = [_numbers(l) for l in (lines[1:] if name else lines) if l]
    if any(r is None for r in rows):
        bad = next(l for l in (lines[1:] if name else lines) if l and _numbers(l) is None)
        raise AirfoilError("E_AIRFOIL_PARSE", f"iki sayı beklenen satır okunamadı: {bad!r}")
    if rows and rows[0][0] > 1.5 and rows[0][1] > 1.5:                      # Lednicer: point counts first
        n_up, n_lo = int(rows[0][0]), int(rows[0][1])
        body = rows[1:]
        if len(body) != n_up + n_lo:
            raise AirfoilError("E_AIRFOIL_PARSE", f"Lednicer: {n_up} + {n_lo} nokta bekleniyordu, {len(body)} var")
        upper, lower = body[:n_up], body[n_up:]
        points = list(reversed(upper)) + (lower[1:] if _close(lower[0], upper[0]) else lower)
        return {"name": name, "format": "lednicer", "points": [list(p) for p in points]}
    return {"name": name, "format": "selig", "points": [list(p) for p in rows]}


def _close(a, b, tol=SAME):
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def normalize(points):
    """Unit chord. A file that already is unit-chord (trailing edge at x = 1, leading edge within 1e-3 of x = 0)
    is kept as it is: shifting it would move the section against the chord line its author used (FVS60: the raw
    MH-45 coordinates x 322 match the answer's section, a shifted copy is 0.13 mm off). Otherwise the leading
    edge (smallest x) is moved to (0, 0) and the chord scaled to 1. Returns (points, scale)."""
    xs = [p[0] for p in points]
    if abs(max(xs) - 1.0) <= 1e-3 and abs(min(xs)) <= 1e-3:
        return [list(p) for p in points], 1.0
    le = min(range(len(points)), key=lambda i: points[i][0])
    x0, y0 = points[le]
    chord = max(xs) - x0
    if chord <= 0:
        raise AirfoilError("E_AIRFOIL_PARSE", "veter sıfır")
    return [[(x - x0) / chord, (y - y0) / chord] for x, y in points], chord


def problems(points):
    """[(code, message)] for a unit-chord profile in Selig order; [] if usable."""
    out = []
    if len(points) < MIN_POINTS:
        out.append(("E_PROFILE", f"en az {MIN_POINTS} nokta gerekli, {len(points)} var"))
        return out
    for i in range(len(points) - 1):
        if _close(points[i], points[i + 1], 1e-12):
            out.append(("E_PROFILE", f"{i}. ve {i + 1}. nokta aynı"))
            break
    xs = [p[0] for p in points]
    if min(xs) < -1e-6 or max(xs) > 1 + 1e-6:
        out.append(("E_PROFILE", f"x/c 0…1 dışında ({min(xs):.6g} … {max(xs):.6g})"))
    if points[0][0] < 0.9 or points[-1][0] < 0.9:
        out.append(("E_PROFILE", "Selig sırası bekleniyor: ilk ve son nokta firarda (x/c ≈ 1) olmalı"))
    le = min(range(len(points)), key=lambda i: points[i][0])
    if not (0 < le < len(points) - 1):
        out.append(("E_PROFILE", "hücum kenarı noktası profilin ortasında değil"))
    elif area(points) <= 0:
        out.append(("E_PROFILE", "profil alanı sıfır ya da yön ters (üst yüzey önce gelmeli)"))
    return out


def area(points):
    """Signed polygon area of the closed profile: positive in Selig order (trailing edge, upper surface leftwards,
    lower surface rightwards = counter-clockwise), negative if the lower surface comes first."""
    n = len(points)
    return sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1] for i in range(n)) / 2


def stats(points):
    ys = [p[1] for p in points]
    return {"points": len(points), "area": area(points), "y_min": min(ys), "y_max": max(ys),
            "thickness": max(ys) - min(ys), "sharp_te": _close(points[0], points[-1], 1e-6)}


def profile_points(points):
    """Points for the builder's spline: a sharp trailing edge loses its closing duplicate."""
    return points[:-1] if len(points) > 1 and _close(points[0], points[-1], 1e-9) else list(points)


MAX_BYTES = 1_000_000   # profile files are a few kB; refuse bigger (untrusted) input


def read(path):
    """Read and normalize a .dat file. Returns {"name", "format", "points", "scale", "sha256", "stats", "problems"}."""
    size = os.path.getsize(path)
    if size > MAX_BYTES:
        raise AirfoilError("E_AIRFOIL_SIZE", f"dosya {size} bayt; en fazla {MAX_BYTES}")
    with open(path, "rb") as fh:
        data = fh.read()
    parsed = parse_dat(data.decode("latin-1"))
    points, scale = normalize(parsed["points"])
    points = [[round(x, 8) + 0.0, round(y, 8) + 0.0] for x, y in points]
    return dict(parsed, points=points, scale=scale, sha256=hashlib.sha256(data).hexdigest(), stats=stats(points),
                problems=problems(points))


def section_box(points, chord, le_u=0.0, le_v=0.0):
    """(u0, v0, u1, v1) of the fit points of a section (the spline may bulge slightly beyond them)."""
    us = [le_u + chord * p[0] for p in points]
    vs = [le_v + chord * p[1] for p in points]
    return min(us), min(vs), max(us), max(vs)


def spline_margin(chord):
    """How far a fitted spline may bulge beyond its fit points (mm). probe_12: 0.0105 mm at the leading edge of a
    200 mm NACA 2410 with 61 points; 5e-4 * chord leaves room for coarser profiles."""
    return 5e-4 * abs(chord) + 1e-9

