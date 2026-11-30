"""Compare a built part with a body of someone else's STEP model, independent of placement and orientation.
Pure Python. Used by scripts/compare_to_step.py.

Only intrinsic quantities are compared:
- volume
- bounding box sizes, sorted (the STEP body may lie along other axes; a rotation that is not a multiple of
  90 degrees would change these, so both models must be axis-aligned the same way up to such a rotation)
- number of through holes per diameter
- number of countersinks per (angle, large diameter)
Tolerances are looser than for our own builds: the two models were drawn independently.
Row: {"check", "code", "measured", "expected", "tol", "ok"}.
"""
from verify.compare import measured_holes

STEP_VOLUME_REL_TOL = 1e-3   # 0.1 %
STEP_LENGTH_TOL_MM = 0.05


class StepBodyError(Exception):
    pass


def find_body(step_result, name=None, volume=None):
    """Pick a measured body of the STEP: by component / occurrence name (exact, then 'contains', case-insensitive),
    or, without a name, the body whose volume is closest to `volume`."""
    bodies = [b for b in step_result["bodies"] if "measured" in b]
    if not bodies:
        raise StepBodyError("STEP içinde ölçülebilen gövde yok")
    if name:
        key = name.lower()
        exact = [b for b in bodies if key in (b["component"].lower(), (b["occurrence"] or "").lower())]
        partial = [b for b in bodies if key in b["component"].lower()]
        found = exact or partial
        if not found:
            names = sorted({b["component"] for b in bodies})
            raise StepBodyError(f"STEP içinde {name!r} adlı gövde yok; olanlar: {names}")
        return found[0]
    if volume is None:
        raise StepBodyError("gövde adı ya da hacim verilmeli")
    return min(bodies, key=lambda b: abs(b["measured"]["volume_mm3"] - volume))


SECTION_AREA_REL_TOL = 1e-3   # 0.1 %


def compare_sections(result, step_result, mapping):
    """Section areas of the build (sketch profile areas recorded by the builder) vs surface bodies of the answer.
    mapping: {sketch id: answer component name}. Rows with code S_SECTION_AREA / S_SECTION_MISSING."""
    steps = {s["step"]: s for s in result.get("build", {}).get("steps", [])}
    rows = []
    for sketch, component in mapping.items():
        ours = (steps.get(sketch) or {}).get("profile_areas_mm2")
        try:
            theirs = find_body(step_result, component)
        except StepBodyError as e:
            rows.append({"check": f"kesit {sketch} ↔ {component}", "code": "S_SECTION_MISSING", "measured": ours,
                         "expected": str(e), "tol": None, "ok": False})
            continue
        if not ours or len(ours) != 1:
            rows.append({"check": f"kesit {sketch} ↔ {component}", "code": "S_SECTION_MISSING", "measured": ours,
                         "expected": "tek profil", "tol": None, "ok": False})
            continue
        want = theirs["area_mm2"]
        tol = SECTION_AREA_REL_TOL * want
        ok = abs(ours[0] - want) <= tol
        rows.append({"check": f"kesit alanı {sketch} ↔ {component} (mm²)", "code": None if ok else "S_SECTION_AREA",
                     "measured": ours[0], "expected": want, "tol": round(tol, 6), "ok": ok})
    return all(r["ok"] for r in rows), rows


def _spans(snap):
    return sorted(b - a for a, b in zip(snap["bbox"]["min"], snap["bbox"]["max"]))


def _countersinks(snap):
    """Concave cones on an axis: (included angle, large diameter)."""
    return [(c["angle_deg"], c["max_diameter"]) for c in snap.get("cones", [])
            if c["axis"] and c["concave"] is True and c["max_diameter"] is not None]


def _group(values, tol, key=lambda v: v):
    """Cluster numbers (or tuples, via key -> list of numbers) that agree within tol: [(representative, count)]."""
    groups = []
    for v in sorted(values):
        for g in groups:
            if all(abs(a - b) <= tol for a, b in zip(_as_list(key(g[0])), _as_list(key(v)))):
                g[1] += 1
                break
        else:
            groups.append([v, 1])
    return [(g[0], g[1]) for g in groups]


def _as_list(v):
    return list(v) if isinstance(v, (list, tuple)) else [v]


def _count_rows(ours, theirs, tol, label, code):
    rows = []
    groups = _group(list(ours) + list(theirs), tol)
    for rep, _ in groups:
        near = lambda v: all(abs(a - b) <= tol for a, b in zip(_as_list(v), _as_list(rep)))  # noqa: E731
        n_ours, n_theirs = sum(1 for v in ours if near(v)), sum(1 for v in theirs if near(v))
        rows.append({"check": label(rep), "code": None if n_ours == n_theirs else code, "measured": n_ours,
                     "expected": n_theirs, "tol": tol, "ok": n_ours == n_theirs})
    return rows


def compare(measured, step_measured):
    """measured: our build's snapshot (build_log result["measured"]); step_measured: a STEP body's measurements.
    Returns (ok, rows)."""
    rows = []
    want = step_measured["volume_mm3"]
    tol = STEP_VOLUME_REL_TOL * abs(want)
    got = measured["volume_mm3"]
    rows.append({"check": "hacim (mm³)", "code": None if abs(got - want) <= tol else "S_VOLUME", "measured": got,
                 "expected": want, "tol": round(tol, 6), "ok": abs(got - want) <= tol})
    a, b = _spans(measured), _spans(step_measured)
    same = all(abs(x - y) <= STEP_LENGTH_TOL_MM for x, y in zip(a, b))
    rows.append({"check": "kutu boyları, küçükten büyüğe (mm)", "code": None if same else "S_BBOX",
                 "measured": [round(x, 4) for x in a], "expected": [round(x, 4) for x in b],
                 "tol": STEP_LENGTH_TOL_MM, "ok": same})
    rows += _count_rows([h["diameter"] for h in measured_holes(measured)],
                        [h["diameter"] for h in measured_holes(step_measured)], STEP_LENGTH_TOL_MM,
                        lambda d: f"Ø{round(d, 3):g} delik sayısı", "S_HOLE_COUNT")
    rows += _count_rows(_countersinks(measured), _countersinks(step_measured), STEP_LENGTH_TOL_MM,
                        lambda c: f"{round(c[0], 2):g}° Ø{round(c[1], 3):g} havşa sayısı", "S_COUNTERSINK_COUNT")
    return all(r["ok"] for r in rows), rows
