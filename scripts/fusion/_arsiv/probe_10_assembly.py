"""Step 5B.3a — Assembly of exported parts. Runs inside Fusion via CadAgentBridge, in a TEMPORARY document that
is closed unsaved at the end. Exports go to outputs/_probe_assembly/ (new names only, never overwritten).

Answers:
  1 which import calls exist; does importing an exported part (.f3d) into OUR design make an occurrence, without
    a new document or a prompt? Is the component parametric (features, user parameters)?
  2 a second instance of the same component placed with a transform (occurrences.addExistingComponent)
  3 interference analysis: two copies 5 mm into each other (plate 10 mm thick -> overlap = V/2), touching
    (coincident faces only), apart; coincident faces included or not
  4 setting occurrence.transform2 afterwards: does the position survive computeAll; snapshots
  5 proxy bodies after a translation / a 90 deg rotation: bbox and hole positions in world coordinates
  6 two different parts with the same parameter name: what happens to the names; can a part parameter be edited
    from the assembly and does the occurrence follow
  7 export of the assembly (f3d + STEP) and reading the exports back (bodies, volumes, occurrences)
Each experiment uses its own occurrences (placed apart). Lengths in mm, converted with fusion.units.
"""
import math
import time
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import export
from fusion import measure
from fusion import session
from fusion import units

PLATE = "outputs/taban_plaka/taban_plaka_v2.f3d"            # 120 x 10 x 80, thickness along +Y, V 93240.708114
PLATE_VOLUME = 93240.708114
PLATE_T = 10.0
PODRACER = ["outputs/podracer_ust_plaka/podracer_ust_plaka.f3d", "outputs/podracer_alt_plaka/podracer_alt_plaka_v2.f3d"]
OUT_DIR = "outputs/_probe_assembly"


def _matrix(dx=0.0, dy=0.0, dz=0.0, rot_y_deg=0.0):
    m = adsk.core.Matrix3D.create()
    if rot_y_deg:
        m.setToRotation(math.radians(rot_y_deg), adsk.core.Vector3D.create(0, 1, 0), adsk.core.Point3D.create(0, 0, 0))
    m.translation = adsk.core.Vector3D.create(units.mm_to_cm(dx), units.mm_to_cm(dy), units.mm_to_cm(dz))
    return m


def _translation_mm(occ):
    t = occ.transform2.translation
    return [round(units.cm_to_mm(v), 6) for v in (t.x, t.y, t.z)]


def _bodies(occ):
    return [occ.bRepBodies.item(i) for i in range(occ.bRepBodies.count)]


def _bbox(occ):
    b = measure.bbox_mm(_bodies(occ)[0])
    return {"min": [round(v, 6) for v in b["min"]], "max": [round(v, 6) for v in b["max"]],
            "span": [round(v, 6) for v in b["span"]]}


def _holes(occ):
    return sorted(([c["axis"], c["diameter"], c["at"]] for c in measure.cylinder_groups(_bodies(occ)[0])
                   if c["concave"] is True), key=lambda h: (h[1], sorted((h[2] or {}).items())))


def _volume(body):
    try:
        return round(measure.volume_mm3(body), 6), "VeryHigh"
    except Exception as e:  # transient bodies may not support physical properties
        return round(units.cm3_to_mm3(body.volume), 6), f"body.volume ({type(e).__name__})"


def _transient_volume(body):
    """Run 1: getPhysicalProperties returned 0 for the interference body (a transient body). Report every way."""
    out = {}
    try:
        out["physical_veryhigh"] = round(measure.volume_mm3(body), 6)
    except Exception as e:
        out["physical_veryhigh"] = f"{type(e).__name__}: {e}"
    try:
        out["body_volume"] = round(units.cm3_to_mm3(body.volume), 6)
    except Exception as e:
        out["body_volume"] = f"{type(e).__name__}: {e}"
    try:
        out["bbox"] = {k: [round(v, 6) for v in measure.bbox_mm(body)[k]] for k in ("min", "max")}
    except Exception as e:
        out["bbox"] = f"{type(e).__name__}: {e}"
    out["is_transient"] = getattr(body, "isTransient", None)
    out["faces"] = body.faces.count
    return out


