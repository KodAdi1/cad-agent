"""SolidWorks assembly from a resolved assembly_spec 1.1 plan (specs/assembly.resolve; probe_25, 11-28).

- New assembly from the user's default assembly template (swDefaultTemplateAssembly 9; here Turkish 'Montaj.asmdot'),
  MMGS. Parts are opened read-only + silent (OpenDoc6), so they can never be saved by accident; a part already open
  in SolidWorks (maybe the user's) is not used (E_ASM_PART_OPEN): the edit test would change it.
- AddComponent5 puts the component's box centre at the given point -> Transform2 is set right after (MathTransform:
  the images of the local X, Y, Z axes one after the other, then t in m, scale 1).
- The first component is fixed (IComponent2.Select4(Append, Data, ShowPopup) + FixComponent); every other one starts
  at the solver's rotation, 10 mm off in X, Y and Z, so its mates visibly move it.
- Mate entities: the PART document's faces, read fresh for every lookup (they go stale after a rebuild); outward
  normal IFace2.Normal (PlaneParams is the surface normal) -> IComponent2.GetCorrespondingEntity -> IEntity.Select4.
  Not used: the component bodies' faces selected directly / None passed to GetCorrespondingEntity (SolidWorks died
  once), SelectByID2 by point (depends on the view: wrong or no face in an assembly).
- AddMate5: coincident 0 (anti-aligned 1 = faces touch, aligned 0 = flush), distance 5 (|offset|; the side comes
  from IMate2.Flipped checked against the plan), concentric 1 with CLOSEST 2 (the component already has the
  plan's rotation). Error status 1 = no error.
- Fully defined: IComponent2.GetConstrainedStatus 3. Interference: InterferenceDetectionManager, coincident faces are
  no interference.
- Edit test: a part's equation changes only while the PART document is active (ActivateDoc3); rebuild the part,
  activate the assembly, ForceRebuild3 -> the components follow their mates; put back the same way.
"""
import time

import pythoncom
from win32com.client import VARIANT

from sw import com, connection, constants, measure, session
from sw import export as sw_export

TEMPLATE_ASSEMBLY = 9                       # swUserPreferenceStringValue_e
DOC_PART = 1                                # swDocumentTypes_e
OPEN_SILENT_READONLY = 1 | 2                # swOpenDocOptions_e
MATE_COINCIDENT, MATE_CONCENTRIC, MATE_DISTANCE = 0, 1, 5   # swMateType_e
ALIGN_ALIGNED, ALIGN_ANTI, ALIGN_CLOSEST = 0, 1, 2          # swMateAlign_e
MATE_NO_ERROR = 1                           # swAddMateError_e
MATE_ERRORS = {0: "bilinmeyen hata", 2: "yanlış mate tipi", 3: "yanlış hizalama", 4: "yanlış seçim",
               5: "montaj fazla tanımlı", 6: "yanlış dişli oranı"}
FULLY_CONSTRAINED = 3                       # swConstrainedStatus_e
START_OFFSET_MM = 10.0
ROT_TOL, POS_TOL_MM = 1e-6, 1e-4
GEOM_TOL_M = 1e-7
COMPONENT_METHODS = ("GetConstrainedStatus", "IsFixed", "Select4", "GetCorrespondingEntity")
ASM_METHODS = ("GetTitle", "AddComponent5", "AddMate5", "FixComponent", "ClearSelection2", "EditRebuild3",
               "ForceRebuild3")
MATE_NAMES = {MATE_COINCIDENT: "coincident", MATE_CONCENTRIC: "concentric", MATE_DISTANCE: "distance"}
ALIGN_NAMES = {ALIGN_ALIGNED: "aligned", ALIGN_ANTI: "anti_aligned", ALIGN_CLOSEST: "closest"}


class AssemblyBuildError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _doubles(values):
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(v) for v in values])


def transform(sw, rot, t_mm):
    data = [rot[r][q] for q in range(3) for r in range(3)] + [v / 1000.0 for v in t_mm] + [1.0, 0.0, 0.0, 0.0]
    return com.flag(sw.GetMathUtility(), "CreateTransform").CreateTransform(_doubles(data))


def read_matrix(sw, comp):
    """{rot, t_mm} of a component from where Transform2 sends the origin and the unit points (layout-free)."""
    xf = comp.Transform2
    pts = [[c * 1000.0 for c in session.math_point(sw, [c / 1000.0 for c in p]).MultiplyTransform(xf).ArrayData]
           for p in ([0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1])]
    o = pts[0]
    return {"rot": [[round(pts[q + 1][r] - o[r], 9) + 0.0 for q in range(3)] for r in range(3)],
            "t_mm": [round(c, 6) + 0.0 for c in o]}


