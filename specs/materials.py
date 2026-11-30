"""part_spec 1.5 `material` (Faz 10 C.2m, user decision 11-26): the builder assigns a CAD library material BY NAME;
its density comes from the library. Pure Python, shared by the validator, the verifier and both builders.

- name: the material's name in the CAD library, exact spelling (SolidWorks is case sensitive, probe_16);
  `fusion` / `solidworks`: the name in that CAD when its library spells it differently (e.g. fusion "Steel, Cast").
- A name missing from the library is not assigned: the build goes on and verification reports V_MATERIAL.
- Fusion's libraries are listed in specs/material_library/fusion.json (scripts/fusion/list_materials.py).
  SolidWorks has no API to list them (the .sldmat files are outside the project).
"""
import difflib
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parent / "material_library" / "fusion.json"
SOLIDWORKS_DATABASES = ("SOLIDWORKS Materials", "SOLIDWORKS DIN Materials", "Custom Materials",
                        "Sustainability Extras")   # probe_16: database = .sldmat file stem, "" = SOLIDWORKS Materials


def _fusion_names():
    try:
        libs = json.loads(CATALOG.read_text(encoding="utf-8"))["libraries"]
    except (OSError, ValueError, KeyError):
        return frozenset()
    return frozenset(name for rows in libs.values() for name, _density in rows)


FUSION_NAMES = _fusion_names()


def cad_name(material, cad):
    """The library name the builder of `cad` ("fusion" / "solidworks") looks for."""
    return material.get(cad) or material["name"]


def _words(text):
    return set("".join(c if c.isalnum() else " " for c in text.lower()).split())


def suggest(name, names, n=3):
    """Closest library names for a name the library does not have: most shared words first ('Cast Carbon Steel' ->
    'Steel, Cast'), then spelling similarity; names sharing no word and spelled differently are left out."""
    want = _words(name)
    scored = []
    for x in set(names):
        shared = len(want & _words(x))
        ratio = difflib.SequenceMatcher(None, name.lower(), x.lower()).ratio()
        if shared or ratio >= 0.6:
            scored.append((-shared, -ratio, x))
    return [x for _s, _r, x in sorted(scored)[:n]]
