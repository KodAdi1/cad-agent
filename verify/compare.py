"""Builder result (raw measurements) vs expectations -> verification rows. Pure Python, CAD-independent.

Input: a builder job's result (Fusion: scripts/fusion/build_spec.py); schema and codes in docs/verification.md.
Row: {"code", "severity": ok|info|warning|error, "state": base|edit|restored, "check", "measured", "expected",
      "tol", "source": spec|spec.checks|expected.json|cad}
The same state checks run on the built part, on the edited part (expectations re-derived with the new value)
and on the restored part. Codes in the edit/restored states carry EDIT (V_HOLE_MISSING -> V_EDIT_HOLE_MISSING).
"""
import math

from verify import expectations as ve

LENGTH_TOL_MM = 0.01
VOLUME_REL_TOL = 1e-4
HOLE_MIN_COVERAGE = 0.75  # concave cylinder group covering >= 3/4 turn = hole (quarter fillets 0.25, slot ends 0.5)


ANGLE_TOL_DEG = 0.01


def measured_countersinks(snapshot):
    """Concave cones on an axis (countersinks); fusion.measure.cone_groups. Outer chamfers are convex."""
    return [c for c in snapshot.get("cones", []) if c["axis"] and c["concave"] is True and c["max_diameter"] is not None]


def _same_countersink(e, c):
    """Expected countersunk hole e vs measured cone c: same axis line, angle, large diameter, and the large end on
    the face the hole starts from."""
    cs = e["countersink"]
    return (c["axis"] == e["axis"] and all(abs(float(c["at"][k]) - float(e["at"][k])) <= LENGTH_TOL_MM for k in e["at"])
            and abs(c["angle_deg"] - cs["angle"]) <= ANGLE_TOL_DEG
            and abs(c["max_diameter"] - cs["diameter"]) <= LENGTH_TOL_MM
            and min(abs(end - cs["opening"]) for end in c["range_mm"]) <= LENGTH_TOL_MM)


def fmt_countersink(h):
    cs = h["countersink"]
    return f"{fmt_hole(h)} havşa Ø{round(cs['diameter'], 6):g} {round(cs['angle'], 6):g}° ({h['axis']}={round(cs['opening'], 6) + 0.0:g} yüzünde)"


def fmt_cone(c):
    at = ", ".join(f"{k}={round(float(v), 6) + 0.0:g}" for k, v in sorted(c["at"].items()))
    rng = "–".join(f"{round(v, 6) + 0.0:g}" for v in c["range_mm"])
    return f"{c['axis']} ({at}) Ø{c['max_diameter']:g}→Ø{c['min_diameter']:g} {c['angle_deg']:g}° ({c['axis']} {rng})"


def measured_holes(snapshot):
    return [c for c in snapshot.get("cylinders", []) if c["axis"] and c["concave"] is True
            and c["coverage"] is not None and c["coverage"] >= HOLE_MIN_COVERAGE]


def _same_hole(a, b):
    return (a["axis"] == b["axis"] and abs(float(a["diameter"]) - float(b["diameter"])) <= LENGTH_TOL_MM
            and all(abs(float(a["at"][k]) - float(b["at"][k])) <= LENGTH_TOL_MM for k in a["at"]))


def fmt_hole(h):
    at = ", ".join(f"{k}={round(float(v), 6) + 0.0:g}" for k, v in sorted(h["at"].items()))
    return f"{h['axis']} ({at}) Ø{round(float(h['diameter']), 6):g}"


def _fmt_box(b):
    return "min (" + ", ".join(f"{round(c, 6) + 0.0:g}" for c in b["min"]) + ") max (" + \
        ", ".join(f"{round(c, 6) + 0.0:g}" for c in b["max"]) + ")"


def _code(base, state):
    return base if state == "base" else base[:2] + "EDIT_" + base[2:]


