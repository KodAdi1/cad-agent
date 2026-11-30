"""Fusion job (Faz 10 B.3): what is inside someone else's f3d (a known answer)? Read only on the source file.
The f3d is imported into a NEW document created by the import (ours, measure_step.py rule) and closed unsaved.

Per component: features by kind (every `*Features` collection of comp.features with count > 0), sketch count,
bodies (solid / visible / volume / box / faces per surface type), mesh bodies. Occurrences: path, component,
translation. Design: type (parametric / direct), timeline length, user parameters. Whole-design views (shaded +
drawing style) into outputs/<out>/views<sfx>/. Nothing is written next to the source file.

args: f3d  path relative to the project root
      out  folder name under outputs/ (ASCII, e.g. kahve_kesif)
"""
import re
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import export
from fusion import measure
from fusion import units

SURFACE = {0: "plane", 1: "cylinder", 2: "cone", 3: "sphere", 4: "torus", 5: "elliptical_cylinder",
           6: "elliptical_cone", 7: "nurbs"}   # adsk.core.SurfaceTypes


def feature_counts(comp):
    out = {}
    feats = comp.features
    for name in dir(feats):
        if not name.endswith("Features") or name.startswith("_"):
            continue
        try:
            n = getattr(feats, name).count
        except Exception:  # some collections need a license / workspace; skip them
            continue
        if n:
            out[name[:-len("Features")]] = n
    return out


def body_entry(body):
    entry = {"name": body.name, "solid": body.isSolid, "visible": body.isVisible, "faces": body.faces.count}
    kinds = {}
    for i in range(body.faces.count):
        k = SURFACE.get(body.faces.item(i).geometry.surfaceType, "other")
        kinds[k] = kinds.get(k, 0) + 1
    entry["surface_types"] = dict(sorted(kinds.items(), key=lambda kv: -kv[1]))
    try:
        bb = measure.bbox_mm(body)
        entry["size_mm"] = [round(v, 3) for v in bb["span"]]
        entry["bbox"] = {"min": [round(v, 3) for v in bb["min"]], "max": [round(v, 3) for v in bb["max"]]}
        entry["volume_mm3"] = round(measure.volume_mm3(body), 3) if body.isSolid else None
        entry["area_mm2"] = round(units.cm2_to_mm2(body.area), 3)
    except Exception as e:  # one odd body must not hide the others
        entry["error"] = f"{type(e).__name__}: {e}"
    return entry


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    path = (root_dir / ctx.args["f3d"]).resolve()
    if root_dir not in path.parents or not path.is_file() or path.suffix.lower() != ".f3d":
        raise ValueError(f"proje içinde bir .f3d dosyası olmalı: {ctx.args['f3d']!r}")
    name = ctx.args["out"]
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9_]+", name):
        raise ValueError(f"out [a-z0-9_]+ olmalı: {name!r}")
    out = (root_dir / "outputs" / name).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sfx = export.next_free_suffix(lambda s: [out / f"views{s}"])
    views_dir = out / f"views{sfx}"
    views_dir.mkdir()
    docs_before = app.documents.count
    im = app.importManager
    doc = adsk.core.Document.cast(im.importToNewDocument(im.createFusionArchiveImportOptions(str(path))))
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        parametric = design.designType == adsk.fusion.DesignTypes.ParametricDesignType
        result = {"file": str(path.relative_to(root_dir)).replace("\\", "/"), "suffix": sfx,
                  "design_type": "parametric" if parametric else "direct",
                  "timeline": design.timeline.count if parametric else None,
                  "user_parameters": [{"name": p.name, "expression": p.expression, "comment": p.comment}
                                      for p in design.userParameters],
                  "components": [], "occurrences": []}
        for comp in design.allComponents:
            result["components"].append({
                "name": comp.name, "part_number": comp.partNumber, "features": feature_counts(comp),
                "sketches": comp.sketches.count, "mesh_bodies": comp.meshBodies.count,
                "bodies": [body_entry(comp.bRepBodies.item(i)) for i in range(comp.bRepBodies.count)]})
        occs = design.rootComponent.allOccurrences
        for i in range(occs.count):
            occ = occs.item(i)
            t = occ.transform2.translation
            result["occurrences"].append({"path": occ.fullPathName, "component": occ.component.name,
                                          "visible": occ.isVisible,
                                          "translation_mm": [round(units.cm_to_mm(v), 3) for v in (t.x, t.y, t.z)]})
        views = export.save_views(app, doc, views_dir)
        result["views"] = {k: v["path"] for k, v in views.items() if v["exists"]}
    finally:
        result_closed = doc.close(False)
    result["closed"] = result_closed
    result["docs_before_after"] = [docs_before, app.documents.count]
    return result
