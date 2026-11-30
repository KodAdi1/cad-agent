"""Outer-surface comparison of two solid bodies from their station sections (Faz 8). Pure Python, CAD-independent.

Input: two results of scripts/fusion/measure_sections.py (ours, truth), the same number of stations; ours cut at
the truth's stations moved by the alignment along the length (scripts/compare_surface.py does that).
Alignment: translation only. align="bbox": the bodies' bbox centres are made to coincide (a model built in its
own frame, e.g. by the agent); align="none": both are already in the same frame (the golden spec).

Per station: area (relative), width and height (mm), outline deviation = symmetric Hausdorff distance between the
two outlines (point to polygon, both ways). Whole body: volume (relative), bbox spans.
The area is the polygon area of the same ordered outline the deviation uses, on both sides. The face area Fusion
reports (createFaceFromPlanarWires) is kept as information: on the truth fuselage at z = -48.3 it was 1.1 % larger
than its own outline (elsewhere they agree to 0.05 %), probably where the plane meets a T-spline face boundary
(Faz 8.5). A station where the two disagree by more than 0.5 % gets a note.
Criteria profiles (user decision, 2026-11-15):
  altin: area +-1 %, deviation <= 0.5 mm per station; volume and spans are information
  ajan:  volume +-5 %, width and height +-3 mm per station, deviation <= 4 mm; area and spans are information
Codes: S_SURF_MISSING, S_SURF_AREA, S_SURF_SIZE, S_SURF_DEVIATION, S_VOLUME, S_BBOX.
"""
import math

AREA_MISMATCH_REL = 0.005   # reported face area vs outline polygon area: above this, a measurement note

CRITERIA = {
    "altin": {"area_rel": 0.01, "deviation_mm": 0.5, "size_mm": None, "volume_rel": None, "span_mm": None},
    "ajan": {"area_rel": None, "deviation_mm": 4.0, "size_mm": 3.0, "volume_rel": 0.05, "span_mm": None},
}


def _point_segment(p, a, b):
    ax, ay = b[0] - a[0], b[1] - a[1]
    L2 = ax * ax + ay * ay
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / L2))
    return math.hypot(p[0] - (a[0] + t * ax), p[1] - (a[1] + t * ay))


def _to_polygon(p, poly):
    n = len(poly)
    return min(_point_segment(p, poly[i], poly[(i + 1) % n]) for i in range(n))


def hausdorff(a, b):
    """Symmetric Hausdorff distance between two closed polylines (mm)."""
    return max(max(_to_polygon(p, b) for p in a), max(_to_polygon(p, a) for p in b))


def _outer(row):
    loops = row.get("outline") or []
    if not loops:
        return None
    return max(loops, key=lambda l: sum(math.dist(l[i], l[(i + 1) % len(l)]) for i in range(len(l))))


def _polygon_area(loop):
    n = len(loop)
    return abs(0.5 * sum(loop[i][0] * loop[(i + 1) % n][1] - loop[(i + 1) % n][0] * loop[i][1] for i in range(n)))


def _center(m):
    return [(a + b) / 2 for a, b in zip(m["bbox"]["min"], m["bbox"]["max"])]


def axial_shift(ours, truth, align="bbox"):
    """How far ours must move along the truth's axis to align (mm): 0 for align='none'."""
    k = "XYZ".index(truth["axis"])
    return 0.0 if align == "none" else _center(truth)[k] - _center(ours)[k]


