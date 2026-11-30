"""part_spec validator: JSON Schema structure first, then semantic rules (docs/part-spec.md).

validate(spec) -> Report(errors, warnings, variables). Semantic checks run only on schema-valid specs.
"""
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from jsonschema import Draft202012Validator

from specs import expressions as ex
from specs import airfoil as af
from specs import geometry as geo
from specs import loops as lp
from specs import materials as mt
from specs import profiles as pf
from specs import sections as sec

SCHEMA_PATH = Path(__file__).with_name("part_spec.schema.json")

BODY_TYPES = {"extrude", "revolve", "loft", "sweep"}
FINISH_TYPES = {"fillet", "chamfer"}
SOLID_TYPES = BODY_TYPES | FINISH_TYPES | {"hole", "pattern_rectangular", "pattern_circular", "mirror", "shell", "draft",
                                           "rib"}
DRAFT_MAX_DEG = 89.0   # 1.6 draft / taper: 0 < |angle| < 89
NORMAL_INDEX = {"XY": 2, "XZ": 1, "YZ": 0}   # model axis along each origin plane's normal (+Z, +Y, +X)
ALONE_TYPES = {"airfoil": "airfoil", "section": "kesit (section)", "point": "nokta (point)"}
PATTERNABLE = {"extrude", "revolve", "hole"}
ORIGIN_PLANES = {"XY", "XZ", "YZ"}
# (u axis, v axis) of each origin plane frame; signs do not matter for the checks here.
PLANE_UV_AXES = {"XY": ("X", "Y"), "XZ": ("X", "Z"), "YZ": ("Z", "Y")}
NORMAL_TO_FRAME = {"X": "YZ", "Y": "XZ", "Z": "XY"}
# allowed variable units per field kind (names inside sin/cos/tan must always be deg)
UNITS_FOR_KIND = {"length": {"mm", "adet"}, "signed": {"mm", "adet"}, "position": {"mm", "adet"},
                  "angle": {"deg", "adet"}, "plane_angle": {"deg", "adet"}, "count": {"adet"}}
EPS = 1e-9


@dataclass
class Issue:
    code: str
    path: str
    message: str


@dataclass
class Report:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    variables: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.errors


def load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _path(parts):
    return "/".join(str(p) for p in parts) or "(kök)"


def validate(spec):
    schema = load_schema()
    name_pattern = schema["$defs"]["name"]["pattern"]
    report = Report()
    errors = sorted(Draft202012Validator(schema).iter_errors(spec), key=lambda e: [str(p) for p in e.absolute_path])
    for err in errors:
        is_name = err.validator == "pattern" and isinstance(err.schema, dict) and err.schema.get("pattern") == name_pattern
        report.errors.append(Issue("E_NAME_FORMAT" if is_name else "E_SCHEMA", _path(err.absolute_path), err.message))
    if not report.errors:
        _Semantic(spec, report).run()
    return report


