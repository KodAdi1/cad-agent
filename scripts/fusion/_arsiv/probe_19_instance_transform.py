"""Step 5B.3b follow-up — where does addExistingComponent put a new instance after the first occurrence was moved
with transform2 + snapshot? Runs inside Fusion via CadAgentBridge, one TEMPORARY document per experiment (closed
unsaved), so the experiments do not share timelines.

Seen in build_assembly (iki_plaka_ic_ice): import -> transform2 (0, 1, 0) + Y 180 -> snapshots.add() ->
addExistingComponent(component, identity) -> after computeAll the instance is at (0, 1, 0), not at the origin.

Experiments (translation of each occurrence immediately and after computeAll; the instance's full matrix):
  A moved first (translate + rotate) + snapshot, then instance at identity
  B moved first (translate only) + snapshot, then instance at (5, 0, 0)
  C first not moved, instance at identity
  D moved first + snapshot, instance at identity, then the instance's transform2 set again + snapshot
  E instance created BEFORE the first is moved (first moved afterwards + snapshot)
  F import twice (two separate imports of the same f3d), second moved + snapshot
Also: interference entities — type, assemblyContext, nativeObject — to map a result back to its occurrence.
"""
import math
import time
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import units

PLATE = "outputs/sabit_plaka/sabit_plaka.f3d"   # 60 x 2 x 40, thickness along +Y


def _matrix(dx=0.0, dy=0.0, dz=0.0, rot_y_deg=0.0):
    m = adsk.core.Matrix3D.create()
    if rot_y_deg:
        m.setToRotation(math.radians(rot_y_deg), adsk.core.Vector3D.create(0, 1, 0), adsk.core.Point3D.create(0, 0, 0))
    m.translation = adsk.core.Vector3D.create(units.mm_to_cm(dx), units.mm_to_cm(dy), units.mm_to_cm(dz))
    return m


def _cells(occ):
    a = occ.transform2.asArray()
    return [round(v, 6) + 0.0 for v in a[:3]] + [round(units.cm_to_mm(a[3]), 6) + 0.0] + \
           [round(v, 6) + 0.0 for v in a[4:7]] + [round(units.cm_to_mm(a[7]), 6) + 0.0] + \
           [round(v, 6) + 0.0 for v in a[8:11]] + [round(units.cm_to_mm(a[11]), 6) + 0.0]


