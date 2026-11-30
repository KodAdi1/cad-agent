"""Builds a part_spec from scratch in a new owned Fusion document. Runs inside Fusion.

The spec must already be validated in the venv (specs.validator needs jsonschema, which Fusion lacks).
Order: user parameters (one per spec variable, derived ones as expressions) -> features in spec order.
After every step: returned object exists, health is OK, sketches are fully constrained; otherwise stop with
BuildError (code, feature, message, last successful step). The document stays open for inspection.
Names: feature/sketch name = spec id; offset plane = <sketch id>_Duzlem; body = part name.
"""
import math
import re
import time
import traceback

import adsk.core
import adsk.fusion

from fusion import expr as fx
from fusion import features
from fusion import frames
from fusion import material
from fusion import session
from fusion import sketcher
from fusion import units
from specs import expressions as sx
from specs import geometry
from specs import profiles as pfl

HEALTHY = adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
# Settings Fusion creates as model parameters that are not part dimensions (role -> default internal value).
# Only these may stay unbound, and only at the default; any other unbound parameter fails the build check.
FUSION_DEFAULTS = {
    "TaperAngle": 0.0,      # extrude draft
    "TangencyWeight": 1.0,  # fillet curvature weight (cepli_blok, 2.3)
    # drill point; no geometric effect on through_all holes (taban_plaka, 2.4); a blind hole without spec
    # tip_angle keeps this default (1.5), a spec tip_angle is bound to a variable
    "TipAngle": units.deg_to_rad(118.0),
    # circular pattern without spec 'angle' = full turn (flans, 2.5)
    "TotalAngle": units.deg_to_rad(360.0),
    # revolve without spec 'angle' = full turn (kademeli_mil, 2.6); a spec angle is bound to a variable instead
    "AlongAngle": units.deg_to_rad(360.0),
    # loft point-tangent end condition weight, unitless; the builder sets 1.0 (govde_valid, Faz 8.4)
    "End Weight": 1.0,
}
# Sweep: the fraction of the path swept, 1 = the whole path. Fusion names it AlongDistance when the path runs away
# from the profile (boru_dirsek, C.2b 11-28) and AgainstDistance when the path's own direction runs towards it
# (onizleme_deneme Dikme, 11-29). Extrudes use the same roles for distances (10 mm = 1.0 cm), so sweeps only.
SWEEP_DEFAULTS = {"AlongDistance": 1.0, "AgainstDistance": 1.0}


class BuildError(Exception):
    def __init__(self, code, feature, message, last_ok=None, tb=None):
        super().__init__(message)
        self.code, self.feature, self.message, self.last_ok, self.tb = code, feature, message, last_ok, tb

    def to_dict(self):
        return {"code": self.code, "feature": self.feature, "message": self.message,
                "last_ok": self.last_ok, "traceback": self.tb}


def display_value(param, unit):
    """Fusion parameter value (cm / rad / unitless) -> spec units (mm / deg / adet)."""
    if unit == "mm":
        return units.cm_to_mm(param.value)
    if unit == "deg":
        return units.rad_to_deg(param.value)
    return param.value


