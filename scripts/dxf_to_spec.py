"""Turn the cutting drawing (DXF) of ONE flat plate into a part_spec 1.1 and save it as the next version.

Usage: .venv/Scripts/python.exe scripts/dxf_to_spec.py <dxf> <parca> --thickness <mm> [--layers A,B] [--assume-mm]
- Reads the DXF (never writes to it), prints the reading report (layers, outline, cutouts, hole groups, what
  was left out and why). Any reading error stops here: nothing is saved.
- The outline and cutouts become FIXED geometry (fixed_geometry); the variables are the plate thickness and
  one diameter per hole group. The plate lies on the XZ plane (DXF x -> X, DXF y -> -Z) and rises along +Y.
- Saves through scripts/save_spec.py (validation, versioning, never overwrites):
  outputs/<parca>/spec{ek}.json, analysis{ek}.md (reading report), dxf_onizleme{ek}.svg (preview).
Exit codes: 0 saved, 1 reading error or invalid spec, 2 file cannot be read.
Next: approval, then scripts/build_part.py outputs/<parca>/spec{ek}.json --no-expected --edit Plaka_Kalinlik=<x> --export
"""
import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import save_spec  # noqa: E402
from specs import dxf_reader  # noqa: E402
from specs import loops as lp  # noqa: E402
from specs.validate_spec import print_report  # noqa: E402

THICKNESS = "Plaka_Kalinlik"
COLOURS = ["#1f6fb4", "#c8501e", "#2a8f4f", "#8a4fc0", "#b0891a", "#c23b6b", "#1f8f95", "#6b6b6b"]


def _number(value):
    """Plain number for a variable value: 3.2 stays 3.2, 3.0000000001 becomes 3."""
    r = round(value, 6)
    return int(r) if r == int(r) else r


def part_name(parca):
    return "_".join(w.capitalize() for w in parca.split("_"))


def _key(point):
    return (round(point[0], 3), round(point[1], 3))


def countersink_candidates(analysis):
    """Circles left out because they are concentric with a hole: {hole centre key: countersink diameter}."""
    return {_key(item["center"]): item["diameter"] for item in analysis["excluded_circles"] if "inner_diameter" in item}


def countersink_depth(d, cd, angle_deg):
    return (cd - d) / 2.0 / math.tan(math.radians(angle_deg) / 2.0)


