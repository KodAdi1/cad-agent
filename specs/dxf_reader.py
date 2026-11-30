"""Reads a flat-plate cutting drawing (DXF) into closed loops and hole groups. Pure Python (stdlib only).

Supported entities (ENTITIES section only): LINE, ARC, CIRCLE, LWPOLYLINE (with bulge). Everything else is
counted and reported, never silently used. Units must be millimetres ($INSUNITS = 4).

analyse() classifies the geometry of ONE plate:
  outer    the single loop that contains every other loop and circle
  cutouts  non-circular closed loops directly inside the outer loop
  holes    circles, grouped by diameter
and accounts for every entity (used as what / left out why). Problems are returned as (code, message)
lists; nothing is fixed up silently.
"""
import hashlib
import math
import os
from collections import Counter

from specs import loops as lp

CHAIN_TOL_MM = 0.01     # end points closer than this are joined; a larger gap leaves the chain open
SAME_TOL_MM = 1e-3      # same circle / same diameter / duplicate segment
MM_INSUNITS = "4"
GEOMETRY = ("LINE", "ARC", "CIRCLE", "LWPOLYLINE")
CURVES_NOT_SUPPORTED = ("SPLINE", "ELLIPSE", "POLYLINE", "INSERT")  # would silently lose part of the outline


class DxfError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# -- parsing ---------------------------------------------------------------------------------------------
def _pairs(text):
    lines = text.splitlines()
    if len(lines) % 2:
        lines.append("")
    for i in range(0, len(lines), 2):
        yield lines[i].strip(), lines[i + 1].strip()


def _float(value, what):
    try:
        return float(value)
    except ValueError:
        raise DxfError("E_DXF_PARSE", f"{what}: sayı bekleniyordu, {value!r} bulundu")


def _finish(raw):
    """Group-code list of one entity -> entity dict, or None for unsupported types."""
    kind = raw["type"]
    codes = raw["codes"]
    first = {}
    for c, v in codes:
        first.setdefault(c, v)
    ent = {"type": kind, "layer": first.get("8", "0"), "index": raw["index"]}
    if kind not in GEOMETRY:
        return ent
    # Extrusion direction (210/220/230). CIRCLE, ARC and LWPOLYLINE coordinates are in the entity's own
    # system (OCS). For (0, 0, -1) the DXF "arbitrary axis" rule gives OCS x = -world x, OCS y = world y:
    # the drawing is mirrored in x, which also reverses arc directions. LINE points are world coordinates.
    normal = [_float(first.get(c, d), f"{kind} #{raw['index']} kod {c}") for c, d in (("210", "0"), ("220", "0"), ("230", "1"))]
    if abs(normal[0]) > 1e-9 or abs(normal[1]) > 1e-9 or abs(abs(normal[2]) - 1) > 1e-9:
        raise DxfError("E_DXF_EXTRUSION", f"{kind} #{raw['index']}: çizim düzlemi XY değil (normal {normal})")
    sx = -1.0 if normal[2] < 0 and kind != "LINE" else 1.0
    ent["mirrored"] = sx < 0
    num = lambda c: _float(first[c], f"{kind} #{raw['index']} kod {c}")  # noqa: E731
    try:
        if kind == "LINE":
            ent.update(p0=(num("10"), num("20")), p1=(num("11"), num("21")))
        elif kind == "CIRCLE":
            ent.update(center=(sx * num("10"), num("20")), radius=num("40"))
        elif kind == "ARC":
            a0, a1 = (num("50"), num("51")) if sx > 0 else (180.0 - num("51"), 180.0 - num("50"))
            ent.update(center=(sx * num("10"), num("20")), radius=num("40"), a0=a0, a1=a1)
        else:  # LWPOLYLINE: repeated 10 / 20, an optional 42 after a vertex is that vertex's bulge
            verts = []
            for c, v in codes:
                if c == "10":
                    verts.append([sx * _float(v, "LWPOLYLINE x"), None, 0.0])
                elif c == "20" and verts:
                    verts[-1][1] = _float(v, "LWPOLYLINE y")
                elif c == "42" and verts:
                    verts[-1][2] = sx * _float(v, "LWPOLYLINE bulge")
            if any(v[1] is None for v in verts):
                raise DxfError("E_DXF_PARSE", f"LWPOLYLINE #{raw['index']}: eksik y koordinatı")
            ent.update(vertices=[tuple(v) for v in verts], closed=bool(int(_float(first.get("70", "0"), "70")) & 1))
    except KeyError as e:
        raise DxfError("E_DXF_PARSE", f"{kind} #{raw['index']}: eksik grup kodu {e.args[0]}")
    return ent


