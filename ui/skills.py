"""Skills for the image-analyst (Faz E, user decision 11-27): CAD-specific modelling recipes the user attaches to a run in
the UI (not read on every run), so the agent follows a known recipe instead of improvising a step.

- Project skills: skills/<cad>/*.md (committed; cannot be removed from the UI, only left unselected).
- User skills: uploaded to skills_local/ (.gitignore); removing one moves it to skills_local/_kaldirilan/ (never deleted).
- A skill is Markdown with an optional front matter between '---' lines: name, cad (fusion | solidworks | genel),
  lang (tr | en, default tr; 11-30: the agent language it is written for), description. Files without ours (e.g. the user's training skills: skill_id, software) still work: the name falls
  back to skill_id / the file stem, the CAD is guessed from `software`.
- id = project-relative POSIX path (what the agent reads and reports in okunan_dosyalar).
Pure Python (no CAD, no LLM); root is replaceable for tests.
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT_DIR, LOCAL_DIR, REMOVED_DIR = "skills", "skills_local", "_kaldirilan"
CADS = ("fusion", "solidworks", "genel")
MAX_BYTES = 100_000


class SkillError(Exception):
    pass


def front_matter(text):
    """{key: value} of the leading '---' block (one-line values; YAML lists / folded text are kept as raw text)."""
    lines = text.lstrip("﻿").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return out
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip("'\"")
    return {}


def _cad(meta):
    cad = meta.get("cad", "").lower()
    if cad in CADS:
        return cad
    soft = meta.get("software", "").lower()
    return "fusion" if "fusion" in soft else "solidworks" if "solidworks" in soft else "genel"


LANGS = ("tr", "en")   # 11-30: a skill is written for the Turkish or the English agent (front matter `lang`)


def _lang(meta):
    lang = meta.get("lang", "").lower()
    return lang if lang in LANGS else "tr"


def _entry(path, root, source):
    text = path.read_text(encoding="utf-8", errors="replace")
    meta = front_matter(text)
    return {"id": path.relative_to(root).as_posix(), "name": meta.get("name") or meta.get("skill_id") or path.stem,
            "cad": _cad(meta), "lang": _lang(meta), "description": meta.get("description", "")[:300],
            "source": source, "bytes": path.stat().st_size}


def catalog(root=ROOT):
    """Every skill: project ones first (by CAD, name), then the user's (removed ones excluded)."""
    root = Path(root)
    out = []
    for folder, source in ((PROJECT_DIR, "proje"), (LOCAL_DIR, "yerel")):
        base = root / folder
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            if REMOVED_DIR in p.relative_to(base).parts:
                continue
            out.append(_entry(p, root, source))
    return out


def get(skill_id, root=ROOT):
    hit = next((s for s in catalog(root) if s["id"] == skill_id), None)
    if hit is None:
        raise SkillError(f"no such skill: {skill_id!r}")
    return hit


def read(skill_id, root=ROOT):
    return (Path(root) / get(skill_id, root)["id"]).read_text(encoding="utf-8", errors="replace")


def _safe_stem(name):
    stem = Path(str(name).replace("\\", "/")).stem
    table = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", stem.translate(table)).strip("._")[:80] or "skill"


def _free(target):
    n = 2
    base = target
    while target.exists():
        target = base.with_name(f"{base.stem}_{n}{base.suffix}")
        n += 1
    return target


def upload(name, data, root=ROOT):
    """Save an uploaded .md under skills_local/ (ASCII name, a taken name gets _2, _3; never overwrites). Returns the id."""
    if Path(str(name)).suffix.lower() != ".md":
        raise SkillError(f"a skill must be a .md file: {name!r}")
    if len(data) > MAX_BYTES:
        raise SkillError(f"{name!r} is too large ({len(data)} bytes; at most {MAX_BYTES})")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise SkillError(f"{name!r} is not UTF-8 text") from e
    base = Path(root) / LOCAL_DIR
    base.mkdir(parents=True, exist_ok=True)
    target = _free(base / f"{_safe_stem(name)}.md")
    with open(target, "xb") as fh:
        fh.write(data)
    return target.relative_to(Path(root)).as_posix()


def remove(skill_id, root=ROOT):
    """Move a user skill to skills_local/_kaldirilan/ (project skills cannot be removed). Returns the new id."""
    s = get(skill_id, root)
    if s["source"] != "yerel":
        raise SkillError("project skills cannot be removed (leave them unselected)")
    src = Path(root) / s["id"]
    dst_dir = Path(root) / LOCAL_DIR / REMOVED_DIR
    dst_dir.mkdir(parents=True, exist_ok=True)
    target = _free(dst_dir / src.name)
    os.replace(src, target)
    return target.relative_to(Path(root)).as_posix()


def validate_selection(ids, root=ROOT):
    """Selected ids -> the same list (unique, catalog order kept as given); unknown id -> SkillError."""
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        raise SkillError("skills must be a list of skill ids")
    known = {s["id"] for s in catalog(root)}
    bad = [i for i in ids if i not in known]
    if bad:
        raise SkillError(f"unknown skills: {bad}")
    return list(dict.fromkeys(ids))
