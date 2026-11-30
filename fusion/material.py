"""part_spec 1.5 material and part properties in Fusion (11-26). Runs inside Fusion.

- The material is assigned BY NAME from the application's material libraries (exact name first, then case ignored);
  its density is the library's. A name no library has is not assigned: the record says so with the closest names
  and verification reports V_MATERIAL (the build goes on; the user can assign one in Fusion).
- rootComponent.partNumber / description from part.number / part.description.
"""
from specs import materials as mt


def _find(app, name):
    libs = [app.materialLibraries.item(i) for i in range(app.materialLibraries.count)]
    for lib in libs:
        m = lib.materials.itemByName(name)
        if m is not None:
            return lib, m
    for lib in libs:
        for j in range(lib.materials.count):
            m = lib.materials.item(j)
            if m.name.lower() == name.lower():
                return lib, m
    return None, None


def _all_names(app):
    return [lib.materials.item(j).name for i in range(app.materialLibraries.count)
            for lib in [app.materialLibraries.item(i)] for j in range(lib.materials.count)]


def _density(mat):
    p = mat.materialProperties.itemByName("Density")
    return float(p.value) if p is not None else None   # kg/m3 (probe_28)


def apply(app, design, body, spec):
    out = {}
    m = spec.get("material")
    if m:
        name = mt.cad_name(m, "fusion")
        lib, mat = _find(app, name)
        if mat is None:
            out = {"name": name, "assigned": False, "suggestions": mt.suggest(name, _all_names(app))}
        else:
            body.material = mat
            got = body.material.name if body.material else None
            out = {"name": name, "assigned": got == mat.name, "cad_name": got, "library": lib.name,
                   "density": _density(mat)}
    root = design.rootComponent
    if spec["part"].get("number"):
        root.partNumber = spec["part"]["number"]
    if spec["part"].get("description"):
        root.description = spec["part"]["description"]
    out["properties"] = [k for k in ("number", "description") if spec["part"].get(k)]
    return out