def _interference(design, occs, coincident):
    coll = adsk.core.ObjectCollection.create()
    for o in occs:
        coll.add(o)
    ii = design.createInterferenceInput(coll)
    ii.areCoincidentFacesIncluded = coincident
    res = design.analyzeInterference(ii)
    out = []
    for i in range(res.count):
        r = res.item(i)
        v = _transient_volume(r.interferenceBody)
        out.append({"one": r.entityOne.name if hasattr(r.entityOne, "name") else type(r.entityOne).__name__,
                    "two": r.entityTwo.name if hasattr(r.entityTwo, "name") else type(r.entityTwo).__name__,
                    "one_type": type(r.entityOne).__name__, "volume": v,
                    "volume_mm3": v["body_volume"] if isinstance(v["body_volume"], float) else 0.0})
    return out


def _params(design):
    ups = design.userParameters
    return [{"name": p.name, "expression": p.expression} for p in (ups.item(i) for i in range(ups.count))]


def row(name, measured, expected, tol):
    return {"quantity": name, "measured": measured, "expected": expected, "ok": abs(measured - expected) <= tol}


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    x = ev["exp"] = {}
    rows = ev["rows"] = []
    root_dir = Path(ctx.project_root).resolve()

    def project_file(rel):
        p = (root_dir / rel).resolve()
        if root_dir not in p.parents or not p.is_file():
            raise ValueError(f"proje içinde bir dosya olmalı: {rel}")
        return p

    def step(name, fn):
        t0 = time.perf_counter()
        try:
            x[name] = {"ok": True, "value": fn()}
        except Exception as e:
            x[name] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        x[name]["seconds"] = round(time.perf_counter() - t0, 3)
        return x[name].get("value")

    im = app.importManager
    ev["docs_before"] = app.documents.count
    ev["active_before"] = app.activeDocument.name if app.activeDocument else None
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    state = {}
    try:
        doc.name = "Probe_Montaj"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        design.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        root = design.rootComponent
        occs = root.occurrences

        step("0_members", lambda: {
            "import_manager": sorted(k for k in dir(im) if k.startswith(("import", "createFusion", "createSTEP"))),
            "occurrences": sorted(k for k in dir(occs) if k.startswith("add")),
            "design": sorted(k for k in dir(design) if "nterference" in k or k.startswith("snapshot"))})

        def import_part(rel):
            before = occs.count
            opts = im.createFusionArchiveImportOptions(str(project_file(rel)))
            if hasattr(im, "importToTarget2"):
                ret = im.importToTarget2(opts, root)
                how = f"importToTarget2 -> {type(ret).__name__} ({ret.count if hasattr(ret, 'count') else '?'})"
            else:
                ret = im.importToTarget(opts, root)
                how = f"importToTarget -> {ret}"
            new = [occs.item(i) for i in range(before, occs.count)]
            return new, how

        # 1 -- import an exported part into our design -------------------------------------------------
        def import_plate():
            t0 = time.perf_counter()
            new, how = import_part(PLATE)
            secs = round(time.perf_counter() - t0, 2)
            occ = new[0]
            state["plate"] = occ
            comp = occ.component
            vol, _ = _volume(_bodies(occ)[0])
            rows.append(row("1_imported_volume_mm3", vol, PLATE_VOLUME, measure.VOLUME_REL_TOL * PLATE_VOLUME))
            feats = comp.features
            return {"how": how, "seconds": secs, "new_occurrences": [o.name for o in new], "docs_during": app.documents.count,
                    "component": comp.name, "bodies": occ.bRepBodies.count, "translation_mm": _translation_mm(occ),
                    "bbox": _bbox(occ), "sketches": comp.sketches.count, "extrudes": feats.extrudeFeatures.count,
                    "holes": feats.holeFeatures.count, "patterns": feats.rectangularPatternFeatures.count,
                    "timeline": design.timeline.count, "user_parameters": _params(design),
                    "component_model_parameters": comp.modelParameters.count,
                    "is_referenced": occ.isReferencedComponent}
        step("1_import_f3d", import_plate)

        def instance(dx=0.0, dy=0.0, dz=0.0, rot=0.0):
            return occs.addExistingComponent(state["plate"].component, _matrix(dx, dy, dz, rot))

        # 2/3 -- second instance overlapping by half the thickness --------------------------------------
        def overlap():
            a = instance(dx=0.0, dz=1000.0)            # pair 1 far away from the original
            b = instance(dx=0.0, dy=PLATE_T / 2, dz=1000.0)
            out = {"a": a.name, "b": b.name, "same_component": a.component == b.component,
                   "b_translation_mm": _translation_mm(b), "b_bbox": _bbox(b)}
            out["excluded"] = _interference(design, [a, b], False)
            out["included"] = _interference(design, [a, b], True)
            if out["excluded"]:
                rows.append(row("3_overlap_volume_mm3", out["excluded"][0]["volume_mm3"], PLATE_VOLUME / 2,
                                measure.VOLUME_REL_TOL * PLATE_VOLUME))
            return out
        step("3_overlap_half_thickness", overlap)

        def touching():
            a = instance(dx=1000.0)
            c = instance(dx=1000.0, dy=PLATE_T)
            return {"excluded": _interference(design, [a, c], False), "included": _interference(design, [a, c], True)}
        step("3_touching", touching)

        def apart():
            a = instance(dx=2000.0)
            d = instance(dx=2000.0, dy=PLATE_T + 2.0)
            return {"excluded": _interference(design, [a, d], False), "included": _interference(design, [a, d], True)}
        step("3_apart", apart)

        # 4 -- transform set afterwards ------------------------------------------------------------------
        snaps = design.snapshots

        def tail(n=3):
            return [design.timeline.item(i).name for i in range(max(0, design.timeline.count - n), design.timeline.count)]

        def moved_no_snapshot():
            # run 1: set, computeAll -> back to the creation position (snapshot taken only after the compute)
            e = instance(dx=3000.0)
            out = {"created": _translation_mm(e)}
            e.transform2 = _matrix(dx=3300.0, dy=7.0)
            out["after_set"] = _translation_mm(e)
            out["pending_snapshot"] = snaps.hasPendingSnapshot
            design.computeAll()
            out["after_compute"] = _translation_mm(e)
            out["pending_after_compute"] = snaps.hasPendingSnapshot
            return out
        step("4a_transform_then_compute", moved_no_snapshot)

        def moved_with_snapshot():
            e = instance(dx=3500.0)
            out = {"created": _translation_mm(e)}
            e.transform2 = _matrix(dx=3800.0, dy=7.0)
            out["pending_snapshot"] = snaps.hasPendingSnapshot
            out["snapshot"] = type(snaps.add()).__name__ if snaps.hasPendingSnapshot else None
            out["pending_after_add"] = snaps.hasPendingSnapshot
            design.computeAll()
            out["after_compute"] = _translation_mm(e)
            out["bbox_min_after_compute"] = _bbox(e)["min"]
            out["timeline_tail"] = tail()
            return out
        step("4b_transform_snapshot_compute", moved_with_snapshot)

        def created_positions_hold():
            # instances placed by addExistingComponent(component, transform) earlier: still there after computes?
            design.computeAll()
            got = {}
            for i in range(occs.count):
                o = occs.item(i)
                if o.component == state["plate"].component:
                    got[o.name] = _translation_mm(o)
            return got
        step("4c_created_positions_after_compute", created_positions_hold)

        # 5 -- proxy geometry in world coordinates -------------------------------------------------------
        def world_geometry():
            base = _holes(state["plate"])
            g = instance(dx=200.0, dz=4000.0)
            shifted = _holes(g)
            expected = sorted(([a, d, {"x": round(at["x"] + 200.0, 6), "z": round(at["z"] + 4000.0, 6)}]
                               for a, d, at in base), key=lambda h: (h[1], sorted(h[2].items())))
            ok_t = len(shifted) == len(expected) and all(
                s[0] == e[0] and abs(s[1] - e[1]) < 1e-6 and all(abs(s[2][k] - e[2][k]) < 1e-4 for k in e[2])
                for s, e in zip(shifted, expected))
            f = instance(dx=5000.0, rot=90.0)
            rotated = _holes(f)
            # rotation about +Y by +90 deg: x' = z, z' = -x
            exp_r = sorted(([a, d, {"x": round(at["z"] + 5000.0, 6), "z": round(-at["x"], 6)}]
                            for a, d, at in base), key=lambda h: (h[1], sorted(h[2].items())))
            ok_r = len(rotated) == len(exp_r) and all(
                s[0] == e[0] and all(abs(s[2][k] - e[2][k]) < 1e-4 for k in e[2]) for s, e in zip(rotated, exp_r))
            return {"base_holes": base, "translated_ok": ok_t, "translated_holes": shifted,
                    "rotated_ok": ok_r, "rotated_holes": rotated, "rotated_bbox": _bbox(f),
                    "rotated_volume": _volume(_bodies(f)[0])[0]}
        step("5_world_geometry", world_geometry)

        # 6 -- two different parts, same parameter names ---------------------------------------------------
        def two_parts():
            before = {p["name"] for p in _params(design)}
            placed = []
            for k, rel in enumerate(PODRACER):
                new, how = import_part(rel)
                occ = new[0]
                occ.transform2 = _matrix(dx=6000.0 + 100.0 * k)
                if snaps.hasPendingSnapshot:
                    snaps.add()          # 4b: capture the position before anything recomputes
                placed.append({"file": rel, "occurrence": occ.name, "how": how, "volume": _volume(_bodies(occ)[0])[0],
                               "bbox": _bbox(occ)})
                state.setdefault("podracer", []).append(occ)
            design.computeAll()
            for p, occ in zip(placed, state["podracer"]):
                p["translation_after_compute"] = _translation_mm(occ)
            after = _params(design)
            new_names = [p for p in after if p["name"] not in before]
            out = {"placed": placed, "new_parameters": new_names}
            # edit a thickness-like parameter from the assembly and see which occurrences follow
            cand = [p["name"] for p in new_names if "Kalinlik" in p["name"]]
            if cand:
                p = design.userParameters.itemByName(cand[0])
                old = p.expression
                vols0 = [_volume(_bodies(o)[0])[0] for o in state["podracer"]]
                p.expression = "3 mm"
                design.computeAll()
                vols1 = [_volume(_bodies(o)[0])[0] for o in state["podracer"]]
                p.expression = old
                design.computeAll()
                vols2 = [_volume(_bodies(o)[0])[0] for o in state["podracer"]]
                out["edit"] = {"parameter": cand[0], "old": old, "volumes_before": vols0, "volumes_edited": vols1,
                               "volumes_restored": vols2}
            return out
        step("6_two_parts_parameters", two_parts)

        def health():
            tl = design.timeline
            items = []
            for i in range(tl.count):
                t = tl.item(i)
                items.append({"name": t.name, "is_group": t.isGroup,
                              "entity": type(t.entity).__name__ if t.entity else None,
                              "health": session.enum_name(adsk.fusion.FeatureHealthStates, t.healthState)})
            return {"count": tl.count,
                    "unhealthy_non_group": [t for t in items if not t["is_group"] and t["health"] != "HealthyFeatureHealthState"],
                    "groups": [t for t in items if t["is_group"]], "kinds": sorted({t["entity"] or "-" for t in items})}
        step("timeline_health", health)

        # 7 -- export and read back --------------------------------------------------------------------------
        def export_and_read():
            out_dir = root_dir / OUT_DIR
            out_dir.mkdir(parents=True, exist_ok=True)
            suffix = export.next_free_suffix(lambda s: [out_dir / f"probe_10{s}.f3d", out_dir / f"probe_10{s}.step"])
            f3d, stp = out_dir / f"probe_10{suffix}.f3d", out_dir / f"probe_10{suffix}.step"
            total = 0.0
            n_bodies = 0
            for i in range(root.allOccurrences.count):
                for b in _bodies(root.allOccurrences.item(i)):
                    total += _volume(b)[0]
                    n_bodies += 1
            out = {"occurrences": root.allOccurrences.count, "bodies": n_bodies, "total_volume_mm3": round(total, 6),
                   "f3d": export.export_f3d(design, f3d), "step": export.export_step(design, stp)}
            for kind, path, opts in (("step", stp, im.createSTEPImportOptions(str(stp))),
                                     ("f3d", f3d, im.createFusionArchiveImportOptions(str(f3d)))):
                t0 = time.perf_counter()
                d2 = adsk.core.Document.cast(im.importToNewDocument(opts))
                try:
                    des2 = adsk.fusion.Design.cast(d2.products.itemByProductType("DesignProductType"))
                    r2 = des2.rootComponent
                    vol2, nb2 = 0.0, 0
                    for i in range(r2.allOccurrences.count):
                        for b in _bodies(r2.allOccurrences.item(i)):
                            vol2 += _volume(b)[0]
                            nb2 += 1
                    for j in range(r2.bRepBodies.count):
                        vol2 += _volume(r2.bRepBodies.item(j))[0]
                        nb2 += 1
                    out[f"read_{kind}"] = {"occurrences": r2.allOccurrences.count, "bodies": nb2,
                                           "total_volume_mm3": round(vol2, 6),
                                           "user_parameters": des2.userParameters.count,
                                           "seconds": round(time.perf_counter() - t0, 2)}
                    rows.append(row(f"7_{kind}_total_volume_mm3", round(vol2, 6), round(total, 6),
                                    measure.VOLUME_REL_TOL * total))
                finally:
                    d2.close(False)
            return out
        step("7_export_read_back", export_and_read)
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count
        ev["active_after"] = app.activeDocument.name if app.activeDocument else None

    failed = sorted(k for k, v in x.items() if not v["ok"])
    return {"failed_experiments": failed, "rows_ok": all(r["ok"] for r in rows) and bool(rows), "rows": rows,
            "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
