"""Step 8.1 — The truth fuselage's outer surface (OML). Runs inside Fusion via CadAgentBridge, read-only: the f3d is
imported into a NEW document created by the import (ours), which is closed unsaved (probe_08/11: no prompt).

probe_11 showed the design: Base Feature1 -> Form2 (T-spline sculpt) -> Shell2 -> 28 sketch/extrude, delete face,
mirror, fillet, chamfer. Rolling the timeline marker back to just after the Form gives the bare outer body.

Reports:
  1 bodies after each of the first timeline items and at the end: solid?, volume (VeryHigh), bbox, face types
  2 the Form feature: T-spline bodies, TSM description size (saved to outputs/<out>/ as a new file)
  3 the OML (marker after the Form): sections perpendicular to the longest axis at N stations — area, width,
    height and their centre. Run 1: planeIntersection of a solid returned a WIRE body (no faces, area 0); the
    area comes from createFaceFromPlanarWires, and points are sampled along the wire (saved as a new file).
args: file (default the Tom Stanton fuselage), stations (default 15), out (default outputs/tomstanton_kesif),
      stages (default 1; 0 skips step 1, which recomputes the 92-item timeline several times: ~3 min),
      points (default 72, points sampled per section outline)
"""
import json
import math
import time
from collections import Counter
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import session
from fusion import units

DEFAULT = "inputs/tomstanton_govde/cevap/3D_Printed_Fuselage.f3d"


def _type(obj):
    return obj.objectType.split("::")[-1] if obj is not None else None


def _body_info(body):
    faces = Counter(session.enum_name(adsk.core.SurfaceTypes, body.faces.item(k).geometry.surfaceType)
                    for k in range(body.faces.count))
    bb = measure.bbox_mm(body)
    out = {"name": body.name, "solid": body.isSolid, "faces": body.faces.count, "face_types": dict(faces),
           "bbox_min": [round(v, 4) for v in bb["min"]], "bbox_max": [round(v, 4) for v in bb["max"]],
           "span": [round(v, 4) for v in bb["span"]]}
    try:
        out["volume_mm3"] = round(measure.volume_mm3(body), 3) if body.isSolid else None
    except Exception as e:
        out["volume_mm3"] = f"{type(e).__name__}: {e}"
    return out


