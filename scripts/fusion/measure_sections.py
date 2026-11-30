"""Fusion job: sections of a design's main solid body along its longest axis (Faz 8, surface comparison).
The design file (.f3d) is imported into a NEW document created by the import (ours) and closed unsaved
(probe_08/11/20). Optionally the timeline is rolled back to just before a named feature (e.g. the truth's
"Shell2" or our "Kabuk") so the outer surface is measured as a solid.

args (paths relative to the project root):
  file      .f3d (ours from build_part --export, or a truth design)
  before    optional timeline item name; the marker is put right before it
  stations  number of stations (default 30), at fractions (s + 0.5) / N of the body's own length
  positions optional list of positions (mm along the longest axis) instead of stations
  points    outline points per section (default 240)
Result: volume (VeryHigh), bbox, axis, length range, rows from fusion.measure.plane_sections.
"""
import time
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    rel = ctx.args["file"]
    path = (root_dir / rel).resolve()
    if root_dir not in path.parents or not path.is_file() or path.suffix.lower() != ".f3d":
        raise ValueError(f"proje içinde bir .f3d olmalı: {rel!r}")
    n = int(ctx.args.get("stations", 30))
    points = int(ctx.args.get("points", 240))
    im = app.importManager
    docs_before = app.documents.count
    t0 = time.perf_counter()
    doc = adsk.core.Document.cast(im.importToNewDocument(im.createFusionArchiveImportOptions(str(path))))
    out = {"file": rel, "before": ctx.args.get("before"), "import_seconds": round(time.perf_counter() - t0, 2)}
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent
        tl = design.timeline
        if ctx.args.get("before"):
            idx = next((i for i in range(tl.count) if tl.item(i).name == ctx.args["before"]), None)
            if idx is None:
                raise ValueError(f"timeline'da {ctx.args['before']!r} yok")
            tl.markerPosition = idx
            design.computeAll()
            out["marker"] = idx
        solids = [root.bRepBodies.item(i) for i in range(root.bRepBodies.count) if root.bRepBodies.item(i).isSolid]
        if not solids:
            raise ValueError("katı gövde yok")
        body = max(solids, key=lambda b: b.volume)
        bb = measure.bbox_mm(body)
        k = max(range(3), key=lambda q: bb["span"][q])
        lo, hi = bb["min"][k], bb["max"][k]
        if ctx.args.get("positions"):
            positions = [float(v) for v in ctx.args["positions"]]
            n = len(positions)
        else:
            positions = [lo + (hi - lo) * (s + 0.5) / n for s in range(n)]
        t1 = time.perf_counter()
        out.update({"body": body.name, "bodies": root.bRepBodies.count, "volume_mm3": round(measure.volume_mm3(body), 4),
                    "bbox": {"min": [round(v, 4) for v in bb["min"]], "max": [round(v, 4) for v in bb["max"]]},
                    "axis": "XYZ"[k], "range_mm": [round(lo, 4), round(hi, 4)], "stations": n,
                    "sections": measure.plane_sections(body, k, positions, points)})
        out["sections_seconds"] = round(time.perf_counter() - t1, 2)
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
