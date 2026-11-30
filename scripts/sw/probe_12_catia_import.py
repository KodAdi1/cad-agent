"""SolidWorks probe 12 (11-23, Faz 10 B.2): CATIA V5 parts as truth data.
Per CATPart (own new document from LoadFile4, closed by its own title; a file whose title is already open, i.e.
the user's document, is skipped):
  bodies     solid / surface body counts, volume (solid), tight box over all bodies, surface area (sheets)
  faces      count per surface type (ISurface.Identity, names from swconst.tlb), edges
  tree       feature type names after the import (is there a CATIA feature tree or one imported body?)
  views      iso / front / top / right shaded PNGs (outputs/<out>/views<sfx>/<part>_<view>.png)
Import options are only read and printed (swImportAutoRunImportDiagnostics*, 3D Interconnect), never changed.
Results are written after every part (a hang loses nothing). SolidWorks is never started.
Usage: .venv/Scripts/python.exe scripts/sw/probe_12_catia_import.py <folder> --out traktor_kesif [--only stem ...]
       [--no-views]
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sw import com, connection, constants, export, measure  # noqa: E402

SURFACE_TYPES = ("PLANE_TYPE", "CYLINDER_TYPE", "CONE_TYPE", "SPHERE_TYPE", "TORUS_TYPE", "BSURF_TYPE",
                 "BLEND_TYPE", "OFFSET_TYPE", "EXTRU_TYPE", "SREV_TYPE")
TOGGLES = ("swImportAutoRunImportDiagnosticsPersist", "swImportAutoRunImportDiagnostics",
           "swMultiCAD_Enable3DInterconnect")
VIEWS = (("iso", 7), ("front", 1), ("top", 5), ("right", 4))   # swStandardViews_e (sw/export.py)
SOLID, SHEET = 0, 1                                             # swBodyType_e


def box_union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return {"min": [round(min(b["min"][i] for b in boxes), 3) for i in range(3)],
            "max": [round(max(b["max"][i] for b in boxes), 3) for i in range(3)]}


def part_record(sw, model, enums, views_dir, stem):
    out = {}
    com.flag(model, "GetBodies2")
    solids, sheets = list(model.GetBodies2(SOLID, True) or []), list(model.GetBodies2(SHEET, True) or [])
    out["solid_bodies"], out["surface_bodies"] = len(solids), len(sheets)
    out["volume_mm3"] = round(sum(measure.volume_mm3(b) for b in solids), 3)
    boxes, kinds, edges, area = [], {}, 0, 0.0
    names = {enums[n]: n.replace("_TYPE", "").lower() for n in SURFACE_TYPES if n in enums}
    for body, is_sheet in [(b, False) for b in solids] + [(b, True) for b in sheets]:
        try:
            boxes.append(measure.bbox_mm(body))
        except RuntimeError as e:
            out.setdefault("box_errors", []).append(str(e))
        b = com.flag(body, "GetFaces", "GetEdgeCount")
        edges += b.GetEdgeCount()
        for face in b.GetFaces() or []:
            f = com.flag(face, "GetSurface", "GetArea")
            kind = names.get(com.flag(f.GetSurface(), "Identity").Identity(), "other")
            kinds[kind] = kinds.get(kind, 0) + 1
            if is_sheet:
                area += f.GetArea() * 1e6        # m2 -> mm2
    out["bbox"] = box_union(boxes)
    if out["bbox"]:
        out["size_mm"] = [round(out["bbox"]["max"][i] - out["bbox"]["min"][i], 3) for i in range(3)]
    out["faces"], out["edges"] = dict(sorted(kinds.items(), key=lambda kv: -kv[1])), edges
    if sheets:
        out["surface_area_mm2"] = round(area, 1)
    feat, tree = com.flag(model, "FirstFeature").FirstFeature(), []
    while feat is not None:
        f = com.flag(feat, "GetTypeName2", "GetNextFeature")
        tree.append(f"{f.Name}:{f.GetTypeName2()}")
        feat = f.GetNextFeature()
    out["tree"] = tree
    if views_dir:
        views_dir.mkdir(parents=True, exist_ok=True)
        ext = com.flag(model.Extension, "SetUserPreferenceToggle")
        for toggle in export.HIDE:
            ext.SetUserPreferenceToggle(toggle, 0, False)
        com.flag(model, "ShowNamedView2", "ViewZoomtofit2", "GraphicsRedraw2")
        model.ActiveView.DisplayMode = export.SHADED_EDGES
        out["views"] = {}
        for name, vid in VIEWS:
            model.ShowNamedView2("", vid)
            model.ViewZoomtofit2()
            model.GraphicsRedraw2()
            r = export.save_as(model, views_dir / f"{stem}_{name}.png", export.SILENT | export.COPY)
            out["views"][name] = r["path"] if r["exists"] else f"FAILED {r}"
    return out


def open_titles(sw):
    docs = com.flag(sw, "GetDocuments").GetDocuments() or []
    return {com.flag(d, "GetTitle").GetTitle().lower() for d in docs}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser()
    p.add_argument("folder")
    p.add_argument("--out", required=True)
    p.add_argument("--only", nargs="*")
    p.add_argument("--no-views", action="store_true")
    a = p.parse_args()
    folder = (ROOT / a.folder).resolve()
    files = sorted(folder.glob("*.CATPart"))
    if a.only:
        files = [f for f in files if f.stem in a.only]
    try:
        sw = com.flag(connection.connect(), "LoadFile4", "CloseDoc", "ActivateDoc3", "GetUserPreferenceToggle",
                      "GetExecutablePath")
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    enums = constants.read_typelib_enums(Path(sw.GetExecutablePath()) / "swconst.tlb")
    options = {t: sw.GetUserPreferenceToggle(enums[t]) for t in TOGGLES if t in enums}
    print("import ayarları (yalnızca okundu):", options)
    out_dir = ROOT / "outputs" / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    sfx = export.next_free_suffix(lambda s: [out_dir / f"catia_olcum{s}.json", out_dir / f"views{s}"])
    path, views_dir = out_dir / f"catia_olcum{sfx}.json", None if a.no_views else out_dir / f"views{sfx}"
    report = {"folder": str(folder.relative_to(ROOT)), "import_options": options, "parts": {}}
    for file in files:
        rec = {}
        if file.stem.lower() in open_titles(sw) or file.name.lower() in open_titles(sw):
            rec["skipped"] = "aynı adlı belge açık (kullanıcının olabilir); dokunulmadı"
        else:
            errors, t0 = com.byref_int(), time.time()
            model = sw.LoadFile4(str(file), "r", com.NOTHING, errors)
            rec["load_s"], rec["load_errors"] = round(time.time() - t0, 1), errors.value
            if model is None:
                rec["error"] = "LoadFile4 None"
            else:
                title = com.flag(model, "GetTitle").GetTitle()
                rec["title"] = title
                try:
                    sw.ActivateDoc3(title, False, 0, com.byref_int())
                    rec.update(part_record(sw, model, enums, views_dir, file.stem))
                except Exception as e:  # noqa: BLE001
                    rec["error"] = f"{type(e).__name__}: {e}"
                finally:
                    sw.CloseDoc(title)
                    rec["closed_own_document"] = title
        report["parts"][file.stem] = rec
        path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        short = {k: rec.get(k) for k in ("load_s", "solid_bodies", "surface_bodies", "volume_mm3", "size_mm",
                                         "faces", "skipped", "error") if k in rec}
        print(f"{file.stem}: {json.dumps(short, ensure_ascii=False)}", flush=True)
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
