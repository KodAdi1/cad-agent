"""report.md for a verified build (builder rule 8). Pure Python; Turkish text.

Input: the build record written by scripts/build_part.py (spec path, expected path, edit, raw builder result,
verification, export info) and the spec. The visual comparison section puts the spec's input images next to
the CAD views and lists what to look for; its "Sonuç" column is filled in by the verifier agent (Faz 4).
"""
import os
from pathlib import Path

from specs import expressions as sx
from verify import expectations as ve
from verify.compare import fmt_hole, measured_holes

MARK = {"ok": "✔", "error": "✘", "warning": "⚠", "info": "ℹ"}
STATE_TITLE = {"base": "Kurulan parça", "edit": "Düzenlenmiş hal", "restored": "Geri alınmış hal"}
SOURCE_TEXT = {"verildi": "verildi", "gorselden": "görselden", "VARSAYIM": "**VARSAYIM**", "turetildi": "türetildi"}
VIEW_ORDER = ["iso", "front", "top", "right", "front_cizim", "top_cizim", "right_cizim"]
VIEW_TITLE = {"iso": "İzometrik", "front": "Ön", "top": "Üst", "right": "Sağ",
              "front_cizim": "Ön (teknik resim)", "top_cizim": "Üst (teknik resim)", "right_cizim": "Sağ (teknik resim)"}
OPERATION = {"new_body": "yeni gövde", "join": "birleştir", "cut": "kes"}
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")


def _cell(v):
    if isinstance(v, list):
        text = "; ".join(map(str, v)) if v else "—"
    else:
        text = "—" if v is None else str(v)
    return text.replace("|", "\\|").replace("\n", " ")


def _num(x):
    return f"{round(float(x), 6) + 0.0:g}"


def _val(expr, values):
    """'Plaka_En' -> '120 (Plaka_En)'; '0' -> '0'."""
    v = _num(sx.evaluate(expr, values))
    return v if expr.strip() == v else f"{v} ({expr})"


def _plane(p):
    if p["ref"] in ("XY", "XZ", "YZ"):
        return f"{p['ref']} düzlemi"
    if p["ref"] == "offset":
        return f"{p['base']} düzlemine {p['distance']} uzaklıkta"
    if p["ref"] == "angled":   # 1.4 (11-28: the tractor steering wheel's spokes crashed the report here)
        return f"{p['base']} düzleminin {p['axis']} ekseni etrafında {p['angle']} döndürülmüşü"
    return f"{p['normal']} yönlü yüz"


