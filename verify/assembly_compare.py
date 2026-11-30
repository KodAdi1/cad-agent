"""Assembly build result (raw measurements) vs its plan -> verification rows. Pure Python, CAD-independent.

Input: plan (specs/assembly.resolve) + result (Fusion job scripts/fusion/build_assembly.py). Rows have the same
shape as verify.compare rows (state is always "base"). Codes: docs/verification.md (montaj).
Expected per placement = the part's own verified measurements moved by the placement (rigid: same volume).
"""
from specs import assembly as asm
from verify import compare as vc

LENGTH_TOL_MM = vc.LENGTH_TOL_MM
VOLUME_REL_TOL = vc.VOLUME_REL_TOL
INTERFERENCE_TOL_MM3 = 1e-3


def _fmt_box(b):
    return vc._fmt_box(b) if b else "—"


def _text(v):
    if isinstance(v, list):
        return "; ".join(map(str, v)) if v else "—"
    return "—" if v is None else str(v)


def expected_placement(plan, pl):
    part = plan["parts"][pl["part"]]
    snap = part["snapshot"]
    rot, t = pl["rotation"], pl["translation"]
    return {"volume_mm3": float(snap["volume_mm3"]),
            "bbox": asm.transform_bbox(rot, t, snap["bbox"]),
            "holes": [asm.transform_hole(rot, t, h) for h in asm.holes(snap)]}


def _box_ok(m, e):
    return all(abs(a - b) <= LENGTH_TOL_MM for a, b in zip(m["min"] + m["max"], e["min"] + e["max"]))


def _coaxial(ha, hb):
    return (ha["axis"] is not None and ha["axis"] == hb["axis"]
            and all(abs(float(ha["at"][k]) - float(hb["at"][k])) <= LENGTH_TOL_MM for k in ha["at"]))


def mate_coaxial(mate, holes_a, holes_b):
    """(matched count, matched hole list of a): holes of a (Ø diameter_a) that have a coaxial hole of b (Ø diameter_b)."""
    da = float(mate["diameter_a"])
    db = float(mate.get("diameter_b", da))
    sa = [h for h in holes_a if abs(float(h["diameter"]) - da) <= LENGTH_TOL_MM]
    sb = [h for h in holes_b if abs(float(h["diameter"]) - db) <= LENGTH_TOL_MM]
    matched = [h for h in sa if any(_coaxial(h, g) for g in sb)]
    return len(matched), matched


def mate_contact(mate, box_a, box_b):
    """(gap mm along the axis, footprint overlaps): b on the `axis` side of a, faces touching when gap = 0."""
    sign, k = mate["axis"][0], asm.AXES.index(mate["axis"][1])
    gap = box_b["min"][k] - box_a["max"][k] if sign == "+" else box_a["min"][k] - box_b["max"][k]
    overlap = all(min(box_a["max"][q], box_b["max"][q]) - max(box_a["min"][q], box_b["min"][q]) > LENGTH_TOL_MM
                  for q in range(3) if q != k)
    return gap, overlap


PLACEMENT_ROT_TOL = 1e-6


def _matrix_errors(m, pl):
    rot_err = max(abs(m["rot"][r][q] - pl["rotation"][r][q]) for r in range(3) for q in range(3))
    pos_err = max(abs(m["t_mm"][r] - pl["translation"][r]) for r in range(3))
    return rot_err, pos_err


