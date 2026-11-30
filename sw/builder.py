"""Builds a part_spec (1.0 + the 1.4 additions: arcs, open / closed shell, angled plane, to_face; 1.5: thin extrude /
revolve, open profiles, blind / counterbore / countersink holes, angled revolve / circular pattern, material) from
scratch in a new own SolidWorks part document (probe_06..18, 11-22..27).

Same contract as fusion/builder.py (verify/ judges both): parameters, steps, timeline, sketches_fully_constrained,
model_parameters, unbound_parameters / cad_defaults. Order: global variables (one per spec variable, derived ones
as equations) -> features in spec order. After every step: the returned object exists, a rebuild leaves the
What's Wrong list empty, sketches are fully defined, one body; otherwise BuildError (code, feature, message,
last successful step). Every dimension the builder creates is bound to an equation, except the CAD settings in
SW_DEFAULTS. Names: feature / sketch = spec id; offset plane <sketch>_Duzlem; Hole Wizard position sketch
<hole>_Sketch and profile sketch <hole>_Profil; reference axes Eksen_X / Eksen_Y / Eksen_Z.
The Modify-dimension dialog preference is switched off during the build and restored afterwards (finally).
The document stays open (its title in self.title) for measuring and export.
"""
import math
import re
import time
import traceback

from specs import expressions as sx
from specs import profiles as pfl
from sw import com, constants, features, material, measure, session, units
from sw import expr as swx
from sw import sketcher

# CAD settings that SolidWorks keeps as dimensions but that are no part dimensions (role -> default SI value or
# None = any value). Only these may stay unbound, only on the feature that set them.
SW_DEFAULTS = {
    "RevolveAngle": "spec 'angle' yok: tam tur (2 pi rad)",
    "PatternTotalAngle": "spec 'angle' yok: dairesel desen tam tur, eşit aralık (2 pi rad)",
    "HoleThroughDepth": "Hole Wizard 'Thru Hole Depth': through_all delikte geometriye etkisi yok",
    "HoleTipAngle": "spec 'tip_angle' yok: kör delik uç açısı 118° (matkap ucu)",
}
_EQ_LHS = re.compile(r'^\s*"([^"]+)"\s*=')
MAX_STATUS = {2: "E_SKETCH_UNDERDEFINED", 4: "E_SKETCH_OVERDEFINED"}


class BuildError(Exception):
    def __init__(self, code, feature, message, last_ok=None, tb=None):
        super().__init__(message)
        self.code, self.feature, self.message, self.last_ok, self.tb = code, feature, message, last_ok, tb

    def to_dict(self):
        return {"code": self.code, "feature": self.feature, "message": self.message,
                "last_ok": self.last_ok, "traceback": self.tb}


