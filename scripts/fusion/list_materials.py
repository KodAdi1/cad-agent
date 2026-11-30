"""Fusion job (C.2m, 11-26): every material of every material library, with its density (kg/m3), for the agent's
material catalog specs/material_library/fusion.json. Reads only; opens no document.

Usage: .venv/Scripts/python.exe scripts/fusion_run.py list_materials
"""


def _density(mat):
    p = mat.materialProperties.itemByName("Density")
    try:
        return round(float(p.value), 6) if p is not None else None
    except Exception:  # noqa: BLE001
        return None


def run_job(ctx):
    libraries = []
    for i in range(ctx.app.materialLibraries.count):
        lib = ctx.app.materialLibraries.item(i)
        mats = [{"name": lib.materials.item(j).name, "density": _density(lib.materials.item(j))}
                for j in range(lib.materials.count)]
        libraries.append({"library": lib.name, "materials": mats})
    return {"libraries": libraries}
