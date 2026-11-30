"""SolidWorks probe 19 (11-28, C.2a.6): one CATPart, body by body, as truth for a part with several solid bodies
(tractor front rim part04: 2 bodies). Own new document from LoadFile4 (inputs/ only read), closed by its own title.
  bodies   per solid body: volume, tight box, face count per surface type
  step     the whole part saved as STEP under outputs/<out>/<stem>.step (never overwritten) for compare_to_step.py
Usage: .venv/Scripts/python.exe scripts/sw/probe_19_catia_bodies.py inputs/traktor/traktor_montaj/part04_on_jant.CATPart
       --out traktor_kesif
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_12_catia_import import SOLID, SURFACE_TYPES, open_titles  # noqa: E402
from sw import com, connection, constants, export, measure  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser()
    p.add_argument("file")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    file = (ROOT / a.file).resolve()
    try:
        sw = com.flag(connection.connect(), "LoadFile4", "CloseDoc", "ActivateDoc3", "GetExecutablePath")
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    if file.stem.lower() in open_titles(sw) or file.name.lower() in open_titles(sw):
        print("aynı adlı belge açık (kullanıcının olabilir); dokunulmadı")
        return 1
    enums = constants.read_typelib_enums(Path(sw.GetExecutablePath()) / "swconst.tlb")
    names = {enums[n]: n.replace("_TYPE", "").lower() for n in SURFACE_TYPES if n in enums}
    out_dir = ROOT / "outputs" / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    errors = com.byref_int()
    model = sw.LoadFile4(str(file), "r", com.NOTHING, errors)
    if model is None:
        print("LoadFile4 None", errors.value)
        return 1
    title = com.flag(model, "GetTitle").GetTitle()
    report = {"file": str(file.relative_to(ROOT)), "bodies": []}
    try:
        sw.ActivateDoc3(title, False, 0, com.byref_int())
        for body in list(com.flag(model, "GetBodies2").GetBodies2(SOLID, True) or []):
            kinds = {}
            for face in com.flag(body, "GetFaces").GetFaces() or []:
                k = names.get(com.flag(com.flag(face, "GetSurface").GetSurface(), "Identity").Identity(), "other")
                kinds[k] = kinds.get(k, 0) + 1
            box = measure.bbox_mm(body)
            report["bodies"].append({"name": str(body.Name),   # property: never com.flag'ged (lessons 11-22)
                                     "volume_mm3": round(measure.volume_mm3(body), 3),
                                     "bbox": {k: [round(c, 3) for c in v] for k, v in box.items()},
                                     "size_mm": [round(hi - lo, 3) for lo, hi in zip(box["min"], box["max"])],
                                     "faces": kinds})
        step = out_dir / f"{file.stem}.step"
        if step.exists():   # saved by an earlier run: kept (never overwritten, no duplicate)
            report["step"] = str(step)
        else:
            r = export.save_as(model, step, export.SILENT | export.COPY)
            report["step"] = r["path"] if r["exists"] else f"FAILED {r}"
    finally:
        sw.CloseDoc(title)
        report["closed_own_document"] = title
    path = out_dir / f"{file.stem}_govdeler{export.next_free_suffix(lambda s: [out_dir / f'{file.stem}_govdeler{s}.json'])}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
