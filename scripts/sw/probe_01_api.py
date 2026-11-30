"""SolidWorks API discovery probe. Run ONLY when SolidWorks is installed and open (it is never started here).

Usage: .venv/Scripts/python.exe scripts/sw/probe_01_api.py
Writes a JSON report to outputs/_smoke_sw/probe_<timestamp>.json and prints it.

Checks the Faz 0 risk points; every step is isolated so one wrong signature does not hide the others:
  - constants in sw/constants.py vs swconst.tlb
  - default planes found by RefPlane order (not by name)
  - VARIANT: SelectByID2 Callout as None vs VARIANT(VT_DISPATCH, None)
  - Modify dialog: swInputDimValOnCreate read -> off -> restore (finally) -> read back
  - dimension SystemValue is SI (m), via sw/units.py
  - global variable + equation binding a sketch dimension, edit through the equation
  - ForceRebuild3, SaveAs with byref VARIANT errors/warnings
Only the document created here is touched and closed (by its own title). CloseAllDocuments is never used.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from sw import connection, constants, units  # noqa: E402

V = connection.value   # late binding: argument-less methods may arrive as properties

OUT = ROOT / "outputs" / "_smoke_sw"


def _plain(v):
    """JSON-safe copy taken while the COM object is alive (a closed document's object cannot be printed later)."""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    return f"<{type(v).__name__}>"


def next_free(path):
    n = 2
    candidate = path
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_v{n}{path.suffix}")
        n += 1
    return candidate


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sw = connection.connect()
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2

    report = {"steps": {}}

    def step(name, fn):
        t0 = time.time()
        try:
            value = fn()
            report["steps"][name] = {"ok": True, "value": _plain(value), "s": round(time.time() - t0, 3)}
            return value
        except Exception as e:  # record and continue: this is a discovery script
            report["steps"][name] = {"ok": False, "error": f"{type(e).__name__}: {e}", "s": round(time.time() - t0, 3)}
            return None

    info = step("app_info", lambda: connection.app_info(sw))
    exe_dir = step("executable_path", lambda: V(sw, "GetExecutablePath"))
    if exe_dir:
        step("constants_vs_swconst_tlb", lambda: constants.verify(Path(exe_dir) / "swconst.tlb"))

    template = (info or {}).get("default_part_template")
    model = step("new_document", lambda: sw.NewDocument(template, 0, 0, 0)) if template else None
    if model is None:
        report["stopped"] = "no new document; later steps skipped"
        return _finish(report)
    title = step("own_title", lambda: V(model, "GetTitle"))

    tid = constants.SW["swInputDimValOnCreate"]
    old_toggle = step("modify_toggle_before", lambda: sw.GetUserPreferenceToggle(tid))
    try:
        def ref_planes():
            names, f = [], V(model, "FirstFeature")
            while f is not None:
                if V(f, "GetTypeName2") == "RefPlane":
                    names.append(f.Name)
                f = V(f, "GetNextFeature")
            return names

        planes = step("ref_planes_in_order", ref_planes) or []
        top = planes[1] if len(planes) >= 3 else None
        ext = model.Extension
        sel_opt = constants.SW["swSelectOptionDefault"]
        if top:
            model.ClearSelection2(True)
            step("select_top_callout_none",
                 lambda: ext.SelectByID2(top, "PLANE", 0, 0, 0, False, 0, None, sel_opt))
            model.ClearSelection2(True)
            step("select_top_callout_variant",
                 lambda: ext.SelectByID2(top, "PLANE", 0, 0, 0, False, 0,
                                         VARIANT(pythoncom.VT_DISPATCH, None), sel_opt))
            step("selected_count_after", lambda: model.SelectionManager.GetSelectedObjectCount2(-1))

        if old_toggle is not None:
            sw.SetUserPreferenceToggle(tid, False)
            step("modify_toggle_off", lambda: sw.GetUserPreferenceToggle(tid))

        sm = model.SketchManager
        step("insert_sketch", lambda: sm.InsertSketch(True))
        step("add_to_db_on", lambda: setattr(sm, "AddToDB", True))
        segs = step("center_rectangle_20x30",
                    lambda: sm.CreateCenterRectangle(0, 0, 0, units.mm_to_m(10), units.mm_to_m(15), 0))
        dim = None
        if segs:
            model.ClearSelection2(True)
            step("select_first_segment", lambda: segs[0].Select4(False, None))
            disp = step("add_dimension2_blocking_test",  # "s" shows whether a dialog blocked the call
                        lambda: model.AddDimension2(0, units.mm_to_m(25), 0))
            dim = step("get_dimension", lambda: disp.GetDimension2(0)) if disp else None
        step("add_to_db_off", lambda: setattr(sm, "AddToDB", False))
        sketch_dim_name = None
        if dim is not None:
            full = step("dimension_full_name", lambda: dim.FullName)
            step("dimension_system_value_m", lambda: dim.SystemValue)
            step("dimension_value_mm_via_units", lambda: units.m_to_mm(dim.SystemValue))
            if full:
                sketch_dim_name = "@".join(str(full).split("@")[:2])  # D1@Sketch1
        step("exit_sketch", lambda: sm.InsertSketch(True))

        eq = step("equation_mgr", lambda: V(model, "GetEquationMgr"))
        if eq is not None and sketch_dim_name:
            step("add_global_var", lambda: eq.Add2(-1, '"Kutu_En" = 20', True))
            step("bind_dimension", lambda: eq.Add2(-1, f'"{sketch_dim_name}" = "Kutu_En"', True))
            step("equation_status", lambda: eq.Status)
            step("equation_list", lambda: [eq.Equation(i) for i in range(V(eq, "GetCount"))])
            step("edit_global_var_25", lambda: eq.SetEquation(0, '"Kutu_En" = 25'))
            step("evaluate_all", lambda: V(eq, "EvaluateAll"))
            step("rebuild_after_edit", lambda: model.ForceRebuild3(False))
            step("dimension_mm_after_edit", lambda: units.m_to_mm(dim.SystemValue))

        step("force_rebuild", lambda: model.ForceRebuild3(False))
        step("whats_wrong_count", lambda: V(model.Extension, "GetWhatsWrongCount"))

        OUT.mkdir(parents=True, exist_ok=True)
        path = next_free(OUT / "probe.SLDPRT")
        errors = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        warnings = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        step("save_as", lambda: model.Extension.SaveAs(
            str(path), constants.SW["swSaveAsCurrentVersion"], constants.SW["swSaveAsOptions_Silent"],
            None, errors, warnings))
        step("save_as_codes", lambda: {"errors": errors.value, "warnings": warnings.value,
                                       "exists": path.exists(), "path": str(path)})
    finally:
        if old_toggle is not None:
            step("modify_toggle_restore", lambda: sw.SetUserPreferenceToggle(tid, old_toggle))
            step("modify_toggle_after", lambda: sw.GetUserPreferenceToggle(tid))
        if title:
            step("close_own_document", lambda: sw.CloseDoc(title))
    return _finish(report)


def _finish(report):
    OUT.mkdir(parents=True, exist_ok=True)
    path = next_free(OUT / f"probe_{time.strftime('%Y%m%d-%H%M%S')}.json")
    text = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    path.write_text(text, encoding="utf-8")
    print(text)
    print(f"\nrapor: {path}")
    failed = [k for k, v in report["steps"].items() if not v["ok"]]
    print(f"başarısız adımlar: {failed or 'yok'}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
