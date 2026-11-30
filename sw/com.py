"""pywin32 late-binding helpers for SolidWorks, each verified by a probe (scripts/sw/probe_01..03, 2026-11-22).

- Argument-less methods may arrive as properties (RevisionNumber was a str) and calling a method through
  getattr can fail with "member not found" (FirstFeature, GetEquationMgr): flag(obj, names) marks them as
  methods (_FlagAsMethod); names the object does not know are skipped.
- An empty object argument (Callout of SelectByID2/Select4, ExportData of SaveAs) must be NOTHING, not None
  (None -> "type mismatch").
- byref integer outputs (SaveAs errors/warnings) need byref_int().
- IEquationMgr has no SetEquation member under late binding; the Equation(index) property is written through
  IDispatch PROPERTYPUT (set_equation). SetEquationAndConfigurationOption returned -1 and changed nothing.
"""
import pythoncom
from win32com.client import VARIANT

NOTHING = VARIANT(pythoncom.VT_DISPATCH, None)


def flag(obj, *names):
    for name in names:
        try:
            obj._FlagAsMethod(name)
        except Exception:  # noqa: BLE001  (not a member of this object)
            pass
    return obj


def byref_int(value=0):
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, value)


def set_equation(eq, index, text):
    """eq.Equation(index) = text (IEquationMgr property put)."""
    dispid = eq._oleobj_.GetIDsOfNames(0, "Equation")
    return eq._oleobj_.Invoke(dispid, 0, pythoncom.DISPATCH_PROPERTYPUT, 0, index, text)


def byref_double(value=0.0):
    """byref double output (GetExtremePoint x, y, z; probe_04)."""
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_R8, value)