def verify_11(plan, result):
    """assembly_spec 1.1: the CAD's own mates / joints hold, every component is fully defined and sits where the
    mate solver puts it, nothing interferes, and after the edit test the components moved as expected."""
    rows, notes = [], []

    def add(check, ok, code, measured=None, expected=None, tol=None, source="assembly"):
        rows.append({"code": None if ok else code, "severity": "ok" if ok else "error", "state": "base", "check": check,
                     "measured": measured, "expected": expected, "tol": tol, "source": source})

    build = result.get("build", {})
    add("montaj kuruldu", bool(build.get("ok")), "V_ASM_BUILD",
        measured=None if build.get("ok") else f"{build.get('error', {}).get('code')}: {build.get('error', {}).get('message')}",
        expected="hatasız", source="cad")
    if not build.get("ok"):
        return _summary(rows, notes)
    add("CAD ağacı sağlıklı", bool(result.get("tree_ok")), "V_TIMELINE",
        measured=result.get("tree_problems") or [t["name"] for t in result.get("timeline", []) if not t.get("is_group")
                                                 and t["health"] != "HealthyFeatureHealthState"] or "sağlıklı",
        expected="sağlıklı", source="cad")
    for rel in result.get("relations", []):
        add(f"{rel['kind']} {rel['name']}: {rel['component']} ↔ {rel['partner']} (mate {', '.join(map(str, rel['mates']))})",
            bool(rel.get("ok")), "V_MATE_ERROR", measured=rel.get("message") or ("hatasız" if rel.get("ok") else "hatalı"),
            expected="hatasız", source="cad")
    for pl in plan["placements"]:
        c = result.get("components", {}).get(pl["id"])
        if not c:
            add(f"{pl['id']}: bileşen var", False, "V_PLACEMENT", measured="yok", expected=pl["part"])
            continue
        defined = c.get("defined")
        how = "sabit" if pl["fixed"] else "mate'lerle"
        add(f"{pl['id']}: tam tanımlı ({how})", defined is True, "V_ASM_UNDERDEFINED",
            measured={True: "tam tanımlı", False: "serbest", None: "okunamadı"}.get(defined, str(defined)),
            expected="tam tanımlı", source="cad")
        rot_err, pos_err = _matrix_errors(c["matrix"], pl)
        add(f"{pl['id']}: konum = mate çözümü", rot_err <= PLACEMENT_ROT_TOL and pos_err <= LENGTH_TOL_MM, "V_PLACEMENT",
            measured=f"öteleme {c['matrix']['t_mm']}" + (f", döndürme farkı {rot_err:.2g}" if rot_err > PLACEMENT_ROT_TOL else ""),
            expected=f"öteleme {[round(v, 6) + 0.0 for v in pl['translation']]}", tol=LENGTH_TOL_MM, source="mate çözücü")
    bad = [r for r in (result.get("interference") or []) if r["volume_mm3"] > INTERFERENCE_TOL_MM3]
    add("parçalar iç içe değil (çakışma analizi, değen yüzler hariç)", not bad, "V_INTERFERENCE",
        measured=[f"{r['a']}–{r['b']}: {r['volume_mm3']:g} mm³" for r in bad] or "çakışma yok",
        expected="çakışma yok", tol=INTERFERENCE_TOL_MM3, source="cad")
    test = plan.get("edit_test")
    if test:
        e = result.get("edit")
        label = f"düzenleme {test['part']}.{test['variable']} = {test['value']:g}"
        if not e or not e.get("ok"):
            add(f"{label}: yapıldı", False, "V_EDIT_MATES", measured=(e or {}).get("error", "yapılmadı"), expected="yapıldı",
                source="cad")
        else:
            broken = [r["name"] for r in e.get("relations", []) if not r["ok"]]
            add(f"{label}: mate'ler hatasız", not broken and e.get("tree_ok", True) is not False, "V_EDIT_MATES",
                measured=broken or "hatasız", expected="hatasız", source="cad")
            by_id = {pl["id"]: pl for pl in plan["placements"]}
            for cid, want in test["expect_move"].items():
                got = e.get("components", {}).get(cid)
                move = None if got is None else [round(g - p, 6) + 0.0 for g, p in zip(got["t_mm"], by_id[cid]["translation"])]
                add(f"{label}: {cid} kayması (mm)", move is not None and all(abs(m - w) <= LENGTH_TOL_MM for m, w in zip(move, want)),
                    "V_EDIT_MOVE", measured=move, expected=list(want), tol=LENGTH_TOL_MM, source="edit_test")
            add(f"{label}: geri alınınca konumlar yine mate çözümünde", e.get("restored") is True, "V_EDIT_MOVE",
                measured="evet" if e.get("restored") else "hayır", expected="evet", source="cad")
    return _summary(rows, notes)


