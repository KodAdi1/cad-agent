"""Step 0.9 — Smoke test 5: export the owned "kutu" box to outputs/_smoke/ (f3d, STEP, 4 views).
The document stays open so the user can edit Kutu_En in Change Parameters."""
from fusion import export, session


def run_job(ctx):
    ev = ctx.evidence
    doc, design = session.get_owned(ctx, "kutu")
    out = ctx.project_root / "outputs" / "_smoke"
    out.mkdir(parents=True, exist_ok=True)
    sfx = export.next_free_suffix(lambda s: [out / f"kutu{s}.f3d", out / f"kutu{s}.step", out / f"views{s}"])
    ev["suffix"] = sfx
    views_dir = out / f"views{sfx}"
    views_dir.mkdir()
    ev["f3d"] = export.export_f3d(design, out / f"kutu{sfx}.f3d")
    ev["step"] = export.export_step(design, out / f"kutu{sfx}.step")
    ev["views"] = export.save_views(ctx.app, doc, views_dir)
    files = [ev["f3d"], ev["step"], *ev["views"].values()]
    bad = [f["path"] for f in files if not (f["executed"] and f["exists"] and f["size"] > 0)]
    if bad:
        raise AssertionError(f"export failed or empty: {bad}")
    return {"passed": True, "files": {f["path"]: f["size"] for f in files}}
