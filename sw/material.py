"""part_spec 1.5 material and part properties in SolidWorks (probe_15, probe_16, 11-26).

- The material is assigned BY NAME: SetMaterialPropertyName2("", database, name) for each database in
  specs/materials.SOLIDWORKS_DATABASES. The name is exact and case sensitive and an unknown name does not fail (the
  part keeps no material), so the name is read back. Density comes from the library material.
- A name no database has is not assigned: the record says so and verification reports V_MATERIAL (the build goes on;
  the user can assign one in SolidWorks).
- Custom properties: PartNo (part.number), Description (part.description).
"""
import pythoncom
from win32com.client import VARIANT

from specs import materials as mt
from sw import com

SW_CUSTOM_INFO_TEXT = 30            # swCustomInfoType_e.swCustomInfoText
SW_CUSTOM_PROPERTY_DELETE_AND_ADD = 1


class MaterialError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _part(model):
    return com.flag(model, "SetMaterialPropertyName2", "GetMaterialPropertyName2")


def material_name(model):
    """(name, database) of the part's material; ("", "") when it has none."""
    db = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
    return _part(model).GetMaterialPropertyName2("", db) or "", db.value or ""


def _density(model):
    mp = com.flag(model.Extension, "CreateMassProperty").CreateMassProperty()
    mp.UseSystemUnits = True
    return float(mp.Density)   # kg/m3


def apply(model, spec):
    """Assign the spec material and write the part properties. Returns the record for the build log."""
    out = {}
    m = spec.get("material")
    if m:
        name = mt.cad_name(m, "solidworks")
        out = {"name": name, "assigned": False}
        for db in mt.SOLIDWORKS_DATABASES:
            _part(model).SetMaterialPropertyName2("", db, name)
            got, got_db = material_name(model)
            if got == name:
                model.ForceRebuild3(False)
                out = {"name": name, "assigned": True, "cad_name": got, "library": got_db, "density": _density(model)}
                break
    props = {"PartNo": spec["part"].get("number"), "Description": spec["part"].get("description")}
    props = {k: v for k, v in props.items() if v}
    if props:
        cpm = com.flag(com.flag(model.Extension, "CustomPropertyManager").CustomPropertyManager(""), "Add3")
        for key, value in props.items():
            if cpm.Add3(key, SW_CUSTOM_INFO_TEXT, str(value), SW_CUSTOM_PROPERTY_DELETE_AND_ADD) != 0:
                raise MaterialError("E_MATERIAL_ASSIGN", f"özel özellik yazılamadı: {key}")
        out["properties"] = sorted(props)
    return out
