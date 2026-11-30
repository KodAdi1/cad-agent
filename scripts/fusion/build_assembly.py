"""Fusion job: build an assembly from a resolved plan (specs/assembly.resolve) and return RAW measurements
(no judging; see verify/assembly_compare.py). Started by scripts/build_assembly.py.

args: plan  the resolved plan (dict): name, placements [{id, part, f3d, rotation 3x3, translation mm}]
The first placement of a part imports its exported f3d (importToTarget2); further placements of the same part are
new instances (addExistingComponent). EVERY occurrence is then positioned with transform2 + an immediate snapshot,
and after computeAll each occurrence's matrix is compared with the plan (E_ASM_PLACEMENT if it differs):
  probe_10_assembly: without the snapshot computeAll moves an occurrence back;
  probe_19_instance_transform: addExistingComponent(component, identity) copies the source occurrence's matrix.
Interference is analysed per pair of placements: the result bodies cannot be mapped back to occurrences (probe_19 G).
The document stays open (owned_docs[<name>]) so export_part can export it after verification.

assembly_spec 1.1 (mates, specs/mates.py): every occurrence is first put where the mate solver says, the fixed one is
grounded, then each other one gets a rigid joint to its partner between the closest circle edges of their first
concentric mate (fusion/joints.py, probe_31). The joint follows edits of the parts; the edit test changes the part
variable, records where every occurrence went, and puts the value back.
"""
import time
from pathlib import Path

import adsk.core
import adsk.fusion

from fusion import joints
from fusion import measure
from fusion import session
from fusion import units


def _project_file(ctx, rel):
    root = Path(ctx.project_root).resolve()
    path = (root / rel).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir dosya olmalı: {rel!r}")
    return path


def _matrix(rotation, translation_mm):
    """world = R · local + t; the columns of R are the images of the local X, Y, Z axes."""
    m = adsk.core.Matrix3D.create()
    col = [adsk.core.Vector3D.create(rotation[0][q], rotation[1][q], rotation[2][q]) for q in range(3)]
    origin = adsk.core.Point3D.create(*(units.mm_to_cm(v) for v in translation_mm))
    m.setWithCoordinateSystem(origin, col[0], col[1], col[2])
    return m


def _translation_mm(occ):
    t = occ.transform2.translation
    return [round(units.cm_to_mm(v), 6) + 0.0 for v in (t.x, t.y, t.z)]


ROTATION_TOL = 1e-9
TRANSLATION_TOL_MM = 1e-6


class PlacementError(Exception):
    """An occurrence is not where the plan puts it after computeAll (E_ASM_PLACEMENT)."""


def _matrix_mismatch(occ, rotation, translation_mm):
    """None if the occurrence's matrix is the plan's; otherwise a short description. Matrix3D.asArray() is
    row-major with the translation (cm) in the last column (probe_19)."""
    a = occ.transform2.asArray()
    rot = [[a[4 * r + q] for q in range(3)] for r in range(3)]
    t = [units.cm_to_mm(a[4 * r + 3]) for r in range(3)]
    if all(abs(rot[r][q] - rotation[r][q]) <= ROTATION_TOL for r in range(3) for q in range(3)) and \
            all(abs(t[r] - translation_mm[r]) <= TRANSLATION_TOL_MM for r in range(3)):
        return None
    return (f"konum {[round(v, 6) + 0.0 for v in t]} (plan {translation_mm}), "
            f"döndürme {[[round(v, 6) + 0.0 for v in row] for row in rot]} (plan {rotation})")


def _place(design, occ, m):
    occ.transform2 = m
    if design.snapshots.hasPendingSnapshot:   # capture before anything recomputes (probe_10)
        design.snapshots.add()


def _measure(occ):
    bodies = [occ.bRepBodies.item(i) for i in range(occ.bRepBodies.count)]
    out = {"occurrence": occ.name, "component": occ.component.name, "bodies": len(bodies),
           "translation_mm": _translation_mm(occ), "volume_mm3": 0.0, "bbox": None, "cylinders": [], "cones": []}
    for b in bodies:   # proxy bodies: world coordinates
        m = measure.body_measurements(b)
        out["volume_mm3"] = round(out["volume_mm3"] + m["volume_mm3"], 6)
        out["cylinders"] += m["cylinders"]
        out["cones"] += m["cones"]
        bb = m["bbox"]
        out["bbox"] = bb if out["bbox"] is None else {
            "min": [min(a, c) for a, c in zip(out["bbox"]["min"], bb["min"])],
            "max": [max(a, c) for a, c in zip(out["bbox"]["max"], bb["max"])]}
    return out