def verify(plan, result):
    if plan.get("assembly_version") == "1.1":
        return verify_11(plan, result)
    rows, notes = [], []

    def add(check, ok, code, measured=None, expected=None, tol=None, source="assembly", bad="error"):
        rows.append({"code": None if ok else code, "severity": "ok" if ok else bad, "state": "base", "check": check,
                     "measured": measured, "expected": expected, "tol": tol, "source": source})

    build = result.get("build", {})
    add("montaj kuruldu", bool(build.get("ok")), "V_ASM_BUILD",
        measured=None if build.get("ok") else f"{build.get('error', {}).get('code')}: {build.get('error', {}).get('message')}",
        expected="hatasız", source="cad")
    if not build.get("ok"):   # a failed build is reported once, not as a chain of missing placements and mates
        return _summary(rows, notes)
    measured = result.get("placements", {})
    add("timeline sağlıklı (gruplar hariç)", bool(result.get("timeline_healthy")), "V_TIMELINE",
        measured=[t["name"] for t in result.get("timeline", []) if not t.get("is_group")
                  and t["health"] != "HealthyFeatureHealthState"] or "sağlıklı", expected="sağlıklı", source="cad")

    total_m, total_e = 0.0, 0.0
    for pl in plan["placements"]:
        e = expected_placement(plan, pl)
        total_e += e["volume_mm3"]
        m = measured.get(pl["id"])
        if not m or not m.get("bodies"):
            add(f"{pl['id']}: yerleşim var", False, "V_PLACEMENT_MISSING", measured="yok", expected=pl["part"])
            continue
        total_m += m["volume_mm3"]
        tol = VOLUME_REL_TOL * e["volume_mm3"]
        add(f"{pl['id']}: hacim (mm³) = {pl['part']}", abs(m["volume_mm3"] - e["volume_mm3"]) <= tol, "V_PLACEMENT_VOLUME",
            measured=m["volume_mm3"], expected=round(e["volume_mm3"], 6), tol=round(tol, 6), source="build_log")
        add(f"{pl['id']}: sınır kutusu (dünya)", _box_ok(m["bbox"], e["bbox"]), "V_PLACEMENT_BBOX",
            measured=_fmt_box(m["bbox"]), expected=_fmt_box(e["bbox"]), tol=LENGTH_TOL_MM, source="build_log + yerleşim")
        if all(h["axis"] for h in e["holes"]):
            got = asm.holes(m)
            missing = [h for h in e["holes"] if not any(vc._same_hole(h, g) for g in got)]
            extra = [g for g in got if not any(vc._same_hole(h, g) for h in e["holes"])]
            add(f"{pl['id']}: delikler (dünya, {len(e['holes'])})", not missing and not extra, "V_PLACEMENT_HOLES",
                measured=[vc.fmt_hole(h) for h in missing + extra] or f"{len(got)} delik yerinde",
                expected=f"{len(e['holes'])} delik", tol=LENGTH_TOL_MM, source="build_log + yerleşim")
        else:
            notes.append(f"{pl['id']}: döndürme 90°'nin katı değil; delik konumları kontrol edilmedi")

    for i, mate in enumerate(plan.get("mates", [])):
        ma, mb = measured.get(mate["a"]), measured.get(mate["b"])
        if not (ma and mb and ma.get("bodies") and mb.get("bodies")):
            add(f"eşleşme {i + 1} ({mate['type']} {mate['a']}–{mate['b']})", False, "V_MATE_MISALIGNED",
                measured="yerleşim eksik", expected="iki yerleşim")
            continue
        if mate["type"] == "coaxial":
            n, matched = mate_coaxial(mate, asm.holes(ma), asm.holes(mb))
            db = mate.get("diameter_b", mate["diameter_a"])
            add(f"eşleşme {i + 1}: {mate['a']} Ø{mate['diameter_a']:g} ↔ {mate['b']} Ø{db:g} eş eksenli",
                n >= mate["count"], "V_MATE_MISALIGNED", measured=f"{n} delik", expected=f"en az {mate['count']}",
                tol=LENGTH_TOL_MM)
        else:
            gap, overlap = mate_contact(mate, ma["bbox"], mb["bbox"])
            add(f"eşleşme {i + 1}: {mate['b']}, {mate['a']}'nın {mate['axis']} yüzüne değiyor",
                abs(gap) <= LENGTH_TOL_MM and overlap, "V_MATE_MISALIGNED",
                measured=f"aralık {round(gap, 6) + 0.0:g} mm" + ("" if overlap else ", izdüşümler örtüşmüyor"),
                expected="aralık 0, izdüşüm örtüşür", tol=LENGTH_TOL_MM)

    bad = [r for r in (result.get("interference") or []) if r["volume_mm3"] > INTERFERENCE_TOL_MM3]
    add("parçalar iç içe değil (çakışma analizi, değen yüzler hariç)", not bad, "V_INTERFERENCE",
        measured=[f"{r['a']}–{r['b']}: {r['volume_mm3']:g} mm³" for r in bad] or "çakışma yok",
        expected="çakışma yok", tol=INTERFERENCE_TOL_MM3, source="cad")
    tol = VOLUME_REL_TOL * total_e
    add("toplam hacim = parçaların toplamı (mm³)", abs(total_m - total_e) <= tol, "V_ASM_VOLUME",
        measured=round(total_m, 6), expected=round(total_e, 6), tol=round(tol, 6), source="build_log")
    return _summary(rows, notes)


