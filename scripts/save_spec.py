"""Validate a part_spec and save it as the next version in outputs/<parca>/ (spec.json, spec_v2.json, ...).

Usage: .venv/Scripts/python.exe scripts/save_spec.py <parca> <spec.json | ->      (- : JSON from stdin)
- <parca>: folder name, must equal the spec's part.name in lower case (outputs/<parca>/ is also the export folder).
- Prints the approval-gate view (variables, sources, VARSAYIM, uncertainties) and the saved path / version suffix.
Never overwrites. Exit codes: 0 saved, 1 invalid spec or name mismatch, 2 unreadable JSON.
Used by the /model-part skill (.claude/skills/model-part/SKILL.md).
"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from specs import airfoil  # noqa: E402
from specs import validator  # noqa: E402
from specs.validate_spec import print_report  # noqa: E402

PARCA_RE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")  # ASCII, no spaces (CLAUDE.md file name rule)


def next_suffix(folder, stem="spec", ext=".json"):
    n = 1
    while True:
        sfx = "" if n == 1 else f"_v{n}"
        if not (folder / f"{stem}{sfx}{ext}").exists():
            return sfx
        n += 1


def expand_profiles(spec, root=ROOT):
    """part_spec 1.2: a fixed_geometry.profiles entry may be the path of an airfoil .dat file inside the project
    (the image-analyst agent writes the path instead of copying the points). Returns (spec with the points
    embedded, problems). The source's sha256 is filled in when source.file is that path."""
    fixed = spec.get("fixed_geometry") if isinstance(spec, dict) else None
    profiles = fixed.get("profiles") if isinstance(fixed, dict) else None
    if not isinstance(profiles, dict) or not any(isinstance(v, str) for v in profiles.values()):
        return spec, []
    out = copy.deepcopy(spec)
    problems = []
    root = Path(root).resolve()
    for name, value in profiles.items():
        if not isinstance(value, str):
            continue
        path = (root / value).resolve()
        if root not in path.parents or not path.is_file():
            problems.append(f"profil dosyası {name}: proje içinde bulunamadı: {value!r}")
            continue
        try:
            read = airfoil.read(path)
        except airfoil.AirfoilError as e:
            problems.append(f"profil dosyası {name}: [{e.code}] {e}")
            continue
        out["fixed_geometry"]["profiles"][name] = read["points"]
        source = out["fixed_geometry"].get("source")
        if isinstance(source, dict) and source.get("file") == value:
            source["sha256"] = read["sha256"]
    return out, problems


def save(spec, parca, out_root):
    """Returns (path or None, suffix or None, validator report, problems). Writes only a valid spec, never overwrites."""
    problems = []
    if not PARCA_RE.fullmatch(parca):
        problems.append(f"parça klasör adı ASCII küçük harf ve alt çizgi olmalı: {parca!r}")
    spec, profile_problems = expand_profiles(spec)
    problems += profile_problems
    report = validator.validate(spec)
    name = (spec.get("part") or {}).get("name", "") if isinstance(spec, dict) else ""
    if report.ok and name.lower() != parca:
        problems.append(f"part.name ({name!r}) küçük harfle {parca!r} olmalı (export klasörü outputs/<part.name küçük harf>)")
    if not report.ok or problems:
        return None, None, report, problems
    folder = Path(out_root) / parca
    folder.mkdir(parents=True, exist_ok=True)
    sfx = next_suffix(folder)
    path = folder / f"spec{sfx}.json"
    with open(path, "x", encoding="utf-8") as fh:  # "x": never overwrite
        json.dump(spec, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return path, sfx, report, problems


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Spec'i doğrula ve outputs/<parca>/ altına yeni sürüm olarak kaydet.")
    parser.add_argument("parca")
    parser.add_argument("spec", help="JSON dosyası veya - (stdin)")
    a = parser.parse_args()
    sys.stdin.reconfigure(encoding="utf-8")  # Windows would decode a piped stdin with the ANSI code page
    try:
        text = sys.stdin.read() if a.spec == "-" else Path(a.spec).read_text(encoding="utf-8")
        spec = json.loads(text)
    except (OSError, json.JSONDecodeError) as e:
        print(f"Spec okunamadı: {e}")
        return 2
    path, sfx, report, problems = save(spec, a.parca, ROOT / "outputs")
    print_report(spec, report, a.spec if a.spec != "-" else "(stdin)")
    for p in problems:
        print(f"  [E_PART_NAME] {p}")
    if path is None:
        print("\nKAYDEDİLMEDİ")
        return 1
    print(f"\nKAYDEDİLDİ: {path.relative_to(ROOT).as_posix()}  (sürüm eki: '{sfx}')")
    return 0


if __name__ == "__main__":
    sys.exit(main())
