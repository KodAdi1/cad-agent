"""Step 7.1 — Inspect someone else's design (.f3z / .f3d / .step) read-only: what it is made of.
Runs inside Fusion via CadAgentBridge. The file is imported into a NEW document created by the import (ours)
and that document is closed unsaved (probe_08: no prompt, document count unchanged).

Reports:
  - user parameters (name, expression, comment)
  - timeline: feature types with counts, and the first items in order (name, type, health)
  - sketches: curve type counts (lines, arcs, circles, splines ...) per sketch, summed
  - bodies: component, name, visible, volume (low accuracy, enough to tell parts apart), bbox,
    face counts per surface type (plane, cylinder, cone, sphere, torus, NURBS ...)

args: file = path relative to the project root
"""
import time
from collections import Counter
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import session
from fusion import units


def _type(obj):
    return obj.objectType.split("::")[-1] if obj is not None else None


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    path = (root_dir / ctx.args["file"]).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir dosya olmalı: {ctx.args['file']!r}")
    im = app.importManager
    ext = path.suffix.lower()
    if ext in (".f3z", ".f3d"):
        options = im.createFusionArchiveImportOptions(str(path))
    elif ext in (".step", ".stp"):
        options = im.createSTEPImportOptions(str(path))
    else:
        raise ValueError(f"desteklenmeyen uzantı: {ext}")
    docs_before = app.documents.count
    t0 = time.perf_counter()
    doc = adsk.core.Document.cast(im.importToNewDocument(options))
    out = {"file": str(path.relative_to(root_dir)).replace("\\", "/"), "import_seconds": round(time.perf_counter() - t0, 2)}
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent
        out["design_type"] = session.enum_name(adsk.fusion.DesignTypes, design.designType)
        out["user_parameters"] = [{"name": p.name, "expression": p.expression, "comment": p.comment}
                                  for p in (design.userParameters.item(i) for i in range(design.userParameters.count))]

        tl = design.timeline
        kinds = Counter()
        items = []
        for i in range(tl.count):
            t = tl.item(i)
            kind = _type(t.entity) if t.entity else ("Group" if t.isGroup else None)
            kinds[kind] += 1
            if len(items) < 120:
                items.append({"i": i, "name": t.name, "type": kind,
                              "health": session.enum_name(adsk.fusion.FeatureHealthStates, t.healthState)})
        out["timeline_count"] = tl.count
        out["timeline_types"] = dict(kinds.most_common())
        out["timeline_first"] = items

        components = [root] + [root.allOccurrences.item(i).component for i in range(root.allOccurrences.count)]
        seen = set()
        curve_kinds = Counter()
        sketches = []
        for comp in components:
            if comp.entityToken in seen:
                continue
            seen.add(comp.entityToken)
            for j in range(comp.sketches.count):
                sk = comp.sketches.item(j)
                c = Counter(_type(sk.sketchCurves.item(k)) for k in range(sk.sketchCurves.count))
                curve_kinds.update(c)
                if len(sketches) < 60:
                    sketches.append({"component": comp.name, "name": sk.name, "curves": dict(c),
                                     "fully_constrained": sk.isFullyConstrained})
        out["sketch_count"] = sum(comp_sk["curves"] != {} for comp_sk in sketches)
        out["sketch_curve_types"] = dict(curve_kinds.most_common())
        out["sketches_first"] = sketches
        out["components"] = sorted({c.name for c in components})

        bodies = []

        def add(body, occ):
            faces = Counter(session.enum_name(adsk.core.SurfaceTypes, body.faces.item(k).geometry.surfaceType)
                            for k in range(body.faces.count))
            bb = measure.bbox_mm(body)
            bodies.append({"occurrence": occ.fullPathName if occ else None,
                           "component": occ.component.name if occ else root.name,
                           "body": body.name, "visible": body.isVisible, "solid": body.isSolid,
                           "volume_mm3_low": round(units.cm3_to_mm3(body.volume), 1),
                           "span_mm": [round(s, 2) for s in bb["span"]],
                           "min_mm": [round(v, 2) for v in bb["min"]], "faces": body.faces.count,
                           "face_types": dict(faces.most_common())})

        for j in range(root.bRepBodies.count):
            add(root.bRepBodies.item(j), None)
        occs = root.allOccurrences
        for i in range(occs.count):
            occ = occs.item(i)
            for j in range(occ.bRepBodies.count):
                add(occ.bRepBodies.item(j), occ)
        out["bodies"] = bodies
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