def _timeline(design):
    tl = design.timeline
    items = []
    for i in range(tl.count):
        t = tl.item(i)
        items.append({"name": t.name, "is_group": t.isGroup,
                      "health": session.enum_name(adsk.fusion.FeatureHealthStates, t.healthState),
                      "message": t.errorOrWarningMessage})
    # timeline groups made by the import report UnknownFeatureHealthState (probe_10); they are not features
    healthy = all(t["is_group"] or t["health"] == "HealthyFeatureHealthState" for t in items)
    return items, healthy


def _interference(design, placed):
    """Pairs of placements that interfere: [{a, b, results, volume_mm3}]. One analysis per pair, because the result
    bodies carry no occurrence (assemblyContext None, probe_19 G)."""
    out = []
    for i in range(len(placed)):
        for j in range(i + 1, len(placed)):
            coll = adsk.core.ObjectCollection.create()
            coll.add(placed[i][0])
            coll.add(placed[j][0])
            ii = design.createInterferenceInput(coll)
            ii.areCoincidentFacesIncluded = False   # touching faces are not an interference
            res = design.analyzeInterference(ii)
            if res.count:
                # the interference body is transient: getPhysicalProperties returns 0 there, body.volume is right
                vol = sum(units.cm3_to_mm3(res.item(k).interferenceBody.volume) for k in range(res.count))
                out.append({"a": placed[i][1], "b": placed[j][1], "results": res.count, "volume_mm3": round(vol, 6)})
    return out


HEALTHY = "HealthyFeatureHealthState"


def _health(obj):
    return session.enum_name(adsk.fusion.FeatureHealthStates, obj.healthState)


def _matrix_record(occ):
    rot, t = joints.read_matrix(occ)
    return {"rot": [[round(v, 9) + 0.0 for v in row] for row in rot], "t_mm": [round(v, 6) + 0.0 for v in t]}


def _import(ctx, design, root, pl, components):
    occs = root.occurrences
    im = ctx.app.importManager
    if pl["part"] in components:
        return occs.addExistingComponent(components[pl["part"]], _matrix(pl["rotation"], pl["translation"])), "instance"
    before = occs.count
    path = pl.get("model") or pl["f3d"]
    im.importToTarget2(im.createFusionArchiveImportOptions(str(_project_file(ctx, path))), root)
    if occs.count != before + 1:
        raise RuntimeError(f"içe alma {occs.count - before} occurrence verdi (1 bekleniyordu)")
    occ = occs.item(before)
    occ.component.name = pl["part"]
    components[pl["part"]] = occ.component
    return occ, "import"


def _cyl(ref):
    return {"point": ref["point"], "dir": ref["dir"], "diameter": ref["diameter"]}


def _joint_for(design, root, plan, pl, occ_of):
    """Rigid joint of placement pl to its partner over their first concentric mate."""
    conc = [i for i in pl["mates"] if plan["mates"][i]["type"] == "concentric"
            and pl["partner"] in (plan["mates"][i]["a"]["component"], plan["mates"][i]["b"]["component"])]
    if not conc:
        raise joints.JointError(f"{pl['id']}: {pl['partner']} ile eş eksen mate'i yok (Fusion joint'i bir delik çifti ister)")
    m = plan["mates"][conc[0]]
    mine, other = (m["a"], m["b"]) if m["a"]["component"] == pl["id"] else (m["b"], m["a"])
    partner = next(p for p in plan["placements"] if p["id"] == other["component"])
    occ, occ_p = occ_of[pl["id"]], occ_of[partner["id"]]
    plan_m, plan_p = (pl["rotation"], pl["translation"]), (partner["rotation"], partner["translation"])
    def find_edges():   # the same pair every time (chosen in plan coordinates), fresh objects after a recompute
        e_m, e_p, _, _ = joints.nearest_edges(occ.component, _cyl(mine), plan_m, occ_p.component, _cyl(other), plan_p)
        return e_m, e_p

    _, _, c_m, _ = joints.nearest_edges(occ.component, _cyl(mine), plan_m, occ_p.component, _cyl(other), plan_p)
    axis = [sum(partner["rotation"][r][q] * other["dir"][q] for q in range(3)) for r in range(3)]
    joint, info = joints.rigid_joint(design, root, occ, occ_p, find_edges, c_m, plan_m, axis)
    try:
        joint.name = f"{pl['id']}_{partner['id']}"
    except Exception:  # noqa: BLE001  (the name is only a label)
        pass
    return joint, {"kind": "joint", "name": joint.name, "component": pl["id"], "partner": partner["id"],
                   "mates": pl["mates"], "via_mate": conc[0], **info}