def _summary(rows, notes):
    errors = [r for r in rows if r["severity"] == "error"]
    warnings = [r for r in rows if r["severity"] == "warning"]
    codes = sorted({r["code"] for r in rows if r["code"]})
    return {"ok": not errors, "errors": len(errors), "warnings": len(warnings), "codes": codes,
            "rows": rows, "notes": notes}


STEP_LENGTH_TOL_MM = 0.05     # two independent CAD models (same as verify.step_compare)
STEP_VOLUME_REL_TOL = 1e-3
UP_TO_Y = {"y": [], "z": [{"axis": "X", "deg": -90}]}   # (X, Y, Z)_Z-up -> (X, Z, -Y): Z becomes +Y


def _step_bodies(step_result, up):
    rot = asm.rotation_matrix(UP_TO_Y[up])
    out = []
    for b in step_result["bodies"]:
        if "measured" not in b:
            continue
        m = b["measured"]
        out.append({"name": b.get("occurrence") or b["component"], "volume_mm3": float(m["volume_mm3"]),
                    "bbox": asm.transform_bbox(rot, [0, 0, 0], m["bbox"]),
                    "holes": [asm.transform_hole(rot, [0, 0, 0], h) for h in asm.holes(m)]})
    return out


def _near(a, b, tol):
    return all(abs(x - y) <= tol for x, y in zip(a["min"] + a["max"], b["min"] + b["max"]))


def _same_hole_step(h, g):
    return (h["axis"] is not None and h["axis"] == g["axis"] and abs(h["diameter"] - g["diameter"]) <= STEP_LENGTH_TOL_MM
            and all(abs(float(h["at"][k]) - float(g["at"][k])) <= STEP_LENGTH_TOL_MM for k in h["at"]))


def compare_to_step(plan, result, step_result, up="z"):
    """Each placement of a built assembly vs the bodies of a truth STEP assembly (fusion measure_step result), in
    world coordinates: a STEP body with the same box (±0.05 mm) and volume (±0.1 %), then the same holes. The STEP's
    up axis is turned to +Y (our builds). Unmatched STEP bodies are reported as information (e.g. parts the
    assembly leaves out). Returns (ok, rows); rows like verify.step_compare."""
    bodies = _step_bodies(step_result, up)
    used, rows = set(), []
    for pl in plan["placements"]:
        m = result["placements"].get(pl["id"])
        if not m or not m.get("bodies"):
            rows.append({"check": f"{pl['id']}: yerleşim", "code": "S_ASM_PLACEMENT", "measured": "yok",
                         "expected": "kurulmuş yerleşim", "tol": None, "ok": False})
            continue
        found = [i for i, s in enumerate(bodies) if i not in used and _near(m["bbox"], s["bbox"], STEP_LENGTH_TOL_MM)
                 and abs(m["volume_mm3"] - s["volume_mm3"]) <= STEP_VOLUME_REL_TOL * s["volume_mm3"]]
        if not found:
            free = [s for i, s in enumerate(bodies) if i not in used] or bodies
            near = min(free, key=lambda s: sum(abs(x - y) for x, y in zip(m["bbox"]["min"] + m["bbox"]["max"],
                                                                           s["bbox"]["min"] + s["bbox"]["max"])))
            rows.append({"check": f"{pl['id']}: aynı kutu ve hacimde STEP gövdesi", "code": "S_ASM_PLACEMENT",
                         "measured": f"{_fmt_box(m['bbox'])}, {m['volume_mm3']:g} mm³",
                         "expected": f"en yakın {near['name']}: {_fmt_box(near['bbox'])}, {near['volume_mm3']:g} mm³",
                         "tol": STEP_LENGTH_TOL_MM, "ok": False})
            continue
        i = found[0]
        used.add(i)
        s = bodies[i]
        rows.append({"check": f"{pl['id']} ↔ {s['name']}: kutu (dünya) ve hacim", "code": None,
                     "measured": f"{_fmt_box(m['bbox'])}, {m['volume_mm3']:g} mm³",
                     "expected": f"{_fmt_box(s['bbox'])}, {s['volume_mm3']:g} mm³", "tol": STEP_LENGTH_TOL_MM, "ok": True})
        ours = asm.holes(m)
        missing = [h for h in s["holes"] if not any(_same_hole_step(h, g) for g in ours)]
        extra = [g for g in ours if not any(_same_hole_step(g, h) for h in s["holes"])]
        ok = not missing and not extra
        rows.append({"check": f"{pl['id']} ↔ {s['name']}: delikler (dünya, {len(s['holes'])})",
                     "code": None if ok else "S_ASM_HOLES",
                     "measured": [f"eksik {vc.fmt_hole(h)}" for h in missing] + [f"fazla {vc.fmt_hole(h)}" for h in extra]
                     or f"{len(ours)} delik yerinde", "expected": f"{len(s['holes'])} delik", "tol": STEP_LENGTH_TOL_MM,
                     "ok": ok})
    for i, s in enumerate(bodies):
        if i not in used:
            rows.append({"check": f"STEP gövdesi {s['name']}: montajda karşılığı yok", "code": None, "info": True,
                         "measured": "—", "expected": f"{_fmt_box(s['bbox'])}, {s['volume_mm3']:g} mm³", "tol": None,
                         "ok": True})
    return all(r["ok"] for r in rows), rows