class _Rows:
    def __init__(self):
        self.rows = []

    def add(self, state, check, ok, code, measured=None, expected=None, tol=None, source="spec", bad="error"):
        self.rows.append({"code": None if ok else _code(code, state), "severity": "ok" if ok else bad,
                          "state": state, "check": check, "measured": measured, "expected": expected,
                          "tol": tol, "source": source})

    def info(self, state, check, code, measured=None, expected=None, source="spec"):
        self.rows.append({"code": code, "severity": "info", "state": state, "check": check, "measured": measured,
                          "expected": expected, "tol": None, "source": source})


def _check_state(r, state, snap, derived, explicit):
    r.add(state, "timeline sağlıklı", snap.get("timeline_healthy") is True, "V_TIMELINE",
          snap.get("timeline_healthy"), True, source="cad")
    r.add(state, "tek gövde", snap.get("bodies") == 1, "V_BODY_COUNT", snap.get("bodies"), 1, source="cad")
    if "volume_mm3" not in snap:
        return
    for v in explicit["volume"]:
        tol = VOLUME_REL_TOL * abs(v["value"])
        r.add(state, "hacim (mm³)", abs(snap["volume_mm3"] - v["value"]) <= tol, "V_VOLUME",
              snap["volume_mm3"], round(v["value"], 6), round(tol, 6), v["source"])
    for m in explicit.get("mass", []):   # 1.5: expected mass (drawing / formula), only with the material assigned
        # 11-28: a drawing's mass (spec checks) is a WARNING: the CAD library density of the same material can differ
        # (Fusion "Steel, Cast" 7850 vs the drawing's 7800 kg/m3 -> +0.7 %), and geometry must never be changed to
        # match a mass. Test truth (expected.json) stays an error.
        tol = m["tol_rel"] * abs(m["value"])
        drawing = m["source"] == "spec.checks"
        r.add(state, "kütle (g)", "mass_g" in snap and abs(snap["mass_g"] - m["value"]) <= tol,
              "W_MASS" if drawing else "V_MASS", snap.get("mass_g"), round(m["value"], 6), round(tol, 6), m["source"],
              bad="warning" if drawing else "error")
    for b in explicit["bbox"]:
        dev = max(abs(m - e) for key in ("min", "max") for m, e in zip(snap["bbox"][key], b[key]))
        r.add(state, "bbox (mm)", dev <= LENGTH_TOL_MM, "V_BBOX", _fmt_box(snap["bbox"]), _fmt_box(b),
              LENGTH_TOL_MM, b["source"])

    bound, got = derived["bbox_bound"], snap["bbox"]
    tol = LENGTH_TOL_MM + derived.get("bbox_margin", 0.0)   # profile splines bulge beyond their fit points
    exceeds = any(m < lo - tol for m, lo in zip(got["min"], bound["min"])) or \
        any(m > hi + tol for m, hi in zip(got["max"], bound["max"]))
    smaller = any(m > lo + tol for m, lo in zip(got["min"], bound["min"])) or \
        any(m < hi - tol for m, hi in zip(got["max"], bound["max"]))
    if exceeds and not derived.get("bbox_exact", True):   # smooth multi-section loft bulges (1.3)
        r.add(state, "bbox kesitlerin kutusunu aşıyor (loft şişmesi)", False, "W_BBOX_LOFT_BULGE",
              _fmt_box(got), _fmt_box(bound), round(tol, 6), bad="warning")
    elif exceeds:
        r.add(state, "bbox spec'ten türetilen sınırın içinde", False, "V_BBOX_EXCEEDS_SPEC",
              _fmt_box(got), _fmt_box(bound), round(tol, 6))
    elif smaller:
        r.add(state, "bbox = spec'ten türetilen sınır", False, "W_BBOX_SMALLER_THAN_SPEC",
              _fmt_box(got), _fmt_box(bound), round(tol, 6), bad="warning")
    else:
        r.add(state, "bbox = spec'ten türetilen sınır", True, None, _fmt_box(got), _fmt_box(bound), round(tol, 6))

    measured = measured_holes(snap)
    expected = list(derived["holes"])
    for h in explicit["holes"]:
        if not any(_same_hole(h, e) for e in expected):
            expected.append(h)
    cones = measured_countersinks(snap)
    matched_cones = []
    for e in expected:
        m = next((m for m in measured if _same_hole(e, m)), None)
        src = e["source"] if e["source"] in ("spec.checks", "expected.json") else "spec"
        cone = None
        if e.get("countersink"):
            cone = next((c for c in cones if _same_countersink(e, c)), None)
            r.add(state, f"havşa {fmt_countersink(e)}", cone is not None, "V_COUNTERSINK_MISSING",
                  fmt_cone(cone) if cone else "yok", fmt_countersink(e), LENGTH_TOL_MM, src)
            if cone is not None:
                matched_cones.append(cone)
        # A countersink as deep as the plate leaves no cylinder: the cone's small end is then the hole (probe_09).
        through_cone = cone is not None and abs(cone["min_diameter"] - float(e["diameter"])) <= LENGTH_TOL_MM
        found = fmt_hole(m) if m else ("havşa konisi delik çapına iniyor (silindir yok)" if through_cone else "yok")
        r.add(state, f"delik {fmt_hole(e)}", m is not None or through_cone, "V_HOLE_MISSING",
              found, fmt_hole(e), LENGTH_TOL_MM, src)
        if m is not None and e.get("depth") is not None and m.get("length_mm") is not None:   # 1.5 blind holes
            r.add(state, f"delik derinliği {fmt_hole(e)}", abs(m["length_mm"] - e["depth"]) <= LENGTH_TOL_MM,
                  "V_HOLE_DEPTH", round(m["length_mm"], 6), round(e["depth"], 6), LENGTH_TOL_MM, src)
        if e.get("tip"):   # drill tip cone at the bottom of a blind hole (SolidWorks reports no apex radius)
            tip = next((c for c in cones if c["axis"] == e["axis"] and abs(c["angle_deg"] - e["tip"]) <= ANGLE_TOL_DEG
                        and abs(c["max_diameter"] - float(e["diameter"])) <= LENGTH_TOL_MM
                        and all(abs(float(c["at"][k]) - float(e["at"][k])) <= LENGTH_TOL_MM for k in e["at"])), None)
            r.add(state, f"delik ucu {fmt_hole(e)} {round(e['tip'], 6):g}°", tip is not None, "V_HOLE_TIP",
                  fmt_cone(tip) if tip else "yok", f"{round(e['tip'], 6):g}° koni", ANGLE_TOL_DEG, src)
            if tip is not None:
                matched_cones.append(tip)
    def on_revolve_axis(f):   # an inner face of a revolve around its own axis (bore, sloped wall) is no hole
        return f["axis"] in derived["revolve_axes"] and all(abs(float(v)) <= LENGTH_TOL_MM for v in f["at"].values())
    extra_cones = [c for c in cones if not any(c is x for x in matched_cones)]
    exempt_cones = [c for c in extra_cones if on_revolve_axis(c)]   # 11-28: tractor rim's conical inner wall
    extra_cones = [c for c in extra_cones if not on_revolve_axis(c)]
    extras = [m for m in measured if not any(_same_hole(m, e) for e in expected)]
    exempt = [m for m in extras if on_revolve_axis(m)]
    extras = [m for m in extras if m not in exempt]
    if derived["holes_complete"]:
        for m in extras:
            r.add(state, f"fazla delik {fmt_hole(m)}", False, "V_HOLE_EXTRA", fmt_hole(m), "yok")
        if not extras:
            r.add(state, "fazla delik yok", True, None, len(measured), len(expected))
        for c in extra_cones:
            r.add(state, f"fazla havşa / iç koni {fmt_cone(c)}", False, "V_COUNTERSINK_EXTRA", fmt_cone(c), "yok")
    else:
        r.add(state, "fazla delik kontrolü (spec'ten türetme eksik)", False, "W_HOLES_PARTIAL",
              [fmt_hole(m) for m in extras] or "yok", "; ".join(derived["notes"]), bad="warning")
    for m in exempt:
        r.info(state, f"revolve eksenindeki iç silindir, delik sayılmadı: {fmt_hole(m)}", "I_REVOLVE_BORE")
    for c in exempt_cones:
        r.info(state, f"revolve eksenindeki iç koni, havşa sayılmadı: {fmt_cone(c)}", "I_REVOLVE_CONE")