def mismatch(m, rot, t_mm):
    return (max(abs(m["rot"][r][q] - rot[r][q]) for r in range(3) for q in range(3)),
            max(abs(m["t_mm"][r] - t_mm[r]) for r in range(3)))


class PartFaces:
    """Faces of an open part document, read fresh for every lookup (faces go stale after a rebuild)."""

    def __init__(self, doc):
        self.doc = doc

    def _faces(self):
        for body in self.doc.GetBodies2(0, True) or []:
            for f in com.flag(body, "GetFaces").GetFaces() or []:
                yield com.flag(f, "GetSurface", "GetClosestPointOn")

    def find(self, ref):
        """The face of a plan reference {kind, point mm, dir, diameter} (part coordinates)."""
        p = [c / 1000.0 for c in ref["point"]]
        d = ref["dir"]
        for f in self._faces():
            s = com.flag(f.GetSurface(), "IsPlane", "IsCylinder")
            if ref["kind"] == "face" and s.IsPlane():
                n = list(f.Normal)
                if all(abs(a - b) < 1e-6 for a, b in zip(n, d)):
                    q = list(f.GetClosestPointOn(*p))[:3]
                    if sum((x - y) ** 2 for x, y in zip(p, q)) ** 0.5 < GEOM_TOL_M:
                        return f
            elif ref["kind"] == "cylinder" and s.IsCylinder():
                prm = list(s.CylinderParams)
                o, a, r = prm[:3], prm[3:6], prm[6]
                if abs(r - ref["diameter"] / 2000.0) > GEOM_TOL_M or abs(abs(sum(x * y for x, y in zip(a, d))) - 1) > 1e-6:
                    continue
                w = [x - y for x, y in zip(p, o)]
                along = sum(x * y for x, y in zip(w, a))
                if sum((w[k] - a[k] * along) ** 2 for k in range(3)) ** 0.5 < GEOM_TOL_M:
                    return f
        what = "yüz" if ref["kind"] == "face" else f"Ø{ref['diameter']:g} silindir"
        raise AssemblyBuildError("E_ASM_MATE_REF", f"{ref['component']}: {ref['point']} noktasında {what} yok "
                                                   f"(yön {ref['dir']})")


