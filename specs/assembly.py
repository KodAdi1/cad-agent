"""assembly_spec 1.1 (mates) and 1.0 (placements, old records): validation and resolution into a build plan
(docs/assembly-spec.md). Runs in the venv.

A part is a built and VERIFIED part: its build_log (scripts/build_part.py --export) gives the exported model (f3d or
SLDPRT) and the raw measurements (volume, bbox, holes) in part coordinates.
1.1: the first component is fixed, the others are placed by mates between faces and cylinders (specs/mates.py).
1.0: a placement rotates the part about the world axes through the origin (in the given order) and then translates
it. Both: world = R · local + t.

validate(asm, root, load, cad) -> specs.validator.Report;  resolve(asm, root, load, cad) -> plan (pure data, JSON),
which the CAD job builds and the verifier (verify/assembly_compare.py) judges.
`load(rel, root)` returns part info (see part_info); tests inject their own.
"""
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator

from specs import mates as mt
from specs.validator import Issue, Report

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = Path(__file__).with_name("assembly_spec.schema.json")
AXES = "XYZ"
HOLE_MIN_COVERAGE = 0.75   # same rule as verify.compare.measured_holes (a test keeps them equal)
AXIS_EPS = 1e-9
REF_TOL_MM = 0.01          # a mate reference vs the part's measured cylinders / box
CADS = {"Fusion": "fusion", "SolidWorks": "solidworks"}
MODEL_EXTS = (".f3d", ".sldprt")


class AssemblyError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# --- geometry ----------------------------------------------------------------------------------------------
def _axis_rotation(axis, deg):
    k = AXES.index(axis)
    if float(deg) % 90.0 == 0.0:      # exact for quarter turns (no 6e-17 noise in hole positions)
        quarter = int(round(float(deg) / 90.0)) % 4
        c, s = (1, 0, -1, 0)[quarter], (0, 1, 0, -1)[quarter]
    else:
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    i, j = (k + 1) % 3, (k + 2) % 3   # right-handed: rotation about X turns Y toward Z, about Y turns Z toward X
    m = [[1.0 if r == q else 0.0 for q in range(3)] for r in range(3)]
    m[i][i], m[i][j], m[j][i], m[j][j] = c, -s, s, c
    return m


def _mul(a, b):
    return [[sum(a[r][k] * b[k][q] for k in range(3)) for q in range(3)] for r in range(3)]


def rotation_matrix(rotations):
    """Rotations about world axes, applied in order: R = R_n · ... · R_1."""
    m = [[1.0 if r == q else 0.0 for q in range(3)] for r in range(3)]
    for rot in rotations or []:
        m = _mul(_axis_rotation(rot["axis"], rot["deg"]), m)
    return m


def apply(rot, t, p):
    return [sum(rot[r][q] * p[q] for q in range(3)) + t[r] for r in range(3)]


def is_quarter_turns(rotations):
    return all(float(r["deg"]) % 90.0 == 0.0 for r in rotations or [])


def transform_bbox(rot, t, bbox):
    corners = [[(bbox["max"] if (n >> q) & 1 else bbox["min"])[q] for q in range(3)] for n in range(8)]
    pts = [apply(rot, t, c) for c in corners]
    return {"min": [min(p[q] for p in pts) for q in range(3)], "max": [max(p[q] for p in pts) for q in range(3)]}


def _axis_letter(vec):
    big = [q for q in range(3) if abs(abs(vec[q]) - 1.0) <= AXIS_EPS]
    return AXES[big[0]] if len(big) == 1 else None


def transform_hole(rot, t, hole):
    """An axis-aligned hole {axis, at: {two other coordinates}, diameter} in world coordinates. The axis letter is
    None if the rotation leaves it off the world axes."""
    k = AXES.index(hole["axis"])
    direction = [rot[r][k] for r in range(3)]
    p = [0.0, 0.0, 0.0]
    for key, v in hole["at"].items():
        p[AXES.index(key.upper())] = float(v)
    w = apply(rot, t, p)
    axis = _axis_letter(direction)
    at = None if axis is None else {AXES[q].lower(): w[q] + 0.0 for q in range(3) if AXES[q] != axis}
    return {"axis": axis, "at": at, "diameter": float(hole["diameter"])}