class Builder:
    def __init__(self, sw, spec):
        self.sw, self.spec = sw, spec
        self.part = spec["part"]["name"]
        self.values, errors = sx.resolve_variables(spec["variables"])
        if errors:
            raise BuildError("E_SPEC", None, "; ".join(f"{e.name}: {e}" for e in errors))
        self.model = self.title = self.eq = self.body = None
        self.sketches = {}    # sketch name -> sketch feature (its ISketch is read at summary time)
        self.sketch_feats = {}  # spec sketch id -> (sketch feature, normal sign)
        self.planes = {}        # spec sketch id -> sketcher.Plane
        self.mirrored = {}      # spec sketch id -> sketch frame is the mirror of the spec (u, v) frame
        self.objects = {}     # spec id -> solid feature
        self.axes = {}        # 'X' -> (RefAxis feature, sign)
        self.bound = {}       # dimension short name -> equation rhs
        self.roles = {}       # dimension short name -> (role, default SI value or None, feature name)
        self.steps, self.parameters = [], []
        self.material = None   # 1.5 material record (sw/material.apply)
        self.last_ok = None

    def evaluate(self, expr):
        return sx.evaluate(expr, self.values)

    # -- run -------------------------------------------------------------------------------------------
    def run(self, until=None):
        if until is not None and until not in {f["id"] for f in self.spec["features"]}:
            raise BuildError("E_SPEC", None, f"--until: spec'te {until!r} id'li feature yok")
        tid = constants.SW["swInputDimValOnCreate"]
        old = self.sw.GetUserPreferenceToggle(tid)
        try:
            self.sw.SetUserPreferenceToggle(tid, False)
            self._step("document", self._document)
            self._step("parameters", self._parameters)
            for f in self.spec["features"]:
                self._step(f["id"], lambda f=f: self._feature(f))
                if f["id"] == until:
                    break
            if self.spec.get("material") or self.spec["part"].get("number") or self.spec["part"].get("description"):
                self._step("material", self._material)   # 1.5: material + part properties (probe_15)
            self._step("final_rebuild", self._final_rebuild)
        finally:
            self.sw.SetUserPreferenceToggle(tid, old)
        return self.summary()

    def _step(self, name, fn):
        t0 = time.perf_counter()
        try:
            info = fn() or {}
        except BuildError:
            raise
        except (sketcher.SketchError, features.FeatureError, material.MaterialError) as e:
            raise BuildError(e.code, name, str(e), self.last_ok, traceback.format_exc()) from e
        except Exception as e:  # noqa: BLE001  (COM errors and anything unexpected)
            raise BuildError("E_SW_API", name, f"{type(e).__name__}: {e}", self.last_ok, traceback.format_exc()) from e
        self.steps.append(dict({"step": name}, **info, t_s=round(time.perf_counter() - t0, 3)))
        self.last_ok = name

    def _material(self):
        self.material = material.apply(self.model, self.spec)
        return {"material": self.material}

    def _document(self):
        self.model, self.title = session.new_part(self.sw)
        self.eq = com.flag(self.model.GetEquationMgr(), "Add2", "EvaluateAll", "GetCount")
        return {"title": self.title, "units": "MMGS"}

    def _add_equation(self, text, owner):
        i = self.eq.Add2(-1, text, True)
        if i is None or i < 0:
            raise BuildError("E_CAD_PARAM", owner, f"denklem eklenemedi: {text}", self.last_ok)
        return i

    def _parameters(self):
        pending = list(self.spec["variables"])
        added = set()
        while pending:   # derived variables after the variables they use
            ready = [v for v in pending if "expr" not in v or set(sx.names(v["expr"])) <= added]
            if not ready:
                raise BuildError("E_SPEC", "parameters", f"türetilmiş değişkenler çözülemedi: {[v['name'] for v in pending]}")
            for v in ready:
                text = swx.variable_equation(v)
                self._add_equation(text, v["name"])
                added.add(v["name"])
                pending.remove(v)
        self.eq.EvaluateAll()
        for v in self.spec["variables"]:
            i = measure._equation_index(self.eq, v["name"])
            got, want = self.eq.Value(i), self.values[v["name"]]
            ok = math.isclose(got, want, rel_tol=1e-12, abs_tol=1e-9)
            self.parameters.append({"name": v["name"], "expression": self.eq.Equation(i).split("=", 1)[1].strip(),
                                    "unit": v["unit"], "value": round(got, 9), "spec_value": round(want, 9), "ok": ok,
                                    "source": v["source"]})
            if not ok:
                raise BuildError("E_PARAM_VALUE", v["name"], f"SolidWorks {got} != spec {want}", self.last_ok)
        return {"count": len(self.parameters)}

    # -- binding -------------------------------------------------------------------------------------------
    def _bind(self, feat, binds, defaults=None):
        """binds: [(prefix 'D1@', rhs, expected[, unit])] of the feature's own dimensions -> equations, each checked
        against the expected value after solving; defaults: {prefix: (role, SI default)} kept unbound."""
        names = {n for _, n in session.dimensions(feat)}
        full = lambda prefix: prefix + feat.Name if prefix.endswith("@") else prefix  # noqa: E731
        for entry in binds:
            prefix, rhs, expected = entry[:3]
            unit = entry[3] if len(entry) > 3 else "mm"
            name = full(prefix)
            if name not in names:
                raise BuildError("E_SW_DIMENSION", feat.Name, f"{name} ölçüsü yok (var: {sorted(names)})", self.last_ok)
            self._add_equation(swx.dimension_equation(name, rhs), feat.Name)
            self.bound[name] = rhs
            sv = self.model.Parameter(name).SystemValue
            got = sv if unit == "adet" else units.rad_to_deg(sv) if unit == "deg" else units.m_to_mm(sv)
            if not math.isclose(got, expected, rel_tol=1e-9, abs_tol=1e-6):
                raise BuildError("E_PARAM_VALUE", feat.Name, f"{name} = {got} ≠ beklenen {expected} ({rhs})", self.last_ok)
        for prefix, (role, default) in (defaults or {}).items():
            self.roles[full(prefix)] = (role, default, feat.Name)

    def _bind_sketch(self, sb, feat=None):
        for dd, rhs, expected in sb.dims:
            name = "@".join(com.flag(dd, "GetDimension2").GetDimension2(0).FullName.split("@")[:2])
            self._bind_name(name, rhs, expected)
        if feat is None or not sb.auto_dims:
            return
        # dimensions SolidWorks added itself (sketch fillet radius): matched to the spec by value, one to one
        free = [(n, units.m_to_mm(d.SystemValue)) for d, n in session.dimensions(feat) if n not in self.bound]
        for expected, rhs in sb.auto_dims:
            hit = next((n for n, v in free if math.isclose(v, expected, rel_tol=1e-9, abs_tol=1e-6)), None)
            if hit is None:
                raise BuildError("E_SW_DIMENSION", feat.Name, f"{expected} mm otomatik ölçüsü yok (boşta: {free})",
                                 self.last_ok)
            free = [(n, v) for n, v in free if n != hit]
            self._bind_name(hit, rhs, expected)

    def _bind_name(self, name, rhs, expected):
        self._add_equation(swx.dimension_equation(name, rhs), name)
        self.bound[name] = rhs
        got = units.m_to_mm(self.model.Parameter(name).SystemValue)
        if not math.isclose(got, expected, rel_tol=1e-9, abs_tol=1e-6):
            raise BuildError("E_PARAM_VALUE", name, f"{name} = {got} mm ≠ beklenen {expected} ({rhs})", self.last_ok)

    # -- features ------------------------------------------------------------------------------------------
    def _feature(self, f):
        handler = {"sketch": self._sketch, "extrude": self._extrude, "revolve": self._revolve, "hole": self._hole,
                   "sweep": self._sweep, "draft": self._draft, "rib": self._rib, "loft": self._loft,
                   "pattern_rectangular": self._pattern, "pattern_circular": self._pattern, "mirror": self._mirror,
                   "shell": self._shell, "fillet": self._edge_finish, "chamfer": self._edge_finish}.get(f["type"])
        if handler is None:
            raise BuildError("E_NOT_IMPLEMENTED", f["id"], f"SolidWorks builder'da henüz yok: {f['type']}", self.last_ok)
        return handler(f)

    def _plane(self, owner, plane_spec, plane_name):
        # the body is read fresh: a body object kept across rebuilds goes stale (no faces; probe_10)
        bodies = measure.bodies(self.model) if self.body is not None else []
        return sketcher.resolve_plane(self.model, bodies[0] if bodies else None, plane_spec, self.evaluate, plane_name,
                                      lambda feat, binds: self._bind(feat, binds), self._axis)

    def _open_sketch(self, plane):
        plane.select(self.model)
        sm = com.flag(self.model.SketchManager, "InsertSketch")
        sm.InsertSketch(True)
        sk = sm.ActiveSketch
        if sk is None:
            raise BuildError("E_SKETCH_FAILED", None, "sketch açılamadı", self.last_ok)
        return sm, sk

    def _check_status(self, name, sb):
        status = sb.status()
        if status != constants.SW["swFullyConstrained"]:
            raise BuildError(MAX_STATUS.get(status, "E_SKETCH_STATUS"), name,
                             f"sketch tam tanımlı değil (durum {status}, {sb.stats})", self.last_ok)

    def _rename(self, feat, name):
        feat.Name = name
        if feat.Name != name:
            raise BuildError("E_NAME_COLLISION", name, f"ad verilemedi (SolidWorks adı {feat.Name})", self.last_ok)

    def _sketch(self, f):
        name = f["id"]
        if any(e["type"] not in ("rectangle_center", "rectangle_corner", "circle", "polyline_closed", "slot",
                                 "profile", "polygon", "fixed_loop", "airfoil", "section", "point")
               for e in f["entities"]):
            kinds = sorted({e["type"] for e in f["entities"]})
            raise BuildError("E_NOT_IMPLEMENTED", name, f"SolidWorks builder'da henüz yok: sketch öğeleri {kinds}",
                             self.last_ok)
        plane = self._plane(name, f["plane"], f"{name}_Duzlem")
        sm, sk = self._open_sketch(plane)
        sb = sketcher.SketchBuilder(self.sw, self.model, sk, plane, self.evaluate)
        sb.fixed = self.spec.get("fixed_geometry", {})
        sb.native_ellipse = name not in sketcher.sec.loft_sketches(self.spec)   # 11-29: loft sections stay splines
        sm.AddToDB = True
        try:
            for ent in f["entities"]:
                sb.entity(ent)
        finally:
            sm.AddToDB = False
        self._check_status(name, sb)
        sm.InsertSketch(True)
        feat = session.last_feature(self.model)
        if feat.GetTypeName2() != "ProfileFeature":
            raise BuildError("E_SKETCH_FAILED", name, f"son feature sketch değil ({feat.GetTypeName2()})", self.last_ok)
        self._rename(feat, name)
        self._bind_sketch(sb, feat)
        self.sketches[name] = feat
        self.sketch_feats[name] = (feat, sb.normal_sign)
        self.planes[name] = plane
        self.mirrored[name] = sb.mirrored
        return dict({"sketch": name, "plane": plane.describe(), "axes": sb.axes, "normal_sign": sb.normal_sign,
                     "fully_constrained": True}, **sb.stats, **({"face_method": plane.face_method}
                                                                 if plane.face_method else {}))

    def _extrude(self, f):
        feat, normal_sign = self.sketch_feats[f["sketch"]]
        face = side = None
        if f["extent"]["type"] == "to_face":   # 1.4: one face of the (fresh) body through the point; side from the point
            point = [self.evaluate(e) for e in f["extent"]["face"]["point"]]
            face = sketcher.single_face(measure.bodies(self.model)[0], point, None, f["id"])
            plane = self.planes[f["sketch"]]
            along = sum((a - b) * n for a, b, n in zip(point, plane.model_mm(0.0, 0.0), plane.spec_normal))
            side = "normal" if along > 0 else "reverse"
        if "thin" in f:
            out = self._solid_done(f, *features.thin_extrude(self.model, f, feat, normal_sign, self.evaluate,
                                                             self._thin_type(f), face, side))
            out["thin_type"] = self._thin_type(f)
            return out
        return self._solid_done(f, *features.extrude(self.model, f, feat, normal_sign, self.evaluate, face, side))

    def _thin_type(self, f):
        """SolidWorks thin wall type for the spec side (probe_14, probe_17): closed profile outside 0 / inside 1 /
        mid 2 whatever the drawing direction; open chain 0 = right of travel in the SKETCH frame, so left / right swap
        when that frame is the mirror of the spec (u, v) frame."""
        ent = next(g for g in self.spec["features"] if g["id"] == f["sketch"])["entities"][0]
        side = f["thin"]["side"]
        if not pfl.is_open(ent):
            return {"outside": 0, "inside": 1, "mid": 2}[side]
        if side == "mid":
            return 2
        return 0 if (side == "right") != self.mirrored[f["sketch"]] else 1

    def _sweep(self, f):
        """1.6: profile sketch (mark 1) along the path sketch's open chain (mark 4)."""
        return self._solid_done(f, *features.sweep(self.model, f, self.sketch_feats[f["profile"]][0],
                                                   self.sketch_feats[f["path"]][0]))

    def _draft(self, f):
        """1.6: faces by point + outward normal (fresh body), neutral plane resolved like a sketch plane."""
        body = measure.bodies(self.model)[0]
        faces = [sketcher.single_face(body, [self.evaluate(e) for e in fc["point"]], fc["normal"], f["id"])
                 for fc in f["faces"]]
        plane = self._plane(f["id"], f["neutral"], f"{f['id']}_Notr_Duzlem")
        out = self._solid_done(f, *features.draft(self.model, f, faces, plane, self.evaluate))
        out["faces"] = len(faces)
        return out

    def _rib(self, f):
        """1.6: a wrong material side adds nothing (probe_20): the volume must grow, else the rib is deleted and
        built with the other side."""
        before = sum(measure.volume_mm3(b) for b in measure.bodies(self.model))
        sketch = self.sketch_feats[f["sketch"]][0]
        for reverse in (False, True):
            feat, binds, defaults = features.rib(self.model, f, sketch, self.evaluate, reverse)
            if feat is None:
                continue
            self.model.ForceRebuild3(False)
            after = sum(measure.volume_mm3(b) for b in measure.bodies(self.model))
            if after > before + 1e-6:
                out = self._solid_done(f, feat, binds, defaults)
                out["material_reversed"] = reverse
                return out
            self.model.ClearSelection2(True)
            feat.Select2(False, 0)
            com.flag(self.model, "EditDelete").EditDelete()
        raise BuildError("E_FEATURE_FAILED", f["id"], "rib iki malzeme yönünde de gövdeye bir şey eklemedi", self.last_ok)

    def _shell(self, f):
        body = measure.bodies(self.model)[0]
        faces = [sketcher.single_face(body, [self.evaluate(e) for e in rf["point"]], rf["normal"], f["id"])
                 for rf in f.get("remove_faces", [])]
        out = self._solid_done(f, *features.shell(self.model, f, faces, self.evaluate))
        if f.get("method") == "inner_loft":
            # A.2 (probe_24): SolidWorks' own shell works on multi-section spline lofts where Fusion's failed, so
            # inner_loft is built as a closed shell (thickness normal to the surface, Fusion: in the section plane)
            out["method"] = "solidworks_shell"
        return out

    def _loft(self, f):
        missing = [s for s in f["sections"] if s not in self.sketch_feats]
        if missing:
            raise BuildError("E_REF_UNKNOWN", f["id"], f"loft kesiti bulunamadı: {missing}", self.last_ok)
        picks = [self._section_start(s) for s in f["sections"]]
        return self._solid_done(f, *features.loft(self.model, f, [self.sketch_feats[s][0] for s in f["sections"]],
                                                  picks))

    def _section_start(self, sketch_id):
        """Model point (mm) where a loft section's closed spline starts (1.3 section: the profile's first point, top
        centre; 1.2 airfoil: its first point), or None for other sections."""
        ent = next(g for g in self.spec["features"] if g["id"] == sketch_id)["entities"][0]
        plane = self.planes[sketch_id]
        if ent["type"] == "section":
            unit = sketcher.sec.resolve(ent["profile"], self.spec.get("fixed_geometry", {}).get("sections", {}))
            cu, cv = (self.evaluate(e) for e in ent["center"])
            return plane.model_mm(cu + self.evaluate(ent["width"]) * unit[0][0],
                                  cv + self.evaluate(ent["height"]) * unit[0][1])
        if ent["type"] == "airfoil":
            x, y = sketcher.af.profile_points(self.spec["fixed_geometry"]["profiles"][ent["profile"]])[0]
            c = self.evaluate(ent["chord"])
            return plane.model_mm(self.evaluate(ent["leading_edge"][0]) + c * x,
                                  self.evaluate(ent["leading_edge"][1]) + c * y)
        if ent["type"] == "point":
            return plane.model_mm(*(self.evaluate(e) for e in ent["at"]))
        return None

    def _axis(self, letter):
        if letter not in self.axes:
            self.axes[letter] = features.reference_axis(self.model, letter, f"Eksen_{letter}")
        return self.axes[letter]

    def _revolve(self, f):
        feat, _ = self.sketch_feats[f["sketch"]]
        thin = self._thin_type(f) if "thin" in f else None
        axis = self._axis(f["axis"])   # created before selecting: a new reference axis drops the selection
        out = self._solid_done(f, *features.revolve(self.model, f, feat, axis, self.evaluate, thin))
        if thin is not None:
            out["thin_type"] = thin
        return out

    def _hole(self, f):
        hid = f["id"]
        fixed = f["positions"]["fixed_points"] if isinstance(f["positions"], dict) else None   # 1.1 (A.1)
        plane = self._plane(hid, f["plane"], f"{hid}_Sketch_Duzlem")
        diameter = self.evaluate(f["diameter"])
        kind = features.hole_wizard_kind(f, diameter)
        if kind is None:
            return self._cut_hole(f, plane, diameter)
        plane = self._wizard_face(f, plane)
        feat = features.hole_wizard(self.model, f, plane, diameter, kind, self.evaluate)
        if feat is None:
            raise BuildError("E_FEATURE_FAILED", hid, f"Hole Wizard deliği oluşturulamadı (None; boyut {kind[2]!r})",
                             self.last_ok)
        feat = session.feature(feat)
        self._rename(feat, hid)
        subs = features.sub_features(feat)
        profile = [s for s in subs if session.dimensions(s)]
        placement = [s for s in subs if not session.dimensions(s)]
        if len(profile) != 1 or len(placement) != 1:
            raise BuildError("E_SW_HOLE", hid, f"Hole Wizard alt sketch'leri beklenmedik: {[s.Name for s in subs]}",
                             self.last_ok)
        profile, placement = profile[0], placement[0]
        self._rename(placement, f"{hid}_Sketch")
        self._rename(profile, f"{hid}_Profil")
        # positions: edit the placement sketch, move / add points, dimension them from the origin
        self.model.ClearSelection2(True)
        placement.Select2(False, 0)
        com.flag(self.model, "EditSketch").EditSketch()
        sm = com.flag(self.model.SketchManager, "InsertSketch")
        sk = com.flag(sm.ActiveSketch, "GetSketchPoints2")
        sb = sketcher.SketchBuilder(self.sw, self.model, sk, plane, self.evaluate)
        sb.fixed = self.spec.get("fixed_geometry", {})
        sm.AddToDB = True
        try:
            if fixed:
                sb.fixed_hole_points(list(sk.GetSketchPoints2() or []), fixed)
            else:
                for p, (u_e, u), (v_e, v) in sb.points(list(sk.GetSketchPoints2() or []), f["positions"]):
                    sb.place(p, "u", u_e, u)
                    sb.place(p, "v", v_e, v)
        finally:
            sm.AddToDB = False
        self._check_status(f"{hid}_Sketch", sb)
        sm.InsertSketch(True)
        self._bind_sketch(sb)
        self.sketches[f"{hid}_Sketch"] = placement
        names = [n for _, n in session.dimensions(profile)]
        binds, defaults = features.hole_binds(f, names, self.evaluate)
        for name, (role, default) in defaults.items():   # a blind hole's drill angle starts at 0 (probe_14): 118 deg
            if role == "HoleTipAngle":
                self.model.Parameter(name).SystemValue = default
        self._bind(profile, binds, defaults)
        out = self._solid_done(f, feat, [], {}, renamed=True)
        out.update({"method": "hole_wizard", "size": kind[2], "sketch": f"{hid}_Sketch", "plane": plane.describe(),
                    "axes": sb.axes, "points": len(f["positions"]), **sb.stats,
                    **({"face_method": plane.face_method} if plane.face_method else {})})
        return out

    def _wizard_face(self, f, plane):
        """Hole Wizard on a plane puts its first point at the plane's origin, which may lie outside the material
        (A.1, a DXF plate away from the origin: HoleWizard5 returns None). When a body face lies in the plane and
        contains the first hole position, the hole is placed on that face instead (face rules for the direction)."""
        if plane.kind == "face" or self.body is None:
            return plane
        if isinstance(f["positions"], dict):
            u, v = sketcher.SketchBuilder.fixed_points_of(self.spec, f["positions"]["fixed_points"])[0]
        else:
            u, v = (self.evaluate(e) for e in f["positions"][0])
        point = plane.model_mm(u, v)
        body = measure.bodies(self.model)[0]
        for sign in (1, -1):
            n = [sign * c for c in plane.spec_normal]
            for face in sketcher._faces_on(body, n, point):   # noqa: SLF001 (shared module helper)
                q = face.GetClosestPointOn(*(units.mm_to_m(c) for c in point))
                if q and math.dist([units.m_to_mm(c) for c in q[:3]], point) <= 1e-3:
                    return sketcher.Plane(plane.frame_name, plane.offset_mm, face, plane.spec_normal, "face",
                                          "wizard_face", outward_sign=sign)
        return plane

    def _cut_hole(self, f, plane, diameter):
        """A hole without a standard (Hole Wizard accepts only table sizes, probe_10): sketch <id>_Sketch with one
        circle per position (diameter bound to the spec expression), cut through all in the spec direction."""
        hid, name = f["id"], f"{f['id']}_Sketch"
        sm, sk = self._open_sketch(plane)
        sb = sketcher.SketchBuilder(self.sw, self.model, sk, plane, self.evaluate)
        sb.fixed = self.spec.get("fixed_geometry", {})
        sm.AddToDB = True
        try:
            if isinstance(f["positions"], dict):   # 1.1: fixed centres (A.1)
                for u, v in sb.fixed_point_list(f["positions"]["fixed_points"]):
                    sb.fixed_circle(u, v, f["diameter"])
            else:
                for u_e, v_e in f["positions"]:
                    sb.circle({"center": [u_e, v_e], "diameter": f["diameter"]})
        finally:
            sm.AddToDB = False
        self._check_status(name, sb)
        sm.InsertSketch(True)
        feat = session.last_feature(self.model)
        self._rename(feat, name)
        self._bind_sketch(sb)
        self.sketches[name] = feat
        cut = {"id": hid, "operation": "cut", "extent": {"type": "through_all", "direction": f["direction"]}}
        out = self._solid_done(f, *features.extrude(self.model, cut, feat, sb.normal_sign, self.evaluate))
        out.update({"method": "cut", "diameter_mm": diameter, "sketch": name, "plane": plane.describe(), "axes": sb.axes,
                    "points": len(f["positions"]), **sb.stats,
                    **({"face_method": plane.face_method} if plane.face_method else {})})
        return out

    def _seeds(self, f):
        missing = [i for i in f["features"] if i not in self.objects]
        if missing:
            raise BuildError("E_REF_UNKNOWN", f["id"], f"desenlenecek feature bulunamadı: {missing}", self.last_ok)
        return [self.objects[i] for i in f["features"]]

    def _pattern(self, f):
        fn = features.pattern_rectangular if f["type"] == "pattern_rectangular" else features.pattern_circular
        return self._solid_done(f, *fn(self.model, f, self._seeds(f), self._axis, self.evaluate))

    def _mirror(self, f):
        return self._solid_done(f, *features.mirror(self.model, self._seeds(f), session.origin_plane(self.model, f["plane"])))

    def _edge_finish(self, f):
        points = [[self.evaluate(c) for c in p] for p in f["edges"]["points"]]
        info = features.edges_by_points(self.model, points, f["edges"]["expect_count"], f["id"])
        fn = features.fillet if f["type"] == "fillet" else features.chamfer
        out = self._solid_done(f, *fn(self.model, f, self.evaluate))
        out["edges"] = info
        return out

    # -- checks ------------------------------------------------------------------------------------------
    def _solid_done(self, f, feat, binds, defaults, renamed=False):
        if feat is None:
            raise BuildError("E_FEATURE_FAILED", f["id"], "feature oluşturulamadı (None)", self.last_ok)
        feat = session.feature(feat)
        if not renamed:
            self._rename(feat, f["id"])
        self._bind(feat, binds, defaults)
        self._rebuild_check(f["id"])
        self.objects[f["id"]] = feat
        bodies = measure.bodies(self.model)
        if len(bodies) != 1:
            raise BuildError("E_BODY_COUNT", f["id"], f"tek gövde bekleniyor, {len(bodies)} gövde var: feature mevcut gövdeye değmiyor (onu bağlayan feature'dan sonra sırala)", self.last_ok)
        if f.get("operation") == "new_body":
            self.body = bodies[0]
        return {"name": feat.Name, "type": feat.GetTypeName2(), "bodies": len(bodies)}

    def _rebuild_check(self, name):
        self.eq.EvaluateAll()
        if not self.model.EditRebuild3():
            raise BuildError("E_REBUILD", name, "EditRebuild3 başarısız", self.last_ok)
        n = session.whats_wrong_count(self.model)
        if n:
            raise BuildError("E_FEATURE_HEALTH", name, f"What's Wrong listesinde {n} öğe var", self.last_ok)

    def _final_rebuild(self):
        self.model.ForceRebuild3(False)
        n = session.whats_wrong_count(self.model)
        if n:
            raise BuildError("E_TIMELINE_HEALTH", "final_rebuild", f"What's Wrong listesinde {n} öğe var", self.last_ok)
        return {"timeline": [t["name"] for t in self.timeline()]}

    # -- records -------------------------------------------------------------------------------------------
    def timeline(self):
        """User features after the origin, in tree order (the template's planes / origin / folders excluded)."""
        if self.model is None:
            return []
        out, seen = [], False
        for f in session.features(self.model):
            if f.GetTypeName2() == "OriginProfileFeature":
                seen = True
                continue
            if seen:
                out.append({"name": f.Name, "type": f.GetTypeName2(), "health": "ok"})
        healthy = session.whats_wrong_count(self.model) == 0
        if not healthy:
            for t in out:
                t["health"] = "unknown (What's Wrong listesi dolu)"
        return out

    def _all_features(self):
        out = []
        for f in session.features(self.model):
            out.append(f)
            out += features.sub_features(f)
        return out

    def model_parameters(self):
        """Every dimension of every feature (each once), with the equation that drives it."""
        if self.model is None:
            return []
        out, seen = [], set()
        for f in self._all_features():
            for d, name in session.dimensions(f):
                if name in seen:
                    continue
                seen.add(name)
                role = self.roles.get(name, (None, None, None))[0]
                out.append({"name": name, "expression": self.bound.get(name, repr(d.SystemValue)),
                            "role": role or "dimension", "value": d.SystemValue, "created_by": f.Name})
        return out

    def equation_lhs(self):
        return {m.group(1) for i in range(self.eq.GetCount()) if (m := _EQ_LHS.match(self.eq.Equation(i)))}

    def unbound_model_parameters(self):
        """Builder rule 1 (no bare numbers): (unbound, sw_defaults). A dimension is bound if an equation drives it,
        accepted unbound if it is 0 or a SW_DEFAULTS setting at its default value."""
        driven = self.equation_lhs() if self.eq is not None else set()
        unbound, defaults = [], []
        for p in self.model_parameters():
            if p["name"] in driven or abs(p["value"]) <= 1e-12:
                continue
            role, default, _ = self.roles.get(p["name"], (None, None, None))
            if role in SW_DEFAULTS and (default is None or math.isclose(p["value"], default, abs_tol=1e-9)):
                defaults.append(dict(p, note=SW_DEFAULTS[role]))
            else:
                unbound.append(p)
        return unbound, defaults

    @staticmethod
    def _fully_constrained(sketch_feat):
        sk = com.flag(sketch_feat.GetSpecificFeature2(), "GetConstrainedStatus")
        return sk.GetConstrainedStatus() == constants.SW["swFullyConstrained"]

    def summary(self):
        tl = self.timeline()
        return {"part": self.part, "parameters": self.parameters, "steps": self.steps, "last_ok": self.last_ok,
                "timeline": tl, "timeline_healthy": bool(tl) and all(t["health"] == "ok" for t in tl),
                "sketches_fully_constrained": {k: self._fully_constrained(f) for k, f in self.sketches.items()},
                "model_parameters": self.model_parameters(), "document": self.title, "material": self.material}