def parse_text(text):
    """DXF text -> {"insunits": str or None, "entities": [entity dict, ...]}."""
    section = None
    want_name = False
    header_var = None
    insunits = None
    entities = []
    raw = None
    for code, value in _pairs(text):
        if code == "0":
            if raw is not None:
                entities.append(_finish(raw))
                raw = None
            if value == "SECTION":
                want_name = True
            elif value == "ENDSEC":
                section = None
            elif section == "ENTITIES":
                raw = {"type": value, "codes": [], "index": len(entities)}
            continue
        if want_name and code == "2":
            section, want_name = value, False
            continue
        if section == "HEADER":
            if code == "9":
                header_var = value
            elif header_var == "$INSUNITS" and code == "70":
                insunits = value
        elif raw is not None:
            raw["codes"].append((code, value))
    if raw is not None:
        entities.append(_finish(raw))
    return {"insunits": insunits, "entities": entities}


# -- segments and chaining -------------------------------------------------------------------------------
def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _arc_segment(ent):
    cx, cy = ent["center"]
    r = ent["radius"]
    sweep = (ent["a1"] - ent["a0"]) % 360.0
    if sweep < 1e-9:
        raise DxfError("E_DXF_PARSE", f"ARC #{ent['index']}: tam tur ya da sıfır açılı yay (CIRCLE olmalıydı)")
    a0, a1 = math.radians(ent["a0"]), math.radians(ent["a0"] + sweep)
    return ((cx + r * math.cos(a0), cy + r * math.sin(a0)), (cx + r * math.cos(a1), cy + r * math.sin(a1)),
            math.tan(math.radians(sweep) / 4.0))


def _polyline_segments(ent):
    verts = ent["vertices"]
    n = len(verts)
    out = []
    for i in range(n if ent["closed"] else n - 1):
        x0, y0, bulge = verts[i]
        x1, y1, _ = verts[(i + 1) % n]
        out.append(((x0, y0), (x1, y1), bulge))
    return out


def _to_loop(segments):
    return {"start": [segments[0][0][0], segments[0][0][1]],
            "segments": [["arc", p1[0], p1[1], b] if b else ["line", p1[0], p1[1]] for _, p1, b in segments]}


def _same_segment(a, b):
    if _dist(a[0], b[0]) <= SAME_TOL_MM and _dist(a[1], b[1]) <= SAME_TOL_MM:
        return abs(a[2] - b[2]) <= 1e-6
    if _dist(a[0], b[1]) <= SAME_TOL_MM and _dist(a[1], b[0]) <= SAME_TOL_MM:
        return abs(a[2] + b[2]) <= 1e-6
    return False


def _chain(pieces, tol):
    """pieces: [(p0, p1, bulge, entity index)] -> (closed chains, open chains, branch points, max joined gap).
    A chain is a list of (p0, p1, bulge, entity index), each piece starting where the previous one ended."""
    unused = list(range(len(pieces)))
    closed, opened, branches = [], [], []
    max_gap = 0.0

    def candidates(point):
        found = []
        for j in unused:
            p0, p1, bulge, idx = pieces[j]
            if _dist(p0, point) <= tol:
                found.append((j, (p0, p1, bulge, idx), _dist(p0, point)))
            elif _dist(p1, point) <= tol:
                found.append((j, (p1, p0, -bulge, idx), _dist(p1, point)))
        return found

    while unused:
        chain = [pieces[unused.pop(0)]]
        is_closed = False
        for grow_tail in (True, False):
            while not is_closed:
                tip = chain[-1][1] if grow_tail else chain[0][0]
                other = chain[0][0] if grow_tail else chain[-1][1]
                found = candidates(tip)
                if not found:
                    if _dist(tip, other) <= tol and len(chain) > 1:
                        max_gap = max(max_gap, _dist(tip, other))
                        is_closed = True
                    break
                if len(found) > 1:
                    branches.append((round(tip[0], 6), round(tip[1], 6)))
                    break
                j, piece, gap = found[0]
                unused.remove(j)
                max_gap = max(max_gap, gap)
                if grow_tail:
                    chain.append((tip, piece[1], piece[2], piece[3]))  # snap the start onto the shared point
                else:
                    flipped = (piece[1], tip, -piece[2], piece[3])   # ends on the chain's first point
                    chain.insert(0, flipped)
        (closed if is_closed else opened).append(chain)
    return closed, opened, branches, max_gap