def holes(snapshot):
    """Through-holes of a measured part: concave axis-aligned cylinder groups covering >= 3/4 of a turn."""
    return [{"axis": c["axis"], "at": c["at"], "diameter": c["diameter"]} for c in snapshot.get("cylinders", [])
            if c["axis"] and c["concave"] is True and c["coverage"] is not None and c["coverage"] >= HOLE_MIN_COVERAGE]


# --- parts -------------------------------------------------------------------------------------------------
def _project_path(rel, root):
    root = Path(root).resolve()
    path = (root / rel).resolve()
    if root not in path.parents:
        raise AssemblyError("E_ASM_PART_FILE", f"proje dışında: {rel!r}")
    return root, path


def part_info(rel, root=ROOT):
    """Part info from a build_log: {build_log, cad, model, f3d (Fusion), part, spec, verified, snapshot}. Raises
    AssemblyError."""
    root, path = _project_path(rel, root)
    if not path.is_file():
        raise AssemblyError("E_ASM_PART_FILE", f"build_log bulunamadı: {rel!r}")
    try:
        log = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise AssemblyError("E_ASM_PART_FILE", f"build_log okunamadı: {rel!r} ({e})")
    files = (log.get("export") or {}).get("files") or {}
    models = [p for p in files if str(p).lower().endswith(MODEL_EXTS)]
    if not models:
        raise AssemblyError("E_ASM_PART_FILE", f"build_log'da export edilmiş model (f3d / SLDPRT) yok: {rel!r}")
    model_path = Path(models[0]).resolve()
    if root not in model_path.parents or not model_path.is_file():
        raise AssemblyError("E_ASM_PART_FILE", f"model dosyası bulunamadı: {models[0]!r}")
    result = log.get("result") or {}
    model = model_path.relative_to(root).as_posix()
    info = {"build_log": Path(rel).as_posix(), "cad": CADS.get((result.get("cad") or {}).get("name")), "model": model,
            "part": result.get("part"), "spec": log.get("spec"),
            "verified": bool((log.get("verification") or {}).get("ok")), "snapshot": result.get("measured") or {}}
    if model.lower().endswith(".f3d"):
        info["f3d"] = model
    return info


# --- validation --------------------------------------------------------------------------------------------
def load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _path(parts):
    return "/".join(str(p) for p in parts) or "(kök)"


def validate(asm, root=ROOT, load=part_info, cad=None):
    """cad None: every build_log the spec lists; 'fusion' / 'solidworks': the parts must have that CAD's build."""
    report = Report()
    schema = load_schema()
    name_pattern = schema["$defs"]["name"]["pattern"]
    for e in sorted(Draft202012Validator(schema).iter_errors(asm), key=lambda e: [str(p) for p in e.absolute_path]):
        is_name = e.validator == "pattern" and isinstance(e.schema, dict) and e.schema.get("pattern") == name_pattern
        report.errors.append(Issue("E_NAME_FORMAT" if is_name else "E_SCHEMA", _path(e.absolute_path), e.message))
    if report.errors:
        return report
    if asm["assembly_version"] == "1.1":
        _check_11(asm, root, load, report, cad)
    elif cad not in (None, "fusion"):
        report.errors.append(Issue("E_ASM_CAD", "assembly_version",
                                   "assembly_spec 1.0 yalnızca Fusion'da kurulur; mate'li 1.1 kullanın"))
    else:
        _check(asm, root, load, report)
    return report


