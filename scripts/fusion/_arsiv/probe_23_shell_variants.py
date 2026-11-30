"""Step 8.5b — Characterise the shell failure on the full golden fuselage (ASM_LOP_TWK_NO_LOOP at 0.5 mm inside;
pieces shell fine; probe_22: no radius of curvature below 2 mm on the loft face). Read-only on an imported copy:
the built v3 .f3d (no shell) is imported into a NEW document (ours), shells are tried one at a time and each is
deleted again; the document is closed unsaved.

Variants: inside 0.3 / 0.5 / 0.8 / 1.2 mm; outside 0.5 mm; inside 0.5 with the tail cap face removed (open shell);
inside 0.5 after a computeAll (in case the failure is a stale-compute issue in the long build).
args: file (default golden v3)
"""
import time
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import measure
from fusion import session

DEFAULT = "outputs/tomstanton_govde/tomstanton_govde_v3.f3d"
VI = adsk.core.ValueInput


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    rel = ctx.args.get("file", DEFAULT)
    path = (root_dir / rel).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir dosya olmalı: {rel!r}")
    im = app.importManager
    docs_before = app.documents.count
    doc = adsk.core.Document.cast(im.importToNewDocument(im.createFusionArchiveImportOptions(str(path))))
    out = {"file": rel, "variants": []}
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent
        feats = root.features

        def body():
            return max((root.bRepBodies.item(i) for i in range(root.bRepBodies.count)), key=lambda b: b.volume)

        b0 = body()
        out["volume_before"] = round(measure.volume_mm3(b0), 3)
        cap = next((b0.faces.item(i) for i in range(b0.faces.count)
                    if session.enum_name(adsk.core.SurfaceTypes, b0.faces.item(i).geometry.surfaceType) == "PlaneSurfaceType"), None)

        def attempt(name, inside=None, outside=None, remove_cap=False, compute_first=False):
            t0 = time.perf_counter()
            row = {"variant": name}
            sh = None
            try:
                if compute_first:
                    design.computeAll()
                coll = adsk.core.ObjectCollection.create()
                coll.add(cap if remove_cap else body())
                si = feats.shellFeatures.createInput(coll, False)
                if inside is not None:
                    si.insideThickness = VI.createByString(f"{inside} mm")
                if outside is not None:
                    si.outsideThickness = VI.createByString(f"{outside} mm")
                sh = feats.shellFeatures.add(si)
                row.update({"health": session.enum_name(adsk.fusion.FeatureHealthStates, sh.healthState),
                            "message": sh.errorOrWarningMessage, "volume_mm3": round(measure.volume_mm3(body()), 3),
                            "faces": body().faces.count})
            except Exception as e:
                row["error"] = f"{type(e).__name__}: {str(e)[:200]}"
            finally:
                if sh is not None:
                    try:
                        sh.deleteMe()
                    except Exception as e:
                        row["delete_error"] = f"{type(e).__name__}: {e}"
                row["seconds"] = round(time.perf_counter() - t0, 2)
                out["variants"].append(row)

        attempt("inside_0.5", inside=0.5)
        attempt("inside_0.5_after_computeAll", inside=0.5, compute_first=True)
        attempt("inside_0.3", inside=0.3)
        attempt("inside_0.8", inside=0.8)
        attempt("inside_1.2", inside=1.2)
        attempt("outside_0.5", outside=0.5)
        if cap is not None:
            attempt("inside_0.5_open_tail", inside=0.5, remove_cap=True)
        out["volume_after"] = round(measure.volume_mm3(body()), 3)
    finally:
        out["closed"] = doc.close(False)
        out["docs_before_after"] = [docs_before, app.documents.count]
    return out