def _vec_text(v):
    return ", ".join(f"{round(c, 6) + 0.0:g}" for c in v)


def _ref_text(r):
    if r["kind"] == "face":
        return f"{r['component']} yüz ({_vec_text(r['point'])}) n ({_vec_text(r['dir'])})"
    return f"{r['component']} Ø{r['diameter']:g} ({_vec_text(r['point'])}) eksen ({_vec_text(r['dir'])})"


def _verification_lines(v):
    lines = ["", "## Doğrulama", "", "| Durum | Kontrol | Ölçülen | Beklenen | Tolerans |", "|---|---|---|---|---|"]
    mark = {"ok": "OK", "error": "HATA", "warning": "UYARI", "info": "BİLGİ"}
    for r in v["rows"]:
        code = f" `{r['code']}`" if r["code"] else ""
        lines.append(f"| {mark[r['severity']]}{code} | {r['check']} | {_text(r['measured'])} "
                     f"| {_text(r['expected'])} | {'' if r['tol'] is None else r['tol']} |")
    return lines + [f"\nNot: {n}" for n in v["notes"]]


def _render_11(record):
    plan, result, v = record["plan"], record["result"], record["verification"]
    lines = [f"# {plan['name']} — montaj raporu (mate'ler, {result.get('cad', {}).get('name', plan.get('cad'))})", "",
             f"Spec: `{record['assembly_spec']}` · iş `{record['job_id']}` · {record['created_iso']}",
             f"Sonuç: **{'OK' if v['ok'] else 'BAŞARISIZ'}** ({v['errors']} hata, {v['warnings']} uyarı"
             + (f": {', '.join(v['codes'])}" if v["codes"] else "") + ")", "", "## Parçalar", "",
             "| Parça | build_log | Model | Hacim mm³ |", "|---|---|---|---|"]
    for pid, p in plan["parts"].items():
        lines.append(f"| {pid} | `{p['build_log']}` | `{p['model']}` | {p['snapshot'].get('volume_mm3')} |")
    lines += ["", "## Bileşenler (konum mate çözümünden)", "",
              "| Bileşen | Parça | Konumu veren | Öteleme (mm) | Döndürme (satırlar) |", "|---|---|---|---|---|"]
    for pl in plan["placements"]:
        src = "sabit" if pl["fixed"] else f"mate {', '.join(map(str, pl['mates']))}"
        rot = "; ".join(_vec_text(row) for row in pl["rotation"])
        lines.append(f"| {pl['id']} | {pl['part']} | {src} | {_vec_text(pl['translation'])} | {rot} |")
    lines += ["", "## Mate'ler", "", "| # | Tip | a | b | Hizalama | Uzaklık mm |", "|---|---|---|---|---|---|"]
    for i, m in enumerate(plan["mates"]):
        offset = f"{m['offset']:g}" if m["type"] == "coincident" else "—"
        lines.append(f"| {i} | {m['type']} | {_ref_text(m['a'])} | {_ref_text(m['b'])} | {m['align']} | {offset} |")
    if result.get("relations"):
        lines += ["", "## CAD ilişkileri", "", "| Ad | Tür | Bileşen | Ortak | Durum | Ayrıntı |", "|---|---|---|---|---|---|"]
        for r in result["relations"]:
            detail = ", ".join(f"{k} {r[k]}" for k in ("flip", "angle_deg", "offset_mm", "mate_type", "align") if k in r)
            lines.append(f"| {r['name']} | {r['kind']} | {r['component']} | {r['partner']} | "
                         f"{'hatasız' if r.get('ok') else 'HATALI'} | {detail} |")
    lines += _verification_lines(v)
    e = result.get("edit")
    if e and e.get("ok"):
        lines += ["", f"Düzenleme testi: `{e['variable']}` {e['old']} → {e['new']}, sonra geri alındı."]
    if result.get("parameters"):
        lines += ["", "## Değişkenler (montajda)", "",
                  ", ".join(f"`{p['name']}` = {p['expression']}" for p in result["parameters"])]
    if record.get("export"):
        lines += ["", "## Dosyalar", ""] + [f"- `{p}`" for p in record["export"]["files"]]
    return "\n".join(lines) + "\n"