def _bodies(root):
    return [root.bRepBodies.item(i) for i in range(root.bRepBodies.count)]


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    root_dir = Path(ctx.project_root).resolve()
    rel = ctx.args.get("file", DEFAULT)
    path = (root_dir / rel).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir dosya olmalı: {rel!r}")
    n_st = int(ctx.args.get("stations", 15))
    out_dir = (root_dir / ctx.args.get("out", "outputs/tomstanton_kesif")).resolve()
    if root_dir not in out_dir.parents:
        raise ValueError("çıktı klasörü proje içinde olmalı")
    im = app.importManager
    ev["docs_before"] = app.documents.count
    doc = adsk.core.Document.cast(im.importToNewDocument(im.createFusionArchiveImportOptions(str(path))))
    out = {"file": rel}
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent
        tl = design.timeline
        out["timeline_count"] = tl.count

        # 1 -- bodies at the first marker positions and at the end
        stages = {}
        for pos in ((1, 2, 3, tl.count) if int(ctx.args.get("stages", 1)) else ()):
            tl.markerPosition = pos
            design.computeAll()
            stages[f"after_{pos}" if pos < tl.count else "end"] = {
                "last_item": tl.item(pos - 1).name, "bodies": [_body_info(b) for b in _bodies(root)]}
        out["stages"] = stages

        # 2 -- the Form feature
        tl.markerPosition = 2
        design.computeAll()
        form = adsk.fusion.FormFeature.cast(tl.item(1).entity)
        info = {"type": _type(tl.item(1).entity)}
        if form:
            tsbs = form.tSplineBodies
            info["tspline_bodies"] = tsbs.count
            descs = []
            out_dir.mkdir(parents=True, exist_ok=True)
            for i in range(tsbs.count):
                tsm = tsbs.item(i).getTSMDescription()
                target = out_dir / f"truth_form_{i}.tsm"
                if not target.exists():
                    target.write_text(tsm, encoding="utf-8")
                descs.append({"name": tsbs.item(i).name, "chars": len(tsm), "lines": tsm.count("\n"),
                              "saved": str(target.relative_to(root_dir)).replace("\\", "/")})
            info["tsm"] = descs
        base = adsk.fusion.BaseFeature.cast(tl.item(0).entity)
        if base:
            info["base_feature_bodies"] = base.bodies.count
        out["form"] = info
        # the shell after the Form (8.5b): thickness and direction
        shell = next((adsk.fusion.ShellFeature.cast(tl.item(i).entity) for i in range(tl.count)
                      if tl.item(i).entity and _type(tl.item(i).entity) == "ShellFeature"), None)
        if shell:
            def thick(v):
                return None if v is None else {"expression": v.expression, "mm": round(units.cm_to_mm(v.value), 6)}
            try:
                out["shell"] = {"name": shell.name, "inside": thick(shell.insideThickness),
                                "outside": thick(shell.outsideThickness)}
            except Exception as e:   # the marker is rolled back before the shell; report, do not stop
                out["shell"] = {"name": shell.name, "error": f"{type(e).__name__}: {e}"}

        # 3 -- OML sections (marker right after the Form)
        oml = [b for b in _bodies(root) if b.isSolid]
        out["oml_bodies"] = len(oml)
        if oml:
            body = max(oml, key=lambda b: b.volume)
            bb = measure.bbox_mm(body)
            k = max(range(3), key=lambda q: bb["span"][q])          # longest axis = fuselage axis
            axis = adsk.core.Vector3D.create(*(1.0 if q == k else 0.0 for q in range(3)))
            lo, hi = bb["min"][k], bb["max"][k]
            tbm = adsk.fusion.TemporaryBRepManager.get()
            n_pts = int(ctx.args.get("points", 72))
            rows, outlines = [], []
            t0 = time.perf_counter()
            for s in range(n_st):
                at = lo + (hi - lo) * (s + 0.5) / n_st
                origin = adsk.core.Point3D.create(*(units.mm_to_cm(at) if q == k else 0.0 for q in range(3)))
                row = {"station": s, "at_mm": round(at, 3)}
                try:
                    wire = tbm.planeIntersection(body, adsk.core.Plane.create(origin, axis))
                    row["wire_edges"] = wire.edges.count
                    sb = measure.bbox_mm(wire)
                    row["min"] = [round(v, 3) for v in sb["min"]]
                    row["max"] = [round(v, 3) for v in sb["max"]]
                    face_body = tbm.createFaceFromPlanarWires([wire])
                    row["area_mm2"] = round(units.cm2_to_mm2(sum(face_body.faces.item(f).area
                                                                 for f in range(face_body.faces.count))), 3)
                    w, h = [sb["span"][q] for q in range(3) if q != k]
                    row["width_mm"], row["height_mm"] = round(w, 3), round(h, 3)
                    row["area_over_ellipse"] = round(row["area_mm2"] / (math.pi * w * h / 4.0), 5)
                    # outline: points evenly spaced in parameter along every edge of the wire
                    pts = []
                    per_edge = max(4, n_pts // max(1, wire.edges.count))
                    for e in range(wire.edges.count):
                        ev_ = wire.edges.item(e).evaluator
                        ok, p0, p1 = ev_.getParameterExtents()
                        for j in range(per_edge):
                            ok, p = ev_.getPointAtParameter(p0 + (p1 - p0) * j / per_edge)
                            pts.append([round(units.cm_to_mm(c), 4) for c in (p.x, p.y, p.z)])
                    outlines.append({"station": s, "at_mm": row["at_mm"], "points": pts})
                except Exception as e:
                    row["error"] = f"{type(e).__name__}: {e}"
                rows.append(row)
            out["oml_axis"] = "XYZ"[k]
            out["oml_volume_mm3"] = round(measure.volume_mm3(body), 3)
            out["oml_bbox"] = {"min": [round(v, 4) for v in bb["min"]], "max": [round(v, 4) for v in bb["max"]]}
            out["oml_sections"] = rows
            out["sections_seconds"] = round(time.perf_counter() - t0, 2)
            out_dir.mkdir(parents=True, exist_ok=True)
            target = out_dir / f"truth_oml_sections_{n_st}.json"
            if not target.exists():
                target.write_text(json.dumps({"file": rel, "axis": out["oml_axis"], "volume_mm3": out["oml_volume_mm3"],
                                              "bbox": out["oml_bbox"], "sections": rows, "outlines": outlines},
                                             ensure_ascii=False, indent=1), encoding="utf-8")
                out["saved"] = str(target.relative_to(root_dir)).replace("\\", "/")
    finally:
        out["closed"] = doc.close(False)
        ev["docs_after"] = app.documents.count
    out["docs_before_after"] = [ev["docs_before"], ev["docs_after"]]
    return out
