"""SolidWorks probe 4 (11-22): measurement API on STEP files Fusion exported, against Fusion's own measurement.
Per part (own new document from LoadFile4, closed by its own title):
  volume   body.GetMassProperties(1.0)[3] (m3)
  box      body.GetBodyBox() (maybe loose) vs GetExtremePoint along +/-X,Y,Z with byref doubles (tight?)
  faces    count, first cylinder CylinderParams, GetTessTriangles / GetTessNorms sizes
Reference: build_log result.measured (volume_mm3, bbox) of the same Fusion export.
Usage: .venv/Scripts/python.exe scripts/sw/probe_04_measure.py [part ...]
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from sw import com, connection, units  # noqa: E402

OUT = ROOT / "outputs" / "_smoke_sw"
PAIRS = {"taban_plaka": ("taban_plaka_v2.step", "build_log_v2.json"),
         "podracer_alt_plaka": ("podracer_alt_plaka_v2.step", "build_log_v2.json"),
         "kademeli_mil": ("kademeli_mil_v2.step", "build_log_v2.json")}


def dbl():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_R8, 0.0)


def plain(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v][:24]
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    return f"<{type(v).__name__}>"


def probe_part(sw, name):
    step_name, log_name = PAIRS[name]
    step_path, log = ROOT / "outputs" / name / step_name, ROOT / "outputs" / name / log_name
    ref = json.loads(log.read_text(encoding="utf-8"))["result"]["measured"]
    out = {"fusion_volume_mm3": ref["volume_mm3"], "fusion_bbox": ref["bbox"]}
    errors = com.byref_int()
    t0 = time.time()
    model = sw.LoadFile4(str(step_path), "r", com.NOTHING, errors)
    out["load_s"], out["load_errors"] = round(time.time() - t0, 2), errors.value
    if model is None:
        out["error"] = "LoadFile4 returned None"
        return out
    com.flag(model, "GetTitle", "GetBodies2", "GetPartBox")
    title = model.GetTitle()
    out["title"] = title
    try:
        def r(label, fn):
            try:
                out[label] = plain(fn())
            except Exception as e:  # noqa: BLE001
                out[label] = f"ERROR {type(e).__name__}: {e}"
        bodies = model.GetBodies2(0, True)
        out["bodies"] = len(bodies or [])
        body = com.flag(bodies[0], "GetMassProperties", "GetBodyBox", "GetExtremePoint", "GetFaces")
        r("mass_properties", lambda: body.GetMassProperties(1.0))
        r("volume_mm3", lambda: units.m3_to_mm3(body.GetMassProperties(1.0)[3]))
        r("body_box_mm", lambda: [units.m_to_mm(v) for v in body.GetBodyBox()])
        r("part_box_mm", lambda: [units.m_to_mm(v) for v in model.GetPartBox(True)])

        def extremes():
            res = {}
            for label, d in (("+x", (1, 0, 0)), ("-x", (-1, 0, 0)), ("+y", (0, 1, 0)), ("-y", (0, -1, 0)),
                             ("+z", (0, 0, 1)), ("-z", (0, 0, -1))):
                x, y, z = dbl(), dbl(), dbl()
                ok = body.GetExtremePoint(*d, x, y, z)
                res[label] = [ok, units.m_to_mm(x.value), units.m_to_mm(y.value), units.m_to_mm(z.value)]
            return res
        r("extreme_points_mm", extremes)
        faces = body.GetFaces()
        out["faces"] = len(faces)
        kinds = {"cylinder": 0, "cone": 0, "plane": 0, "other": 0}
        for f in faces:
            s = com.flag(com.flag(f, "GetSurface", "GetArea", "GetTessTriangles", "GetTessNorms", "GetEdges").GetSurface(),
                         "IsCylinder", "IsCone", "IsPlane")
            if s.IsCylinder():
                kinds["cylinder"] += 1
                if "cylinder_params" not in out:
                    r("cylinder_params", lambda: s.CylinderParams)
                    r("cylinder_area_mm2", lambda: f.GetArea() * 1e6)
                    r("tess_triangles_len", lambda: len(f.GetTessTriangles(True)))
                    r("tess_norms_len", lambda: len(f.GetTessNorms()))
            elif s.IsCone():
                kinds["cone"] += 1
                if "cone_params" not in out:
                    r("cone_params", lambda: s.ConeParams)
            elif s.IsPlane():
                kinds["plane"] += 1
            else:
                kinds["other"] += 1
        out["face_kinds"] = kinds
    finally:
        com.flag(sw, "CloseDoc").CloseDoc(title)
        out["closed_own_document"] = title
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        sw = com.flag(connection.connect(), "LoadFile4", "CloseDoc")
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    report = {}
    for name in sys.argv[1:] or PAIRS:
        try:
            report[name] = probe_part(sw, name)
        except Exception as e:  # noqa: BLE001
            report[name] = {"error": f"{type(e).__name__}: {e}"}
        print(f"== {name}\n{json.dumps(report[name], ensure_ascii=False)}")
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"probe04_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("rapor:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
