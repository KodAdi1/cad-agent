"""Step 7.4 — Sections as exact scaled copies (the designer's method), kept parametric. TEMPORARY document.

probe_15/16: Fusion fits the spline anew at every size, so a section dimensioned with 'Chord * k' is not an
exact scaled copy (185 vs 322 chord: +0.233 % area). Here the spline is fitted once at a reference chord and
then scaled by a feature whose factor is an expression ("P_Kok / P_Ref"):
  1 reference-chord study: plain spline at Ref = 1, 10, 100, 322 mm, area scaled to 322 (answer: 6318.666)
  2 ScaleFeature on a SKETCH (factor expression, about the leading-edge point): allowed? profile area?
  3 patch surface from the reference profile + ScaleFeature on the surface body: area, parametric edit
  4 loft between two scaled sections (root, and tip on an offset plane with leading edge at P_Kayma):
    healthy? tip / root area ratio / (185 / 322)^2 (1 = exact copies), volume, edit P_Uc -> follows
args: spec (profile source), profile (default MH45), ref (reference chord in mm for 2-4, default 100)
"""
import json
import time
import traceback
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import units
from specs import airfoil as af

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create
VH = adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy
NEW_BODY = adsk.fusion.FeatureOperations.NewBodyFeatureOperation


def run_job(ctx):
    app = ctx.app
    root_dir = Path(ctx.project_root).resolve()
    spec = json.loads((root_dir / ctx.args["spec"]).read_text(encoding="utf-8"))
    pts = af.profile_points(spec["fixed_geometry"]["profiles"][ctx.args.get("profile", "MH45")])
    ref = float(ctx.args.get("ref", "100"))
    x = {}
    docs_before = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)

    def step(name, fn):
        t0 = time.perf_counter()
        try:
            x[name] = {"ok": True, "value": fn()}
        except Exception as e:
            x[name] = {"ok": False, "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-900:]}
        x[name]["seconds"] = round(time.perf_counter() - t0, 2)
        return x[name].get("value")

    try:
        doc.name = "Probe_Olcekli_Kesit"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        feats = root.features
        for k, v in (("P_Ref", ref), ("P_Kok", 322.0), ("P_Uc", 185.0), ("P_Aciklik", 762.0), ("P_Kayma", 38.0)):
            design.userParameters.add(k, VI.createByString(f"{v} mm"), "mm", "")

        def area_of(profile_or_face):
            if isinstance(profile_or_face, adsk.fusion.Profile):
                return units.cm2_to_mm2(profile_or_face.areaProperties(VH).area)
            return units.cm2_to_mm2(profile_or_face.area)

        def ref_sketch(plane, chord, dx=0.0, z=0.0, fix=True):
            sk = root.sketches.add(plane)
            coll = adsk.core.ObjectCollection.create()
            for px, py in pts:
                coll.add(sk.modelToSketchSpace(P3(units.mm_to_cm(dx + chord * px), units.mm_to_cm(chord * py), units.mm_to_cm(z))))
            sp = sk.sketchCurves.sketchFittedSplines.add(coll)
            ln = sk.sketchCurves.sketchLines.addByTwoPoints(sp.startSketchPoint, sp.endSketchPoint)
            le = sk.sketchPoints.add(sk.modelToSketchSpace(P3(units.mm_to_cm(dx), 0, units.mm_to_cm(z))))
            if fix:
                sp.isFixed = True
                ln.isFixed = True
                le.isFixed = True
                for i in range(sp.fitPoints.count):
                    sp.fitPoints.item(i).isFixed = True
            return sk, le

        def study():
            out = {}
            for i, r in enumerate((1.0, 10.0, 100.0, 322.0)):
                sk, _ = ref_sketch(root.xYConstructionPlane, r, dx=1000.0 * (i + 1), fix=False)
                a = area_of(sk.profiles.item(0)) if sk.profiles.count else None
                out[f"ref_{r:g}mm"] = {"area_at_ref": a, "scaled_to_322": round(a * (322.0 / r) ** 2, 4) if a else None,
                                       "profiles": sk.profiles.count}
            out["answer_322"] = 6318.666
            return out
        step("1_reference_chord_study", study)

        def scale_sketch():
            sk, le = ref_sketch(root.xYConstructionPlane, ref, dx=-1000.0)
            coll = adsk.core.ObjectCollection.create()
            coll.add(sk)
            si = feats.scaleFeatures.createInput(coll, le, VI.createByString("P_Kok / P_Ref"))
            sc = feats.scaleFeatures.add(si)
            return {"health": sc.healthState, "message": sc.errorOrWarningMessage, "profiles": sk.profiles.count,
                    "area": area_of(sk.profiles.item(0)) if sk.profiles.count else None,
                    "fully_constrained": sk.isFullyConstrained}
        step("2_scale_feature_on_sketch", scale_sketch)

        state = {}

        def scaled_surface(plane, scale_expr, dx, z, tag):
            sk, le = ref_sketch(plane, ref, dx=dx, z=z)
            pi = feats.patchFeatures.createInput(sk.profiles.item(0), NEW_BODY)
            patch = feats.patchFeatures.add(pi)
            body = patch.bodies.item(0)
            coll = adsk.core.ObjectCollection.create()
            coll.add(body)
            si = feats.scaleFeatures.createInput(coll, le, VI.createByString(scale_expr))
            sc = feats.scaleFeatures.add(si)
            face = sc.bodies.item(0).faces.item(0) if sc.bodies.count else body.faces.item(0)
            state[tag] = {"sketch": sk, "body": body, "scale": sc, "face_body": sc.bodies.item(0) if sc.bodies.count else body}
            return {"patch_health": patch.healthState, "scale_health": sc.healthState, "scale_message": sc.errorOrWarningMessage,
                    "area_ref": round(area_of(sk.profiles.item(0)), 6), "area_scaled": round(area_of(face), 6),
                    "fully_constrained_ref": sk.isFullyConstrained, "bodies_out": sc.bodies.count}

        step("3_root_patch_scaled", lambda: scaled_surface(root.xYConstructionPlane, "P_Kok / P_Ref", 0.0, 0.0, "root"))

        def tip_and_loft():
            pi = root.constructionPlanes.createInput()
            pi.setByOffset(root.xYConstructionPlane, VI.createByString("P_Aciklik"))
            tip_plane = root.constructionPlanes.add(pi)
            info = scaled_surface(tip_plane, "P_Uc / P_Ref", 38.0, 762.0, "tip")
            r_face = state["root"]["face_body"].faces.item(0)
            t_face = state["tip"]["face_body"].faces.item(0)
            ratio = area_of(t_face) / area_of(r_face) / (185.0 / 322.0) ** 2
            li = feats.loftFeatures.createInput(NEW_BODY)
            li.loftSections.add(r_face)
            li.loftSections.add(t_face)
            li.isSolid = True
            loft = feats.loftFeatures.add(li)
            body = loft.bodies.item(0)
            vol = units.cm3_to_mm3(body.getPhysicalProperties(VH).volume)
            # parametric: change the tip chord and the root chord
            p = design.userParameters.itemByName("P_Uc")
            p.expression = "200 mm"
            design.computeAll()
            t_face2 = state["tip"]["face_body"].faces.item(0)
            tip_200 = area_of(t_face2)
            vol_200 = units.cm3_to_mm3(body.getPhysicalProperties(VH).volume) if body.isValid else None
            p.expression = "185 mm"
            design.computeAll()
            info.update(tip_root_ratio_over_similar=round(ratio, 8), loft_health=loft.healthState,
                        loft_message=loft.errorOrWarningMessage, loft_volume=round(vol, 3), loft_solid=body.isSolid,
                        tip_area_at_200=round(tip_200, 6), tip_200_over_185_squared=round(tip_200 / area_of(t_face) / (200 / 185) ** 2, 8)
                        if area_of(t_face) else None, loft_volume_tip_200=round(vol_200, 3) if vol_200 else None,
                        timeline=[design.timeline.item(i).name for i in range(design.timeline.count)][-8:])
            return info
        step("4_tip_and_loft", tip_and_loft)
    finally:
        closed = doc.close(False)
    return {"exp": x, "closed": closed, "docs_before_after": [docs_before, app.documents.count]}