def compare(ours, truth, criteria="altin", align="bbox"):
    """Returns {"ok", "rows", "stations", "summary"}; rows like verify.step_compare (check, code, measured,
    expected, tol, ok, info)."""
    c = CRITERIA[criteria]
    if ours["axis"] != truth["axis"] or len(ours["sections"]) != len(truth["sections"]):
        raise ValueError(f"eksen ya da istasyon sayısı farklı: {ours['axis']}/{len(ours['sections'])} ↔ "
                         f"{truth['axis']}/{len(truth['sections'])}")
    k = "XYZ".index(truth["axis"])
    others = [q for q in range(3) if q != k]
    shift = [0.0, 0.0] if align == "none" else [_center(truth)[q] - _center(ours)[q] for q in others]
    rows, stations = [], []

    def row(check, code, measured, expected, tol, ok, info=False):
        rows.append({"check": check, "code": None if ok or info else code, "measured": measured,
                     "expected": expected, "tol": tol, "ok": ok or info, "info": info})

    worst = {"deviation_mm": 0.0, "area_rel": 0.0, "size_mm": 0.0}
    for o, t in zip(ours["sections"], truth["sections"]):
        st = {"truth_at_mm": t["at_mm"], "ours_at_mm": o["at_mm"]}
        to, oo = _outer(t), _outer(o)
        if not oo or not o.get("area_mm2"):
            row(f"istasyon z={t['at_mm']:.1f}: kesit var", "S_SURF_MISSING", "yok", "kesit", None, False)
            stations.append(st)
            continue
        moved = [[p[0] + shift[0], p[1] + shift[1]] for p in oo]
        ao, at = _polygon_area(oo), _polygon_area(to) if to else 0.0
        st["area_rel"] = ao / at - 1 if at else None
        for who, row_, poly in (("bizim", o, ao), ("doğru cevap", t, at)):
            if poly and row_.get("area_mm2") and abs(row_["area_mm2"] / poly - 1) > AREA_MISMATCH_REL:
                st.setdefault("notes", []).append(
                    f"{who}: Fusion yüz alanı {row_['area_mm2']:.1f} ≠ çevre alanı {poly:.1f} mm² "
                    f"({100 * (row_['area_mm2'] / poly - 1):+.2f} %); ölçümde çevre kullanıldı")
        st["width_diff_mm"] = (o["max"][0] - o["min"][0]) - (t["max"][0] - t["min"][0])
        st["height_diff_mm"] = (o["max"][1] - o["min"][1]) - (t["max"][1] - t["min"][1])
        st["deviation_mm"] = hausdorff(moved, to) if to else None
        stations.append(st)
        if st["deviation_mm"] is not None:
            worst["deviation_mm"] = max(worst["deviation_mm"], st["deviation_mm"])
        if st["area_rel"] is not None:
            worst["area_rel"] = max(worst["area_rel"], abs(st["area_rel"]))
        worst["size_mm"] = max(worst["size_mm"], abs(st["width_diff_mm"]), abs(st["height_diff_mm"]))
        label = f"istasyon z={t['at_mm']:.1f}"
        for note in st.get("notes", []):
            row(f"{label}: ölçüm notu", None, note, "—", None, True, info=True)
        if c["area_rel"] is not None and st["area_rel"] is not None:
            row(f"{label}: kesit alanı (bağıl)", "S_SURF_AREA", f"{100 * st['area_rel']:+.3f} %",
                f"±{100 * c['area_rel']:g} %", c["area_rel"], abs(st["area_rel"]) <= c["area_rel"])
        if c["size_mm"] is not None:
            ok = max(abs(st["width_diff_mm"]), abs(st["height_diff_mm"])) <= c["size_mm"]
            row(f"{label}: en / yükseklik farkı (mm)", "S_SURF_SIZE",
                f"{st['width_diff_mm']:+.2f} / {st['height_diff_mm']:+.2f}", f"±{c['size_mm']:g}", c["size_mm"], ok)
        if st["deviation_mm"] is not None:
            row(f"{label}: çevre sapması (mm)", "S_SURF_DEVIATION", round(st["deviation_mm"], 3),
                f"≤ {c['deviation_mm']:g}", c["deviation_mm"], st["deviation_mm"] <= c["deviation_mm"])

    vol_rel = ours["volume_mm3"] / truth["volume_mm3"] - 1
    if c["volume_rel"] is not None:
        row("hacim (bağıl)", "S_VOLUME", f"{100 * vol_rel:+.3f} %", f"±{100 * c['volume_rel']:g} %", c["volume_rel"],
            abs(vol_rel) <= c["volume_rel"])
    else:
        row("hacim (bilgi)", "S_VOLUME", f"{ours['volume_mm3']:.1f} ({100 * vol_rel:+.3f} %)",
            f"{truth['volume_mm3']:.1f}", None, True, info=True)
    spans = [[round(b - a, 3) for a, b in zip(m["bbox"]["min"], m["bbox"]["max"])] for m in (ours, truth)]
    row("kutu boyları X, Y, Z (bilgi)", "S_BBOX", spans[0], spans[1], None, True, info=True)
    summary = dict(worst, volume_rel=vol_rel, shift_mm=[round(s, 4) for s in shift],
                   axial_shift_mm=round(axial_shift(ours, truth, align), 4))
    return {"ok": all(r["ok"] for r in rows), "rows": rows, "stations": stations, "summary": summary,
            "criteria": criteria, "align": align}