def _edit_test(design, plan, occ_of, joint_list):
    test = plan["edit_test"]
    p = design.allParameters.itemByName(test["variable"])
    if p is None:
        return {"ok": False, "error": f"montajda {test['variable']!r} parametresi yok"}
    old = p.expression
    new = f"{test['value']:.9g} {p.unit}".strip()
    out = {"ok": True, "variable": p.name, "old": old, "new": new}
    try:
        p.expression = new
        design.computeAll()
        out["components"] = {pid: _matrix_record(occ) for pid, occ in occ_of.items()}
        out["relations"] = [{"name": j.name, "ok": _health(j) == HEALTHY} for j in joint_list]
        out["tree_ok"] = _timeline(design)[1]
    except Exception as e:  # noqa: BLE001
        out.update(ok=False, error=f"{type(e).__name__}: {e}")
    finally:
        p.expression = old
        design.computeAll()
    out["restored"] = all(max(joints.mismatch(occ_of[pl["id"]], pl["rotation"], pl["translation"])) <= 1e-4
                          for pl in plan["placements"])
    return out


def _run_11(ctx, plan):
    app = ctx.app
    result = {"cad": {"name": "Fusion", "version": app.version}, "assembly": plan["name"], "assembly_version": "1.1",
              "build": {"ok": False, "steps": []}, "components": {}, "relations": [], "placements": {},
              "interference": None, "edit": None}
    steps = result["build"]["steps"]
    doc, design = session.new_owned_design(ctx, plan["name"])
    root = design.rootComponent
    components, occ_of, placed, joint_list = {}, {}, [], []
    current = None
    try:
        for pl in plan["placements"]:
            current = pl["id"]
            t0 = time.perf_counter()
            occ, how = _import(ctx, design, root, pl, components)
            _place(design, occ, _matrix(pl["rotation"], pl["translation"]))
            if pl["fixed"]:
                occ.isGrounded = True
            occ_of[pl["id"]] = occ
            placed.append((occ, pl["id"]))
            steps.append({"step": pl["id"], "part": pl["part"], "how": how + (" + grounded" if pl["fixed"] else ""),
                          "occurrence": occ.name, "seconds": round(time.perf_counter() - t0, 2)})
        design.computeAll()
        for pl in plan["placements"]:
            if pl["fixed"]:
                continue
            current = pl["id"]
            t0 = time.perf_counter()
            joint, rel = _joint_for(design, root, plan, pl, occ_of)
            joint_list.append(joint)
            rel["ok"] = _health(joint) == HEALTHY
            result["relations"].append(rel)
            steps.append({"step": f"{pl['id']} joint", "part": pl["part"], "how": f"rigid joint → {rel['partner']}",
                          "occurrence": rel["name"], "seconds": round(time.perf_counter() - t0, 2)})
        current = None
        design.computeAll()
        for occ, pid in placed:
            pl = next(p for p in plan["placements"] if p["id"] == pid)
            rot_err, pos_err = joints.mismatch(occ, pl["rotation"], pl["translation"])
            if rot_err > joints.ROT_TOL or pos_err > joints.POS_TOL_MM:
                current = pid
                raise PlacementError(f"computeAll sonrası {occ.name}: döndürme farkı {rot_err:.3g}, konum farkı "
                                     f"{pos_err:.4g} mm")
        result["build"]["ok"] = True
    except Exception as e:
        code = ("E_ASM_PLACEMENT" if isinstance(e, PlacementError) else
                "E_ASM_JOINT" if isinstance(e, joints.JointError) else "E_ASM_BUILD")
        result["build"]["error"] = {"code": code, "placement": current, "message": f"{type(e).__name__}: {e}",
                                    "last_ok": steps[-1]["step"] if steps else None}
    jointed = {r["component"] for r in result["relations"] if r["ok"]}
    for occ, pid in placed:
        result["components"][pid] = {"occurrence": occ.name, "matrix": _matrix_record(occ),
                                     "defined": bool(occ.isGrounded) or pid in jointed}
        result["placements"][pid] = _measure(occ)
    items, healthy = _timeline(design)
    result["timeline"], result["timeline_healthy"] = items, healthy
    result["tree_ok"] = healthy
    ups = design.userParameters
    result["parameters"] = [{"name": p.name, "expression": p.expression} for p in (ups.item(i) for i in range(ups.count))]
    if result["build"]["ok"]:
        t0 = time.perf_counter()
        result["interference"] = _interference(design, placed) if len(placed) > 1 else []
        result["interference_seconds"] = round(time.perf_counter() - t0, 2)
        if plan.get("edit_test"):
            result["edit"] = _edit_test(design, plan, occ_of, joint_list)
    ctx.evidence["build"] = result["build"]
    return result