def _feature_line(f, sketches, values, fixed_geometry=None):
    t = f["type"]
    if t == "extrude":
        sk = sketches[f["sketch"]]
        ext = f["extent"]
        kinds = ", ".join(sorted({e["type"] for e in sk["entities"]}))
        if ext["type"] == "through_all":
            depth = "boydan boya"
        elif ext["type"] == "symmetric":
            depth = f"simetrik toplam {_val(ext['distance'], values)} mm"
        elif ext["type"] == "two_sides":
            depth = f"normal yönde {_val(ext['distance'], values)} mm, ters yönde {_val(ext['distance2'], values)} mm"
        elif ext["type"] == "to_face":
            depth = "yüze kadar"
        else:
            side = "normal" if ext.get("direction", "normal") == "normal" else "ters"
            depth = f"{_val(ext['distance'], values)} mm, {side} yönde"
        if "taper_angle" in f:
            depth += f", eğim {_val(f['taper_angle'], values)}°"
        if "thin" in f:
            depth += f", ince cidar {_val(f['thin']['thickness'], values)} mm ({f['thin']['side']})"
        return f"Ekstrüzyon ({OPERATION[f['operation']]}): {f['sketch']} ({kinds}, {_plane(sk['plane'])}), {depth}"
    if t == "sweep":
        return f"Sweep ({OPERATION[f['operation']]}): {f['profile']} kesiti, {f['path']} yolu boyunca"
    if t == "draft":
        return (f"Draft: {len(f['faces'])} yüz, {_val(f['angle'], values)}°, nötr düzlem {_plane(f['neutral'])}, "
                f"çekme {f['pull']}")
    if t == "rib":
        return f"Nervür: {f['sketch']} çizgisi, {_val(f['thickness'], values)} mm"
    if t == "shell":
        open_faces = f", {len(f['remove_faces'])} yüz açık" if f.get("remove_faces") else ""
        return f"Kabuk: {_val(f['thickness'], values)} mm{open_faces}"
    if t == "loft":
        return f"Loft ({OPERATION[f['operation']]}): " + " → ".join(f["sections"])
    if t == "revolve":
        angle = f"{_val(f['angle'], values)}°" if "angle" in f else "tam tur"
        return f"Döndürme ({OPERATION[f['operation']]}): {f['sketch']}, {f['axis']} ekseni etrafında, {angle}"
    if t == "hole":
        depth = "boydan boya" if f["depth"]["type"] == "through_all" else f"{_val(f['depth']['depth'], values)} mm derin"
        std = f", {f['standard']['designation']} {f['standard']['fit']}" if "standard" in f else ""
        fixed = isinstance(f["positions"], dict)
        count = len(fixed_geometry["points"][f["positions"]["fixed_points"]]) if fixed else len(f["positions"])
        where = " (sabit konumlar)" if fixed else ""
        cs = f.get("countersink")
        cs_text = f", havşa Ø{_val(cs['diameter'], values)} mm {_val(cs['angle'], values)}° (deliğin başladığı yüzde)" if cs else ""
        return f"Delik: Ø{_val(f['diameter'], values)} mm{cs_text}, {depth}, {count} konum{where}, {_plane(f['plane'])}{std}"
    if t == "pattern_rectangular":
        dirs = [f"{f[k]['axis']} yönünde {_val(f[k]['count'], values)} adet × {_val(f[k]['spacing'], values)} mm"
                for k in ("dir1", "dir2") if k in f]
        return f"Dikdörtgen desen ({', '.join(f['features'])}): " + "; ".join(dirs)
    if t == "pattern_circular":
        angle = f"{_val(f['angle'], values)}°" if "angle" in f else "tam tur"
        return f"Dairesel desen ({', '.join(f['features'])}): {f['axis']} ekseni, {_val(f['count'], values)} adet, {angle}"
    if t == "mirror":
        return f"Ayna ({', '.join(f['features'])}): {f['plane']} düzlemine göre"
    if t == "fillet":
        return f"Yuvarlatma: R{_val(f['radius'], values)} mm, {f['edges']['expect_count']} kenar"
    if t == "chamfer":
        return f"Pah: {_val(f['distance'], values)} mm (45°), {f['edges']['expect_count']} kenar"
    return t


def visual_checklist(spec, derived):
    """(what, expected) lines a reviewer checks against the input images."""
    values = derived["values"]
    lo, hi = derived["bbox_bound"]["min"], derived["bbox_bound"]["max"]
    items = [("Genel ölçüler (X × Y × Z)", " × ".join(_num(b - a) for a, b in zip(lo, hi)) + " mm")]
    groups = {}
    for h in derived["holes"]:
        groups.setdefault((h["axis"], round(h["diameter"], 6)), []).append(h)
    for (axis, d), holes in groups.items():
        at = "; ".join("(" + ", ".join(f"{k}={_num(v)}" for k, v in sorted(h["at"].items())) + ")" for h in holes)
        items.append((f"{len(holes)} × Ø{_num(d)} delik, {axis} ekseni", at))
    if not derived["holes"]:
        items.append(("Delik", "yok"))
    sketches = {f["id"]: f for f in spec["features"] if f["type"] == "sketch"}
    for f in spec["features"]:
        if f["type"] != "sketch":
            items.append((f["id"], _feature_line(f, sketches, values, spec.get("fixed_geometry"))))
    for v in spec["variables"]:
        if v["source"] == "VARSAYIM":
            items.append((f"VARSAYIM: {v['name']}", f"{_num(values[v['name']])} {v['unit']} — görselde doğrulayın"
                          + (f" ({v['note']})" if v.get("note") else "")))
    return items


def _rel(target, start):
    return Path(os.path.relpath(target, start)).as_posix()


