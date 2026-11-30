"""SolidWorks probe 11 (11-23): export of a built part, in its own document (sw/builder builds cepli_blok).
  sldprt  Extension.SaveAs(.SLDPRT, current version, Silent) -> errors/warnings, file, the document's NEW title
  step    Extension.SaveAs(.step, Silent|Copy) -> the document stays the SLDPRT (title unchanged?)
  views   own document only: sketches/planes/origins/axes hidden (document toggles), ShowNamedView2 by ID,
          ViewZoomtofit2, IModelView.DisplayMode ShadedWithEdges / HiddenLinesGrayed, SaveAs .png
  back    the STEP opened again (LoadFile4) in an own document: volume and box equal to the built part?
Every document opened here is closed by its own title. Output: outputs/_smoke_sw/probe11_<time>/
Usage: .venv/Scripts/python.exe scripts/sw/probe_11_export.py
"""
import json
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_07_features import Log  # noqa: E402
from sw import builder, com, measure, session  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"
IDS = {"swSaveAsCurrentVersion": 0, "swSaveAsOptions_Silent": 1, "swSaveAsOptions_Copy": 2, "swFrontView": 1,
       "swTopView": 5, "swRightView": 4, "swIsometricView": 7, "ShadedWithEdges": 5, "HiddenLinesGrayed": 3,
       "swDisplaySketches": 196, "swDisplayPlanes": 5, "swDisplayOrigins": 6, "swDisplayAxes": 4}
VIEWS = [("front", "swFrontView", "ShadedWithEdges"), ("top", "swTopView", "ShadedWithEdges"),
         ("right", "swRightView", "ShadedWithEdges"), ("iso", "swIsometricView", "ShadedWithEdges"),
         ("front_cizim", "swFrontView", "HiddenLinesGrayed"), ("top_cizim", "swTopView", "HiddenLinesGrayed"),
         ("right_cizim", "swRightView", "HiddenLinesGrayed")]


def save_as(model, path, options):
    err, warn = com.byref_int(), com.byref_int()
    ok = com.flag(model.Extension, "SaveAs").SaveAs(str(path), IDS["swSaveAsCurrentVersion"], options, com.NOTHING,
                                                     err, warn)
    return {"ok": ok, "errors": err.value, "warnings": warn.value, "exists": path.exists(),
            "size": path.stat().st_size if path.exists() else 0}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    com.flag(sw, "LoadFile4", "ActivateDoc3")
    out = OUT / f"probe11_{time.strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True)
    log, titles = Log(), []
    spec = json.loads((ROOT / "tests/reference_parts/cepli_blok/spec.json").read_text(encoding="utf-8"))
    b = builder.Builder(sw, spec)
    try:
        b.run()
        titles.append(b.title)
        model = b.model
        built = measure.snapshot(model)
        log("built_volume", lambda: built["volume_mm3"])
        log("sldprt", lambda: save_as(model, out / "cepli_blok.SLDPRT", IDS["swSaveAsOptions_Silent"]))
        new_title = com.flag(model, "GetTitle").GetTitle()
        titles.append(new_title)
        log("title_after_sldprt", lambda: [b.title, new_title])
        log("step_copy", lambda: save_as(model, out / "cepli_blok.step",
                                         IDS["swSaveAsOptions_Silent"] | IDS["swSaveAsOptions_Copy"]))
        log("title_after_step", lambda: model.GetTitle())
        ext = com.flag(model.Extension, "SetUserPreferenceToggle", "GetUserPreferenceToggle")
        for k in ("swDisplaySketches", "swDisplayPlanes", "swDisplayOrigins", "swDisplayAxes"):
            log(f"hide_{k}", lambda k=k: ext.SetUserPreferenceToggle(IDS[k], 0, False))
        log("activate_own", lambda: sw.ActivateDoc3(model.GetTitle(), False, 0, com.byref_int()) is not None)
        com.flag(model, "ShowNamedView2", "ViewZoomtofit2", "GraphicsRedraw2")
        view = model.ActiveView
        log("display_mode_before", lambda: view.DisplayMode)
        for name, vid, mode in VIEWS:
            def shot(name=name, vid=vid, mode=mode):
                model.ShowNamedView2("", IDS[vid])
                view.DisplayMode = IDS[mode]
                model.ViewZoomtofit2()
                model.GraphicsRedraw2()
                return save_as(model, out / f"{name}.png", IDS["swSaveAsOptions_Silent"] | IDS["swSaveAsOptions_Copy"])
            log(f"view_{name}", shot)
        log("title_after_views", lambda: model.GetTitle())
        back = sw.LoadFile4(str(out / "cepli_blok.step"), "r", com.NOTHING, com.byref_int())
        if back is not None:
            back_title = com.flag(back, "GetTitle").GetTitle()
            titles.append(back_title)
            snap = measure.snapshot(back)
            log("step_back_volume_bbox", lambda: {"volume": snap["volume_mm3"], "bbox": snap["bbox"],
                                                  "same_volume": abs(snap["volume_mm3"] / built["volume_mm3"] - 1) < 1e-6})
    except Exception:  # noqa: BLE001
        log["crash"] = {"ok": False, "error": traceback.format_exc()[-1500:]}
    finally:
        for t in reversed(titles[-2:] if len(titles) > 2 else titles[-1:]):
            try:
                session.close_own(sw, t)
                log[f"closed_{t}"] = {"ok": True, "value": t}
            except Exception as e:  # noqa: BLE001
                log[f"closed_{t}"] = {"ok": False, "error": str(e)}
    (out / "probe11.json").write_text(json.dumps(dict(log), ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in log.items():
        print("OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:400])
    print("klasör:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
