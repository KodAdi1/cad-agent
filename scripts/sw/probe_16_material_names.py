"""SolidWorks probe 16 (11-26, C.2m by name): which databases there are and how SetMaterialPropertyName2 finds a name.
One own document, box 10 x 20 x 30 mm (6000 mm3). Material database files are not read (outside the project).
  dbs       sw.GetMaterialDatabases() -> database paths (names only)
  assign    SetMaterialPropertyName2("", db, name) for db in ("", "SOLIDWORKS Materials", each database's file stem)
            and names: exact, lower case, a DIN name, a missing name -> read-back name / database, density
Usage: .venv/Scripts/python.exe scripts/sw/probe_16_material_names.py
"""
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from probe_07_features import Log  # noqa: E402
from probe_15_material import box, mass_g, part, read_name  # noqa: E402
from sw import com, constants, session  # noqa: E402

NAMES = ["Cast Carbon Steel", "cast carbon steel", "Brass", "1.0038 (S235JRG2)", "S235JR", "Unobtanium"]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    log = Log()
    try:
        sw.SetUserPreferenceToggle(tid, False)
        dbs = []
        log("dbs", lambda: dbs.extend(list(com.flag(sw, "GetMaterialDatabases").GetMaterialDatabases() or [])) or dbs)
        model, title = session.new_part(sw)
        try:
            box(model)
            cands = ["", "SOLIDWORKS Materials"] + [Path(p).stem for p in dbs]
            for db in dict.fromkeys(cands):
                for n in NAMES:
                    def go(db=db, n=n):
                        part(model).SetMaterialPropertyName2("", "", "")
                        part(model).SetMaterialPropertyName2("", db, n)
                        model.ForceRebuild3(False)
                        m = mass_g(model)
                        return {"read": read_name(model), "density": round(m / 6000 * 1e6, 3)}
                    log(f"{db!r} / {n!r}", go)
        except Exception:  # noqa: BLE001
            log["crash"] = {"ok": False, "error": traceback.format_exc()[-1500:]}
        finally:
            session.close_own(sw, title)
    finally:
        sw.SetUserPreferenceToggle(tid, old)
    for k, v in log.items():
        print("OK  " if v["ok"] else "HATA", k, json.dumps(v.get("value", v.get("error")), ensure_ascii=False)[:400])
    return 0


if __name__ == "__main__":
    sys.exit(main())
