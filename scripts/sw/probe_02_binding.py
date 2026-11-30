"""SolidWorks probe 2 (11-22): late-binding fixes for the failures of probe_01, each experiment isolated.
  A  FirstFeature / GetNextFeature / GetTypeName2 after _FlagAsMethod -> RefPlane names in order
  B  GetEquationMgr after _FlagAsMethod; global variable + dimension binding + edit through the equation
  C  Select4 / SelectByID2 with Callout = VARIANT(VT_DISPATCH, None) vs None
  D  Extension.SaveAs with ExportData = VARIANT(VT_DISPATCH, None) + byref errors/warnings
Only the document created here is used and closed by its own title. Never starts SolidWorks.
Usage: .venv/Scripts/python.exe scripts/sw/probe_02_binding.py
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

OUT = ROOT / "outputs" / "_smoke_sw"
NOTHING = VARIANT(pythoncom.VT_DISPATCH, None)


def plain(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    return f"<{type(v).__name__}>"


UNKNOWN = []


def methods(obj, *names):
    """_FlagAsMethod for the names the object knows; unknown names are recorded (not every guess is a member)."""
    for name in names:
        try:
            obj._FlagAsMethod(name)
        except Exception:  # noqa: BLE001
            UNKNOWN.append(name)
    return obj


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sw = connection.connect()
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    report = {}

    def step(name, fn):
        t0 = time.time()
        try:
            report[name] = {"ok": True, "value": plain(fn()), "s": round(time.time() - t0, 3)}
        except Exception as e:  # discovery: record and continue
            report[name] = {"ok": False, "error": f"{type(e).__name__}: {e}", "s": round(time.time() - t0, 3)}
        return report[name].get("value")

    template = connection.app_info(sw)["default_part_template"]
    methods(sw, "NewDocument", "CloseDoc", "GetUserPreferenceToggle", "SetUserPreferenceToggle")
    model = sw.NewDocument(template, 0, 0, 0)
    methods(model, "GetTitle", "FirstFeature", "GetEquationMgr", "ClearSelection2", "ForceRebuild3", "AddDimension2",
            "EditRebuild3")
    title = model.GetTitle()
    report["own_title"] = title
    tid = constants.SW["swInputDimValOnCreate"]
    old_toggle = sw.GetUserPreferenceToggle(tid)
    try:
        sw.SetUserPreferenceToggle(tid, False)

        def planes():
            out, f = [], model.FirstFeature()
            while f is not None:
                methods(f, "GetTypeName2", "GetNextFeature")
                if f.GetTypeName2() == "RefPlane":
                    out.append(f.Name)
                f = f.GetNextFeature()
            return out
        names = step("A_ref_planes_in_order", planes) or []

        ext = model.Extension
        methods(ext, "SelectByID2", "SaveAs", "GetWhatsWrongCount")
        sel_mgr = model.SelectionManager
        methods(sel_mgr, "GetSelectedObjectCount2")
        sel_opt = constants.SW["swSelectOptionDefault"]
        if len(names) >= 3:
            model.ClearSelection2(True)
            step("C_selectbyid2_none", lambda: ext.SelectByID2(names[1], "PLANE", 0, 0, 0, False, 0, None, sel_opt))
            model.ClearSelection2(True)
            step("C_selectbyid2_variant", lambda: ext.SelectByID2(names[1], "PLANE", 0, 0, 0, False, 0, NOTHING, sel_opt))
            step("C_selected_count", lambda: sel_mgr.GetSelectedObjectCount2(-1))

        sm = model.SketchManager
        methods(sm, "InsertSketch", "CreateCenterRectangle")
        sm.InsertSketch(True)
        sm.AddToDB = True
        segs = sm.CreateCenterRectangle(0, 0, 0, units.mm_to_m(10), units.mm_to_m(15), 0)
        model.ClearSelection2(True)
        seg = segs[0]
        methods(seg, "Select4")
        step("C_select4_none", lambda: seg.Select4(False, None))
        model.ClearSelection2(True)
        step("C_select4_variant", lambda: seg.Select4(False, NOTHING))
        disp = step("C_add_dimension2_returns", lambda: model.AddDimension2(0, units.mm_to_m(25), 0))
        dim_name = None
        disp_obj = model.AddDimension2 if False else None   # placeholder (dimension object read below)
        sm.AddToDB = False
        sm.InsertSketch(True)

        # dimension object: select the segment again and read the display dimension is complex; instead find
        # D1@Sketch1 through Parameter() after naming the sketch
        def sketch_dim():
            f = model.FirstFeature()
            last = None
            while f is not None:
                methods(f, "GetTypeName2", "GetNextFeature")
                if f.GetTypeName2() == "ProfileFeature":
                    last = f.Name
                f = f.GetNextFeature()
            return last
        sketch = step("B_sketch_name", sketch_dim)
        if sketch:
            dim_name = f"D1@{sketch}"
            methods(model, "Parameter")
            dim = model.Parameter(dim_name)
            step("B_dimension_mm_before", lambda: units.m_to_mm(dim.SystemValue))
            eq = step("B_equation_mgr", lambda: model.GetEquationMgr())
            eq = model.GetEquationMgr()
            methods(eq, "Add2", "SetEquation", "EvaluateAll", "GetCount", "Equation")
            step("B_add_global_var", lambda: eq.Add2(-1, '"Kutu_En" = 20', True))
            step("B_bind_dimension", lambda: eq.Add2(-1, f'"{dim_name}" = "Kutu_En"', True))
            step("B_equations", lambda: [eq.Equation(i) for i in range(eq.GetCount())])
            step("B_dimension_mm_bound", lambda: units.m_to_mm(dim.SystemValue))
            step("B_edit_global_var_25", lambda: eq.SetEquation(0, '"Kutu_En" = 25'))
            step("B_evaluate_all", lambda: eq.EvaluateAll())
            step("B_rebuild", lambda: model.ForceRebuild3(False))
            step("B_dimension_mm_after_edit", lambda: units.m_to_mm(model.Parameter(dim_name).SystemValue))
        step("whats_wrong_count", lambda: ext.GetWhatsWrongCount())

        OUT.mkdir(parents=True, exist_ok=True)
        n, path = 1, OUT / "probe02.SLDPRT"
        while path.exists():
            n += 1
            path = OUT / f"probe02_v{n}.SLDPRT"
        errors = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        warnings = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        step("D_save_as_variant", lambda: ext.SaveAs(str(path), constants.SW["swSaveAsCurrentVersion"],
                                                     constants.SW["swSaveAsOptions_Silent"], NOTHING, errors, warnings))
        step("D_save_as_codes", lambda: {"errors": errors.value, "warnings": warnings.value, "exists": path.exists(),
                                         "path": str(path)})
        title = model.GetTitle()     # SaveAs renames the document
    finally:
        sw.SetUserPreferenceToggle(tid, old_toggle)
        report["modify_toggle_restored"] = sw.GetUserPreferenceToggle(tid) == old_toggle
        step("close_own_document", lambda: sw.CloseDoc(title))
    report["unknown_member_names"] = sorted(set(UNKNOWN))
    path = OUT / f"probe02_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in report.items():
        if isinstance(v, dict):
            val = v.get("value") if v["ok"] else v["error"]
            print(("OK  " if v["ok"] else "HATA"), k, json.dumps(val, ensure_ascii=False)[:150], f"({v['s']} s)")
        else:
            print("    ", k, v)
    print(f"rapor: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