def render(record):
    """report.md of an assembly build (build_assembly.py --export)."""
    if record["plan"].get("assembly_version") == "1.1":
        return _render_11(record)
    plan, result, v = record["plan"], record["result"], record["verification"]
    lines = [f"# {plan['name']} — montaj raporu", "",
             f"Spec: `{record['assembly_spec']}` · iş `{record['job_id']}` · {record['created_iso']}",
             f"Sonuç: **{'OK' if v['ok'] else 'BAŞARISIZ'}** ({v['errors']} hata, {v['warnings']} uyarı"
             + (f": {', '.join(v['codes'])}" if v["codes"] else "") + ")", "", "## Parçalar", "",
             "| Parça | build_log | f3d | Hacim mm³ |", "|---|---|---|---|"]
    for pid, p in plan["parts"].items():
        lines.append(f"| {pid} | `{p['build_log']}` | `{p['f3d']}` | {p['snapshot'].get('volume_mm3')} |")
    lines += ["", "## Yerleşimler", "", "| Yerleşim | Parça | Döndürme | Öteleme (mm) | Occurrence |", "|---|---|---|---|---|"]
    for pl in plan["placements"]:
        rot = ", ".join(f"{r['axis']} {r['deg']:g}°" for r in pl["rotate"]) or "—"
        occ = result.get("placements", {}).get(pl["id"], {}).get("occurrence", "—")
        lines.append(f"| {pl['id']} | {pl['part']} | {rot} | {', '.join(f'{c:g}' for c in pl['translation'])} | {occ} |")
    lines += ["", "## Doğrulama", "", "| Durum | Kontrol | Ölçülen | Beklenen | Tolerans |", "|---|---|---|---|---|"]
    mark = {"ok": "OK", "error": "HATA", "warning": "UYARI", "info": "BİLGİ"}
    for r in v["rows"]:
        code = f" `{r['code']}`" if r["code"] else ""
        lines.append(f"| {mark[r['severity']]}{code} | {r['check']} | {_text(r['measured'])} "
                     f"| {_text(r['expected'])} | {'' if r['tol'] is None else r['tol']} |")
    for n in v["notes"]:
        lines.append(f"\nNot: {n}")
    if result.get("parameters"):
        lines += ["", "## Değişkenler (montajda; çakışan adlara Fusion `_1`, `_2` ekler)", "",
                  ", ".join(f"`{p['name']}` = {p['expression']}" for p in result["parameters"])]
    if record.get("export"):
        lines += ["", "## Dosyalar", ""] + [f"- `{p}`" for p in record["export"]["files"]]
    return "\n".join(lines) + "\n"
