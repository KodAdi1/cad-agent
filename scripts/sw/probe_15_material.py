"""SolidWorks probe 15 (11-26, Faz 10 C.2m.1): material assignment, custom density, mass properties, custom properties.
Same questions as Fusion probe_28. One own document per experiment, box 10 x 20 x 30 mm from the origin (volume 6000 mm3).
  names     SetMaterialPropertyName2("", "SOLIDWORKS Materials", name) for common names -> return, read-back name,
            density = mass / volume
  doc_density  no material; Extension.SetUserPreferenceDouble(swMaterialPropertyDensity = 7, 0, 7800) -> mass?
               then a library material on top -> which wins?
  custom_db    SetMaterialPropertyName2 with a database path that does not exist -> error / fallback?
  massprops    CreateMassProperty: Mass, CenterOfMass, GetMomentOfInertia(0 / 1), PrincipleMomentsOfInertia (units)
  custom_props CustomPropertyManager("").Add3 text properties, read back
Usage: .venv/Scripts/python.exe scripts/sw/probe_15_material.py [experiment ...]
"""
import json
import sys
import time
import traceback
from pathlib import Path

import pythoncom
from win32com.client import VARIANT

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_07_features import M, Log, close_sketch, extrude, sketch_on  # noqa: E402
from sw import com, constants, measure, session, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"
E = {}
NAMES = ["Cast Carbon Steel", "Plain Carbon Steel", "AISI 1020", "AISI 304", "Gray Cast Iron", "6061 Alloy",
         "6061-T6 (SS)", "1060 Alloy", "Brass", "Copper", "ABS", "PLA", "Nylon 6/10", "Ti-6Al-4V Solution treated and aged (SS)"]


def box(model):
    sm, sk = sketch_on(model, session.origin_plane(model, "XY"))
    com.flag(sm, "CreateCornerRectangle").CreateCornerRectangle(0, 0, 0, M(10), M(20), 0)
    f = close_sketch(model, sm, "Kutu_Sketch")
    extrude(model, f, M(30))
    model.ForceRebuild3(False)


def mass_g(model):
    mp = com.flag(model.Extension, "CreateMassProperty").CreateMassProperty()
    mp.UseSystemUnits = True
    return round(mp.Mass * 1000, 6)


def part(model):
    return com.flag(model, "SetMaterialPropertyName2", "GetMaterialPropertyName2")


def read_name(model):
    db = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
    try:
        name = part(model).GetMaterialPropertyName2("", db)
        return {"name": name, "db": db.value}
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {str(e)[:120]}"


def names(sw, model, log):
    box(model)
    log("none", lambda: {"mass_g": mass_g(model), "read": read_name(model)})
    for n in NAMES:
        def go(n=n):
            ok = part(model).SetMaterialPropertyName2("", "SOLIDWORKS Materials", n)
            model.ForceRebuild3(False)
            m = mass_g(model)
            return {"ok": ok, "read": read_name(model), "mass_g": m, "density_kg_m3": round(m / 6000 * 1e6, 3)}
        log(n, go)


def doc_density(sw, model, log):
    box(model)
    ext = com.flag(model.Extension, "SetUserPreferenceDouble", "GetUserPreferenceDouble")
    log("before", lambda: {"density_pref": ext.GetUserPreferenceDouble(E["swMaterialPropertyDensity"], 0),
                           "mass_g": mass_g(model)})
    log("set_7800", lambda: ext.SetUserPreferenceDouble(E["swMaterialPropertyDensity"], 0, 7800.0))
    model.ForceRebuild3(False)
    log("after_7800", lambda: {"density_pref": ext.GetUserPreferenceDouble(E["swMaterialPropertyDensity"], 0),
                               "mass_g": mass_g(model), "read": read_name(model)})
    log("library_on_top", lambda: part(model).SetMaterialPropertyName2("", "SOLIDWORKS Materials", "6061 Alloy"))
    model.ForceRebuild3(False)
    log("after_library", lambda: {"mass_g": mass_g(model), "read": read_name(model),
                                  "density_pref": ext.GetUserPreferenceDouble(E["swMaterialPropertyDensity"], 0)})
    log("remove_material", lambda: part(model).SetMaterialPropertyName2("", "", ""))
    model.ForceRebuild3(False)
    log("after_remove", lambda: {"mass_g": mass_g(model), "read": read_name(model)})


def custom_db(sw, model, log):
    box(model)
    log("missing_db", lambda: part(model).SetMaterialPropertyName2("", str(OUT / "yok.sldmat"), "Cast Carbon Steel"))
    model.ForceRebuild3(False)
    log("after", lambda: {"mass_g": mass_g(model), "read": read_name(model)})


def massprops(sw, model, log):
    box(model)
    part(model).SetMaterialPropertyName2("", "SOLIDWORKS Materials", "Cast Carbon Steel")
    model.ForceRebuild3(False)
    mp = com.flag(model.Extension, "CreateMassProperty").CreateMassProperty()
    mp.UseSystemUnits = True
    log("mass_kg", lambda: mp.Mass)
    log("volume_m3", lambda: mp.Volume)
    log("density", lambda: mp.Density)
    log("com_m", lambda: list(mp.CenterOfMass))
    log("moi_about_com", lambda: list(com.flag(mp, "GetMomentOfInertia").GetMomentOfInertia(0)))
    log("moi_about_origin", lambda: list(mp.GetMomentOfInertia(1)))
    log("principal", lambda: list(mp.PrincipleMomentsOfInertia))
    m = 7800 * 6e-6
    log("analytic", lambda: {"mass_kg": m, "com_m": [0.005, 0.01, 0.015],
                             "Ixx_com": m * (0.02 ** 2 + 0.03 ** 2) / 12, "Iyy_com": m * (0.01 ** 2 + 0.03 ** 2) / 12,
                             "Izz_com": m * (0.01 ** 2 + 0.02 ** 2) / 12})


def custom_props(sw, model, log):
    box(model)
    cpm = com.flag(model.Extension, "CustomPropertyManager").CustomPropertyManager("")
    com.flag(cpm, "Add3", "Get6", "GetNames")
    for name, value in (("PartNo", "GW-001"), ("Description", "Gear wheel"), ("Material", '"SW-Material@Part1.SLDPRT"')):
        log(f"add_{name}", lambda name=name, value=value: cpm.Add3(name, E["swCustomInfoText"], value,
                                                                     E["swCustomPropertyDeleteAndAdd"]))
    log("names", lambda: list(cpm.GetNames() or []))
    v = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
    r = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
    w = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)
    log("get_PartNo", lambda: (cpm.Get6("PartNo", False, v, r, w, False), v.value, r.value))


EXPERIMENTS = {"names": names, "doc_density": doc_density, "custom_db": custom_db, "massprops": massprops,
               "custom_props": custom_props}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    E.update(constants.read_typelib_enums(Path(sw.GetExecutablePath()) / "swconst.tlb"))
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    report = {}
    try:
        sw.SetUserPreferenceToggle(tid, False)
        for name in sys.argv[1:] or EXPERIMENTS:
            log = Log()
            model, title = session.new_part(sw)
            try:
                EXPERIMENTS[name](sw, model, log)
            except Exception:  # noqa: BLE001
                log["crash"] = {"ok": False, "error": traceback.format_exc()[-1500:]}
            finally:
                session.close_own(sw, title)
            report[name] = dict(log)
            print(f"== {name}")
            for k, v in log.items():
                print("  ", "OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:500])
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        print("Modify tercihi geri yüklendi:", sw.GetUserPreferenceToggle(tid) == old)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe15_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