class AssemblyJob:
    """Build, measure, edit test, export and close. Only documents opened here are closed."""

    def __init__(self, sw, plan, root):
        self.sw = com.flag(sw, "OpenDoc6", "GetOpenDocumentByName", "ActivateDoc3", "CloseDoc")
        self.plan, self.root = plan, root
        self.model = self.title = None
        self.docs, self.faces, self.comps, self.mate_feats = {}, {}, {}, {}
        self.part_of = {pl["id"]: pl["part"] for pl in plan["placements"]}
        self.result = {"cad": {"name": "SolidWorks", "version": connection.value(sw, "RevisionNumber")},
                       "assembly": plan["name"], "assembly_version": "1.1",
                       "build": {"ok": False, "steps": []}, "components": {}, "relations": [], "interference": None,
                       "edit": None, "tree_ok": None, "tree_problems": None}

    # -- documents ---------------------------------------------------------------------------------------------
    def _activate(self, title):
        self.sw.ActivateDoc3(title, False, 0, com.byref_int())

    def _new_assembly(self):
        template = self.sw.GetUserPreferenceStringValue(TEMPLATE_ASSEMBLY)
        model = self.sw.NewDocument(template, 0, 0, 0)
        if model is None:
            raise AssemblyBuildError("E_ASM_BUILD", f"yeni montaj belgesi açılamadı (şablon {template!r})")
        self.model = com.flag(model, *ASM_METHODS, *session.MODEL_METHODS)
        self.title = self.model.GetTitle()
        ext = com.flag(self.model.Extension, "SetUserPreferenceInteger")
        ext.SetUserPreferenceInteger(constants.SW["swUnitSystem"], 0, constants.SW["swUnitSystem_MMGS"])

    def _open_parts(self):
        for pid, info in self.plan["parts"].items():
            path = (self.root / info["model"]).resolve()
            if self.sw.GetOpenDocumentByName(str(path)) is not None:
                raise AssemblyBuildError("E_ASM_PART_OPEN", f"{path.name} SolidWorks'te zaten açık; kapatıp yeniden "
                                                            "deneyin (açık belgeye dokunulmaz)")
            err, warn = com.byref_int(), com.byref_int()
            doc = self.sw.OpenDoc6(str(path), DOC_PART, OPEN_SILENT_READONLY, "", err, warn)
            if doc is None:
                raise AssemblyBuildError("E_ASM_PART_FILE", f"{path.name} açılamadı (hata {err.value})")
            doc = com.flag(doc, *session.MODEL_METHODS, "GetSaveFlag")
            self.docs[pid] = (doc, doc.GetTitle(), path)
            self.faces[pid] = PartFaces(doc)
        self._activate(self.title)

    def close(self):
        for title in [self.title] + [t for _, t, _ in self.docs.values()]:
            if title:
                try:
                    self.sw.CloseDoc(title)
                except Exception:  # noqa: BLE001  (SolidWorks gone: nothing left to close)
                    pass

    # -- build -------------------------------------------------------------------------------------------------
    def _select(self, cid, face, append):
        ent = self.comps[cid].GetCorrespondingEntity(face)
        if ent is None:
            raise AssemblyBuildError("E_ASM_MATE_REF", f"{cid}: yüzün montajda karşılığı yok")
        if not com.flag(ent, "Select4").Select4(append, com.NOTHING):
            raise AssemblyBuildError("E_ASM_MATE_REF", f"{cid}: yüz seçilemedi")

    def _mate(self, i, cid):
        m = self.plan["mates"][i]
        mine, other = (m["a"], m["b"]) if m["a"]["component"] == cid else (m["b"], m["a"])
        partner = other["component"]
        f_mine = self.faces[self.part_of[cid]].find(mine)
        f_other = self.faces[self.part_of[partner]].find(other)
        self.model.ClearSelection2(True)
        self._select(cid, f_mine, False)
        self._select(partner, f_other, True)
        dist = 0.0
        if m["type"] == "coincident":
            align = ALIGN_ALIGNED if m["align"] == "aligned" else ALIGN_ANTI
            kind = MATE_COINCIDENT if abs(m["offset"]) < 1e-9 else MATE_DISTANCE
            dist = abs(m["offset"]) / 1000.0
        else:
            kind, align = MATE_CONCENTRIC, ALIGN_CLOSEST
        es = com.byref_int()
        feat = self.model.AddMate5(kind, align, False, dist, dist, dist, 0.0, 0.0, 0.0, 0.0, 0.0, False, False, 0, es)
        self.model.ClearSelection2(True)
        name = f"Mate_{i}_{cid}_{partner}"
        if feat is not None:
            try:
                session.feature(feat).Name = name
            except Exception:  # noqa: BLE001  (the name is only a label)
                pass
            self.mate_feats[i] = feat
        self.model.EditRebuild3()
        ok = feat is not None and es.value == MATE_NO_ERROR
        self.result["relations"].append({
            "kind": "mate", "name": name, "component": cid, "partner": partner, "mates": [i],
            "mate_type": MATE_NAMES[kind], "align": ALIGN_NAMES[align], "ok": ok,
            "message": None if ok else MATE_ERRORS.get(es.value, f"AddMate5 hata durumu {es.value}")})

    def _distance_side(self, pl):
        """A distance mate gives two places (one per side of the face): flip the ones that put the component on the
        wrong side of the plan."""
        comp = self.comps[pl["id"]]
        for i in pl["mates"]:
            if max(mismatch(read_matrix(self.sw, comp), pl["rotation"], pl["translation"])) <= POS_TOL_MM:
                return
            feat = self.mate_feats.get(i)
            rel = next(r for r in self.result["relations"] if r["mates"] == [i])
            if feat is None or rel["mate_type"] != "distance":
                continue
            mate = session.feature(feat).GetSpecificFeature2()
            mate.Flipped = not mate.Flipped
            self.model.EditRebuild3()
            rel["flipped"] = bool(mate.Flipped)

    def _add(self, pl):
        path = self.docs[pl["part"]][2]
        comp = self.model.AddComponent5(str(path), 0, "", False, "", 0.0, 0.0, 0.0)
        if comp is None:
            raise AssemblyBuildError("E_ASM_BUILD", f"{pl['id']}: AddComponent5 bileşen vermedi")
        comp = com.flag(comp, *COMPONENT_METHODS)
        t = list(pl["translation"]) if pl["fixed"] else [v + START_OFFSET_MM for v in pl["translation"]]
        comp.Transform2 = transform(self.sw, pl["rotation"], t)
        self.comps[pl["id"]] = comp
        if pl["fixed"]:
            self.model.ClearSelection2(True)
            comp.Select4(False, com.NOTHING, False)   # IComponent2.Select4(Append, Data, ShowPopup)
            self.model.FixComponent()
            self.model.ClearSelection2(True)
        self.model.EditRebuild3()
        return comp

    def _read(self):
        for pl in self.plan["placements"]:
            comp = self.comps.get(pl["id"])
            if comp is None:
                continue
            status = comp.GetConstrainedStatus()
            self.result["components"][pl["id"]] = {"occurrence": comp.Name2, "matrix": read_matrix(self.sw, comp),
                                                   "defined": status == FULLY_CONSTRAINED, "status": status}
        n = session.whats_wrong_count(self.model)
        self.result["tree_ok"] = n == 0
        self.result["tree_problems"] = [f"What's Wrong: {n} hata/uyarı"] if n else None

    def _interference(self):
        id_of = {c.Name2: pid for pid, c in self.comps.items()}
        idm = self.model.InterferenceDetectionManager
        idm.TreatCoincidenceAsInterference = False
        com.flag(idm, "GetInterferences", "Done")
        pairs = {}
        for itf in idm.GetInterferences() or []:
            names = sorted(id_of.get(c.Name2, c.Name2) for c in (itf.Components or []))
            key = tuple(names[:2])
            entry = pairs.setdefault(key, {"a": key[0], "b": key[-1], "results": 0, "volume_mm3": 0.0})
            entry["results"] += 1
            entry["volume_mm3"] = round(entry["volume_mm3"] + itf.Volume * 1e9, 6)
        idm.Done()
        return list(pairs.values())

    def _edit_test(self):
        test = self.plan["edit_test"]
        doc, part_title, _ = self.docs[test["part"]]
        eq = com.flag(doc.GetEquationMgr(), "EvaluateAll")
        try:
            i = measure._equation_index(eq, test["variable"])
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        old = eq.Equation(i)
        new = f'"{test["variable"]}" = {test["value"]:.9g}'

        def apply(text):   # equations change only while the part document is active (probe_25)
            self._activate(part_title)
            com.set_equation(eq, i, text)
            eq.EvaluateAll()
            doc.ForceRebuild3(False)
            self._activate(self.title)
            self.model.ForceRebuild3(False)
            return eq.Equation(i)

        out = {"ok": True, "variable": test["variable"], "old": old.split("=", 1)[1].strip()}
        try:
            applied = apply(new)
            out["new"] = applied.split("=", 1)[1].strip()
            n = session.whats_wrong_count(self.model)
            out["components"] = {pid: read_matrix(self.sw, c) for pid, c in self.comps.items()}
            out["relations"] = [{"name": r["name"], "ok": n == 0} for r in self.result["relations"]]
            out["tree_ok"] = n == 0 and all(c.GetConstrainedStatus() == FULLY_CONSTRAINED for c in self.comps.values())
        except Exception as e:  # noqa: BLE001
            out.update(ok=False, error=f"{type(e).__name__}: {e}")
        finally:
            apply(old)
        out["restored"] = all(max(mismatch(read_matrix(self.sw, self.comps[pl["id"]]), pl["rotation"],
                                           pl["translation"])) <= POS_TOL_MM for pl in self.plan["placements"])
        return out

    def run(self):
        steps = self.result["build"]["steps"]
        current = None
        try:
            self._new_assembly()
            self._open_parts()
            for pl in self.plan["placements"]:
                current = pl["id"]
                t0 = time.perf_counter()
                comp = self._add(pl)
                for i in pl["mates"]:
                    self._mate(i, pl["id"])
                self._distance_side(pl)
                steps.append({"step": pl["id"], "part": pl["part"],
                              "how": "fixed" if pl["fixed"] else f"{len(pl['mates'])} mate → {pl['partner']}",
                              "occurrence": comp.Name2, "seconds": round(time.perf_counter() - t0, 2)})
            current = None
            self.model.EditRebuild3()
            self.result["build"]["ok"] = True
        except Exception as e:  # noqa: BLE001
            code = e.code if isinstance(e, AssemblyBuildError) else "E_ASM_BUILD"
            self.result["build"]["error"] = {"code": code, "placement": current, "message": f"{type(e).__name__}: {e}",
                                             "last_ok": steps[-1]["step"] if steps else None}
        if self.model is not None:
            self._read()
            if self.result["build"]["ok"]:
                t0 = time.perf_counter()
                self.result["interference"] = self._interference()
                self.result["interference_seconds"] = round(time.perf_counter() - t0, 2)
                if self.plan.get("edit_test"):
                    self.result["edit"] = self._edit_test()
        return self.result

    def export(self, outputs_dir):
        exp = sw_export.export_part(self.sw, self.model, self.plan["name"], outputs_dir, ext=".SLDASM")
        self.title = exp.pop("title")
        return exp
