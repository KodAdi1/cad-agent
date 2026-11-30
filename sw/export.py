"""Local export of an own, built SolidWorks part (probe_11, 11-23). Existing files are never overwritten.

- SLDPRT: Extension.SaveAs (Silent) -> the document's title becomes the file name (re-read before closing).
- STEP: SaveAs with Silent|Copy (the document stays the SLDPRT); the STEP reopens with the same volume and box.
- Views (same names as fusion/export.py, verify/report.py finds them by name): the document's sketches, planes,
  origins and axes are hidden (document toggles of OUR document), ShowNamedView2 by view ID, ViewZoomtofit2,
  IModelView.DisplayMode shaded with edges / hidden lines grayed (dashed), SaveAs .png (Silent|Copy).
"""
from pathlib import Path

from sw import com

SAVE_CURRENT, SILENT, COPY = 0, 1, 2           # swSaveAsVersion_e, swSaveAsOptions_e (tlb 11-23)
VIEW_ID = {"front": 1, "top": 5, "right": 4, "iso": 7}   # swStandardViews_e
SHADED_EDGES, HIDDEN_GRAYED = 5, 3             # swViewDisplayMode_e
HIDE = (196, 5, 6, 4)                          # swDisplaySketches, Planes, Origins, Axes (swUserPreferenceToggle_e)
VIEWS = [("front", "front", SHADED_EDGES), ("top", "top", SHADED_EDGES), ("right", "right", SHADED_EDGES),
         ("iso", "iso", SHADED_EDGES), ("front_cizim", "front", HIDDEN_GRAYED), ("top_cizim", "top", HIDDEN_GRAYED),
         ("right_cizim", "right", HIDDEN_GRAYED)]


def next_free_suffix(paths_for_suffix):
    """First suffix ('', '_v2', ...) for which none of paths_for_suffix(suffix) exists (fusion/export.py rule)."""
    n = 1
    while True:
        suffix = "" if n == 1 else f"_v{n}"
        if not any(Path(p).exists() for p in paths_for_suffix(suffix)):
            return suffix
        n += 1


def save_as(model, path, options):
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"üzerine yazılmaz: {path}")
    err, warn = com.byref_int(), com.byref_int()
    ok = com.flag(model.Extension, "SaveAs").SaveAs(str(path), SAVE_CURRENT, options, com.NOTHING, err, warn)
    return {"path": str(path), "executed": bool(ok) and err.value == 0, "errors": err.value, "warnings": warn.value,
            "exists": path.exists(), "size": path.stat().st_size if path.exists() else 0}


def save_views(sw, model, views_dir):
    """7 PNG views of OUR document (activated by its own title)."""
    com.flag(sw, "ActivateDoc3").ActivateDoc3(com.flag(model, "GetTitle").GetTitle(), False, 0, com.byref_int())
    ext = com.flag(model.Extension, "SetUserPreferenceToggle")
    for toggle in HIDE:
        ext.SetUserPreferenceToggle(toggle, 0, False)
    com.flag(model, "ShowNamedView2", "ViewZoomtofit2", "GraphicsRedraw2")
    view = model.ActiveView
    out = {}
    for name, orientation, mode in VIEWS:
        model.ShowNamedView2("", VIEW_ID[orientation])
        view.DisplayMode = mode
        model.ViewZoomtofit2()
        model.GraphicsRedraw2()
        out[name] = save_as(model, Path(views_dir) / f"{name}.png", SILENT | COPY)
    view.DisplayMode = SHADED_EDGES
    return out


def export_part(sw, model, part, outputs_dir, model_dir=None, tag="", ext=".SLDPRT"):
    """SLDPRT + STEP into model_dir (user choice) or outputs/<part>/, views into outputs/<part>/views<sfx>/.
    tag (11-28): added to the model file names, e.g. '_dogrulanmadi' for a model exported with errors.
    ext: '.SLDASM' for an assembly (A.3.3; saved alone: its parts are read-only and never saved).
    Returns the same dict as the Fusion export job (folder, model_dir, suffix, files, failed, build_log, report)
    plus 'title': the document's title after the SLDPRT save (close it by this title)."""
    stem = part.lower()
    name = f"{stem}{tag}"
    outputs_dir = Path(outputs_dir).resolve()
    out = (outputs_dir / stem).resolve()
    if out.parent != outputs_dir:
        raise ValueError(f"export klasörü outputs/ içinde olmalı: {out}")
    models = Path(model_dir).resolve() if model_dir else out
    if model_dir and not (Path(model_dir).is_absolute() and models.is_dir()):
        raise ValueError(f"model_dir var olan mutlak bir klasör olmalı: {model_dir!r}")
    out.mkdir(parents=True, exist_ok=True)
    sfx = next_free_suffix(lambda s: [models / f"{name}{s}{ext}", models / f"{name}{s}.step",
                                      out / f"{name}{s}{ext}", out / f"{name}{s}.step", out / f"views{s}",
                                      out / f"build_log{s}.json", out / f"report{s}.md"])
    views_dir = out / f"views{sfx}"
    views_dir.mkdir()
    sldprt = save_as(model, models / f"{name}{sfx}{ext}", SILENT)
    step = save_as(model, models / f"{name}{sfx}.step", SILENT | COPY)
    views = save_views(sw, model, views_dir)
    files = [sldprt, step, *views.values()]
    bad = [f["path"] for f in files if not (f["executed"] and f["exists"] and f["size"] > 0)]
    return {"folder": str(out), "model_dir": str(models), "suffix": sfx,
            "files": {f["path"]: f["size"] for f in files}, "failed": bad,
            "build_log": str(out / f"build_log{sfx}.json"), "report": str(out / f"report{sfx}.md"),
            "title": com.flag(model, "GetTitle").GetTitle()}