# -- analysis --------------------------------------------------------------------------------------------
def analyse(parsed, layers=None, tol=CHAIN_TOL_MM, source=None, assume_mm=False):
    """Classify one plate. Returns a dict; `errors` empty means the result can be turned into a spec.

    layers: iterable of layer names to use (None = all). assume_mm: accept a file without $INSUNITS."""
    errors, warnings = [], []
    ents = parsed["entities"]
    units = parsed["insunits"]
    if units != MM_INSUNITS:
        if units in (None, "0") and assume_mm:
            warnings.append(("W_DXF_UNITS", "birim yazılı değil ($INSUNITS yok ya da 0); mm kabul edildi"))
        else:
            errors.append(("E_DXF_UNITS", f"birim mm değil ya da yazılı değil ($INSUNITS = {units}); beklenen 4 (mm)"))

    layer_table = {}
    for e in ents:
        layer_table.setdefault(e["layer"], Counter())[e["type"]] += 1
    wanted = None if layers is None else set(layers)
    if wanted is not None:
        for name in sorted(wanted - set(layer_table)):
            errors.append(("E_DXF_LAYER", f"katman yok: {name!r}"))

    status = {}          # entity index -> what happened to it
    pieces, circles = [], []
    ready_loops = []     # (segments, entity index) for closed polylines
    dropped_zero = 0
    unsupported_curves = Counter()
    for e in ents:
        i = e["index"]
        if wanted is not None and e["layer"] not in wanted:
            status[i] = f"yok sayıldı: katman {e['layer']}"
            continue
        if e["type"] in CURVES_NOT_SUPPORTED:
            status[i] = f"kullanılmadı: desteklenmeyen eğri {e['type']}"
            unsupported_curves[e["type"]] += 1
            continue
        if e["type"] not in GEOMETRY:
            status[i] = f"yok sayıldı: çizim öğesi değil ({e['type']})"
            continue
        if e["type"] == "CIRCLE":
            circles.append(e)
            continue
        if e["type"] == "LINE":
            segs = [(e["p0"], e["p1"], 0.0)]
        elif e["type"] == "ARC":
            segs = [_arc_segment(e)]
        else:
            segs = _polyline_segments(e)
        kept = [s for s in segs if _dist(s[0], s[1]) > 1e-9]
        dropped_zero += len(segs) - len(kept)
        if not kept:
            status[i] = "yok sayıldı: sıfır uzunluk"
        elif e["type"] == "LWPOLYLINE" and e["closed"]:
            ready_loops.append((kept, i))
        else:
            pieces += [(p0, p1, b, i) for p0, p1, b in kept]

    for kind, n in sorted(unsupported_curves.items()):
        errors.append(("E_DXF_UNSUPPORTED", f"{n} adet {kind} var; bu eğri tipi okunamıyor (parça eksik kalırdı)"))

    # duplicate loose segments (drawn twice)
    unique = []
    for piece in pieces:
        if any(_same_segment(piece, u) for u in unique):
            status.setdefault(piece[3], "yok sayıldı: aynı parça iki kez çizilmiş")
        else:
            unique.append(piece)
    duplicates = len(pieces) - len(unique)

    closed, opened, branches, max_gap = _chain(unique, tol)
    for point in branches:
        errors.append(("E_DXF_BRANCH", f"({point[0]}, {point[1]}) noktasında ikiden fazla parça birleşiyor"))
    for chain in opened:
        a, b = chain[0][0], chain[-1][1]
        errors.append(("E_DXF_OPEN", f"açık hat: {len(chain)} parça, uçlar ({a[0]:.4f}, {a[1]:.4f}) ve "
                                     f"({b[0]:.4f}, {b[1]:.4f}), aralık {_dist(a, b):.4f} mm"))
        for piece in chain:
            status[piece[3]] = "kullanılmadı: açık hat"

    found = []  # {"loop", "entities"}
    for segs, i in ready_loops:
        found.append({"loop": lp.counter_clockwise(_to_loop(segs)), "entities": [i]})
    for chain in closed:
        segs = [(p0, p1, b) for p0, p1, b, _ in chain]
        segs[-1] = (segs[-1][0], segs[0][0], segs[-1][2])  # close exactly on the first point
        found.append({"loop": lp.counter_clockwise(_to_loop(segs)), "entities": sorted({p[3] for p in chain})})
    for f in found:
        f["area"] = lp.area(f["loop"])
        f["polygon"] = lp.flatten(f["loop"])
        f["bbox"] = lp.bbox(f["loop"])
    found.sort(key=lambda f: -f["area"])

    # nesting: parent = smallest loop that contains this loop's first point
    for k, f in enumerate(found):
        probe = f["polygon"][0]
        parents = [j for j in range(len(found)) if j != k and found[j]["area"] > f["area"]
                   and lp.contains(found[j]["polygon"], probe)]
        f["depth"] = len(parents)
    tops = [f for f in found if f["depth"] == 0]
    outer = None
    if not found:
        errors.append(("E_DXF_NO_OUTER", "kapalı dış hat bulunamadı"))
    elif len(tops) > 1:
        errors.append(("E_DXF_MULTI_OUTER", f"{len(tops)} ayrı dış hat var; dosya birden çok parça içeriyor olabilir "
                                            "(katman seçin ya da parçaları ayırın)"))
    else:
        outer = tops[0]
    cutouts = [f for f in found if f["depth"] == 1]
    for f in found:
        if f["depth"] >= 2:
            errors.append(("E_DXF_ISLAND", f"boşaltmanın içinde ada var (alan {f['area']:.3f} mm²); desteklenmiyor"))
    if outer:
        for i in outer["entities"]:
            status[i] = "dış hat"
    for n, f in enumerate(cutouts, 1):
        f["name"] = f"Bosaltma_{n}"
        for i in f["entities"]:
            status[i] = f"boşaltma {n}"

    for f in found:
        for i in f["entities"]:
            status.setdefault(i, "kullanılmadı: sınıflandırılamayan kapalı hat")

    # circles: duplicates, concentric rings, position relative to the loops
    kept = []
    for c in circles:
        twin = next((k for k in kept if _dist(k["center"], c["center"]) <= SAME_TOL_MM
                     and abs(k["radius"] - c["radius"]) <= SAME_TOL_MM), None)
        if twin is not None:
            status[c["index"]] = "yok sayıldı: aynı daire iki kez çizilmiş"
            duplicates += 1
        else:
            kept.append(c)
    excluded = []
    holes = []
    for c in sorted(kept, key=lambda c: c["radius"]):
        inner = next((h for h in holes if _dist(h["center"], c["center"]) <= SAME_TOL_MM), None)
        if inner is not None:
            status[c["index"]] = "kullanılmadı: eş merkezli büyük daire"
            excluded.append({"center": c["center"], "diameter": 2 * c["radius"], "layer": c["layer"],
                             "reason": f"Ø{2 * inner['radius']:.3f} delikle eş merkezli",
                             "inner_diameter": 2 * inner["radius"]})  # a countersink candidate
            continue
        if outer is not None:
            if not lp.contains(outer["polygon"], c["center"]):
                status[c["index"]] = "kullanılmadı: dış hattın dışında"
                excluded.append({"center": c["center"], "diameter": 2 * c["radius"], "layer": c["layer"],
                                 "reason": "dış hattın dışında"})
                continue
            host = next((f for f in cutouts if lp.contains(f["polygon"], c["center"])), None)
            if host is not None:
                status[c["index"]] = "kullanılmadı: boşaltmanın içinde"
                excluded.append({"center": c["center"], "diameter": 2 * c["radius"], "layer": c["layer"],
                                 "reason": f"{host['name']} içinde"})
                continue
        holes.append(c)
    for item in excluded:
        warnings.append(("W_DXF_CIRCLE_EXCLUDED",
                         f"Ø{item['diameter']:.3f} daire ({item['center'][0]:.3f}, {item['center'][1]:.3f}) "
                         f"[katman {item['layer']}] kullanılmadı: {item['reason']}"))

    # overlap: the volume formula assumes holes and cutouts do not touch each other or the outline
    for a_i, a in enumerate(holes):
        for b in holes[a_i + 1:]:
            if _dist(a["center"], b["center"]) < a["radius"] + b["radius"] - SAME_TOL_MM:
                errors.append(("E_DXF_OVERLAP", f"iki delik kesişiyor: ({a['center'][0]:.3f}, {a['center'][1]:.3f}) ve "
                                                f"({b['center'][0]:.3f}, {b['center'][1]:.3f})"))
        for f in ([outer] if outer else []) + cutouts:
            if lp.distance_to(f["polygon"], a["center"]) < a["radius"] - SAME_TOL_MM:
                errors.append(("E_DXF_OVERLAP", f"Ø{2 * a['radius']:.3f} delik ({a['center'][0]:.3f}, "
                                                f"{a['center'][1]:.3f}) bir hattı kesiyor"))

    groups = []
    for c in sorted(holes, key=lambda c: (c["radius"], c["center"][0], c["center"][1])):
        d = 2 * c["radius"]
        group = next((g for g in groups if abs(g["diameter"] - d) <= SAME_TOL_MM), None)
        if group is None:
            group = {"diameter": d, "points": [], "layers": Counter()}
            groups.append(group)
        group["points"].append([c["center"][0], c["center"][1]])
        group["layers"][c["layer"]] += 1
    for n, g in enumerate(groups, 1):
        g["name"] = f"Delik_{n}"
        g["layers"] = dict(g["layers"])
    for c in holes:
        d = 2 * c["radius"]
        n = next(i for i, g in enumerate(groups, 1) if abs(g["diameter"] - d) <= SAME_TOL_MM)
        status[c["index"]] = f"delik grubu {n}"

    hole_area = sum(math.pi * (g["diameter"] / 2) ** 2 * len(g["points"]) for g in groups)
    cut_area = sum(f["area"] for f in cutouts)
    result = {
        "source": source,
        "insunits": units,
        "layers": {name: dict(c) for name, c in sorted(layer_table.items())},
        "used_layers": sorted(wanted) if wanted is not None else sorted(layer_table),
        "outer": {"loop": outer["loop"], "area": outer["area"], "bbox": list(outer["bbox"]),
                  "segments": len(outer["loop"]["segments"])} if outer else None,
        "cutouts": [{"name": f["name"], "loop": f["loop"], "area": f["area"], "bbox": list(f["bbox"]),
                     "segments": len(f["loop"]["segments"])} for f in cutouts],
        "hole_groups": groups,
        "excluded_circles": excluded,
        "area": {"outer": outer["area"] if outer else None, "cutouts": cut_area, "holes": hole_area,
                 "net": (outer["area"] - cut_area - hole_area) if outer else None},
        "max_joined_gap": max_gap,
        "duplicates": duplicates,
        "zero_length_dropped": dropped_zero,
        "entity_count": len(ents),
        "accounting": dict(Counter(status.get(e["index"], "?") for e in ents)),
        "errors": errors,
        "warnings": warnings,
    }
    return result


MAX_BYTES = 50_000_000   # a cut drawing of one plate is far below this; refuse bigger (untrusted) input


def read(path, layers=None, tol=CHAIN_TOL_MM, assume_mm=False):
    """Read and analyse a DXF file. The file is only read, never written."""
    size = os.path.getsize(path)
    if size > MAX_BYTES:
        raise DxfError("E_DXF_SIZE", f"dosya {size} bayt; en fazla {MAX_BYTES} (tek plakalık bir çizim beklenir)")
    with open(path, "rb") as fh:
        data = fh.read()
    text = data.decode("utf-8", errors="replace")
    source = {"file": str(path).replace("\\", "/"), "sha256": hashlib.sha256(data).hexdigest(), "unit": "mm"}
    return analyse(parse_text(text), layers=layers, tol=tol, source=source, assume_mm=assume_mm)