def render(record, spec, project_root, report_path):
    """Markdown text of report.md. report_path: where it will be written (for relative links)."""
    result, verification = record["result"], record["verification"]
    derived = ve.derive(spec) if result["build"]["ok"] else None
    report_dir = Path(report_path).parent
    lines = [f"# {spec['part']['name']} — yapım ve doğrulama raporu", ""]
    if spec["part"].get("description"):
        lines += [spec["part"]["description"], ""]
    codes = f" ({', '.join(verification['codes'])})" if verification["codes"] else ""
    lines += [f"**Sonuç: {'✔ OK' if verification['ok'] else '✘ BAŞARISIZ'}** — {verification['errors']} hata, "
              f"{verification['warnings']} uyarı{codes}", "",
              "| | |", "|---|---|",
              f"| Spec | `{record['spec']}` |",
              f"| Beklenen değerler | {('`' + record['expected'] + '`') if record.get('expected') else 'yalnızca spec (ve checks)'} |",
              f"| CAD | {result['cad']['name']} {result['cad']['version']} |",
              f"| Tarih | {record.get('created_iso', '—')} |",
              f"| Düzenleme testi | {('`' + record['edit'] + '`') if record.get('edit') else 'yok'} |", ""]

    lines += ["## Değişkenler", "", "| Ad | Spec | Birim | CAD değeri | Kaynak | Not |", "|---|---|---|---|---|---|"]
    cad = {p["name"]: p for p in result.get("parameters", [])}
    for v in spec["variables"]:
        spec_text = v["expr"] if "expr" in v else _num(v["value"])
        cad_text = _num(cad[v["name"]]["value"]) if v["name"] in cad else "—"
        lines.append(f"| {v['name']} | `{spec_text}` | {v['unit']} | {cad_text} | {SOURCE_TEXT[v['source']]} "
                     f"| {_cell(v.get('note', ''))} |")
    lines.append("")

    fixed = spec.get("fixed_geometry")
    if fixed:
        n_points = sum(len(pts) for pts in fixed.get("points", {}).values())
        lines += [f"**Sabit geometri:** {len(fixed.get('loops', {}))} kapalı hat ve {n_points} delik konumu "
                  f"`{fixed['source']['file']}` dosyasından alındı. Bunlar değişkenlere bağlı değildir; "
                  "değiştirmek için çizim düzeltilir ve spec yeniden üretilir.", ""]

    assumptions = [v for v in spec["variables"] if v["source"] == "VARSAYIM"]
    lines += ["## Varsayımlar ve belirsizlikler", ""]
    for v in assumptions:
        lines.append(f"- **{v['name']}** = {_num(v['value'])} {v['unit']} (VARSAYIM){': ' + v['note'] if v.get('note') else ''}")
    for u in spec.get("uncertainties", []):
        lines.append(f"- {u['about']}: {u['question']}")
    lines += [""] if assumptions or spec.get("uncertainties") else ["Yok.", ""]

    measured = result.get("measured") or {}
    mat = result.get("material") or {}
    if spec.get("material") or spec["part"].get("number"):   # 1.5: library material by name, mass properties
        lines += ["## Malzeme ve kütle özellikleri", "", "| | |", "|---|---|"]
        if mat.get("assigned"):
            density = f", {_num(mat['density'])} kg/m³" if mat.get("density") is not None else ""
            lines.append(f"| Malzeme | {mat['cad_name']} ({mat.get('library')}){density} |")
        elif spec.get("material"):
            near = f"; yakın adlar: {', '.join(mat['suggestions'])}" if mat.get("suggestions") else ""
            lines.append(f"| Malzeme | **atanmadı**: {mat.get('name') or spec['material']['name']!r} CAD kütüphanesinde yok{near} |")
        else:
            lines.append("| Malzeme | çizimde yok, atanmadı (CAD'de sonradan atanabilir) |")
        if mat.get("assigned") and "mass_g" in measured:
            ine = measured.get("inertia_com_g_mm2") or {}
            com_mm = ", ".join(_num(round(c, 3)) for c in measured.get("center_of_mass_mm", []))
            lines += [f"| Kütle | {_num(round(measured['mass_g'], 3))} g |",
                      f"| Ağırlık merkezi | ({com_mm}) mm |",
                      f"| Atalet (ağırlık merkezinde) | Ixx {_num(ine.get('Ixx'))}, Iyy {_num(ine.get('Iyy'))}, "
                      f"Izz {_num(ine.get('Izz'))}; Pxy {_num(ine.get('Pxy'))}, Pyz {_num(ine.get('Pyz'))}, "
                      f"Pxz {_num(ine.get('Pxz'))} g·mm² |"]
        if spec["part"].get("number"):
            lines.append(f"| Parça no | {spec['part']['number']} |")
        lines.append("")

    lines += ["## Feature ağacı", ""]
    if result["build"]["ok"]:
        lines += ["| # | Ad | Durum |", "|---|---|---|"]
        for i, t in enumerate(result.get("timeline", []), 1):
            state = "sağlıklı" if t["health"] == "HealthyFeatureHealthState" else f"**{t['health']}** {t.get('message', '')}"
            lines.append(f"| {i} | {t['name']} | {state} |")
        lines.append("")
        if result.get("cad_defaults"):
            lines += ["CAD'in kendi ayar parametreleri (ölçü değil, varsayılan değerinde): "
                      + ", ".join(f"`{p['name']} = {p['expression']}` ({p['role']}, {p['created_by']})"
                                  for p in result["cad_defaults"]), ""]
    else:
        e = result["build"]["error"]
        lines += [f"Build durdu: **{e['code']}** @ `{e['feature']}` — {e['message']} (son başarılı adım: {e['last_ok']})", ""]

    lines += ["## Doğrulama"]
    state = None
    for row in verification["rows"]:
        if row["state"] != state:
            state = row["state"]
            title = STATE_TITLE[state]
            if state in ("edit", "restored") and result.get("edit"):
                e = result["edit"]
                title += f" (`{e['variable']} = {e['expression'] if state == 'edit' else e['restored_expression']}`)"
            lines += ["", f"### {title}", "", "| | Kontrol | Ölçülen | Beklenen | Tolerans | Kaynak | Kod |",
                      "|---|---|---|---|---|---|---|"]
        tol = "—" if row["tol"] is None else f"±{row['tol']:g}"
        lines.append(f"| {MARK[row['severity']]} | {_cell(row['check'])} | {_cell(row['measured'])} "
                     f"| {_cell(row['expected'])} | {tol} | {row['source']} | {row['code'] or ''} |")
    lines.append("")
    for note in verification.get("notes", []):
        lines.append(f"- not: {note}")
    if result.get("measured"):
        holes = measured_holes(result["measured"])
        others = [c for c in result["measured"].get("cylinders", []) if c not in holes]
        if others:
            lines += ["", "Delik sayılmayan silindirik yüzler (fillet, dış çap vb.): " + "; ".join(
                f"{fmt_hole(c) if c['axis'] else 'eğik eksen'} {'içbükey' if c['concave'] is True else 'dışbükey'}, "
                f"kapsama {c['coverage']}" for c in others)]
    lines.append("")

    lines += ["## Görsel karşılaştırma", ""]
    inputs = [p for p in spec.get("inputs", []) if p.lower().endswith(IMAGE_EXT)]
    if inputs:
        lines += ["**Girdi görselleri**", ""]
        lines += [f"![{Path(p).name}]({_rel(Path(project_root) / p, report_dir)})" for p in inputs]
        lines.append("")
    else:
        lines += ["Spec'te girdi görseli yok (`inputs`).", ""]
    views = {Path(p).stem: Path(p) for p in (record.get("export") or {}).get("files", {}) if p.endswith(".png")}
    for title, names in (("CAD görünüşleri (gölgeli)", VIEW_ORDER[:4]), ("CAD görünüşleri (teknik resim: gizli kenarlar kesik)", VIEW_ORDER[4:])):
        shown = [n for n in names if n in views]
        if shown:
            lines += [f"**{title}**", "", "| " + " | ".join(VIEW_TITLE[n] for n in shown) + " |",
                      "|" + "---|" * len(shown),
                      "| " + " | ".join(f"![{n}]({_rel(views[n], report_dir)})" for n in shown) + " |", ""]
    if derived:
        lines += ["**Kontrol listesi** (Sonuç: görüldü / farklı / görünmüyor — verifier doldurur)", "",
                  "| # | Ne | Beklenen (spec) | Sonuç | Not |", "|---|---|---|---|---|"]
        for i, (what, expected) in enumerate(visual_checklist(spec, derived), 1):
            lines.append(f"| {i} | {_cell(what)} | {_cell(expected)} |  |  |")
        lines.append("")

    exp = record.get("export")
    if exp:
        lines += ["## Dosyalar", ""]
        for path, size in exp["files"].items():
            lines.append(f"- [`{Path(path).name}`]({_rel(path, report_dir)}) — {size} B")
        lines += [f"- [`{Path(exp['build_log']).name}`]({_rel(exp['build_log'], report_dir)}) — ham ölçüm + doğrulama", ""]
    return "\n".join(lines)
