"""Preview of a part spec (11-29, branch onizleme): a three-view wireframe as PNG in a new folder
outputs/<parca>/onizleme{ek}/ next to the spec (nothing is overwritten: an existing folder gets _2, _3 ...); with
--show, one more picture per variable with its dimensions drawn (what the UI shows on hover). No CAD needed.

Usage: .venv/Scripts/python.exe scripts/sketch_preview.py <spec.json> [--edit Ad=deger ...] [--show Ad ...]
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from specs import sketch_preview as sp  # noqa: E402


def free_folder(base):
    if not base.exists():
        return base
    k = 2
    while (base.parent / f"{base.name}_{k}").exists():
        k += 1
    return base.parent / f"{base.name}_{k}"


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("spec")
    ap.add_argument("--edit", action="append", default=[], help="Ad=deger (yalnızca sabit değerli değişken)")
    ap.add_argument("--show", nargs="+", default=[], help="ölçüleri ayrı resimde çizilecek değişkenler")
    args = ap.parse_args(argv)
    path = Path(args.spec)
    spec = json.loads(path.read_text(encoding="utf-8"))
    fixed = {v["name"] for v in spec["variables"] if "value" in v}
    overrides = {}
    for item in args.edit:
        name, _, value = item.partition("=")
        if name not in fixed:
            ap.error(f"{name}: spec'te sabit değerli bir değişken değil")
        overrides[name] = float(value.replace(",", "."))
    suffix = re.sub(r"^spec", "", path.stem)
    folder = free_folder(path.parent / f"onizleme{suffix}")
    pv = sp.build(spec, overrides)
    names = {v["name"] for v in spec["variables"]}
    unknown = [n for n in args.show if n not in names]
    if unknown:
        ap.error(f"spec'te yok: {', '.join(unknown)}")
    for p in sp.write_png(pv, folder, args.show):
        print(p)
    for line in pv.problems:
        print("SORUN:", line)
    return 1 if pv.problems else 0


if __name__ == "__main__":
    sys.exit(main())
