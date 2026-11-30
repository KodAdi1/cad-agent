"""Step 7.1 — Face-by-face description of chosen bodies of someone else's design (read-only).
Imports the .f3d / .step into a new document (ours) and closes it unsaved (probe_08 / probe_11).

args: file = path relative to the project root; match = comma-separated substrings of component names
Per matching body: volume (very high accuracy), bbox, and per face: surface type, area (mm²),
plane normal and a point (planes), axis / origin / radius (cylinders), bbox of the face (mm).
"""
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import session
from fusion import units


def _mm(p):
    return [round(units.cm_to_mm(v), 3) for v in (p.x, p.y, p.z)]


def _face(face):
    g = face.geometry
    kind = session.enum_name(adsk.core.SurfaceTypes, g.surfaceType)
    bb = face.boundingBox
    out = {"type": kind.replace("SurfaceType", ""), "area_mm2": round(units.cm2_to_mm2(face.area), 3),
           "min": _mm(bb.minPoint), "max": _mm(bb.maxPoint)}
    if g.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType:
        pl = adsk.core.Plane.cast(g)
        out["normal"] = [round(v, 5) for v in (pl.normal.x, pl.normal.y, pl.normal.z)]
    elif g.surfaceType == adsk.core.SurfaceTypes.CylinderSurfaceType:
        cy = adsk.core.Cylinder.cast(g)
        out.update(axis=[round(v, 5) for v in (cy.axis.x, cy.axis.y, cy.axis.z)], origin=_mm(cy.origin),
                   diameter=round(units.cm_to_mm(2 * cy.radius), 4))
    return out


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    path = (root_dir / ctx.args["file"]).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir dosya olmalı: {ctx.args['file']!r}")
    keys = [k.strip().lower() for k in ctx.args.get("match", "").split(",") if k.strip()]
    im = app.importManager
    options = (im.createSTEPImportOptions(str(path)) if path.suffix.lower() in (".step", ".stp")
               else im.createFusionArchiveImportOptions(str(path)))
    docs_before = app.documents.count
    doc = adsk.core.Document.cast(im.importToNewDocument(options))
    found = []
    try:
        root = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType")).rootComponent
        occs = root.allOccurrences
        for i in range(occs.count):
            occ = occs.item(i)
            if keys and not any(k in occ.component.name.lower() for k in keys):
                continue
            for j in range(occ.bRepBodies.count):
                body = occ.bRepBodies.item(j)
                bb = measure.bbox_mm(body)
                found.append({"occurrence": occ.fullPathName, "component": occ.component.name, "body": body.name,
                              "visible": body.isVisible, "volume_mm3": round(measure.volume_mm3(body), 3),
                              "bbox_min": [round(v, 4) for v in bb["min"]], "bbox_max": [round(v, 4) for v in bb["max"]],
                              "faces": [_face(body.faces.item(k)) for k in range(min(body.faces.count, 80))],
                              "face_count": body.faces.count})
    finally:
        closed = doc.close(False)
    return {"file": str(path.relative_to(root_dir)).replace("\\", "/"), "bodies": found, "closed": closed,
            "docs_before_after": [docs_before, app.documents.count]}