def _check(asm, root, load, report):
    def err(code, path, message):
        report.errors.append(Issue(code, path, message))

    def warn(code, path, message):
        report.warnings.append(Issue(code, path, message))

    seen = {}
    for kind in ("parts", "placements"):
        for i, item in enumerate(asm[kind]):
            if item["id"] in seen:
                err("E_NAME_DUPLICATE", f"{kind}/{i}/id", f"{item['id']!r} adı {seen[item['id']]} ile çakışıyor")
            else:
                seen[item["id"]] = f"{kind}/{i}/id"

    infos = {}
    for i, part in enumerate(asm["parts"]):
        try:
            info = load(part["build_log"], root)
        except AssemblyError as e:
            err(e.code, f"parts/{i}/build_log", str(e))
            continue
        if not info["verified"]:
            err("E_ASM_PART_NOT_VERIFIED", f"parts/{i}/build_log",
                f"{part['id']}: build_log doğrulaması geçmemiş; parça önce hatasız kurulmalı")
        if "f3d" not in info:
            err("E_ASM_PART_FILE", f"parts/{i}/build_log", f"{part['id']}: 1.0 montajı Fusion f3d'si ister")
        infos[part["id"]] = info

    placement_part = {}
    used = set()
    for i, pl in enumerate(asm["placements"]):
        if pl["part"] not in {p["id"] for p in asm["parts"]}:
            err("E_ASM_REF", f"placements/{i}/part", f"tanımsız parça {pl['part']!r}")
            continue
        used.add(pl["part"])
        placement_part[pl["id"]] = pl["part"]
        if not is_quarter_turns(pl.get("rotate")):
            warn("W_ASM_ROTATION", f"placements/{i}/rotate",
                 f"{pl['id']}: 90°'nin katı olmayan döndürmede delik eksenleri dünya eksenine paralel değil; "
                 "eş eksen ve delik konumu kontrolü yapılamaz")
    for i, part in enumerate(asm["parts"]):
        if part["id"] not in used:
            warn("W_UNUSED_PART", f"parts/{i}/id", f"{part['id']} hiçbir yerleşimde kullanılmıyor")

    mates = asm.get("mates", [])
    if not mates:
        warn("W_NO_MATES", "mates", "eşleşme yok: parçaların birbirine göre hizası kontrol edilmeyecek")
    for i, m in enumerate(mates):
        for side in ("a", "b"):
            if m[side] not in placement_part:
                err("E_ASM_REF", f"mates/{i}/{side}", f"tanımsız yerleşim {m[side]!r}")
        if m["a"] == m["b"]:
            err("E_ASM_REF", f"mates/{i}", "bir yerleşim kendisiyle eşleşemez")
        if m["type"] != "coaxial":
            continue
        for side, key in (("a", "diameter_a"), ("b", "diameter_b")):
            info = infos.get(placement_part.get(m[side]))
            if info is None:
                continue
            d = float(m.get(key, m["diameter_a"]))
            n = sum(1 for h in holes(info["snapshot"]) if abs(float(h["diameter"]) - d) <= 0.01)
            if n < m["count"]:
                err("E_ASM_MATE_HOLES", f"mates/{i}/{key if key in m else 'diameter_a'}",
                    f"{m[side]} ({placement_part[m[side]]}) parçasında Ø{d:g} delik {n} adet; eşleşme {m['count']} istiyor")


def _cylinder_known(snapshot, ref):
    """A measured cylinder group with the reference's axis, position and diameter (only axis-aligned references can
    be checked; others are left to the CAD builder)."""
    axis = _axis_letter(ref["dir"])
    if axis is None:
        return True
    for c in snapshot.get("cylinders", []):
        if c.get("axis") != axis or abs(float(c["diameter"]) - ref["diameter"]) > REF_TOL_MM:
            continue
        if all(abs(float(v) - ref["point"][AXES.index(k.upper())]) <= REF_TOL_MM for k, v in c["at"].items()):
            return True
    return False


def _inside_box(snapshot, p):
    box = snapshot.get("bbox")
    return box is None or all(box["min"][q] - REF_TOL_MM <= p[q] <= box["max"][q] + REF_TOL_MM for q in range(3))


