"""Faz 10 C.2m.1 probe (Fusion): material libraries, assigning a material to a body, a design copy with its own
density, mass / centre of mass / inertia units. Independent experiments in own documents (closed at the end).

E1 libraries: names of the material libraries; materials whose name holds steel / aluminum / iron / brass / copper /
   plastic words, with their Density property (value and units).
E2 assign: 10 x 20 x 30 mm box, body.material = library "Steel" (or the first steel) -> mass, centre of mass, inertia.
   Analytic for density rho: m = rho * 6000 mm3; Ixx = m (20^2 + 30^2) / 12 about the centre of mass, etc.
E3 custom density: design.materials.addByCopy(library material, "Ozel_7800"); set its Density to 7800 kg/m3 ->
   assign -> mass; then change the density to 2700 -> mass follows?
E4 part number / description: rootComponent.partNumber, description writable?
"""
import traceback

import adsk.core
import adsk.fusion

from fusion import session
from fusion import units

VI = adsk.core.ValueInput
P = adsk.core.Point3D.create
WORDS = ("steel", "alumin", "iron", "brass", "copper", "abs", "pla", "nylon", "titanium", "stainless", "carbon")


def new(ctx, key):
    doc, design = session.new_owned_design(ctx, key)
    return doc, design, design.rootComponent


def box(root):
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.sketchCurves.sketchLines.addTwoPointRectangle(P(0, 0, 0), P(units.mm_to_cm(10), units.mm_to_cm(20), 0))
    ext = root.features.extrudeFeatures.addSimple(sk.profiles.item(0), VI.createByString("30 mm"),
                                                  adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    return ext.bodies.item(0)


def density(mat):
    p = mat.materialProperties.itemByName("Density")
    if p is None:
        return None
    try:
        return {"value": p.value, "units": getattr(p, "units", None), "type": p.objectType.split("::")[-1]}
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {e}"


def mass_props(body):
    pp = body.getPhysicalProperties(adsk.fusion.CalculationAccuracy.VeryHighCalculationAccuracy)
    c = pp.centerOfMass
    ok, xx, yy, zz, xy, yz, xz = pp.getXYZMomentsOfInertia()
    ok2, p1, p2, p3 = pp.getPrincipalMomentsOfInertia()
    return {"mass_kg": pp.mass, "volume_cm3": pp.volume, "density_kg_cm3": pp.density,
            "com_cm": [c.x, c.y, c.z], "xyz_moments_kg_cm2": [xx, yy, zz, xy, yz, xz],
            "principal_kg_cm2": [p1, p2, p3], "material": body.material.name if body.material else None}


def e1_libraries(ctx):
    app = ctx.app
    out = {"libraries": [], "found": []}
    for i in range(app.materialLibraries.count):
        lib = app.materialLibraries.item(i)
        out["libraries"].append({"name": lib.name, "id": lib.id, "materials": lib.materials.count})
        for j in range(lib.materials.count):
            m = lib.materials.item(j)
            if any(w in m.name.lower() for w in WORDS):
                out["found"].append({"lib": lib.name, "name": m.name, "id": m.id, "density": density(m)})
    out["found"] = out["found"][:120]
    return out


def _steel(app):
    for i in range(app.materialLibraries.count):
        lib = app.materialLibraries.item(i)
        m = lib.materials.itemByName("Steel")
        if m:
            return lib, m
    for i in range(app.materialLibraries.count):
        lib = app.materialLibraries.item(i)
        for j in range(lib.materials.count):
            if "steel" in lib.materials.item(j).name.lower():
                return lib, lib.materials.item(j)
    return None, None


def e2_assign(ctx):
    doc, design, root = new(ctx, "Probe28_E2")
    body = box(root)
    out = {"default_material": body.material.name if body.material else None, "default": mass_props(body)}
    lib, steel = _steel(ctx.app)
    out["chosen"] = {"lib": lib.name if lib else None, "name": steel.name if steel else None,
                     "density": density(steel) if steel else None}
    if steel:
        body.material = steel
        out["after"] = mass_props(body)
    return out


def e3_custom(ctx):
    doc, design, root = new(ctx, "Probe28_E3")
    body = box(root)
    lib, steel = _steel(ctx.app)
    out = {}
    try:
        copy = design.materials.addByCopy(steel, "Ozel_7800")
        out["copy"] = {"name": copy.name, "density_before": density(copy)}
        p = copy.materialProperties.itemByName("Density")
        p.value = 7800 / 1e6   # guess: kg/cm3? recorded below either way
        out["density_set_7800"] = density(copy)
        body.material = copy
        out["mass_7800"] = mass_props(body)
        p.value = 2700 / 1e6
        out["mass_2700"] = mass_props(body)
    except Exception:  # noqa: BLE001
        out["error"] = traceback.format_exc()[-700:]
    out["design_materials"] = [design.materials.item(i).name for i in range(design.materials.count)]
    return out


def e4_properties(ctx):
    doc, design, root = new(ctx, "Probe28_E4")
    out = {}
    for name, value in (("partNumber", "GW-001"), ("description", "Gear wheel, cast carbon steel")):
        try:
            setattr(root, name, value)
            out[name] = getattr(root, name)
        except Exception as e:  # noqa: BLE001
            out[name] = f"{type(e).__name__}: {e}"
    return out


def run_job(ctx):
    docs_before = ctx.app.documents.count
    res = {}
    only = ctx.args.get("only")
    for name, fn in (("E1", e1_libraries), ("E2", e2_assign), ("E3", e3_custom), ("E4", e4_properties)):
        if only and name not in only.split(","):
            continue
        try:
            res[name] = fn(ctx)
        except Exception:  # noqa: BLE001
            res[name] = {"error": traceback.format_exc()[-800:]}
    for key in [k for k in ctx.state["owned_docs"] if k.startswith("Probe28_")]:
        session.close_owned(ctx, key)
    res["docs_before_after"] = [docs_before, ctx.app.documents.count]
    return res
