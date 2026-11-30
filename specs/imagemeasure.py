"""Dimensions from view images (Faz 10 C.1.6): silhouette of the part in a picture or drawing, scaled by one known
length. Pillow only (no numpy); everything else is plain Python.

Steps: grayscale -> foreground mask (darker than a threshold; Otsu by default, or the side unlike the border) ->
background = flood fill from the image border through non-foreground pixels -> silhouette = everything else
(closed outlines of line drawings fill up) -> largest 8-connected component (drops loose text and arrows that do
not touch the part) -> box, stations (extent across the view at evenly spaced positions), outline traced and
simplified (Douglas-Peucker) -> millimetres with the origin at the box's lower-left corner, y up.
A crop box keeps dimension lines and title blocks out. Values are as good as the picture: one pixel = one scale
step; perspective photos are only approximately orthographic.
"""
import math
from collections import deque

from PIL import Image, ImageDraw


def load_gray(path, crop=None):
    """path: an image file or an already open PIL image (tests draw their pictures in memory)."""
    img = path if isinstance(path, Image.Image) else Image.open(path)
    img.load()
    if crop:
        img = img.crop(tuple(crop))
    return img.convert("L")


def otsu(gray):
    hist = gray.histogram()
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    best, threshold, w0, sum0 = -1.0, 127, 0, 0.0
    for t in range(256):
        w0 += hist[t]
        if w0 == 0:
            continue
        w1 = total - w0
        if w1 == 0:
            break
        sum0 += t * hist[t]
        m0, m1 = sum0 / w0, (sum_all - sum0) / w1
        between = w0 * w1 * (m0 - m1) ** 2
        if between > best:
            best, threshold = between, t
    return threshold