def _spec_variables(rel, root):
    try:
        spec = json.loads((Path(root) / rel).read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError):
        return None
    return {v["name"] for v in spec.get("variables", [])}


def _check_11(asm, root, load, report, cad):
    def err(code, path, message):
        report.errors.append(Issue(code, path, message))

    def warn(code, path, message):
        report.warnings.append(Issue(code, path, message))

    seen = {}
    for kind in ("parts", "components"):
        for i, item in enumerate(asm[kind]):
            if item["id"] in seen:
                err("E_NAME_DUPLICATE", f"{kind}/{i}/id", f"{item['id']!r} adı {seen[item['id']]} ile çakışıyor")
            else:
                seen[item["id"]] = f"{kind}/{i}/id"

    infos = {}   # part id -> [info of each CAD build checked]
    for i, part in enumerate(asm["parts"]):
        logs = part["build_log"]
        if cad and cad not in logs:
            err("E_ASM_PART_FILE", f"parts/{i}/build_log", f"{part['id']}: {cad} build_log'u verilmemiş")
        for key, rel in logs.items():
            if cad and key != cad:
                continue
            try:
                info = load(rel, root)
            except AssemblyError as e:
                err(e.code, f"parts/{i}/build_log/{key}", str(e))
                continue
            if info.get("cad") != key:
                err("E_ASM_PART_FILE", f"parts/{i}/build_log/{key}", f"{part['id']}: {info.get('cad')} build'i, {key} değil")
            if not info["verified"]:
                err("E_ASM_PART_NOT_VERIFIED", f"parts/{i}/build_log/{key}",
                    f"{part['id']}: build_log doğrulaması geçmemiş; parça önce hatasız kurulmalı")
            infos.setdefault(part["id"], []).append(info)

    part_ids = {p["id"] for p in asm["parts"]}
    comp_ids = {c["id"] for c in asm["components"]}
    comp_part = {}
    for i, c in enumerate(asm["components"]):
        if c["part"] not in part_ids:
            err("E_ASM_REF", f"components/{i}/part", f"tanımsız parça {c['part']!r}")
        else:
            comp_part[c["id"]] = c["part"]
        if i == 0 and not c.get("fixed"):
            err("E_ASM_FIXED", "components/0/fixed", f"ilk bileşen ({c['id']}) sabit olmalı (fixed: true)")
        if i > 0 and c.get("fixed"):
            err("E_ASM_FIXED", f"components/{i}/fixed", f"{c['id']}: yalnızca ilk bileşen sabittir; konumu mate'lerden gelir")
        if i > 0 and ("translate" in c or "rotate" in c):
            err("E_ASM_FIXED", f"components/{i}", f"{c['id']}: translate/rotate yalnızca sabit bileşende; konum mate'lerden gelir")
    for i, part in enumerate(asm["parts"]):
        if part["id"] not in comp_part.values():
            warn("W_UNUSED_PART", f"parts/{i}/id", f"{part['id']} hiçbir bileşende kullanılmıyor")

    for i, m in enumerate(asm["mates"]):
        for side in ("a", "b"):
            ref, path = m[side], f"mates/{i}/{side}"
            if ref["component"] not in comp_ids:
                err("E_ASM_REF", f"{path}/component", f"tanımsız bileşen {ref['component']!r}")
                continue
            try:
                r = mt.reference(ref)
            except ValueError:
                err("E_ASM_MATE_REF", path, "normal / eksen sıfır vektör")
                continue
            for info in infos.get(comp_part.get(ref["component"]), []):
                snap = info["snapshot"]
                if not _inside_box(snap, r["point"]):
                    err("E_ASM_MATE_REF", f"{path}/{r['kind']}/point",
                        f"{ref['component']}: nokta {r['point']} parçanın kutusunun dışında ({info['cad']})")
                elif r["kind"] == "cylinder" and not _cylinder_known(snap, r):
                    err("E_ASM_MATE_REF", f"{path}/cylinder",
                        f"{ref['component']}: {r['point']} noktasından geçen Ø{r['diameter']:g} silindir parçada yok "
                        f"({info['cad']} ölçümü)")
        if m["a"]["component"] == m["b"]["component"]:
            err("E_ASM_REF", f"mates/{i}", "bir bileşen kendisiyle eşleşemez")

    test = asm.get("edit_test")
    if test:
        if test["part"] not in part_ids:
            err("E_ASM_REF", "edit_test/part", f"tanımsız parça {test['part']!r}")
        else:
            for info in infos.get(test["part"], []):
                names = _spec_variables(info.get("spec"), root)
                if names is not None and test["variable"] not in names:
                    err("E_ASM_EDIT", "edit_test/variable", f"{test['part']} spec'inde {test['variable']!r} değişkeni yok")
                    break
        for cid in test["expect_move"]:
            if cid not in comp_ids:
                err("E_ASM_REF", f"edit_test/expect_move/{cid}", f"tanımsız bileşen {cid!r}")
    if report.errors:
        return
    fixed = asm["components"][0]
    _, _, _, _, issues = mt.solve(asm["components"], mt.normalized(asm["mates"]), rotation_matrix(fixed.get("rotate")),
                                  [float(v) for v in fixed.get("translate", [0, 0, 0])])
    for severity, code, path, message in issues:
        (err if severity == "error" else warn)(code, path, message)


