"""Step 5B.1a — Importing a STEP file for comparison. Runs inside Fusion via CadAgentBridge.
The STEP is imported into a NEW document created by the import itself (ours), which is closed unsaved.

Answers:
  1 which import calls exist (importManager members); does importToNewDocument return the document?
  2 does the import or the close open a modal prompt? (if it does, this job hangs until the timeout)
  3 design type of the imported document; occurrences (name, component, bodies, position)
  4 can fusion.measure.body_measurements measure bodies of occurrences in assembly (world) coordinates?
  5 time needed

args: step = path relative to the project root (default: the PodRacer assembly)
"""
import time
from collections import Counter
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import session
from fusion import units

DEFAULT = "inputs/source_podracer/cevap/Source_PodRacer_v1.0_assembled.step"


def _summary(m):
    holes = Counter(c["diameter"] for c in m["cylinders"] if c["concave"] is True and (c["coverage"] or 0) >= 0.75)
    span = [round(b - a, 4) for a, b in zip(m["bbox"]["min"], m["bbox"]["max"])]
    return {"volume_mm3": m["volume_mm3"], "bbox_min": m["bbox"]["min"], "bbox_max": m["bbox"]["max"], "span": span,
            "full_concave_cylinders_by_diameter": {str(k): v for k, v in sorted(holes.items())},
            "cylinder_groups": len(m["cylinders"]),
            "cones": [{k: c[k] for k in ("axis", "at", "angle_deg", "max_diameter", "min_diameter", "length_mm", "concave")}
                      for c in m["cones"]]}


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    root_dir = Path(ctx.project_root).resolve()
    path = (root_dir / ctx.args.get("step", DEFAULT)).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir STEP dosyası olmalı: {path}")
    im = app.importManager
    ev["import_manager_members"] = sorted(k for k in dir(im) if k.startswith(("import", "createSTEP", "createFusion")))
    ev["docs_before"] = app.documents.count
    ev["active_before"] = app.activeDocument.name if app.activeDocument else None

    t0 = time.perf_counter()
    doc = im.importToNewDocument(im.createSTEPImportOptions(str(path)))
    ev["import_seconds"] = round(time.perf_counter() - t0, 2)
    ev["returned"] = type(doc).__name__
    out = {"file": str(path.relative_to(root_dir)).replace("\\", "/"), "size_bytes": path.stat().st_size}
    try:
        doc = adsk.core.Document.cast(doc)
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent
        out.update({"doc_name": doc.name, "is_saved": doc.isSaved, "is_modified": doc.isModified,
                    "design_type": session.enum_name(adsk.fusion.DesignTypes, design.designType),
                    "docs_during": app.documents.count, "root_bodies": root.bRepBodies.count,
                    "occurrences": root.occurrences.count, "all_occurrences": root.allOccurrences.count})
        t1 = time.perf_counter()
        bodies = []
        occs = root.allOccurrences
        for i in range(occs.count):
            occ = occs.item(i)
            tr = occ.transform2.translation
            for j in range(occ.bRepBodies.count):
                body = occ.bRepBodies.item(j)   # proxy: geometry in assembly (world) coordinates
                entry = {"occurrence": occ.name, "full_path": occ.fullPathName, "component": occ.component.name,
                         "body": body.name, "faces": body.faces.count,
                         "occurrence_translation_mm": [round(units.cm_to_mm(v), 4) for v in (tr.x, tr.y, tr.z)]}
                tb = time.perf_counter()
                try:
                    entry.update(_summary(measure.body_measurements(body)))
                except Exception as e:  # a freeform body may fail or be slow; report, do not stop
                    entry["error"] = f"{type(e).__name__}: {e}"
                entry["seconds"] = round(time.perf_counter() - tb, 2)
                bodies.append(entry)
        for j in range(root.bRepBodies.count):
            body = root.bRepBodies.item(j)
            entry = {"occurrence": None, "component": root.name, "body": body.name, "faces": body.faces.count}
            entry.update(_summary(measure.body_measurements(body)))
            bodies.append(entry)
        out["measure_seconds"] = round(time.perf_counter() - t1, 2)
        out["bodies"] = bodies
    finally:
        t2 = time.perf_counter()
        ev["close_result"] = doc.close(False)
        ev["close_seconds"] = round(time.perf_counter() - t2, 2)
        ev["docs_after"] = app.documents.count
        ev["active_after"] = app.activeDocument.name if app.activeDocument else None
    out["docs_before_after"] = [ev["docs_before"], ev["docs_after"]]
    out["import_seconds"] = ev["import_seconds"]
    return out
