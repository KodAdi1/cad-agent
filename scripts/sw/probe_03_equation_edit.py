"""SolidWorks probe 3 (11-22): editing a global variable through IEquationMgr (late binding), isolated experiments.
probe_02: Add2 binds a sketch dimension to a global variable, but there is no SetEquation member.
  A  SetEquationAndConfigurationOption(index, text, swAllConfiguration, NOTHING)
  B  property put Equation(index) = text through IDispatch.Invoke(DISPATCH_PROPERTYPUT)
Each experiment uses its own new document (closed by its own title); success = the bound dimension follows.
Usage: .venv/Scripts/python.exe scripts/sw/probe_03_equation_edit.py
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


def flag(obj, *names):
    for n in names:
        try:
            obj._FlagAsMethod(n)
        except Exception:  # noqa: BLE001
            pass
    return obj


def experiment(sw, template, label, edit):
    """New doc, 20 mm sketch line bound to "Deneme_En" = 20, edit(eq) -> 25, rebuild, read the dimension."""
    out = {}
    model = flag(sw.NewDocument(template, 0, 0, 0), "GetTitle", "FirstFeature", "GetEquationMgr", "ClearSelection2",
                 "ForceRebuild3", "AddDimension2", "Parameter")
    title = model.GetTitle()
    try:
        sm = flag(model.SketchManager, "InsertSketch", "CreateLine")
        sm.InsertSketch(True)
        sm.AddToDB = True
        line = flag(sm.CreateLine(0, 0, 0, units.mm_to_m(20), 0, 0), "Select4")
        model.ClearSelection2(True)
        line.Select4(False, NOTHING)
        model.AddDimension2(units.mm_to_m(10), units.mm_to_m(5), 0)
        sm.AddToDB = False
        sm.InsertSketch(True)
        eq = flag(model.GetEquationMgr(), "Add2", "SetEquationAndConfigurationOption", "EvaluateAll", "GetCount")
        eq.Add2(-1, '"Deneme_En" = 20', True)
        eq.Add2(-1, '"D1@Sketch1" = "Deneme_En"', True)
        out["before_mm"] = units.m_to_mm(model.Parameter("D1@Sketch1").SystemValue)
        t0 = time.time()
        out["edit_returns"] = str(edit(eq))
        eq.EvaluateAll()
        model.ForceRebuild3(False)
        out["after_mm"] = units.m_to_mm(model.Parameter("D1@Sketch1").SystemValue)
        out["equations"] = [eq.Equation(i) for i in range(eq.GetCount())]
        out["s"] = round(time.time() - t0, 3)
        out["ok"] = abs(out["after_mm"] - 25.0) <= 1e-6
    except Exception as e:  # noqa: BLE001
        out.update(ok=False, error=f"{type(e).__name__}: {e}")
    finally:
        flag(sw, "CloseDoc").CloseDoc(title)
        out["closed_own_document"] = title
    print(("OK  " if out.get("ok") else "HATA"), label, json.dumps(out, ensure_ascii=False))
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sw = flag(connection.connect(), "NewDocument", "GetExecutablePath", "GetUserPreferenceToggle",
                  "SetUserPreferenceToggle")
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    enums = constants.read_typelib_enums(Path(sw.GetExecutablePath()) / "swconst.tlb")
    all_cfg = enums.get("swAllConfiguration")
    print("swAllConfiguration =", all_cfg)
    template = connection.app_info(sw)["default_part_template"]
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    report = {}
    try:
        sw.SetUserPreferenceToggle(tid, False)
        report["A_set_equation_and_configuration_option"] = experiment(
            sw, template, "A SetEquationAndConfigurationOption",
            lambda eq: eq.SetEquationAndConfigurationOption(0, '"Deneme_En" = 25', all_cfg, NOTHING))

        def put(eq):
            dispid = eq._oleobj_.GetIDsOfNames(0, "Equation")
            return eq._oleobj_.Invoke(dispid, 0, pythoncom.DISPATCH_PROPERTYPUT, 0, 0, '"Deneme_En" = 25')
        report["B_property_put_equation"] = experiment(sw, template, "B Equation property put", put)
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        report["modify_toggle_restored"] = sw.GetUserPreferenceToggle(tid) == old
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe03_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Modify tercihi geri yüklendi:", report["modify_toggle_restored"], "| rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
