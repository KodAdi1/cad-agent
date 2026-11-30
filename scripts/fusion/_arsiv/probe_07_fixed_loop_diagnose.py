"""Step 5.8 diagnosis — why is a sketch of fixed curves not fully constrained?
Draws ONE fixed loop of a spec with the builder's own code (fusion.sketcher.SketchBuilder.fixed_loop) on the
XZ plane of a TEMPORARY document (closed unsaved) and reports the state of every curve and sketch point.

args: spec = spec path relative to the project root, loop = name in fixed_geometry.loops (default Dis_Hat)
Run: .venv/Scripts/python.exe scripts/fusion_run.py probe_07_fixed_loop_diagnose --arg spec=<...> --arg loop=<...>
"""
import json
import math
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import frames
from fusion import sketcher
from fusion import units
from specs import loops as lp


def _mm(p):
    return [round(units.cm_to_mm(p.x), 5), round(units.cm_to_mm(p.y), 5)]


def _kind(entity):
    return entity.objectType.split("::")[-1]


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    root_dir = Path(ctx.project_root).resolve()
    path = (root_dir / ctx.args["spec"]).resolve()
    if root_dir not in path.parents:
        raise ValueError("spec proje içinde olmalı")
    spec = json.loads(path.read_text(encoding="utf-8"))
    name = ctx.args.get("loop", "Dis_Hat")
    loop = spec["fixed_geometry"]["loops"][name]
    edges = lp.edges(loop)

    ev["docs_before"] = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Hat_Teshis"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        pf = frames.resolve_plane(root, None, {"ref": "XZ"}, float, "Teshis_Duzlem")
        sk = frames.new_sketch(root, pf)
        sb = sketcher.SketchBuilder(root, sk, pf, float, spec["fixed_geometry"])
        points_before = sk.sketchPoints.count
        sb.fixed_loop({"type": "fixed_loop", "loop": name})

        curves = sk.sketchCurves
        rows = []
        for i in range(curves.count):
            c = curves.item(i)
            p0, p1, bulge = edges[i] if i < len(edges) else ((0, 0), (0, 0), 0)
            rows.append({"i": i, "kind": _kind(c), "fixed": c.isFixed, "full": c.isFullyConstrained,
                         "length_mm": round(units.cm_to_mm(c.length), 5),
                         "spec_chord_mm": round(math.dist(p0, p1), 5), "spec_bulge": round(bulge, 6),
                         "start": _mm(c.startSketchPoint.geometry), "end": _mm(c.endSketchPoint.geometry)})
        points = []
        for i in range(sk.sketchPoints.count):
            p = sk.sketchPoints.item(i)
            connected = p.connectedEntities
            points.append({"i": i, "at": _mm(p.geometry), "fixed": p.isFixed, "full": p.isFullyConstrained,
                           "connected": connected.count if connected else 0})
        ev["curves"] = rows
        ev["points"] = points
        ev["constraints"] = [_kind(sk.geometricConstraints.item(i)) for i in range(sk.geometricConstraints.count)]
        summary = {
            "loop": name, "spec_pieces": len(edges), "curves": curves.count,
            "lines": curves.sketchLines.count, "arcs": curves.sketchArcs.count,
            "points_before": points_before, "points": sk.sketchPoints.count,
            "profiles": sk.profiles.count, "sketch_fully_constrained": sk.isFullyConstrained,
            "curves_not_full": [r for r in rows if not r["full"]],
            "curves_not_fixed": [r["i"] for r in rows if not r["fixed"]],
            "points_not_full": [p for p in points if not p["full"]],
            "constraints": sorted(set(ev["constraints"])), "constraint_count": len(ev["constraints"]),
            "stats": sb.stats,
        }
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count
    return summary
