"""Fusion job: raw measurements of every body in a STEP or Fusion (.f3d) file (someone else's model, used as a
known answer). Hidden bodies are measured too (probe_13: a design keeps its section surfaces hidden).
Started by scripts/compare_to_step.py; judging is done in the venv (verify/step_compare.py).

The STEP is imported into a NEW document created by the import (ours) and that document is closed unsaved
(probe_08: no prompt, document count before = after, the user's active document stays active).

args: step = path relative to the project root
"""
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import units


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    path = (root_dir / ctx.args["step"]).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir STEP dosyası olmalı: {ctx.args['step']!r}")
    docs_before = app.documents.count
    im = app.importManager
    options = (im.createFusionArchiveImportOptions(str(path)) if path.suffix.lower() == ".f3d"   # .f3z: not supported
               else im.createSTEPImportOptions(str(path)))
    doc = adsk.core.Document.cast(im.importToNewDocument(options))
    bodies = []
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent

        def add(body, occurrence):
            entry = {"occurrence": occurrence.name if occurrence else None,
                     "component": occurrence.component.name if occurrence else root.name,
                     "body": body.name, "faces": body.faces.count, "visible": body.isVisible, "solid": body.isSolid,
                     "area_mm2": round(units.cm2_to_mm2(body.area), 6)}   # one-face surface body: a section
            if occurrence:
                t = occurrence.transform2.translation
                entry["translation_mm"] = [round(units.cm_to_mm(v), 6) for v in (t.x, t.y, t.z)]
            try:
                entry["measured"] = measure.body_measurements(body)
            except Exception as e:  # report and go on: one odd body must not hide the others
                entry["error"] = f"{type(e).__name__}: {e}"
            bodies.append(entry)

        occs = root.allOccurrences
        for i in range(occs.count):
            occ = occs.item(i)
            for j in range(occ.bRepBodies.count):
                add(occ.bRepBodies.item(j), occ)   # proxy body: geometry in assembly coordinates
        for j in range(root.bRepBodies.count):
            add(root.bRepBodies.item(j), None)
    finally:
        closed = doc.close(False)
    return {"file": str(path.relative_to(root_dir)).replace("\\", "/"), "bodies": bodies, "closed": closed,
            "docs_before_after": [docs_before, app.documents.count]}