def run_job(ctx):
    plan = ctx.args["plan"]
    if plan.get("assembly_version") == "1.1":
        return _run_11(ctx, plan)
    app = ctx.app
    result = {"cad": {"name": "Fusion", "version": app.version}, "assembly": plan["name"],
              "build": {"ok": False, "steps": []}, "placements": {}, "interference": None}
    steps = result["build"]["steps"]
    doc, design = session.new_owned_design(ctx, plan["name"])
    root = design.rootComponent
    occs = root.occurrences
    im = app.importManager
    components, placed = {}, []   # placed: [(occurrence, placement id)]; Occurrence objects are not hashable
    current = None
    try:
        for pl in plan["placements"]:
            current = pl["id"]
            t0 = time.perf_counter()
            m = _matrix(pl["rotation"], pl["translation"])
            if pl["part"] not in components:
                before = occs.count
                im.importToTarget2(im.createFusionArchiveImportOptions(str(_project_file(ctx, pl["f3d"]))), root)
                if occs.count != before + 1:
                    raise RuntimeError(f"içe alma {occs.count - before} occurrence verdi (1 bekleniyordu)")
                occ = occs.item(before)
                occ.component.name = pl["part"]
                components[pl["part"]] = occ.component
                how = "import"
            else:
                occ = occs.addExistingComponent(components[pl["part"]], m)
                how = "instance"
            _place(design, occ, m)
            placed.append((occ, pl["id"]))
            steps.append({"step": pl["id"], "part": pl["part"], "how": how, "occurrence": occ.name,
                          "seconds": round(time.perf_counter() - t0, 2)})
        current = None
        design.computeAll()
        for (occ, pid), pl in zip(placed, plan["placements"]):
            bad = _matrix_mismatch(occ, pl["rotation"], pl["translation"])
            if bad:
                current = pid
                raise PlacementError(f"computeAll sonrası {occ.name}: {bad}")
        result["build"]["ok"] = True
    except Exception as e:
        code = "E_ASM_PLACEMENT" if isinstance(e, PlacementError) else "E_ASM_BUILD"
        result["build"]["error"] = {"code": code, "placement": current, "message": f"{type(e).__name__}: {e}",
                                    "last_ok": steps[-1]["step"] if steps else None}
    for occ, pid in placed:
        result["placements"][pid] = _measure(occ)
    items, healthy = _timeline(design)
    result["timeline"], result["timeline_healthy"] = items, healthy
    ups = design.userParameters
    result["parameters"] = [{"name": p.name, "expression": p.expression} for p in (ups.item(i) for i in range(ups.count))]
    if result["build"]["ok"] and len(placed) > 1:
        t0 = time.perf_counter()
        result["interference"] = _interference(design, placed)
        result["interference_seconds"] = round(time.perf_counter() - t0, 2)
    elif result["build"]["ok"]:
        result["interference"] = []
    ctx.evidence["build"] = result["build"]
    return result