class Builder:
    def __init__(self, ctx, spec):
        self.ctx = ctx
        self.spec = spec
        self.part = spec["part"]["name"]
        self.values, errors = sx.resolve_variables(spec["variables"])
        if errors:
            raise BuildError("E_SPEC", None, "; ".join(f"{e.name}: {e}" for e in errors))
        self.units = {v["name"]: v["unit"] for v in spec["variables"]}
        self.doc = self.design = self.root = self.body = None
        self.sketches = {}   # id -> (Sketch, PlaneFrame, SketchBuilder)
        self.objects = {}    # id -> Fusion feature
        self.steps = []      # one entry per completed step
        self.parameters = []
        self.material = None   # 1.5 material record (fusion/material.apply)
        self.last_ok = None

    def evaluate(self, expr):
        return sx.evaluate(expr, self.values)

    # -- steps -----------------------------------------------------------------------------------------
    def run(self, until=None):
        """until: stop after this feature id (debugging; the document stays open, nothing is verified)."""
        if until is not None and until not in {f["id"] for f in self.spec["features"]}:
            raise BuildError("E_SPEC", None, f"--until: spec'te {until!r} id'li feature yok")
        self._step("document", self._document)
        self._step("parameters", self._parameters)
        for f in self.spec["features"]:
            self._step(f["id"], lambda f=f: self._feature(f))
            if f["id"] == until:
                break
        if self.spec.get("material") or self.spec["part"].get("number") or self.spec["part"].get("description"):
            self._step("material", self._material)   # 1.5: library material by name + part properties
        self._step("final_compute", self._final_compute)
        return self.summary()

    def _step(self, name, fn):
        t0 = time.perf_counter()
        try:
            info = fn() or {}
        except BuildError:
            raise
        except (frames.FrameError, sketcher.SketchError, features.FeatureError) as e:
            raise BuildError(e.code, name, str(e), self.last_ok, traceback.format_exc()) from e
        except Exception as e:
            raise BuildError("E_FUSION_API", name, f"{type(e).__name__}: {e}", self.last_ok,
                             traceback.format_exc()) from e
        self.steps.append(dict({"step": name}, **info, t_s=round(time.perf_counter() - t0, 3)))
        self.last_ok = name

    def _material(self):
        if self.body is None:
            raise BuildError("E_FIRST_BODY", "material", "malzeme için önce bir gövde gerekli", self.last_ok)
        self.material = material.apply(self.ctx.app, self.design, self.root.bRepBodies.item(0), self.spec)
        return {"material": self.material}

    def _document(self):
        self.doc, self.design = session.new_owned_design(self.ctx, self.part)
        self.root = self.design.rootComponent
        return {"documents_open": self.ctx.app.documents.count}

    def _parameters(self):
        up = self.design.userParameters
        pending = list(self.spec["variables"])
        while pending:  # derived variables after the variables they use (Fusion needs them to exist)
            ready = [v for v in pending if "expr" not in v or all(up.itemByName(n) for n in sx.names(v["expr"]))]
            if not ready:
                raise BuildError("E_SPEC", "parameters", f"türetilmiş değişkenler çözülemedi: {[v['name'] for v in pending]}")
            for v in ready:
                expression = fx.variable_expression(v)
                comment = v["source"] + (f": {v['note']}" if v.get("note") else "")
                try:
                    p = up.add(v["name"], adsk.core.ValueInput.createByString(expression), fx.FUSION_UNIT[v["unit"]], comment)
                except Exception as e:
                    raise BuildError("E_CAD_PARAM_NAME" if "name is not valid" in str(e) else "E_CAD_PARAM",
                                     v["name"], f"{expression!r}: {e}", self.last_ok) from e
                got, want = display_value(p, v["unit"]), self.values[v["name"]]
                ok = math.isclose(got, want, rel_tol=1e-12, abs_tol=1e-9)
                self.parameters.append({"name": v["name"], "expression": p.expression, "unit": v["unit"],
                                        "value": round(got, 9), "spec_value": round(want, 9), "ok": ok,
                                        "source": v["source"]})
                if not ok:
                    raise BuildError("E_PARAM_VALUE", v["name"], f"Fusion {got} != spec {want}", self.last_ok)
                pending.remove(v)
        return {"count": len(self.parameters)}

    def _feature(self, f):
        handler = {"sketch": self._sketch, "extrude": self._extrude, "revolve": self._revolve, "loft": self._loft,
                   "sweep": self._sweep, "draft": self._draft, "rib": self._rib,
                   "shell": self._shell, "hole": self._hole,
                   "pattern_rectangular": self._pattern_rectangular, "pattern_circular": self._pattern_circular,
                   "mirror": self._mirror,
                   "fillet": self._edge_finish, "chamfer": self._edge_finish}.get(f["type"])
        if handler is None:
            raise BuildError("E_NOT_IMPLEMENTED", f["id"], f"feature tipi henüz desteklenmiyor: {f['type']}", self.last_ok)
        return handler(f)

    def _new_sketch(self, owner_id, sketch_name, plane_spec):
        if sketch_name in self.sketches:
            raise BuildError("E_NAME_COLLISION", owner_id, f"sketch adı zaten kullanılıyor: {sketch_name}", self.last_ok)
        pf = frames.resolve_plane(self.root, self.body, plane_spec, self.evaluate, f"{sketch_name}_Duzlem")
        sk = frames.new_sketch(self.root, pf)
        if sk is None:
            raise BuildError("E_SKETCH_FAILED", owner_id, "sketch oluşturulamadı", self.last_ok)
        sk.name = sketch_name
        sb = sketcher.SketchBuilder(self.root, sk, pf, self.evaluate, self.spec.get("fixed_geometry"))
        self.sketches[sketch_name] = (sk, pf, sb)
        return sk, pf, sb

    def _close_sketch(self, sketch_name):
        sk, pf, sb = self.sketches[sketch_name]
        sb.require_fully_constrained()
        self._require_healthy(sketch_name, sk)
        info = {"sketch": sketch_name, "plane": pf.describe(), "axes": sb.axes,
                "fully_constrained": sk.isFullyConstrained, "profiles": sk.profiles.count}
        areas = self._profile_areas(sk)
        if areas is not None:
            info["profile_areas_mm2"] = areas
        info.update(sb.stats)
        if hasattr(pf, "face_method"):
            info["face_method"] = pf.face_method
        return info

    @staticmethod
    def _profile_areas(sk):
        """Section areas (mm²), compared with a known answer by compare_to_step; None for many profiles."""
        if not 0 < sk.profiles.count <= 20:
            return None
        return [round(units.cm2_to_mm2(sk.profiles.item(i).areaProperties(
            adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy).area), 6) for i in range(sk.profiles.count)]

    def _sketch(self, f):
        sk, pf, sb = self._new_sketch(f["id"], f["id"], f["plane"])
        sb.native_ellipse = f["id"] not in sketcher.sec.loft_sketches(self.spec)   # 11-29: loft sections stay splines
        for ent in f["entities"]:
            sb.entity(ent)
        info = self._close_sketch(f["id"])
        for anchor, factor in sb.scales:   # airfoil sections: exact scaled copies (probe_18)
            name = f"{f['id']}_Olcek"
            sc = features.scale_sketch(self.root, sk, anchor, factor)
            if sc is None:
                raise BuildError("E_FEATURE_FAILED", name, "ölçekleme feature'ı oluşturulamadı", self.last_ok)
            sc.name = name
            self._require_healthy(name, sc)
            info["scale"] = {"feature": name, "factor": sc.scaleFactor.expression}
            info["profile_areas_mm2"] = self._profile_areas(sk)
        return info

    def _hole(self, f):
        # Builder-added helper sketch: <hole id>_Sketch (and <hole id>_Sketch_Duzlem for an offset plane).
        name = f"{f['id']}_Sketch"
        sk, pf, sb = self._new_sketch(f["id"], name, f["plane"])
        if isinstance(f["positions"], dict):  # part_spec 1.1: fixed positions from a drawing
            points = sb.fixed_points(f["positions"]["fixed_points"])
        else:
            points = [sb.point(u, v) for u, v in f["positions"]]
        info = self._close_sketch(name)
        feat = features.hole(self.root, f, points, sb.axes["normal_sign"])
        out = self._solid_done(f, feat)
        out.update(info)
        return out

    def _seeds(self, f):
        missing = [i for i in f["features"] if i not in self.objects]
        if missing:
            raise BuildError("E_REF_UNKNOWN", f["id"], f"desenlenecek feature bulunamadı: {missing}", self.last_ok)
        return [self.objects[i] for i in f["features"]]

    def _pattern_rectangular(self, f):
        feat = features.pattern_rectangular(self.root, f, self._seeds(f))
        return self._solid_done(f, feat)

    def _pattern_circular(self, f):
        feat = features.pattern_circular(self.root, f, self._seeds(f))
        return self._solid_done(f, feat)

    def _mirror(self, f):
        feat = features.mirror(self.root, self._seeds(f), frames.origin_plane(self.root, f["plane"]))
        return self._solid_done(f, feat)

    def _extrude(self, f):
        sk, pf, sb = self.sketches[f["sketch"]]
        face = side = None
        if f["extent"]["type"] == "to_face":   # 1.4: one face of the body through the point; side from the point
            point = [self.evaluate(e) for e in f["extent"]["face"]["point"]]
            face = frames.single_face(self.root, self.body, point, None, f["id"])
            along = geometry.dot([a - b for a, b in zip(point, pf.model_mm(0.0, 0.0))], pf.spec_normal)
            side = "normal" if along > 0 else "reverse"
        if "thin" in f:
            return self._thin_extrude(f, sk, pf, sb, face, side)
        feat = features.extrude(self.root, f, sk, sb.axes["normal_sign"], max(1, sb.fixed_loops), face, side)
        return self._solid_done(f, feat)

    def _sketch_entity(self, sketch_id):
        return next(g for g in self.spec["features"] if g["id"] == sketch_id)["entities"][0]

    def _thin_extrude(self, f, sk, pf, sb, face, face_side):
        """1.5 thin extrude (probe_27): closed profile -> fixed wall location; open chain -> open profile, Side1
        then Side2 until a point half a wall on the spec side (left / right of travel) is inside the body."""
        ent, side = self._sketch_entity(f["sketch"]), f["thin"]["side"]
        if not pfl.is_open(ent):
            feat = features.extrude(self.root, f, sk, sb.axes["normal_sign"], 1, face, face_side,
                                    thin_location=features.THIN_CLOSED[side])
            return self._solid_done(f, feat)
        loop, _ = pfl.entity_loop(ent, self.evaluate)
        check = None
        if side == "mid":
            locations = [features.THIN_CLOSED["mid"]]
        else:
            t = self.evaluate(f["thin"]["thickness"])
            locations = list(features.THIN_OPEN)
            want = self._inside_point(f, pf, pfl.side_point(loop, (t if side == "left" else -t) / 2), face_side)
            other = self._inside_point(f, pf, pfl.side_point(loop, (-t if side == "left" else t) / 2), face_side)
            # decide on a point the body did not reach before this feature: the spec side must be filled, or the
            # other side must stay empty
            if not self._inside(want):
                check = (want, True)
            elif not self._inside(other):
                check = (other, False)
            else:
                raise BuildError("E_THIN_SIDE", f["id"], "ince cidarın iki tarafı da gövdenin içinde; taraf denetlenemez",
                                 self.last_ok)
        for loc in locations:
            profile = self.root.createOpenProfile(sb.chain[0], True)
            feat = features.extrude(self.root, f, sk, sb.axes["normal_sign"], 1, face, face_side, profile, loc)
            if feat is None or check is None or self._inside(check[0]) == check[1]:
                break
            feat.deleteMe()
            feat = None
        if feat is None and check is not None:
            raise BuildError("E_THIN_SIDE", f["id"], f"ince cidar {side} tarafına kurulamadı", self.last_ok)
        out = self._solid_done(f, feat)
        out["thin_location"] = session.enum_name(adsk.fusion.ThinExtrudeWallLocation, loc)
        return out

    def _sweep(self, f):
        """1.6: the profile sketch's profile along the path sketch's open chain (sketcher.chain, travel order)."""
        prof_sk = self.sketches[f["profile"]][0]
        chain = getattr(self.sketches[f["path"]][2], "chain", None)
        if not chain:
            raise BuildError("E_SWEEP_PATH", f["id"], f"{f['path']}: açık zincir bulunamadı", self.last_ok)
        return self._solid_done(f, features.sweep(self.root, f, prof_sk, chain))

    def _draft(self, f):
        """1.6: faces by point + outward normal; neutral plane resolved like a sketch plane (offset -> named
        construction plane <id>_Notr_Duzlem)."""
        if self.body is None:
            raise BuildError("E_FIRST_BODY", f["id"], "draft için önce bir gövde gerekli", self.last_ok)
        faces = [frames.single_face(self.root, self.body, [self.evaluate(e) for e in fc["point"]], fc["normal"], f["id"])
                 for fc in f["faces"]]
        pf = frames.resolve_plane(self.root, self.body, f["neutral"], self.evaluate, f"{f['id']}_Notr_Duzlem")
        feat, flip = features.draft(self.root, f, faces, pf.entity, geometry.AXIS_VEC[f["pull"]])
        out = self._solid_done(f, feat)
        out.update({"faces": len(faces), "direction_flipped": flip})
        return out

    def _rib(self, f):
        """1.6: the rib sketch's open chain on the body."""
        if self.body is None:
            raise BuildError("E_FIRST_BODY", f["id"], "rib için önce bir gövde gerekli", self.last_ok)
        chain = getattr(self.sketches[f["sketch"]][2], "chain", None)
        if not chain:
            raise BuildError("E_RIB", f["id"], f"{f['sketch']}: açık zincir bulunamadı", self.last_ok)
        return self._solid_done(f, features.rib(self.root, f, chain, self.root.bRepBodies.item(0)))

    def _inside(self, point):
        if self.root.bRepBodies.count == 0:
            return False
        state = self.root.bRepBodies.item(0).pointContainment(point)
        return state == adsk.fusion.PointContainment.PointInsidePointContainment

    def _inside_point(self, f, pf, uv, face_side):
        """Model point (cm) at sketch position uv and halfway along the extrude."""
        ext = f["extent"]
        if ext["type"] == "symmetric":
            along = 0.0
        elif ext["type"] == "to_face":
            point = [self.evaluate(e) for e in ext["face"]["point"]]
            along = geometry.dot([a - b for a, b in zip(point, pf.model_mm(0.0, 0.0))], pf.spec_normal) / 2
        else:
            d = self.evaluate(ext["distance"]) / 2
            along = d if ext.get("direction", "normal") == "normal" else -d
        mm = [c + along * n for c, n in zip(pf.model_mm(*uv), pf.spec_normal)]
        return adsk.core.Point3D.create(*(units.mm_to_cm(c) for c in mm))

    def _loft(self, f):
        missing = [s for s in f["sections"] if s not in self.sketches]
        if missing:
            raise BuildError("E_REF_UNKNOWN", f["id"], f"loft kesiti bulunamadı: {missing}", self.last_ok)
        sections = [(self.sketches[s][0], self.sketches[s][2].loft_point) for s in f["sections"]]
        return self._solid_done(f, features.loft(self.root, f, sections))

    def _shell(self, f):
        if self.body is None:
            raise BuildError("E_FIRST_BODY", f["id"], "kabuk için önce bir gövde gerekli", self.last_ok)
        if f.get("method") == "inner_loft":
            return self._inner_loft_shell(f)
        faces = [frames.single_face(self.root, self.body, [self.evaluate(e) for e in rf["point"]], rf["normal"], f["id"])
                 for rf in f.get("remove_faces", [])]   # 1.4 open shell: each point names exactly one planar face
        return self._solid_done(f, features.shell(self.root, self.body, f["thickness"], faces or None))

    def _inner_loft_shell(self, f):
        """Shell by an inner loft (Faz 8.5b; Fusion's shell failed on the 27-section fuselage for every thickness).
        For every section of the body loft a sketch <shell id>_<section id>: the outer spline projected and offset
        inward by the thickness (sketcher.inner_offset); a point end stays a point. The end sections move inward by
        the thickness along the loft axis. The inner loft (same end conditions) is cut from the body: wall
        thickness is measured in the section planes."""
        loft_f = next(g for g in reversed(self.spec["features"][:self.spec["features"].index(f)]) if g["type"] == "loft")
        t_e = f["thickness"]
        names = loft_f["sections"]
        specs = {g["id"]: g for g in self.spec["features"] if g["type"] == "sketch"}
        pos = [self.evaluate(specs[s]["plane"].get("distance", "0")) for s in names]
        sign = 1 if pos[-1] > pos[0] else -1
        sections = []
        for k, sid in enumerate(names):
            outer = specs[sid]
            plane = dict(outer["plane"])
            if k in (0, len(names) - 1):
                if plane["ref"] != "offset":
                    raise BuildError("E_NOT_IMPLEMENTED", f["id"], f"inner_loft: uç kesit {sid} bir öteleme düzleminde olmalı",
                                     self.last_ok)
                inward = sign if k == 0 else -sign
                plane["distance"] = f"({plane['distance']}) {'+' if inward > 0 else '-'} ({t_e})"
            name = f"{f['id']}_{sid}"
            sk, pf, sb = self._new_sketch(f["id"], name, plane)
            ent = outer["entities"][0]
            if ent["type"] == "point":
                sb.loft_point = sb.point(*ent["at"])
            else:
                sb.inner_offset(self.sketches[sid][0], ent["center"], t_e)
            self.steps.append(dict({"step": name}, **self._close_sketch(name)))
            sections.append((sk, sb.loft_point))
        cut = {"id": f["id"], "operation": "cut", "ends": loft_f.get("ends", {})}
        return self._solid_done(f, features.loft(self.root, cut, sections))

    def _revolve(self, f):
        sk, pf, sb = self.sketches[f["sketch"]]
        if "thin" not in f:
            return self._solid_done(f, features.revolve(self.root, f, sk))
        # 1.5 thin revolve: Fusion has no thin option (probe_27 E3); the wall is drawn in the sketch by an offset
        ent = self._sketch_entity(f["sketch"])
        if ent["type"] != "profile":
            raise BuildError("E_NOT_IMPLEMENTED", f["id"], "Fusion'da ince revolve yalnızca profile öğesiyle (offset için "
                             "eğri zinciri gerekli)", self.last_ok)
        loop, _ = pfl.entity_loop(ent, self.evaluate)
        profile = sb.thin_wall(loop, not pfl.is_open(ent), f["thin"]["thickness"], f["thin"]["side"])
        sb.require_fully_constrained()
        out = self._solid_done(f, features.revolve(self.root, f, sk, profile))
        out.update({"thin_offsets": sb.stats.get("offsets"), "offset_retry": sb.stats.get("offset_retry")})
        return out

    def _edge_finish(self, f):
        sel = f["edges"]
        points = [[self.evaluate(c) for c in p] for p in sel["points"]]
        edges, info = features.edges_by_points(self.root, points, sel["expect_count"], f["id"])
        if f["type"] == "fillet":
            feat = features.fillet(self.root, edges, f["radius"])
        else:
            feat = features.chamfer(self.root, edges, f["distance"])
        out = self._solid_done(f, feat)
        out["edges"] = info
        return out

    # -- checks ------------------------------------------------------------------------------------------
    def _solid_done(self, f, feat):
        if feat is None:
            raise BuildError("E_FEATURE_FAILED", f["id"], "feature oluşturulamadı (None)", self.last_ok)
        feat.name = f["id"]
        self._require_healthy(f["id"], feat)
        self.objects[f["id"]] = feat
        if f.get("operation") == "new_body":
            self.body = feat.bodies.item(0)
            self.body.name = self.part
        n = self.root.bRepBodies.count
        if n != 1:
            raise BuildError("E_BODY_COUNT", f["id"], f"tek gövde bekleniyor, {n} gövde var: feature mevcut gövdeye değmiyor (onu bağlayan feature'dan sonra sırala)", self.last_ok)
        return {"name": feat.name, "bodies": n}

    def _require_healthy(self, fid, obj):
        state = obj.healthState
        if state != HEALTHY:
            raise BuildError("E_FEATURE_HEALTH", fid,
                             f"{session.enum_name(adsk.fusion.FeatureHealthStates, state)}: {obj.errorOrWarningMessage}",
                             self.last_ok)

    def _final_compute(self):
        self.design.computeAll()
        tl = session.timeline_health(self.design)
        if not session.all_healthy(tl):
            bad = [t for t in tl if t["health"] != "HealthyFeatureHealthState"]
            raise BuildError("E_TIMELINE_HEALTH", "final_compute", f"sağlıksız timeline öğeleri: {bad}", self.last_ok)
        return {"timeline": [t["name"] for t in tl]}

    def model_parameters(self):
        """Every model parameter Fusion created (sketch dimensions, feature distances, taper angles...)."""
        out = []
        mps = self.design.rootComponent.modelParameters
        for i in range(mps.count):
            p = mps.item(i)
            created_by = p.createdBy
            out.append({"name": p.name, "expression": p.expression, "role": p.role, "value": p.value,
                        "created_by": getattr(created_by, "name", None) if created_by else None})
        return out

    def unbound_model_parameters(self):
        """Builder rule 1 (no bare numbers). Returns (unbound, fusion_defaults):
        unbound = model parameters that refer to no user parameter, are not 0 and are not a known Fusion default
        setting at its default value; fusion_defaults = the ones accepted because of FUSION_DEFAULTS (any feature)
        or SWEEP_DEFAULTS (sweep features only)."""
        user = {p["name"] for p in self.parameters}
        sweeps = {self.design.rootComponent.features.sweepFeatures.item(i).name
                  for i in range(self.design.rootComponent.features.sweepFeatures.count)}
        unbound, defaults = [], []
        for p in self.model_parameters():
            if user.intersection(_IDENTIFIER.findall(p["expression"])) or abs(p["value"]) <= 1e-12:
                continue
            known = dict(FUSION_DEFAULTS, **(SWEEP_DEFAULTS if p["created_by"] in sweeps else {}))
            if p["role"] in known and math.isclose(p["value"], known[p["role"]], abs_tol=1e-9):
                defaults.append(p)
            else:
                unbound.append(p)
        return unbound, defaults

    def summary(self):
        tl = session.timeline_health(self.design) if self.design else []
        return {"part": self.part, "parameters": self.parameters, "steps": self.steps, "last_ok": self.last_ok,
                "timeline": tl, "timeline_healthy": session.all_healthy(tl) if tl else False,
                "sketches_fully_constrained": {k: v[0].isFullyConstrained for k, v in self.sketches.items()},
                "model_parameters": self.model_parameters() if self.design else [], "material": self.material}