class _Semantic:
    def __init__(self, spec, report):
        self.spec = spec
        self.report = report
        self.units = {v["name"]: v["unit"] for v in spec["variables"]}
        self.values = {}
        self.used = set()
        self.sketches = {}  # id -> {"frame", "origin_plane", "points2d"}
        self.sketch_used = set()
        fixed = spec.get("fixed_geometry", {})
        self.fixed_loops = fixed.get("loops", {})
        self.fixed_points = fixed.get("points", {})
        self.fixed_profiles = fixed.get("profiles", {})
        self.fixed_sections = fixed.get("sections", {})
        self.fixed_used = set()  # ("loops" | "points" | "profiles" | "sections", name)

    def err(self, code, path, message):
        self.report.errors.append(Issue(code, path, message))

    def warn(self, code, path, message):
        self.report.warnings.append(Issue(code, path, message))

    def run(self):
        self.check_names()
        self.resolve_variables()
        self.check_versions()
        self.check_fixed_geometry()
        self.check_material()
        self.check_features()
        self.check_checks()
        self.finish_warnings_and_table()

    # --- names and variables -------------------------------------------------------------------
    def check_names(self):
        seen = {}
        entries = [(f"variables/{i}/name", v["name"]) for i, v in enumerate(self.spec["variables"])]
        entries += [(f"features/{i}/id", f["id"]) for i, f in enumerate(self.spec["features"])]
        for path, name in entries:
            if name in seen:
                self.err("E_NAME_DUPLICATE", path, f"{name!r} adı {seen[name]} ile çakışıyor")
            else:
                seen[name] = path

    def resolve_variables(self):
        index = {v["name"]: i for i, v in enumerate(self.spec["variables"])}
        self.values, errors = ex.resolve_variables(self.spec["variables"])
        for e in errors:
            self.err(e.code, f"variables/{index[e.name]}/expr", str(e))

    # --- expression fields ---------------------------------------------------------------------
    def field(self, path, expr, kind):
        """kind: length (>0) | signed | position | angle (0<a<=360) | count (integer >=1) | free.
        Returns the evaluated value, or None if it cannot be evaluated."""
        try:
            outside, trig, ratio = ex.names_by_context(expr)
        except ex.ExprError as e:
            self.err(e.code, path, str(e))
            return None
        used = outside | trig | ratio
        self.used |= used
        unknown = sorted(used - set(self.units))
        if unknown:
            self.err("E_EXPR_UNKNOWN_VAR", path, f"{expr!r}: tanımsız değişken {unknown}")
            return None
        if kind != "free":
            bad = sorted([n for n in outside if self.units[n] not in UNITS_FOR_KIND[kind]] +
                         [n for n in trig if self.units[n] != "deg"])
            if bad:
                self.err("E_UNIT_MISMATCH", path,
                         f"{expr!r}: {kind} alanında uygun olmayan birim: " +
                         ", ".join(f"{n} [{self.units[n]}]" for n in bad))
        if any(n not in self.values for n in used):
            return None  # a variable failed to resolve; already reported
        try:
            value = ex.evaluate(expr, self.values)
        except ex.ExprError as e:
            self.err(e.code, path, str(e))
            return None
        if kind != "free" and not used and abs(value) > EPS:
            self.err("E_BARE_NUMBER", path, f"{expr!r}: çıplak sayı; bir değişkene bağlayın (yalnızca 0 serbest)")
        if kind == "length" and value <= EPS:
            self.err("E_NON_POSITIVE", path, f"{expr!r} = {value:g}: pozitif olmalı")
        elif kind == "count" and (value < 1 - EPS or abs(value - round(value)) > EPS):
            self.err("E_NON_POSITIVE", path, f"{expr!r} = {value:g}: 1 veya daha büyük tam sayı olmalı")
        elif kind == "angle" and not (EPS < value <= 360 + EPS):
            self.err("E_NON_POSITIVE", path, f"{expr!r} = {value:g}: 0 < açı <= 360 olmalı")
        elif kind == "plane_angle" and not (EPS < abs(value) < 180 - EPS):
            self.err("E_NON_POSITIVE", path, f"{expr!r} = {value:g}: düzlem açısı 0 < |açı| < 180 olmalı")
        return value

    def point(self, path, exprs, kind="position"):
        vals = [self.field(f"{path}/{i}", e, kind) for i, e in enumerate(exprs)]
        return None if any(v is None for v in vals) else vals

    def plane(self, path, plane):
        """Returns (frame, origin_plane_or_None, position): position = the plane's model coordinate along the
        frame's normal axis (None if it cannot be evaluated). Angled planes (1.4): frame is a text key
        'angled:<base>:<axis>:<angle>' and position None."""
        ref = plane["ref"]
        if ref in ORIGIN_PLANES:
            return ref, ref, 0.0
        if ref == "angled":
            a = self.field(f"{path}/angle", plane["angle"], "plane_angle")
            if plane["axis"] not in geo.PLANE_AXES[plane["base"]]:
                self.err("E_PLANE_AXIS", f"{path}/axis",
                         f"{plane['axis']} ekseni {plane['base']} düzleminde değil ({'/'.join(geo.PLANE_AXES[plane['base']])} olmalı)")
            return f"angled:{plane['base']}:{plane['axis']}:{a}", None, None
        if ref == "offset":
            d = self.field(f"{path}/distance", plane["distance"], "signed")
            return plane["base"], None, d
        frame = NORMAL_TO_FRAME[plane["normal"][1]]
        pt = self.point(f"{path}/point", plane["point"])
        return frame, None, (pt[NORMAL_INDEX[frame]] if pt else None)

    # --- 1.4 / 1.5 additions are gated by spec_version -----------------------------------------------
    def check_versions(self):
        have = tuple(int(x) for x in self.spec["spec_version"].split("."))
        found = []   # (path, what, needed version)
        for i, f in enumerate(self.spec["features"]):
            p = f"features/{i}"
            plane = f.get("plane")
            if isinstance(plane, dict) and plane.get("ref") == "angled":   # mirror's plane is a name
                found.append((f"{p}/plane", "eğik düzlem (angled)", "1.4"))
            for j, e in enumerate(f.get("entities", [])):
                if e["type"] in ("slot", "profile"):
                    found.append((f"{p}/entities/{j}", e["type"], "1.4"))
                if "corner_radius" in e:
                    found.append((f"{p}/entities/{j}/corner_radius", "corner_radius", "1.4"))
                if "closed" in e:
                    found.append((f"{p}/entities/{j}/closed", "açık profil (closed)", "1.5"))
            if f.get("extent", {}).get("type") == "to_face":
                found.append((f"{p}/extent", "to_face", "1.4"))
            if "remove_faces" in f:
                found.append((f"{p}/remove_faces", "remove_faces", "1.4"))
            if "thin" in f:
                found.append((f"{p}/thin", "ince cidar (thin)", "1.5"))
            if "counterbore" in f:
                found.append((f"{p}/counterbore", "kademeli delik (counterbore)", "1.5"))
            if "tip_angle" in f.get("depth", {}):
                found.append((f"{p}/depth/tip_angle", "uç açısı (tip_angle)", "1.5"))
            if "taper_angle" in f:
                found.append((f"{p}/taper_angle", "eğimli extrude (taper_angle)", "1.6"))
            if f.get("extent", {}).get("type") == "two_sides":
                found.append((f"{p}/extent", "iki yönlü extrude (two_sides)", "1.6"))
            if f["type"] in ("sweep", "draft", "rib"):
                found.append((p, f["type"], "1.6"))
        for path, what in (("material", "malzeme (material)"), ("part/number", "parça no (part.number)"),
                           ("checks/mass", "kütle kontrolü (checks.mass)")):
            node = self.spec
            for key in path.split("/"):
                node = node.get(key) if isinstance(node, dict) else None
            if node is not None:
                found.append((path, what, "1.5"))
        for path, what, need in found:
            if have < tuple(int(x) for x in need.split(".")):
                self.err("E_SPEC_VERSION", path, f"{what} en az spec_version {need} ile kullanılabilir")

    def check_material(self):
        """1.5: the material is assigned by name from the CAD library; a name missing from the Fusion catalog
        (specs/material_library/fusion.json) is only a warning (SolidWorks names are not listed there)."""
        m = self.spec.get("material")
        if not m:
            return
        name = mt.cad_name(m, "fusion")
        if mt.FUSION_NAMES and name not in mt.FUSION_NAMES:
            near = mt.suggest(name, mt.FUSION_NAMES)
            self.warn("W_MATERIAL_FUSION", "material/fusion",
                      f"{name!r} Fusion kütüphanesinde yok, Fusion'da atanmaz"
                      + (f" (yakın: {', '.join(near)}; 'fusion' alanına yazılabilir)" if near else ""))

    def loop_entity(self, ep, ent):
        """1.4 slot / profile / rounded rectangle: fields, then the shared loop (specs/profiles.py) and its problems.
        Returns bbox corner points or []."""
        t = ent["type"]
        ok, errors_before = True, len(self.report.errors)
        if t == "slot":
            ok &= self.point(f"{ep}/center", ent["center"]) is not None
            ok &= self.field(f"{ep}/length", ent["length"], "length") is not None
            ok &= self.field(f"{ep}/width", ent["width"], "length") is not None
        elif t == "profile":
            ok &= self.point(f"{ep}/start", ent["start"]) is not None
            for k, s in enumerate(ent["segments"]):
                ok &= self.point(f"{ep}/segments/{k}", s[1:3]) is not None
                if s[0] == "arc":
                    ok &= self.field(f"{ep}/segments/{k}/3", s[3], "length") is not None
        else:
            ok &= self.field(f"{ep}/corner_radius", ent["corner_radius"], "length") is not None
        if not ok or len(self.report.errors) > errors_before:   # e.g. a zero radius: no geometry from bad fields
            return []
        try:
            loop, problems = pf.entity_loop(ent, lambda e: ex.evaluate(e, self.values))
        except (ex.ExprError, ValueError, ZeroDivisionError):
            return []
        for code, index, message in problems:
            self.err(code, f"{ep}/segments/{index}" if index is not None else ep, message)
        if loop is None:
            return []
        u0, v0, u1, v1 = lp.bbox(loop)
        return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]

    # --- fixed geometry (1.1) --------------------------------------------------------------------
    def check_fixed_geometry(self):
        for name, loop in self.fixed_loops.items():
            for kind, index, message in lp.problems(loop):
                self.err("E_FIXED_LOOP", f"fixed_geometry/loops/{name}/segments/{index}", f"{name}: {message}")
        for name, points in self.fixed_profiles.items():
            for code, message in af.problems(points):
                self.err(code, f"fixed_geometry/profiles/{name}", f"{name}: {message}")
        for name, points in self.fixed_sections.items():
            for code, message in sec.problems(points):
                self.err(code, f"fixed_geometry/sections/{name}", f"{name}: {message}")

    def fixed_ref(self, path, kind, name):
        table = {"loops": self.fixed_loops, "points": self.fixed_points, "profiles": self.fixed_profiles,
                 "sections": self.fixed_sections}[kind]
        if name not in table:
            self.err("E_FIXED_REF", path, f"fixed_geometry.{kind} içinde {name!r} yok")
            return None
        self.fixed_used.add((kind, name))
        return table[name]

    # --- features ------------------------------------------------------------------------------
    def check_features(self):
        features = self.spec["features"]
        all_ids = {f["id"]: f for f in features}
        self.seen = {}
        has_body = False
        new_bodies = 0
        finish_started = False
        for i, f in enumerate(features):
            p, t = f"features/{i}", f["type"]
            self.has_body = has_body
            if t in FINISH_TYPES:
                finish_started = True
            elif finish_started:
                self.err("E_FINISH_ORDER", p, f"{f['id']} ({t}) fillet/pah'tan sonra gelemez; fillet ve pah en sonda olmalı")
            if t in BODY_TYPES:
                if not has_body and f["operation"] != "new_body":
                    self.err("E_FIRST_BODY", f"{p}/operation", f"ilk gövde feature'ı new_body olmalı, {f['operation']!r} değil")
                if f["operation"] == "new_body":
                    new_bodies += 1
                    if new_bodies > 1:
                        self.err("E_FIRST_BODY", f"{p}/operation", "yalnızca tek gövde desteklenir (MVP); join veya cut kullanın")
                has_body = True
            elif t in SOLID_TYPES and not has_body:
                self.err("E_FIRST_BODY", p, f"{f['id']} ({t}) için önce bir gövde (extrude/revolve/loft new_body) olmalı")
            getattr(self, f"f_{t}")(p, f, all_ids)
            self.seen[f["id"]] = f
        for sid in self.sketches:
            if sid not in self.sketch_used:
                self.warn("W_UNUSED_SKETCH", "features", f"{sid} hiçbir feature tarafından kullanılmıyor")

    def ref(self, path, name, all_ids, allowed_types):
        if name not in all_ids:
            self.err("E_REF_UNKNOWN", path, f"{name!r} adında feature yok")
            return None
        if name not in self.seen:
            self.err("E_REF_ORDER", path, f"{name!r} bu feature'dan sonra tanımlanmış; önce gelmeli")
            return None
        target = all_ids[name]
        if target["type"] not in allowed_types:
            self.err("E_REF_TYPE", path, f"{name!r} tipi {target['type']!r}; beklenen: {sorted(allowed_types)}")
            return None
        return target

    def f_sketch(self, p, f, all_ids):
        frame, origin, pos = self.plane(f"{p}/plane", f["plane"])
        pts = []
        kinds = {ent["type"] for ent in f["entities"]}
        if "fixed_loop" in kinds and len(kinds) > 1:
            self.err("E_FIXED_MIXED", f"{p}/entities",
                     f"{f['id']}: fixed_loop başka entity tipleriyle aynı sketch'te olamaz ({sorted(kinds)})")
        for t, label in ALONE_TYPES.items():
            if t in kinds and len(f["entities"]) > 1:
                self.err("E_FIXED_MIXED", f"{p}/entities", f"{f['id']}: {label} sketch'te tek başına olmalı")
        has_open = any(pf.is_open(e) for e in f["entities"])
        if has_open and len(f["entities"]) > 1:
            self.err("E_THIN_PROFILE", f"{p}/entities", f"{f['id']}: açık profil sketch'te tek başına olmalı")
        for j, ent in enumerate(f["entities"]):
            ep, et = f"{p}/entities/{j}", ent["type"]
            if et in ("rectangle_center", "rectangle_corner"):
                key = "center" if et == "rectangle_center" else "corner"
                c = self.point(f"{ep}/{key}", ent[key])
                w = self.field(f"{ep}/width", ent["width"], "length")
                h = self.field(f"{ep}/height", ent["height"], "length")
                if c and w and h:
                    u0, v0 = (c[0] - w / 2, c[1] - h / 2) if key == "center" else (c[0], c[1])
                    pts += [(u0, v0), (u0 + w, v0), (u0 + w, v0 + h), (u0, v0 + h)]
                    if "corner_radius" in ent:
                        self.loop_entity(ep, ent)
            elif et in ("slot", "profile"):
                pts += self.loop_entity(ep, ent)
            elif et == "airfoil":
                prof = self.fixed_ref(f"{ep}/profile", "profiles", ent["profile"])
                chord = self.field(f"{ep}/chord", ent["chord"], "length")
                self.field(f"{ep}/reference_chord", ent["reference_chord"], "length")
                le = self.point(f"{ep}/leading_edge", ent["leading_edge"])
                if prof and chord and le and not af.problems(prof):
                    u0, v0, u1, v1 = af.section_box(prof, chord, le[0], le[1])
                    pts += [(u0, v0), (u1, v1)]
            elif et == "polygon":
                poly = [self.point(f"{ep}/points/{k}", q) for k, q in enumerate(ent["points"])]
                if all(q is not None for q in poly):
                    n = len(poly)
                    for k in range(n):
                        (u1, v1), (u2, v2) = poly[k], poly[(k + 1) % n]
                        if abs(u2 - u1) <= EPS and abs(v2 - v1) <= EPS:
                            self.err("E_POLYLINE_DEGENERATE", f"{ep}/points/{k}", f"{k}. ve {(k + 1) % n}. köşe çakışıyor")
                            break
                    pts += [tuple(q) for q in poly]
            elif et == "section":
                prof = ent["profile"]
                if isinstance(prof, str):
                    self.fixed_ref(f"{ep}/profile", "sections", prof)
                c = self.point(f"{ep}/center", ent["center"])
                w = self.field(f"{ep}/width", ent["width"], "length")
                h = self.field(f"{ep}/height", ent["height"], "length")
                if c and w and h:
                    pts += [(c[0] - w / 2, c[1] - h / 2), (c[0] + w / 2, c[1] + h / 2)]
            elif et == "point":
                q = self.point(f"{ep}/at", ent["at"])
                if q:
                    pts.append(tuple(q))
            elif et == "fixed_loop":
                loop = self.fixed_ref(f"{ep}/loop", "loops", ent["loop"])
                if loop and not lp.problems(loop):
                    x0, y0, x1, y1 = lp.bbox(loop)
                    pts += [(x0, y0), (x1, y1)]
            elif et == "circle":
                c = self.point(f"{ep}/center", ent["center"])
                d = self.field(f"{ep}/diameter", ent["diameter"], "length")
                if c and d:
                    pts += [(c[0] - d / 2, c[1] - d / 2), (c[0] + d / 2, c[1] + d / 2)]
            else:
                poly = [self.point(f"{ep}/points/{k}", q) for k, q in enumerate(ent["points"])]
                if all(q is not None for q in poly):
                    self.check_polyline(f"{ep}/points", poly)
                    pts += [tuple(q) for q in poly]
        is_point = len(f["entities"]) == 1 and f["entities"][0]["type"] == "point"
        self.sketches[f["id"]] = {"frame": frame, "origin_plane": origin, "points2d": pts, "position": pos,
                                  "is_point": is_point, "angled": f["plane"]["ref"] == "angled",
                                  "open": has_open, "entities": f["entities"]}

    def check_polyline(self, path, poly):
        n = len(poly)
        dirs = []
        for k in range(n):
            (u1, v1), (u2, v2) = poly[k], poly[(k + 1) % n]
            du, dv = u2 - u1, v2 - v1
            if abs(du) <= EPS and abs(dv) <= EPS:
                self.err("E_POLYLINE_DEGENERATE", f"{path}/{k}", f"{k}. ve {(k + 1) % n}. nokta çakışıyor (sıfır uzunluk)")
                return
            if abs(du) > EPS and abs(dv) > EPS:
                self.err("E_POLYLINE_NOT_ORTHO", f"{path}/{k}",
                         f"{k}. kenar eksene paralel değil ({u1:g},{v1:g}) -> ({u2:g},{v2:g})")
                return
            dirs.append("u" if abs(du) > EPS else "v")
        for k in range(n):
            if dirs[k] == dirs[(k + 1) % n]:
                self.err("E_POLYLINE_DEGENERATE", f"{path}/{(k + 1) % n}",
                         f"{k}. ve {(k + 1) % n}. kenar aynı doğrultuda ardışık; aradaki nokta gereksiz")
                return

    def use_sketch(self, p, f, all_ids):
        target = self.ref(f"{p}/sketch", f["sketch"], all_ids, {"sketch"})
        if target:
            self.sketch_used.add(f["sketch"])
            sk = self.sketches.get(f["sketch"])
            if sk and sk["is_point"]:
                self.err("E_REF_TYPE", f"{p}/sketch", f"{f['sketch']} yalnızca bir nokta; nokta sketch'i yalnızca loft ucu olabilir")
                return None
            return sk
        return None

    def thin(self, p, f, sk):
        """1.5 thin wall: one entity, side matching an open / closed profile, wall that fits inside. Returns the
        (u, v) corner points of the wall's box, [] if unknown; reports an open profile used without thin."""
        if "thin" not in f:
            if sk and sk["open"]:
                self.err("E_PROFILE_OPEN", f"{p}/sketch", f"{f['sketch']} açık profil; yalnızca thin ile kullanılabilir")
            return sk["points2d"] if sk else []
        th = f["thin"]
        t = self.field(f"{p}/thin/thickness", th["thickness"], "length")
        if f["operation"] == "cut":
            self.err("E_THIN_PROFILE", f"{p}/thin", "ince cidar kesmede kullanılamaz (yalnızca new_body / join)")
        if not sk:
            return []
        if len(sk["entities"]) != 1:
            self.err("E_THIN_PROFILE", f"{p}/thin", f"{f['sketch']}: ince feature'ın sketch'i tek öğeli olmalı")
            return []
        ent = sk["entities"][0]
        is_open = pf.is_open(ent)
        try:
            loop = pf.entity_loop(ent, self._ev)[0] if is_open else pf.closed_loop(ent, self._ev)
        except (ex.ExprError, ValueError, ZeroDivisionError, KeyError):
            return []
        if loop is None:
            if not is_open:
                self.err("E_THIN_PROFILE", f"{p}/thin", f"{ent['type']} ince feature'da kullanılamaz")
            return []
        sides = ("left", "right", "mid") if is_open else ("inside", "outside", "mid")
        if th["side"] not in sides:
            self.err("E_THIN_PROFILE", f"{p}/thin/side",
                     f"{'açık' if is_open else 'kapalı'} profilde side {'/'.join(sides)} olmalı ({th['side']!r})")
            return []
        if t is None:
            return []
        limit = self._inner_limit(ent)
        need = {"inside": t, "mid": t / 2}.get(th["side"])
        if not is_open and limit is not None and need is not None and need >= limit - EPS:
            self.err("E_THIN_THICKNESS", f"{p}/thin/thickness",
                     f"cidar ({t:g}, {th['side']}) profilin içini kapatıyor (içe en fazla {limit:g} mm)")
            return []
        u0, v0, u1, v1, _ = pf.thin_bbox(loop, t, th["side"], not is_open)
        return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]

    def _ev(self, expr):
        return ex.evaluate(expr, self.values)

    def _inner_limit(self, ent):
        """Half of the smallest inside width of simple closed entities (None if not simple)."""
        t = ent["type"]
        vals = {k: self._value(ent[k]) for k in ("width", "height", "diameter") if k in ent}
        if any(v is None for v in vals.values()):
            return None
        if t in ("rectangle_center", "rectangle_corner"):
            return min(vals["width"], vals["height"]) / 2
        if t == "circle":
            return vals["diameter"] / 2
        if t == "slot":
            return vals["width"] / 2
        return None

    def f_extrude(self, p, f, all_ids):
        sk = self.use_sketch(p, f, all_ids)
        self.thin(p, f, sk)
        ext = f["extent"]
        if "distance" in ext:
            self.field(f"{p}/extent/distance", ext["distance"], "length")
        if "distance2" in ext:
            self.field(f"{p}/extent/distance2", ext["distance2"], "length")
        if "taper_angle" in f:
            self.taper(p, f, sk)
        if ext["type"] == "to_face":
            self.point(f"{p}/extent/face/point", ext["face"]["point"])
            if not self.has_body:
                self.err("E_FIRST_BODY", f"{p}/extent", "to_face için önce bir gövde (varılacak yüz) olmalı")

    def taper(self, p, f, sk):
        """1.6 taper: distance / symmetric only, not thin; a shrinking profile must not collapse."""
        a = self.field(f"{p}/taper_angle", f["taper_angle"], "free")   # field(): also marks the variables used
        if a is None:
            return
        if f["extent"]["type"] not in ("distance", "symmetric") or "thin" in f:
            self.err("E_TAPER", f"{p}/taper_angle", "taper_angle yalnızca distance / symmetric extrude ile ve thin olmadan")
            return
        if not EPS < abs(a) < DRAFT_MAX_DEG:
            self.err("E_TAPER", f"{p}/taper_angle", f"0 < |taper_angle| < {DRAFT_MAX_DEG:g} olmalı ({a:g})")
            return
        d = self._value(f["extent"].get("distance", "0"))
        if a < 0 and d is not None and sk and len(sk["entities"]) == 1:
            reach = (d / 2 if f["extent"]["type"] == "symmetric" else d) * math.tan(math.radians(-a))
            limit = self._inner_limit(sk["entities"][0])
            if limit is not None and reach >= limit - EPS:
                self.err("E_TAPER", f"{p}/taper_angle",
                         f"profil {reach:g} mm içe daralıyor, en fazla {limit:g} mm olabilir (kendine çöker)")

    def f_sweep(self, p, f, all_ids):
        """1.6: closed profile sketch perpendicular to the open path at its start, through the start point;
        arcs of the path wider than the profile."""
        target_p = self.ref(f"{p}/profile", f["profile"], all_ids, {"sketch"})
        prof = self.sketches.get(f["profile"]) if target_p else None
        if target_p:
            self.sketch_used.add(f["profile"])
        if prof and prof["is_point"]:
            self.err("E_SWEEP_PROFILE", f"{p}/profile", f"{f['profile']} yalnızca bir nokta; sweep profili kapalı olmalı")
            return
        target = self.ref(f"{p}/path", f["path"], all_ids, {"sketch"})
        path = self.sketches.get(f["path"]) if target else None
        if target:
            self.sketch_used.add(f["path"])
        if not prof or not path:
            return
        if prof["open"]:
            self.err("E_SWEEP_PROFILE", f"{p}/profile", f"{f['profile']} açık profil; sweep profili kapalı olmalı")
            return
        if not path["open"] or len(path["entities"]) != 1:
            self.err("E_SWEEP_PATH", f"{p}/path", f"{f['path']} tek açık profile (closed false) olmalı")
            return
        if prof["angled"] or path["angled"]:
            self.err("E_SWEEP_PATH", p, "sweep profili ve yolu eğik düzlemde olamaz")
            return
        try:
            loop, _ = pf.entity_loop(path["entities"][0], self._ev)
            spec_p = self.spec_feature(f["profile"])["plane"]
            spec_q = self.spec_feature(f["path"])["plane"]
            fp, op, np_ = geo.plane_frame(spec_p, self._ev)
            fq, oq, _ = geo.plane_frame(spec_q, self._ev)
        except (ex.ExprError, ValueError, ZeroDivisionError, KeyError):
            return
        if loop is None:
            return
        (u, v), (tu, tv) = pf.path_start(loop)
        start = geo.model_mm(fq, oq, u, v)
        o = geo.model_mm(fq, oq, 0.0, 0.0)
        tangent = [a - b for a, b in zip(geo.model_mm(fq, oq, tu, tv), o)]
        if abs(abs(geo.dot(tangent, np_)) - 1) > 1e-6:
            self.err("E_SWEEP_PROFILE", f"{p}/profile", f"{f['profile']} düzlemi yolun başlangıç teğetine dik değil")
            return
        on_plane = geo.dot([a - b for a, b in zip(start, geo.model_mm(fp, op, 0.0, 0.0))], np_)
        if abs(on_plane) > 1e-6:
            self.err("E_SWEEP_PROFILE", f"{p}/profile",
                     f"yolun başlangıç noktası {f['profile']} düzleminde değil ({on_plane:g} mm uzakta)")
            return
        r_min = pf.min_arc_radius(loop)
        pts = [geo.model_mm(fp, op, a, b) for a, b in prof["points2d"]]
        reach = max((math.dist(q, start) for q in pts), default=0.0)
        if r_min is not None and reach >= r_min - EPS:
            self.err("E_SWEEP_RADIUS", f"{p}/path",
                     f"yoldaki en küçük yay yarıçapı ({r_min:g}) profilin uzanımından ({reach:g}) büyük olmalı")

    def f_draft(self, p, f, all_ids):
        """1.6: planar faces by point + outward normal, an origin / offset neutral plane, pull = ± its normal."""
        if not self.has_body:
            self.err("E_FIRST_BODY", p, "draft için önce bir gövde olmalı")
        for k, face in enumerate(f["faces"]):
            self.point(f"{p}/faces/{k}/point", face["point"])
        if f["neutral"]["ref"] not in ORIGIN_PLANES and f["neutral"]["ref"] != "offset":
            self.err("E_DRAFT", f"{p}/neutral", "nötr düzlem origin ya da offset düzlem olmalı")
            return
        frame, _, _ = self.plane(f"{p}/neutral", f["neutral"])
        normal = geo.FRAMES[frame][2]
        if abs(abs(geo.dot(normal, geo.AXIS_VEC[f["pull"]])) - 1) > 1e-9:
            self.err("E_DRAFT", f"{p}/pull", f"pull ({f['pull']}) nötr düzlemin ({frame}) normaline paralel olmalı")
        a = self.field(f"{p}/angle", f["angle"], "free")
        if a is not None and not EPS < abs(a) < DRAFT_MAX_DEG:
            self.err("E_DRAFT", f"{p}/angle", f"0 < |angle| < {DRAFT_MAX_DEG:g} olmalı ({a:g})")

    def f_rib(self, p, f, all_ids):
        """1.6: one open profile on an origin / offset plane; the rib reaches the body."""
        if not self.has_body:
            self.err("E_FIRST_BODY", p, "rib için önce bir gövde olmalı")
        sk = self.use_sketch(p, f, all_ids)
        self.field(f"{p}/thickness", f["thickness"], "length")
        if not sk:
            return
        if not sk["open"] or len(sk["entities"]) != 1:
            self.err("E_RIB", f"{p}/sketch", f"{f['sketch']} tek açık profile (closed false, çoğunlukla tek çizgi) olmalı")
        elif sk["angled"] or self.spec_feature(f["sketch"])["plane"]["ref"] == "face":
            self.err("E_RIB", f"{p}/sketch", f"{f['sketch']} origin ya da offset düzlemde olmalı")

    def f_loft(self, p, f, all_ids):
        names = f["sections"]
        sks = []
        for k, name in enumerate(names):
            target = self.ref(f"{p}/sections/{k}", name, all_ids, {"sketch"})
            if target:
                self.sketch_used.add(name)
                sks.append(self.sketches.get(name))
        if len(sks) != len(names) or any(s is None for s in sks):
            return
        if any(s["open"] for s in sks):
            self.err("E_PROFILE_OPEN", f"{p}/sections", "loft kesiti açık profil olamaz")
            return
        if any(s["angled"] for s in sks):
            self.err("E_PLANE_UNSUPPORTED", f"{p}/sections", "loft kesitleri eğik düzlemde olamaz (1.4)")
            return
        frames = [s["frame"] for s in sks]
        if len(set(frames)) > 1:
            self.err("E_LOFT_SECTIONS", f"{p}/sections", f"kesitler paralel düzlemlerde değil ({' / '.join(frames)})")
            return
        if len(set(names)) != len(names):
            self.err("E_LOFT_SECTIONS", f"{p}/sections", "aynı sketch birden çok kez kesit olarak verilmiş")
            return
        last = len(sks) - 1
        for k, s in enumerate(sks):
            if s["is_point"] and 0 < k < last:
                self.err("E_LOFT_SECTIONS", f"{p}/sections/{k}", f"{names[k]} nokta; nokta yalnızca ilk ya da son kesit olabilir")
        if all(s["is_point"] for s in (sks[0], sks[last])) and len(sks) == 2:
            self.err("E_LOFT_SECTIONS", f"{p}/sections", "iki noktayla loft olmaz; en az bir kesit profili gerekli")
        for key, k in (("start", 0), ("end", last)):
            if key in f.get("ends", {}) and not sks[k]["is_point"]:
                self.err("E_LOFT_END", f"{p}/ends/{key}", f"uç koşulu yalnızca nokta kesitte verilir ({names[k]} nokta değil)")
        pos = [s["position"] for s in sks]
        if any(v is None for v in pos):
            return
        steps = [b - a for a, b in zip(pos, pos[1:])]
        if any(abs(d) <= EPS for d in steps):
            k = next(i for i, d in enumerate(steps) if abs(d) <= EPS)
            self.err("E_LOFT_ORDER", f"{p}/sections/{k + 1}", f"{names[k]} ve {names[k + 1]} aynı düzlemde")
        elif not (all(d > 0 for d in steps) or all(d < 0 for d in steps)):
            k = next(i for i, d in enumerate(steps) if (d > 0) != (steps[0] > 0))
            self.err("E_LOFT_ORDER", f"{p}/sections/{k + 1}",
                     f"kesitler normal boyunca sıralı değil ({names[k]} {pos[k]:g} → {names[k + 1]} {pos[k + 1]:g})")

    def f_shell(self, p, f, all_ids):
        t = self.field(f"{p}/thickness", f["thickness"], "length")
        for k, face in enumerate(f.get("remove_faces", [])):
            self.point(f"{p}/remove_faces/{k}/point", face["point"])
        if f.get("method") != "inner_loft":
            return
        if "remove_faces" in f:
            self.err("E_SHELL", f"{p}/remove_faces", "remove_faces yalnızca method offset ile kullanılabilir")
            return
        # inner_loft: the body must be a loft of section / point sketches; every section wider and taller than 2t
        bodies = [g for g in self.seen.values() if g["type"] in BODY_TYPES]
        loft = bodies[-1] if bodies else None
        if loft is None or loft["type"] != "loft":
            self.err("E_SHELL", f"{p}/method", "inner_loft yalnızca bir loft gövdesinden sonra kullanılabilir")
            return
        for k, sid in enumerate(loft["sections"]):
            ents = [e for e in self.spec_feature(sid)["entities"]]
            if not all(e["type"] in ("section", "point") for e in ents):
                self.err("E_SHELL", f"{p}/method", f"inner_loft: {sid} kesit (section) ya da nokta değil")
                return
            if t is None or ents[0]["type"] != "section":
                continue
            w = self._value(ents[0]["width"])
            h = self._value(ents[0]["height"])
            if w is not None and h is not None and min(w, h) <= 2 * t + EPS:
                self.err("E_SHELL", f"{p}/thickness",
                         f"{sid}: kesit ({w:g} × {h:g}) kabuk kalınlığının iki katından ({2 * t:g}) büyük olmalı")

    def spec_feature(self, fid):
        return next(f for f in self.spec["features"] if f["id"] == fid)

    def _value(self, expr):
        try:
            return ex.evaluate(expr, self.values)
        except ex.ExprError:
            return None

    def f_revolve(self, p, f, all_ids):
        sk = self.use_sketch(p, f, all_ids)
        if "angle" in f:
            self.field(f"{p}/angle", f["angle"], "angle")
        points = self.thin(p, f, sk)
        if not sk:
            return
        axis = f["axis"]
        if sk["origin_plane"] is None or axis not in PLANE_UV_AXES[sk["origin_plane"]]:
            self.err("E_REVOLVE_AXIS", f"{p}/axis",
                     f"{axis} ekseni sketch düzleminde değil (sketch bir origin düzleminde olmalı ve ekseni içermeli)")
            return
        u_axis, _ = PLANE_UV_AXES[sk["origin_plane"]]
        perp = [q[1] if axis == u_axis else q[0] for q in points]   # 1.5 thin: the wall's box
        if perp and min(perp) < -EPS and max(perp) > EPS:
            self.err("E_REVOLVE_AXIS", f"{p}/axis", f"profil {axis} ekseninin iki tarafına taşıyor; tek tarafta kalmalı")

    def f_hole(self, p, f, all_ids):
        self.plane(f"{p}/plane", f["plane"])
        if f["plane"]["ref"] == "angled":
            self.err("E_PLANE_UNSUPPORTED", f"{p}/plane", "delik eğik düzlemde olamaz (1.4); sketch + cut kullanın")
        if isinstance(f["positions"], dict):
            self.fixed_ref(f"{p}/positions/fixed_points", "points", f["positions"]["fixed_points"])
        else:
            for k, q in enumerate(f["positions"]):
                self.point(f"{p}/positions/{k}", q)
        d = self.field(f"{p}/diameter", f["diameter"], "length")
        depth = self.field(f"{p}/depth/depth", f["depth"]["depth"], "length") if "depth" in f["depth"] else None
        if "tip_angle" in f["depth"]:
            tip = self.field(f"{p}/depth/tip_angle", f["depth"]["tip_angle"], "angle")
            if tip is not None and tip > 180 + EPS:
                self.err("E_HOLE_TIP", f"{p}/depth/tip_angle", f"uç açısı 0 < açı <= 180 olmalı ({tip:g}; 180 = düz dip)")
        if "counterbore" in f:
            cb = f["counterbore"]
            cd = self.field(f"{p}/counterbore/diameter", cb["diameter"], "length")
            cdepth = self.field(f"{p}/counterbore/depth", cb["depth"], "length")
            if "countersink" in f:
                self.err("E_HOLE_COUNTERBORE", f"{p}/counterbore", "kademe ve havşa aynı delikte olamaz")
            if d is not None and cd is not None and cd <= d + EPS:
                self.err("E_HOLE_COUNTERBORE", f"{p}/counterbore/diameter",
                         f"kademe çapı ({cd:g}) delik çapından ({d:g}) büyük olmalı")
            if depth is not None and cdepth is not None and cdepth >= depth - EPS:
                self.err("E_HOLE_COUNTERBORE", f"{p}/counterbore/depth",
                         f"kademe derinliği ({cdepth:g}) delik derinliğinden ({depth:g}) küçük olmalı")
        if "countersink" in f:
            cs = f["countersink"]
            cd = self.field(f"{p}/countersink/diameter", cs["diameter"], "length")
            angle = self.field(f"{p}/countersink/angle", cs["angle"], "angle")
            if d is not None and cd is not None and cd <= d + EPS:
                self.err("E_COUNTERSINK", f"{p}/countersink/diameter",
                         f"havşa çapı ({cd:g}) delik çapından ({d:g}) büyük olmalı")
            if angle is not None and angle >= 180 - EPS:
                self.err("E_COUNTERSINK", f"{p}/countersink/angle", f"havşa açısı 180'den küçük olmalı ({angle:g})")

    def refs(self, p, f, all_ids):
        for k, name in enumerate(f["features"]):
            self.ref(f"{p}/features/{k}", name, all_ids, PATTERNABLE)

    def f_pattern_rectangular(self, p, f, all_ids):
        self.refs(p, f, all_ids)
        for d in ("dir1", "dir2"):
            if d in f:
                self.field(f"{p}/{d}/count", f[d]["count"], "count")
                self.field(f"{p}/{d}/spacing", f[d]["spacing"], "length")

    def f_pattern_circular(self, p, f, all_ids):
        self.refs(p, f, all_ids)
        self.field(f"{p}/count", f["count"], "count")
        if "angle" in f:
            self.field(f"{p}/angle", f["angle"], "angle")

    def f_mirror(self, p, f, all_ids):
        self.refs(p, f, all_ids)

    def edges(self, p, f):
        for k, q in enumerate(f["edges"]["points"]):
            self.point(f"{p}/edges/points/{k}", q)

    def f_fillet(self, p, f, all_ids):
        self.edges(p, f)
        self.field(f"{p}/radius", f["radius"], "length")

    def f_chamfer(self, p, f, all_ids):
        self.edges(p, f)
        self.field(f"{p}/distance", f["distance"], "length")

    # --- checks, warnings, table ---------------------------------------------------------------
    def check_checks(self):
        checks = self.spec.get("checks")
        if not checks:
            return
        for key in ("bbox_min", "bbox_max"):
            if key in checks:
                self.point(f"checks/{key}", checks[key], "free")
        if "volume" in checks:
            self.field("checks/volume", checks["volume"], "free")
        if "mass" in checks:
            self.field("checks/mass", checks["mass"], "free")
            if "material" not in self.spec:
                self.err("E_MATERIAL", "checks/mass", "kütle kontrolü için malzeme (material) gerekli")
        for k, h in enumerate(checks.get("holes", [])):
            self.point(f"checks/holes/{k}/point", h["point"], "free")
            self.field(f"checks/holes/{k}/diameter", h["diameter"], "free")

    def finish_warnings_and_table(self):
        variables = self.spec["variables"]
        derived = {v["name"]: v["expr"] for v in variables if "expr" in v}
        used, frontier = set(self.used), list(self.used)
        while frontier:  # variables needed by used derived variables are used too
            name = frontier.pop()
            if name in derived:
                try:
                    deps = ex.names(derived[name])
                except ex.ExprError:
                    continue
                for d in deps - used:
                    used.add(d)
                    frontier.append(d)
        for i, v in enumerate(variables):
            if v["name"] not in used:
                self.warn("W_UNUSED_VAR", f"variables/{i}", f"{v['name']} hiçbir yerde kullanılmıyor")
        for kind, table in (("loops", self.fixed_loops), ("points", self.fixed_points), ("profiles", self.fixed_profiles),
                            ("sections", self.fixed_sections)):
            for name in table:
                if (kind, name) not in self.fixed_used:
                    self.warn("W_UNUSED_FIXED", f"fixed_geometry/{kind}/{name}", f"{name} hiçbir feature tarafından kullanılmıyor")
        assumed = [v["name"] for v in variables if v["source"] == "VARSAYIM"]
        if assumed:
            self.warn("W_ASSUMPTIONS", "variables", "VARSAYIM olan değişkenler onay kapısında sorulmalı: " + ", ".join(assumed))
        self.report.variables = [{
            "name": v["name"], "value": self.values.get(v["name"]), "unit": v["unit"], "source": v["source"],
            "expr": v.get("expr"), "note": v.get("note", ""),
        } for v in variables]