# --- plan --------------------------------------------------------------------------------------------------
def _resolve_11(asm, root, load, cad):
    parts = {p["id"]: load(p["build_log"][cad], root) for p in asm["parts"]}
    comps = {c["id"]: c for c in asm["components"]}
    fixed = asm["components"][0]
    mates = mt.normalized(asm["mates"])
    placed, order, used, aligns, issues = mt.solve(
        asm["components"], mates, rotation_matrix(fixed.get("rotate")),
        [float(v) for v in fixed.get("translate", [0, 0, 0])])
    errors = [x for x in issues if x[0] == "error"]
    if errors:
        raise AssemblyError(errors[0][1], errors[0][3])
    placements = []
    for cid in order:
        rot, t = placed[cid]
        ids = used[cid]
        partner = None
        if ids:   # the joint partner (Fusion): the other side of the first concentric mate, else of the first mate
            m = mates[([i for i in ids if mates[i]["type"] == "concentric"] or ids)[0]]
            partner = m["a"]["component"] if m["b"]["component"] == cid else m["b"]["component"]
        placements.append({"id": cid, "part": comps[cid]["part"], "model": parts[comps[cid]["part"]]["model"],
                           "fixed": cid == fixed["id"], "rotate": comps[cid].get("rotate", []), "rotation": rot,
                           "translation": t, "mates": ids, "partner": partner})
    plan_mates = [dict(m, align=m["align"] or aligns.get(i)) for i, m in enumerate(mates)]
    return {"assembly_version": "1.1", "name": asm["assembly"]["name"], "cad": cad, "parts": parts,
            "placements": placements, "mates": plan_mates, "edit_test": asm.get("edit_test")}


def resolve(asm, root=ROOT, load=part_info, cad="fusion"):
    """Build plan for a VALID assembly spec: part infos and per placement R (3x3) and t (mm); 1.1 adds the resolved
    mates (explicit align) and each component's mates and joint partner."""
    if asm["assembly_version"] == "1.1":
        return _resolve_11(asm, root, load, cad)
    parts = {p["id"]: load(p["build_log"], root) for p in asm["parts"]}
    placements = []
    for pl in asm["placements"]:
        rotations = pl.get("rotate", [])
        placements.append({"id": pl["id"], "part": pl["part"], "f3d": parts[pl["part"]]["f3d"],
                           "rotate": rotations, "rotation": rotation_matrix(rotations),
                           "translation": [float(v) for v in pl["translate"]]})
    return {"assembly_version": asm["assembly_version"], "name": asm["assembly"]["name"],
            "parts": parts, "placements": placements, "mates": asm.get("mates", [])}