def spec_from_analysis(analysis, parca, thickness_mm, thickness_note=None, countersink=None, countersink_angle=90.0):
    """Reading result (specs.dxf_reader.analyse, no errors) -> part_spec 1.1 dict.
    countersink: None, "bottom" or "top". With it, every circle concentric with a hole becomes that hole's
    countersink (large diameter from the DXF, angle countersink_angle as an assumption), opening on the
    bottom face (y = 0) or on the top face (y = thickness)."""
    if analysis["errors"]:
        raise ValueError("okuma hataları varken spec üretilemez")
    source = dict(analysis["source"] or {"file": "(bellek)", "unit": "mm"})
    source["layers"] = analysis["used_layers"]
    outer, cutouts, groups = analysis["outer"], analysis["cutouts"], analysis["hole_groups"]
    variables = [{"name": THICKNESS, "value": _number(thickness_mm), "unit": "mm", "source": "verildi",
                  "note": thickness_note or "Y yönü; DXF'te yazmaz, komut satırından verildi"}]
    loops = {"Dis_Hat": outer["loop"]}
    points = {}
    features = [
        {"id": "Dis_Hat_Sketch", "type": "sketch", "description": "Plakanın dış hattı (DXF'ten, sabit geometri)",
         "plane": {"ref": "XZ"}, "entities": [{"type": "fixed_loop", "loop": "Dis_Hat"}]},
        {"id": "Plaka", "type": "extrude", "description": "Temel gövde: dış hat, +Y yönünde plaka kalınlığı kadar",
         "sketch": "Dis_Hat_Sketch", "operation": "new_body",
         "extent": {"type": "distance", "distance": THICKNESS, "direction": "normal"}},
    ]
    if cutouts:
        for c in cutouts:
            loops[c["name"]] = c["loop"]
        features += [
            {"id": "Bosaltma_Sketch", "type": "sketch",
             "description": f"{len(cutouts)} adet dairesel olmayan iç boşaltma (DXF'ten, sabit geometri)",
             "plane": {"ref": "XZ"}, "entities": [{"type": "fixed_loop", "loop": c["name"]} for c in cutouts]},
            {"id": "Bosaltma", "type": "extrude", "description": "Boşaltmalar: boydan boya kesme",
             "sketch": "Bosaltma_Sketch", "operation": "cut", "extent": {"type": "through_all", "direction": "normal"}},
        ]
    hole_terms, cs_terms, cs_used, deep = [], [], set(), []
    candidates = countersink_candidates(analysis) if countersink else {}
    if countersink:
        variables.append({"name": "Havsa_Aci", "value": _number(countersink_angle), "unit": "deg", "source": "VARSAYIM",
                          "note": "Havşa koni açısı; DXF'te yazmaz (90° yaygın: metrik havşa başlı vida)"})
        cs_plane = {"ref": "XZ"} if countersink == "bottom" else {"ref": "offset", "base": "XZ", "distance": THICKNESS}
        cs_direction = "normal" if countersink == "bottom" else "reverse"
    for g in groups:
        var, n_all = f"{g['name']}_Cap", len(g["points"])
        layers = ", ".join(f"{k}: {v}" for k, v in sorted(g["layers"].items()))
        variables.append({"name": var, "value": _number(g["diameter"]), "unit": "mm", "source": "verildi",
                          "note": f"DXF'ten: {n_all} adet Ø{_number(g['diameter'])} daire (katman {layers})"})
        plain = [p for p in g["points"] if _key(p) not in candidates]
        sunk = {}
        for p in g["points"]:
            if _key(p) in candidates:
                sunk.setdefault(round(candidates[_key(p)], 6), []).append(p)
        if plain:
            pts, n = f"{g['name']}_Konum", len(plain)
            points[pts] = plain
            features.append({"id": g["name"], "type": "hole",
                             "description": f"{n} adet Ø{_number(g['diameter'])} boydan boya delik (konumlar DXF'ten, sabit)",
                             "plane": {"ref": "XZ"}, "positions": {"fixed_points": pts}, "diameter": var,
                             "direction": "normal", "depth": {"type": "through_all"}})
            hole_terms.append(f"{n} * {var} * {var}")
        for j, (cd, pts_list) in enumerate(sorted(sunk.items()), 1):
            suffix = "" if len(sunk) == 1 else f"_{j}"
            fid = f"{g['name']}_Havsali{suffix}"
            cs_var = f"Havsa_{g['name'].split('_')[1]}{suffix}_Cap"
            n = len(pts_list)
            variables.append({"name": cs_var, "value": _number(cd), "unit": "mm", "source": "verildi",
                              "note": f"DXF'ten: Ø{_number(g['diameter'])} delikle eş merkezli {n} adet Ø{_number(cd)} daire, "
                                      "havşanın yüzdeki çapı olarak alındı"})
            points[f"{fid}_Konum"] = pts_list
            face_word = "alt" if countersink == "bottom" else "üst"
            features.append({"id": fid, "type": "hole",
                             "description": f"{n} adet Ø{_number(g['diameter'])} havşalı boydan boya delik, havşa "
                                            f"{face_word} yüzde (konumlar DXF'ten, sabit)",
                             "plane": cs_plane, "positions": {"fixed_points": f"{fid}_Konum"}, "diameter": var,
                             "countersink": {"diameter": cs_var, "angle": "Havsa_Aci"},
                             "direction": cs_direction, "depth": {"type": "through_all"}})
            hole_terms.append(f"{n} * {var} * {var}")
            depth = f"(({cs_var} - {var}) / (2 * tan(Havsa_Aci / 2)))"
            cs_terms.append(f"{n} * pi / 12 * {depth} * ({cs_var} * {cs_var} + {cs_var} * {var} + {var} * {var})"
                            f" - {n} * pi / 4 * {var} * {var} * {depth}")
            cs_used.update(_key(p) for p in pts_list)
            h = countersink_depth(g["diameter"], cd, countersink_angle)
            if h > thickness_mm + 1e-9:
                deep.append(f"Ø{_number(g['diameter'])} / Ø{_number(cd)}: derinlik {h:.3f} mm > kalınlık {_number(thickness_mm)} mm")

    solid_area = outer["area"] - sum(c["area"] for c in cutouts)
    area_expr = repr(solid_area)
    if hole_terms:
        area_expr += " - pi / 4 * (" + " + ".join(hole_terms) + ")"
    x0, y0, x1, y1 = outer["bbox"]
    volume = f"({area_expr}) * {THICKNESS}"
    if cs_terms:  # material a countersink removes beyond its hole's cylinder (valid while depth <= thickness)
        volume += " - (" + " + ".join(cs_terms) + ")"
    checks = {"bbox_min": [repr(x0), "0", repr(-y1)], "bbox_max": [repr(x1), THICKNESS, repr(-y0)], "volume": volume}

    uncertainties = []
    seen = {}
    for item in analysis["excluded_circles"]:
        if _key(item["center"]) in cs_used:
            continue
        key = (_number(item["diameter"]), item["reason"], item["layer"])
        seen[key] = seen.get(key, 0) + 1
    for (d, reason, layer), n in sorted(seen.items(), key=lambda kv: str(kv[0])):
        uncertainties.append({"about": "Plaka",
                              "question": f"{n} adet Ø{d} daire (katman {layer}) modele alınmadı: {reason}. "
                                          "Bu daireler havşa, işaret ya da açıklama çizimi mi? Modelde olmaları gerekiyor mu?"})
    if cs_used:
        face = "alt yüzde (y = 0)" if countersink == "bottom" else "üst yüzde (y = Plaka_Kalinlik)"
        uncertainties.append({"about": "Havsa_Aci",
                              "question": f"Havşalar {face} açıldı ve açıları {_number(countersink_angle)}° kabul edildi; "
                                          "ikisi de DXF'te yazmaz. Doğru mu?"})
        uncertainties.append({"about": "Plaka",
                              "question": "Havşa çapı, DXF'te delikle eş merkezli çizilen dairenin çapı olarak alındı. "
                                          "Bu daire gerçekten havşa çapı mı (vida başı ya da işaret de olabilir)?"})
        for text in deep:
            uncertainties.append({"about": "Plaka",
                                  "question": f"Havşa plakadan derin: {text}. Hacim kontrolü bu durumda geçerli değil."})
    drawing_layers = [name for name, kinds in analysis["layers"].items()
                      if name in analysis["used_layers"] and any(k in dxf_reader.GEOMETRY for k in kinds)]
    if len(drawing_layers) > 1:
        uncertainties.append({"about": "Dis_Hat_Sketch",
                              "question": "Çizimde birden çok katman kullanıldı (" + ", ".join(drawing_layers) +
                                          "). Kesim hattı olmayan (açıklama, işaret) bir katman var mı? "
                                          "Varsa --layers ile yalnızca kesim katmanlarını seçin."})

    spec = {
        "spec_version": "1.1",
        "part": {"name": part_name(parca),
                 "description": f"Düz plaka; dış hat ve boşaltmalar {source['file']} dosyasından alınan sabit geometri. "
                                "Değişkenler: plaka kalınlığı ve delik grubu çapları."},
        "inputs": [source["file"]],
        "variables": variables,
        "fixed_geometry": {"source": source, "loops": loops},
        "features": features,
        "checks": checks,
    }
    if points:
        spec["fixed_geometry"]["points"] = points
    if uncertainties:
        spec["uncertainties"] = uncertainties
    return spec