def _t(occ):
    t = occ.transform2.translation
    return [round(units.cm_to_mm(v), 6) + 0.0 for v in (t.x, t.y, t.z)]


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    x = ev["exp"] = {}
    root_dir = Path(ctx.project_root).resolve()
    path = (root_dir / PLATE).resolve()
    if root_dir not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir dosya olmalı: {PLATE}")
    im = app.importManager
    ev["docs_before"] = app.documents.count

    def experiment(name, fn):
        t0 = time.perf_counter()
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        try:
            doc.name = f"Probe_Instance_{name}"
            design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
            design.designType = adsk.fusion.DesignTypes.ParametricDesignType
            root = design.rootComponent

            def imp():
                before = root.occurrences.count
                im.importToTarget2(im.createFusionArchiveImportOptions(str(path)), root)
                return root.occurrences.item(before)

            def snap():
                if design.snapshots.hasPendingSnapshot:
                    design.snapshots.add()
                    return True
                return False

            x[name] = {"ok": True, "value": fn(design, root, imp, snap)}
        except Exception as e:
            x[name] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        finally:
            doc.close(False)
        x[name]["seconds"] = round(time.perf_counter() - t0, 3)

    def a(design, root, imp, snap):
        first = imp()
        first.transform2 = _matrix(dy=1.0, rot_y_deg=180.0)
        out = {"snapshot": snap()}
        inst = root.occurrences.addExistingComponent(first.component, _matrix())
        out["immediately"] = {"first": _t(first), "instance": _t(inst), "instance_matrix": _cells(inst)}
        design.computeAll()
        out["after_compute"] = {"first": _t(first), "instance": _t(inst), "instance_matrix": _cells(inst),
                                "pending": design.snapshots.hasPendingSnapshot}
        return out
    experiment("A_moved_rotated_then_identity", a)

    def b(design, root, imp, snap):
        first = imp()
        first.transform2 = _matrix(dy=1.0)
        out = {"snapshot": snap()}
        inst = root.occurrences.addExistingComponent(first.component, _matrix(dx=5.0))
        out["immediately"] = {"first": _t(first), "instance": _t(inst)}
        design.computeAll()
        out["after_compute"] = {"first": _t(first), "instance": _t(inst)}
        return out
    experiment("B_moved_then_translated", b)

    def c(design, root, imp, snap):
        first = imp()
        inst = root.occurrences.addExistingComponent(first.component, _matrix())
        design.computeAll()
        return {"first": _t(first), "instance": _t(inst)}
    experiment("C_not_moved_identity", c)

    def d(design, root, imp, snap):
        first = imp()
        first.transform2 = _matrix(dy=1.0, rot_y_deg=180.0)
        snap()
        inst = root.occurrences.addExistingComponent(first.component, _matrix())
        inst.transform2 = _matrix()
        out = {"pending_after_reset": design.snapshots.hasPendingSnapshot, "snapshot": snap()}
        design.computeAll()
        out["after_compute"] = {"first": _t(first), "instance": _t(inst), "instance_matrix": _cells(inst)}
        return out
    experiment("D_instance_reset_with_snapshot", d)

    def e(design, root, imp, snap):
        first = imp()
        inst = root.occurrences.addExistingComponent(first.component, _matrix())
        first.transform2 = _matrix(dy=1.0, rot_y_deg=180.0)
        out = {"snapshot": snap()}
        design.computeAll()
        out["after_compute"] = {"first": _t(first), "first_matrix": _cells(first), "instance": _t(inst)}
        return out
    experiment("E_instance_before_move", e)

    def f(design, root, imp, snap):
        one = imp()
        two = imp()
        two.transform2 = _matrix(dy=1.0, rot_y_deg=180.0)
        out = {"snapshot": snap(), "components": [one.component.name, two.component.name],
               "same_component": one.component == two.component}
        design.computeAll()
        out["after_compute"] = {"one": _t(one), "two": _t(two)}
        return out
    experiment("F_two_imports", f)

    def g(design, root, imp, snap):
        # interference entities: can a result be mapped back to its occurrence?
        one = imp()
        two = root.occurrences.addExistingComponent(one.component, _matrix(dy=1.0))
        design.computeAll()
        coll = adsk.core.ObjectCollection.create()
        coll.add(one)
        coll.add(two)
        ii = design.createInterferenceInput(coll)
        ii.areCoincidentFacesIncluded = False
        res = design.analyzeInterference(ii)
        out = {"count": res.count, "occurrences": [one.name, two.name], "entities": []}
        for i in range(res.count):
            r = res.item(i)
            for ent in (r.entityOne, r.entityTwo):
                info = {"type": type(ent).__name__, "name": getattr(ent, "name", None)}
                for attr in ("assemblyContext", "nativeObject"):
                    try:
                        v = getattr(ent, attr)
                        info[attr] = None if v is None else f"{type(v).__name__}:{getattr(v, 'name', '?')}"
                    except Exception as err:
                        info[attr] = f"{type(err).__name__}: {err}"
                try:
                    info["entityToken_eq_one_body"] = ent.entityToken == one.bRepBodies.item(0).entityToken
                    info["entityToken_eq_two_body"] = ent.entityToken == two.bRepBodies.item(0).entityToken
                except Exception as err:
                    info["entityToken"] = f"{type(err).__name__}: {err}"
                out["entities"].append(info)
            out["volume_mm3"] = round(units.cm3_to_mm3(r.interferenceBody.volume), 6)
        return out
    experiment("G_interference_entities", g)

    ev["docs_after"] = app.documents.count
    failed = sorted(k for k, v in x.items() if not v["ok"])
    return {"failed_experiments": failed, "docs_before_after": [ev["docs_before"], ev["docs_after"]],
            "exp": {k: v.get("value", v.get("error")) for k, v in x.items()}}
