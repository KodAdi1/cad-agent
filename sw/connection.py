"""Connection to a RUNNING SolidWorks through COM (pywin32). Never starts SolidWorks.

Late binding (11-22): some argument-less methods arrive as properties (RevisionNumber was a str, not callable)
-> read them through value().
"""
import pythoncom
import pywintypes
import win32com.client

from sw import constants

PROG_ID = "SldWorks.Application"


class SolidWorksUnavailable(RuntimeError):
    pass


def is_registered(prog_id=PROG_ID):
    """True if the ProgID is registered for COM (i.e. installed). Reads the registry only."""
    try:
        pywintypes.IID(prog_id)  # a non-GUID string is resolved with CLSIDFromProgID
        return True
    except pywintypes.com_error:
        return False


def connect():
    """SldWorks application object of the running SolidWorks.
    Only GetActiveObject: win32com.client.Dispatch would START SolidWorks, which CLAUDE.md forbids."""
    if not is_registered():
        raise SolidWorksUnavailable(
            "SolidWorks kurulu değil (SldWorks.Application COM kaydı yok).")
    try:
        return win32com.client.GetActiveObject(PROG_ID)
    except pywintypes.com_error as e:
        raise SolidWorksUnavailable(
            "SolidWorks çalışmıyor. Lütfen SolidWorks'ü açın (kendim başlatmıyorum).") from e


def status():
    """{"installed", "running"} without starting SolidWorks (GetActiveObject only). Safe in any thread (the UI
    server's handler threads): COM is initialised and the object released before uninitialising."""
    if not is_registered():
        return {"installed": False, "running": False}
    pythoncom.CoInitialize()
    try:
        app = win32com.client.GetActiveObject(PROG_ID)
        del app
        return {"installed": True, "running": True}
    except pywintypes.com_error:
        return {"installed": True, "running": False}
    finally:
        pythoncom.CoUninitialize()


def value(obj, name, *args):
    """obj.name(*args), or obj.name when late binding exposes an argument-less method as a property."""
    v = getattr(obj, name)
    return v(*args) if callable(v) else v


def app_info(sw):
    """Version, UI language, default part template path."""
    info = {
        "revision": value(sw, "RevisionNumber"),
        "language": value(sw, "GetCurrentLanguage"),
        "default_part_template": sw.GetUserPreferenceStringValue(constants.SW["swDefaultTemplatePart"]),
    }
    info["warnings"] = []
    if str(info["language"]).lower() != "english":
        info["warnings"].append(f"SolidWorks arayüz dili {info['language']!r}, beklenen English")
    if not str(info["default_part_template"]).lower().endswith(".prtdot"):
        info["warnings"].append("varsayılan parça şablonu .prtdot değil; swDefaultTemplatePart sabitini doğrula")
    return info