# -- reading report ----------------------------------------------------------------------------------------
def report_lines(analysis):
    a = analysis
    out = [f"Kaynak: {a['source']['file'] if a['source'] else '(bellek)'}  ({a['entity_count']} öğe, birim kodu {a['insunits']})"]
    out.append("Katmanlar (öğe sayıları):")
    for name, kinds in a["layers"].items():
        used = "" if name in a["used_layers"] else "  [kullanılmadı]"
        out.append(f"  - {name}: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) + used)
    if a["outer"]:
        b = a["outer"]["bbox"]
        out.append(f"Dış hat: {a['outer']['segments']} parça, alan {a['outer']['area']:.3f} mm², "
                   f"kutu {b[2] - b[0]:.3f} x {b[3] - b[1]:.3f} mm (x {b[0]:.3f}..{b[2]:.3f}, y {b[1]:.3f}..{b[3]:.3f})")
    out.append(f"Boşaltmalar: {len(a['cutouts'])} adet" + (", toplam alan %.3f mm²" % a["area"]["cutouts"] if a["cutouts"] else ""))
    for c in a["cutouts"]:
        b = c["bbox"]
        out.append(f"  - {c['name']}: {c['segments']} parça, alan {c['area']:.3f} mm², merkez yaklaşık "
                   f"({(b[0] + b[2]) / 2:.3f}, {(b[1] + b[3]) / 2:.3f})")
    out.append(f"Delik grupları: {len(a['hole_groups'])} adet")
    for g in a["hole_groups"]:
        layers = ", ".join(f"{k}: {v}" for k, v in sorted(g["layers"].items()))
        out.append(f"  - {g['name']}: {len(g['points'])} adet Ø{_number(g['diameter'])} (katman {layers})")
    if a["excluded_circles"]:
        out.append(f"Modele alınmayan daireler: {len(a['excluded_circles'])} adet")
        for item in a["excluded_circles"]:
            out.append(f"  - Ø{_number(item['diameter'])} ({item['center'][0]:.3f}, {item['center'][1]:.3f}) "
                       f"katman {item['layer']}: {item['reason']}")
    if a["area"]["net"] is not None:
        out.append(f"Net alan (dış hat - boşaltmalar - delikler): {a['area']['net']:.3f} mm²")
    out.append(f"Birleştirilen en büyük uç aralığı: {a['max_joined_gap']:.6f} mm; iki kez çizilmiş öğe: {a['duplicates']}; "
               f"sıfır uzunluklu parça: {a['zero_length_dropped']}")
    out.append("Öğe hesabı (her öğeye ne oldu):")
    for what, n in sorted(a["accounting"].items()):
        out.append(f"  - {what}: {n}")
    for title, items in (("HATALAR", a["errors"]), ("Uyarılar", a["warnings"])):
        if items:
            out.append(f"{title}:")
            out += [f"  [{code}] {msg}" for code, msg in items]
    return out


# -- preview -----------------------------------------------------------------------------------------------
def _path_d(loop):
    es = lp.edges(loop)
    d = [f"M {es[0][0][0]:.4f} {es[0][0][1]:.4f}"]
    for p0, p1, bulge in es:
        if bulge:
            _, r, _, sweep = lp.arc_geometry(p0, p1, bulge)
            d.append(f"A {r:.4f} {r:.4f} 0 {1 if abs(sweep) > math.pi else 0} {1 if bulge > 0 else 0} {p1[0]:.4f} {p1[1]:.4f}")
        else:
            d.append(f"L {p1[0]:.4f} {p1[1]:.4f}")
    return " ".join(d) + " Z"


def svg_preview(analysis, title, countersunk=False):
    """What was read, drawn as it will be built (y up). Outline dark, cutouts and each hole group in their own
    colour, circles that were left out dashed grey."""
    x0, y0, x1, y1 = analysis["outer"]["bbox"]
    for item in analysis["excluded_circles"]:
        r = item["diameter"] / 2
        x0, y0 = min(x0, item["center"][0] - r), min(y0, item["center"][1] - r)
        x1, y1 = max(x1, item["center"][0] + r), max(y1, item["center"][1] + r)
    w, h = x1 - x0, y1 - y0
    m = 0.06 * max(w, h)
    stroke = max(w, h) / 400.0
    legend = [("#222222", f"Dış hat ({analysis['outer']['segments']} parça)")]
    body = [f'<path d="{_path_d(analysis["outer"]["loop"])}" fill="#f3f3f0" stroke="#222222" stroke-width="{stroke:.4f}"/>']
    if analysis["cutouts"]:
        legend.append((COLOURS[1], f"Boşaltmalar ({len(analysis['cutouts'])} adet)"))
        for c in analysis["cutouts"]:
            body.append(f'<path d="{_path_d(c["loop"])}" fill="#ffffff" stroke="{COLOURS[1]}" stroke-width="{stroke:.4f}"/>')
    for i, g in enumerate(analysis["hole_groups"]):
        colour = COLOURS[(i + 2) % len(COLOURS)] if i else COLOURS[0]
        legend.append((colour, f"{g['name']}: {len(g['points'])} adet Ø{_number(g['diameter'])}"))
        for x, y in g["points"]:
            body.append(f'<circle cx="{x:.4f}" cy="{y:.4f}" r="{g["diameter"] / 2:.4f}" fill="#ffffff" '
                        f'stroke="{colour}" stroke-width="{stroke:.4f}"/>')
    sinks = [i for i in analysis["excluded_circles"] if countersunk and "inner_diameter" in i]
    others = [i for i in analysis["excluded_circles"] if i not in sinks]
    if sinks:
        legend.append((COLOURS[7], f"Havşa: delikle eş merkezli daireler ({len(sinks)} adet)"))
        for item in sinks:
            body.append(f'<circle cx="{item["center"][0]:.4f}" cy="{item["center"][1]:.4f}" r="{item["diameter"] / 2:.4f}" '
                        f'fill="none" stroke="{COLOURS[7]}" stroke-width="{stroke:.4f}"/>')
    if others:
        legend.append(("#999999", f"Modele alınmayan daireler ({len(others)} adet, kesik çizgi)"))
        for item in others:
            body.append(f'<circle cx="{item["center"][0]:.4f}" cy="{item["center"][1]:.4f}" r="{item["diameter"] / 2:.4f}" '
                        f'fill="none" stroke="#999999" stroke-width="{stroke:.4f}" stroke-dasharray="{3 * stroke:.4f}"/>')
    scale = 900.0 / (w + 2 * m)
    width, height = 900, int((h + 2 * m) * scale)
    line_h = 20
    top = 34 + line_h * len(legend)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height + top}" '
           f'viewBox="0 0 {width} {height + top}" font-family="sans-serif">',
           f'<rect width="{width}" height="{height + top}" fill="#ffffff"/>',
           f'<text x="12" y="22" font-size="15" fill="#222222">{title}</text>']
    for i, (colour, text) in enumerate(legend):
        y = 44 + line_h * i
        out.append(f'<rect x="12" y="{y - 10}" width="14" height="10" fill="none" stroke="{colour}" stroke-width="2"/>')
        out.append(f'<text x="34" y="{y}" font-size="13" fill="#222222">{text}</text>')
    # y up: flip, then move the drawing's top-left corner (x0 - m, y1 + m) to the origin
    out.append(f'<g transform="translate(0 {top}) scale({scale:.6f} {-scale:.6f}) translate({-(x0 - m):.4f} {-(y1 + m):.4f})">')
    out += body
    out += ["</g>", "</svg>"]
    return "\n".join(out) + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Tek bir düz plakanın DXF çizimini part_spec 1.1'e çevirir ve kaydeder.")
    parser.add_argument("dxf")
    parser.add_argument("parca", help="çıktı klasörü adı (ASCII küçük harf ve alt çizgi)")
    parser.add_argument("--thickness", type=float, required=True, help="plaka kalınlığı, mm")
    parser.add_argument("--thickness-note", help="kalınlığın kaynağı (ör. README: 2 mm)")
    parser.add_argument("--layers", help="yalnızca bu katmanlar (virgülle ayrılmış); verilmezse hepsi")
    parser.add_argument("--assume-mm", action="store_true", help="birim yazmayan dosyayı mm kabul et")
    parser.add_argument("--countersink", choices=["bottom", "top"],
                        help="delikle eş merkezli büyük daireleri havşa yap; havşanın açıldığı yüz (bottom: y=0, top: y=kalınlık)")
    parser.add_argument("--countersink-angle", type=float, default=90.0, help="havşa açısı, derece (varsayılan 90; VARSAYIM)")
    a = parser.parse_args()
    if a.thickness <= 0:
        print("Kalınlık pozitif olmalı.")
        return 1
    path = Path(a.dxf)
    layers = [x.strip() for x in a.layers.split(",") if x.strip()] if a.layers else None
    try:
        rel = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        print(f"DXF proje klasörünün içinde olmalı: {path}")
        return 2
    try:
        analysis = dxf_reader.read(path, layers=layers, assume_mm=a.assume_mm)
    except OSError as e:
        print(f"DXF okunamadı: {e}")
        return 2
    except dxf_reader.DxfError as e:
        print(f"DXF okunamadı [{e.code}]: {e}")
        return 1
    analysis["source"]["file"] = rel
    lines = report_lines(analysis)
    print("\n".join(lines))
    if analysis["errors"]:
        print("\nOkuma hataları var: spec ÜRETİLMEDİ.")
        return 1

    note = a.thickness_note or "Y yönü; DXF'te yazmaz, komut satırından verildi"
    if a.countersink and not countersink_candidates(analysis):
        print("\n--countersink verildi ama delikle eş merkezli daire yok: spec ÜRETİLMEDİ.")
        return 1
    spec = spec_from_analysis(analysis, a.parca, a.thickness, note, a.countersink, a.countersink_angle)
    saved, sfx, report, problems = save_spec.save(spec, a.parca, ROOT / "outputs")
    print()
    print_report(spec, report, f"{rel} → spec")
    for p in problems:
        print(f"  [E_PART_NAME] {p}")
    if saved is None:
        print("\nKAYDEDİLMEDİ")
        return 1
    folder = saved.parent
    written = [saved]
    for name, text in ((f"analysis{sfx}.md", f"# {spec['part']['name']} — DXF okuma raporu\n\n"
                                             f"Spec: `outputs/{a.parca}/spec{sfx}.json`\n\n```\n" + "\n".join(lines) + "\n```\n"),
                       (f"dxf_onizleme{sfx}.svg", svg_preview(analysis, f"{spec['part']['name']} — {rel}", bool(a.countersink)))):
        target = folder / name
        try:
            with open(target, "x", encoding="utf-8") as fh:  # "x": never overwrite
                fh.write(text)
            written.append(target)
        except FileExistsError:
            print(f"  zaten var, yazılmadı: {target.relative_to(ROOT).as_posix()}")
    print(f"\nKAYDEDİLDİ (sürüm eki: '{sfx}'):")
    for w in written:
        print(f"  {w.relative_to(ROOT).as_posix()}")
    edit = _number(a.thickness * 1.5)
    print(f"\nOnaydan sonra: .venv/Scripts/python.exe scripts/build_part.py outputs/{a.parca}/spec{sfx}.json "
          f"--no-expected --edit {THICKNESS}={edit} --export")
    return 0


if __name__ == "__main__":
    sys.exit(main())
