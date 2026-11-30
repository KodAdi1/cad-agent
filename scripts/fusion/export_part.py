"""Fusion job: export a verified, still-open built part (f3d, STEP, views).
Started by scripts/build_part.py --export after verification passed. The venv side then writes
build_log<sfx>.json and report<sfx>.md with the same version suffix.

args: part       owned document key = spec part name (e.g. "Taban_Plaka")
      model_dir  optional: an existing absolute folder the user chose for f3d + STEP (CLAUDE.md exception,
                 2026-11-22); views, build_log and report always stay in outputs/<part>/
One suffix ('', _v2, _v3, ...) for the whole set, free in both folders; existing files are never overwritten.
"""
import re
from pathlib import Path

from fusion import export
from fusion import session


def model_folder(value):
    """The user's f3d/STEP folder: must be an existing absolute directory."""
    p = Path(str(value))
    if not p.is_absolute() or not p.is_dir():
        raise ValueError(f"model_dir must be an existing absolute folder: {value!r}")
    return p.resolve()


def run_job(ctx):
    part = ctx.args["part"]
    if not isinstance(part, str) or not re.fullmatch(r"[A-Za-z0-9_]+", part):
        raise ValueError(f"part adı [A-Za-z0-9_]+ olmalı: {part!r}")
    doc, design = session.get_owned(ctx, part)
    stem = part.lower()
    tag = ctx.args.get("tag") or ""   # 11-28: '_dogrulanmadi' for a model exported with errors
    if not re.fullmatch(r"[A-Za-z0-9_]*", tag):
        raise ValueError(f"tag [A-Za-z0-9_]* olmalı: {tag!r}")
    name = f"{stem}{tag}"
    outputs = (Path(ctx.project_root) / "outputs").resolve()
    out = (outputs / stem).resolve()
    if out.parent != outputs:
        raise ValueError(f"export klasörü outputs/ içinde olmalı: {out}")
    models = model_folder(ctx.args["model_dir"]) if ctx.args.get("model_dir") else out
    out.mkdir(parents=True, exist_ok=True)
    sfx = export.next_free_suffix(lambda s: [models / f"{name}{s}.f3d", models / f"{name}{s}.step",
                                             out / f"{name}{s}.f3d", out / f"{name}{s}.step", out / f"views{s}",
                                             out / f"build_log{s}.json", out / f"report{s}.md"])
    views_dir = out / f"views{sfx}"
    views_dir.mkdir()
    f3d = export.export_f3d(design, models / f"{name}{sfx}.f3d")
    step = export.export_step(design, models / f"{name}{sfx}.step")
    views = export.save_views(ctx.app, doc, views_dir)
    files = [f3d, step, *views.values()]
    bad = [f["path"] for f in files if not (f["executed"] and f["exists"] and f["size"] > 0)]
    return {"folder": str(out), "model_dir": str(models), "suffix": sfx,
            "files": {f["path"]: f["size"] for f in files}, "failed": bad,
            "build_log": str(out / f"build_log{sfx}.json"), "report": str(out / f"report{sfx}.md")}
