"""Step 8.5b — Why does a 0.5 mm shell fail on the full golden fuselage loft (ASM_LOP_TWK_NO_LOOP) while every
piece of it (K01-K05, K05-K14, K13-K22, K22-K27 + nose) shells fine? Measure the curvature of the loft faces:
an inward offset by t collapses where the surface curves with a radius below t.

Runs inside Fusion via CadAgentBridge, read-only: the .f3d is imported into a NEW document (ours), closed unsaved.
args: file (default the golden v3 fuselage), nu, nv (sample grid, default 240 x 72), worst (default 15)
Reports per non-planar face: parameter range, sampled points, the smallest radii of curvature (1 / |k| of both
principal curvatures) with their model position, and a histogram of radii below 2 mm.
"""
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import session
from fusion import units

DEFAULT = "outputs/tomstanton_govde/tomstanton_govde_v3.f3d"


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    rel = ctx.args.get("file", DEFAULT)
    path = (root_dir / rel).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir dosya olmalı: {rel!r}")
    nu, nv = int(ctx.args.get("nu", 240)), int(ctx.args.get("nv", 72))
    n_worst = int(ctx.args.get("worst", 15))
    im = app.importManager
    docs_before = app.documents.count
    doc = adsk.core.Document.cast(im.importToNewDocument(im.createFusionArchiveImportOptions(str(path))))
    out = {"file": rel, "grid": [nu, nv]}
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent
        body = max((root.bRepBodies.item(i) for i in range(root.bRepBodies.count)), key=lambda b: b.volume)
        out["body"] = {"faces": body.faces.count, "volume_mm3": round(measure.volume_mm3(body), 3)}
        faces = []
        for fi in range(body.faces.count):
            face = body.faces.item(fi)
            kind = session.enum_name(adsk.core.SurfaceTypes, face.geometry.surfaceType)
            info = {"face": fi, "type": kind, "area_mm2": round(units.cm2_to_mm2(face.area), 3)}
            if kind == "PlaneSurfaceType":
                faces.append(info)
                continue
            ev = face.evaluator
            rng = ev.parametricRange()   # BoundingBox2D (not an (ok, value) pair)
            u0, u1, v0, v1 = rng.minPoint.x, rng.maxPoint.x, rng.minPoint.y, rng.maxPoint.y
            samples, hist = [], {"<0.25": 0, "<0.5": 0, "<1": 0, "<2": 0}
            n_ok, n_fail, fails = 0, 0, []
            for i in range(nu + 1):
                for j in range(nv + 1):
                    p2 = adsk.core.Point2D.create(u0 + (u1 - u0) * i / nu, v0 + (v1 - v0) * j / nv)
                    try:   # raises at some points (degenerate nose point, face boundary)
                        ok, tangent, kmax, kmin = ev.getCurvature(p2)
                    except Exception:
                        n_fail += 1
                        if len(fails) < 5:
                            fails.append([round(p2.x, 5), round(p2.y, 5)])
                        continue
                    if not ok:
                        continue
                    n_ok += 1
                    k = max(abs(kmax), abs(kmin))     # 1/cm
                    if k <= 1e-12:
                        continue
                    r_mm = units.cm_to_mm(1.0 / k)
                    for key, lim in (("<0.25", 0.25), ("<0.5", 0.5), ("<1", 1.0), ("<2", 2.0)):
                        if r_mm < lim:
                            hist[key] += 1
                    if r_mm < 2.0:
                        ok, pt = ev.getPointAtParameter(p2)
                        samples.append({"r_mm": round(r_mm, 4), "kmax": round(kmax, 4), "kmin": round(kmin, 4),
                                        "uv": [round(p2.x, 5), round(p2.y, 5)],
                                        "xyz_mm": [round(units.cm_to_mm(c), 3) for c in (pt.x, pt.y, pt.z)]})
            samples.sort(key=lambda s: s["r_mm"])
            info.update({"u": [round(u0, 5), round(u1, 5)], "v": [round(v0, 5), round(v1, 5)], "evaluated": n_ok,
                         "failed": n_fail, "failed_uv": fails,
                         "radius_histogram": hist, "smallest": samples[:n_worst]})
            faces.append(info)
        out["faces"] = faces
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
