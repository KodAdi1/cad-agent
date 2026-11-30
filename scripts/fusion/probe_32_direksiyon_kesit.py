"""Fusion probe 32 (11-28): what the tractor steering wheel's spokes are (truth: CATIA part22, exported STEP
outputs/traktor_kesif/part22_direksiyon.step; one body, 693076 mm³, faces: 6 B-spline, 4 torus, 2 plane,
2 cylinder). The drawing says "Ø35" (top view, on a spoke) and "Ø12" (section A-A, on a spoke).
Horizontal sections (the STEP is Z up) at several heights: every outline loop -> area (shoelace), centroid, size
along its own principal axes. The spoke loops' centroids give the spoke axis and angle; the loop sizes say whether
the spoke is round (Ø12), flat (35 x 12) or tapering. Vertical sections along X show the hub and the rim tube.
The STEP is imported into a NEW document (ours) and closed unsaved (as measure_step).
args: step (default the path above), z (list mm), x (list mm)
"""
import json
import math
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure

STEP = "outputs/traktor_kesif/part22_direksiyon.step"


def _loop_stats(loop):
    """area (shoelace), centroid, principal sizes (2·sqrt of second moments ×2 for an ellipse: full axes)."""
    n = len(loop)
    a = cx = cy = 0.0
    for i in range(n):
        x0, y0 = loop[i]
        x1, y1 = loop[(i + 1) % n]
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    a /= 2.0
    if abs(a) < 1e-9:
        return None
    cx /= 6.0 * a
    cy /= 6.0 * a
    # principal directions from the point cloud (approximate; enough to tell 35 x 12 from 12 x 12)
    sxx = sum((x - cx) ** 2 for x, _ in loop) / n
    syy = sum((y - cy) ** 2 for _, y in loop) / n
    sxy = sum((x - cx) * (y - cy) for x, y in loop) / n
    ang = 0.5 * math.atan2(2 * sxy, sxx - syy)
    u = (math.cos(ang), math.sin(ang))
    v = (-u[1], u[0])
    pu = [(x - cx) * u[0] + (y - cy) * u[1] for x, y in loop]
    pv = [(x - cx) * v[0] + (y - cy) * v[1] for x, y in loop]
    return {"area_mm2": round(abs(a), 3), "centroid": [round(cx, 3), round(cy, 3)],
            "major_dir_deg": round(math.degrees(ang), 2), "size_major": round(max(pu) - min(pu), 3),
            "size_minor": round(max(pv) - min(pv), 3), "points": n}


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    path = (root_dir / ctx.args.get("step", STEP)).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir STEP olmalı: {path}")
    docs_before = app.documents.count
    im = app.importManager
    doc = adsk.core.Document.cast(im.importToNewDocument(im.createSTEPImportOptions(str(path))))
    out = {}
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent
        bodies = [root.bRepBodies.item(j) for j in range(root.bRepBodies.count)]
        for i in range(root.allOccurrences.count):
            occ = root.allOccurrences.item(i)
            bodies += [occ.bRepBodies.item(j) for j in range(occ.bRepBodies.count)]
        body = max((b for b in bodies if b.isSolid), key=lambda b: b.volume)
        out["body"] = measure.body_measurements(body)
        out["faces"] = [{"type": f.geometry.objectType.split("::")[-1], "area_mm2": round(f.area * 100, 3)}
                        for f in body.faces]
        for axis, key in ((2, "z"), (0, "x")):
            vals = ctx.args.get(key, [])
            vals = json.loads(vals) if isinstance(vals, str) else vals   # --arg passes text
            rows = measure.plane_sections(body, axis, [float(v) for v in vals], points=360)
            for row in rows:
                row["loops"] = [s for s in (_loop_stats(lp) for lp in row.pop("outline", [])) if s]
            out[f"sections_{key}"] = rows
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