def verify(spec, result, expected_json=None):
    """result: builder job result. Returns {ok, errors, warnings, codes, rows, notes}."""
    r = _Rows()
    build = result.get("build", {})
    if not build.get("ok"):
        e = build.get("error") or {}
        r.add("base", "build", False, "V_BUILD", f"{e.get('code')} @ {e.get('feature')}: {e.get('message')}",
              "hatasız build", source="cad")
        return _summary(r, [])
    derived = ve.derive(spec)
    explicit = ve.explicit(spec, expected_json, derived["values"])
    assigned = True
    if spec.get("material"):   # 1.5: assigned by name from the CAD library (sw/material.py, fusion/material.py)
        mat = result.get("material") or {}
        assigned = bool(mat.get("assigned"))
        r.add("base", f"malzeme kütüphaneden atandı: {mat.get('name') or spec['material']['name']}", assigned,
              "V_MATERIAL", f"{mat.get('cad_name')} ({mat.get('library')})" if assigned
              else "kütüphanede yok" + (f"; yakın: {', '.join(mat['suggestions'])}" if mat.get("suggestions") else ""),
              "kütüphanede aynı ad", source="cad")
    if not assigned:   # the CAD's default material: a mass check would only repeat V_MATERIAL
        explicit["mass"] = []

    cad = {p["name"]: p for p in result.get("parameters", [])}
    bad = []
    for v in spec["variables"]:
        p, want = cad.get(v["name"]), derived["values"][v["name"]]
        if p is None or not math.isclose(float(p["value"]), want, rel_tol=1e-9, abs_tol=1e-9):
            bad.append(f"{v['name']}: CAD {p['value'] if p else 'yok'} ≠ spec {want:g}")
    r.add("base", f"parametreler = spec değerleri ({len(spec['variables'])})", not bad, "V_PARAM_VALUE",
          bad or "hepsi eşit", "spec değerleri", source="spec")
    unbound = result.get("unbound_parameters", [])
    r.add("base", "model parametreleri değişkene bağlı", not unbound, "V_UNBOUND_PARAM",
          [f"{p['name']}={p['expression']} ({p['role']}, {p['created_by']})" for p in unbound] or "hepsi bağlı",
          "hepsi bağlı", source="cad")
    sk = result.get("sketches_fully_constrained", {})
    under = [k for k, ok in sk.items() if not ok]
    r.add("base", f"sketch'ler tam tanımlı ({len(sk)})", not under, "V_SKETCH_UNDERDEFINED",
          under or "hepsi", "hepsi", source="cad")
    names = [t["name"] for t in result.get("timeline", [])]
    it = iter(names)
    r.add("base", "feature sırası (spec id'leri timeline'da, spec sırasıyla)", all(n in it for n in derived["order"]),
          "V_ORDER", names, derived["order"])
    if not explicit["volume"]:
        r.info("base", "hacim beklentisi yok (spec checks.volume / expected.json); hacim yalnızca raporlanır",
               "I_NO_VOLUME_CHECK", result["measured"].get("volume_mm3"))

    _check_state(r, "base", result["measured"], derived, explicit)
    edit = result.get("edit")
    if edit:
        edited = ve.derive(spec, {edit["variable"]: edit["value"]})
        edited_explicit = ve.explicit(spec, expected_json, edited["values"], include_fixed=False)
        if not assigned:
            edited_explicit["mass"] = []
        _check_state(r, "edit", edit["edited"], edited, edited_explicit)
        _check_state(r, "restored", edit["restored"], derived, explicit)
    else:
        r.add("base", "düzenleme testi", False, "W_NO_EDIT_TEST", "yok", "Degisken=deger", bad="warning")
    return _summary(r, derived["notes"])


def _summary(r, notes):
    errors = [x for x in r.rows if x["severity"] == "error"]
    warnings = [x for x in r.rows if x["severity"] == "warning"]
    return {"ok": not errors, "errors": len(errors), "warnings": len(warnings),
            "codes": sorted({x["code"] for x in errors + warnings}), "rows": r.rows, "notes": notes}