def foreground(gray, threshold=None):
    """bytearray mask (1 = part ink / body). Dark-on-light unless the border is dark (then light-on-dark)."""
    w, h = gray.size
    t = otsu(gray) if threshold is None else threshold
    px = gray.load()
    border = [px[x, 0] for x in range(w)] + [px[x, h - 1] for x in range(w)] + \
             [px[0, y] for y in range(h)] + [px[w - 1, y] for y in range(h)]
    light_border = sorted(border)[len(border) // 2] > t
    data = gray.tobytes()
    if light_border:
        return bytearray(1 if v <= t else 0 for v in data), t
    return bytearray(1 if v > t else 0 for v in data), t


def silhouette(mask, w, h):
    """1 where the pixel is not reachable from the border through background (fills closed outlines)."""
    outside = bytearray(w * h)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            i = y * w + x
            if not mask[i] and not outside[i]:
                outside[i] = 1
                q.append(i)
    for y in range(h):
        for x in (0, w - 1):
            i = y * w + x
            if not mask[i] and not outside[i]:
                outside[i] = 1
                q.append(i)
    while q:
        i = q.popleft()
        x, y = i % w, i // w
        for j in ((i - 1) if x > 0 else -1, (i + 1) if x < w - 1 else -1, i - w, i + w):
            if 0 <= j < w * h and not outside[j] and not mask[j]:
                outside[j] = 1
                q.append(j)
    return bytearray(1 - v for v in outside)


def largest_component(sil, w, h):
    """The biggest 8-connected region of the silhouette (others cleared). Returns (mask, pixel count)."""
    label = bytearray(w * h)
    best, best_pixels = None, 0
    for start in range(w * h):
        if not sil[start] or label[start]:
            continue
        pixels, q = [start], deque([start])
        label[start] = 1
        while q:
            i = q.popleft()
            x, y = i % w, i // w
            for dy in (-1, 0, 1):
                yy = y + dy
                if yy < 0 or yy >= h:
                    continue
                for dx in (-1, 0, 1):
                    xx = x + dx
                    if 0 <= xx < w:
                        j = yy * w + xx
                        if sil[j] and not label[j]:
                            label[j] = 1
                            q.append(j)
                            pixels.append(j)
        if len(pixels) > best_pixels:
            best, best_pixels = pixels, len(pixels)
    out = bytearray(w * h)
    for i in best or []:
        out[i] = 1
    return out, best_pixels


def box(region, w, h):
    xs = [i % w for i in range(w * h) if region[i]]
    ys = [i // w for i in range(w * h) if region[i]]
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def trace(region, w, h):
    """Outer boundary of the region as pixel corner points (clockwise in image coordinates), by walking the cracks
    between region and non-region pixels. Exact for pixel shapes; the first point is not repeated."""
    def inside(x, y):
        return 0 <= x < w and 0 <= y < h and region[y * w + x]
    start = next(((i % w, i // w) for i in range(w * h) if region[i]), None)
    if start is None:
        return []
    x, y = start          # topmost-leftmost pixel: its top edge is boundary; walk with the region on the right
    pts, d = [(x, y)], (1, 0)
    px, py = x, y
    for _ in range(4 * w * h + 4):
        dx, dy = d
        # pixels ahead-left and ahead-right of the current corner, moving in direction d
        if d == (1, 0):
            left, right = inside(px, py - 1), inside(px, py)
        elif d == (0, 1):
            left, right = inside(px, py), inside(px - 1, py)
        elif d == (-1, 0):
            left, right = inside(px - 1, py), inside(px - 1, py - 1)
        else:
            left, right = inside(px - 1, py - 1), inside(px, py - 1)
        if left:                      # turn left
            d = (dy, -dx)
        elif not right:               # turn right
            d = (-dy, dx)
        else:
            px, py = px + dx, py + dy
            if (px, py) == pts[0]:
                break
            if len(pts) >= 2 and _collinear(pts[-2], pts[-1], (px, py)):
                pts[-1] = (px, py)
            else:
                pts.append((px, py))
    return pts


def _collinear(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) == (b[1] - a[1]) * (c[0] - a[0])


def simplify(points, tolerance):
    """Douglas-Peucker on a closed polygon (tolerance in the points' units)."""
    if len(points) < 4:
        return list(points)
    far = max(range(len(points)), key=lambda i: math.dist(points[0], points[i]))
    a = _dp(points[:far + 1], tolerance)
    b = _dp(points[far:] + [points[0]], tolerance)
    return a[:-1] + b[:-1]


def _dp(pts, tol):
    if len(pts) < 3:
        return list(pts)
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    length = math.hypot(x1 - x0, y1 - y0) or 1e-12
    worst, k = -1.0, 0
    for i in range(1, len(pts) - 1):
        d = abs((x1 - x0) * (y0 - pts[i][1]) - (x0 - pts[i][0]) * (y1 - y0)) / length
        if d > worst:
            worst, k = d, i
    if worst <= tol:
        return [pts[0], pts[-1]]
    return _dp(pts[:k + 1], tol)[:-1] + _dp(pts[k:], tol)


def stations(region, w, h, bx, count, axis="x"):
    """Extent of the region across the view at `count` evenly spaced positions along axis 'x' (columns: bottom /
    top) or 'y' (rows: left / right), inside the box. Returns [(position px, low px, high px) or (position, None, None)]."""
    x0, y0, x1, y1 = bx
    out = []
    a0, a1 = (x0, x1) if axis == "x" else (y0, y1)
    for k in range(count):
        pos = round(a0 + (a1 - a0) * (k + 0.5) / count)
        if axis == "x":
            hits = [y for y in range(y0, y1 + 1) if region[y * w + pos]]
        else:
            hits = [x for x in range(x0, x1 + 1) if region[pos * w + x]]
        out.append((pos, min(hits), max(hits) + 1) if hits else (pos, None, None))
    return out


def measure(path, known, crop=None, threshold=None, count=10, axis="x", tolerance_px=1.5):
    """known: {"width": mm} (silhouette width), {"height": mm}, or {"points": [x1, y1, x2, y2], "mm": d}.
    Returns a JSON-ready dict in mm (origin at the silhouette box's lower-left corner, y up) plus the pixel data the
    overlay needs."""
    gray = load_gray(path, crop)
    w, h = gray.size
    mask, t = foreground(gray, threshold)
    region, pixels = largest_component(silhouette(mask, w, h), w, h)
    bx = box(region, w, h)
    if bx is None:
        raise ValueError("resimde ön plan bulunamadı (eşik / kırpma?)")
    x0, y0, x1, y1 = bx
    wpx, hpx = x1 - x0 + 1, y1 - y0 + 1
    if "width" in known:
        mm_per_px = known["width"] / wpx
    elif "height" in known:
        mm_per_px = known["height"] / hpx
    else:
        ax, ay, bx2, by = known["points"]
        mm_per_px = known["mm"] / math.hypot(bx2 - ax, by - ay)

    def mm(px_x, px_y):
        return [round((px_x - x0) * mm_per_px, 3), round((y1 + 1 - px_y) * mm_per_px, 3)]
    outline_px = simplify(trace(region, w, h), tolerance_px)
    st = stations(region, w, h, bx, count, axis)
    st_mm = []
    for pos, lo, hi in st:
        if lo is None:
            st_mm.append({"at": None})
        elif axis == "x":
            st_mm.append({"at": round((pos + 0.5 - x0) * mm_per_px, 3), "low": round((y1 + 1 - hi) * mm_per_px, 3),
                          "high": round((y1 + 1 - lo) * mm_per_px, 3), "size": round((hi - lo) * mm_per_px, 3)})
        else:
            st_mm.append({"at": round((y1 + 1 - pos - 0.5) * mm_per_px, 3), "low": round((lo - x0) * mm_per_px, 3),
                          "high": round((hi - x0) * mm_per_px, 3), "size": round((hi - lo) * mm_per_px, 3)})
    return {"image": None if isinstance(path, Image.Image) else str(path), "crop": list(crop) if crop else None, "threshold": t,
            "image_px": [w, h], "box_px": list(bx), "pixels": pixels, "mm_per_px": round(mm_per_px, 6),
            "size_mm": [round(wpx * mm_per_px, 3), round(hpx * mm_per_px, 3)], "known": known,
            "stations": {"axis": axis, "items": st_mm},
            "outline_mm": [mm(px, py) for px, py in outline_px], "outline_tolerance_mm": round(tolerance_px * mm_per_px, 3),
            "_overlay": {"outline_px": outline_px, "stations_px": st}}


def overlay(path, result, out_path, crop=None):
    """Picture with the silhouette outline (red), box (blue) and stations (green) for a human check."""
    img = Image.open(path).convert("RGB")
    if crop:
        img = img.crop(tuple(crop))
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = result["box_px"]
    d.rectangle([x0, y0, x1 + 1, y1 + 1], outline=(40, 90, 255))
    pts = result["_overlay"]["outline_px"]
    if len(pts) > 1:
        d.line(pts + [pts[0]], fill=(230, 30, 30), width=2)
    axis = result["stations"]["axis"]
    for pos, lo, hi in result["_overlay"]["stations_px"]:
        if lo is None:
            continue
        d.line([pos, lo, pos, hi] if axis == "x" else [lo, pos, hi, pos], fill=(20, 170, 60), width=1)
    img.save(out_path)
