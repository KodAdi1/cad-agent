"""part_spec 1.5 `material` (Faz 10 C.2m, user decision 11-26): assigned by name from the CAD library, density from
the library; a name the library does not have is not assigned (V_MATERIAL). Fusion catalog: list_materials job."""
import copy
import json
import unittest
from pathlib import Path

from specs import materials as mt
from specs import validator

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "tests" / "spec_cases" / "c15_valid.json").read_text(encoding="utf-8"))


def issues(spec):
    r = validator.validate(spec)
    return {i.code for i in r.errors}, {i.code for i in r.warnings}


class CatalogTests(unittest.TestCase):
    def test_fusion_catalog(self):
        self.assertGreater(len(mt.FUSION_NAMES), 300)
        for name in ("Steel", "Steel, Cast", "Brass", "Aluminum 6061", "ABS Plastic"):
            self.assertIn(name, mt.FUSION_NAMES)
        self.assertNotIn("Cast Carbon Steel", mt.FUSION_NAMES)   # a SolidWorks name

    def test_cad_name_and_suggestions(self):
        m = {"name": "Cast Carbon Steel", "fusion": "Steel, Cast"}
        self.assertEqual((mt.cad_name(m, "fusion"), mt.cad_name(m, "solidworks")), ("Steel, Cast", "Cast Carbon Steel"))
        self.assertIn("Brass", mt.suggest("brass", mt.FUSION_NAMES))
        self.assertEqual(mt.suggest("Unobtanium", ["Steel", "Brass"]), [])


class ValidatorTests(unittest.TestCase):
    def spec(self, **top):
        s = copy.deepcopy(BASE)
        s.update(top)
        return s

    def test_valid(self):
        s = self.spec(material={"name": "Brass"})
        s["part"]["number"] = "C15-001"
        s["checks"] = {"mass": "636.48", "mass_tol_rel": 0.01}
        self.assertEqual(issues(s), (set(), set()))
        self.assertEqual(issues(self.spec(material={"name": "Cast Carbon Steel", "fusion": "Steel, Cast"})),
                         (set(), set()))

    def test_errors_and_warnings(self):
        self.assertEqual(issues(self.spec(material={"name": "Cast Carbon Steel"})), (set(), {"W_MATERIAL_FUSION"}))
        self.assertEqual(issues(self.spec(material={"name": "Steel", "density": 7800}))[0], {"E_SCHEMA"})
        self.assertEqual(issues(self.spec(checks={"mass": "100"}))[0], {"E_MATERIAL"})
        old = self.spec(material={"name": "Steel"})
        old["spec_version"] = "1.4"
        paths = {i.path for i in validator.validate(old).errors if i.code == "E_SPEC_VERSION"}
        self.assertIn("material", paths)


class VerifyTests(unittest.TestCase):
    """verify.compare rows for a 6000 mm3 box (probe_15: Cast Carbon Steel 46.8 g)."""

    def codes(self, material, checks=None, edit=False):
        from verify import compare
        spec = {"spec_version": "1.5", "part": {"name": "K"}, "variables": [{"name": "A", "value": 10, "unit": "mm",
                "source": "verildi"}], "material": {"name": "Cast Carbon Steel"}, "checks": checks or {},
                "features": [{"id": "S", "type": "sketch", "plane": {"ref": "XY"}, "entities": [
                                 {"type": "rectangle_center", "center": ["5", "10"], "width": "A", "height": "20"}]},
                             {"id": "B", "type": "extrude", "sketch": "S", "operation": "new_body",
                              "extent": {"type": "distance", "distance": "30", "direction": "normal"}}]}
        snap = {"timeline_healthy": True, "bodies": 1, "volume_mm3": 6000.0, "mass_g": 46.8,
                "bbox": {"min": [0, 0, 0], "max": [10, 20, 30]}, "cylinders": [], "cones": []}
        result = {"build": {"ok": True}, "parameters": [{"name": "A", "value": 10}], "measured": snap,
                  "material": material, "sketches_fully_constrained": {}, "timeline": [{"name": "S"}, {"name": "B"}]}
        if edit:
            result["edit"] = {"variable": "A", "value": 10, "edited": snap, "restored": snap}
        out = compare.verify(spec, result)
        self.last_rows = out["rows"]
        return set(out["codes"]) - {"W_NO_EDIT_TEST", "W_BBOX_SMALLER_THAN_SPEC"}

    def states(self, material, checks):
        self.codes(material, checks, edit=True)
        return {r["state"] for r in self.last_rows if r["check"] == "kütle (g)"}

    def test_rows(self):
        lib = {"name": "Cast Carbon Steel", "assigned": True, "cad_name": "Cast Carbon Steel",
               "library": "SOLIDWORKS Materials", "density": 7800.0}
        missing = {"name": "Cast Carbon Steel", "assigned": False, "suggestions": ["Steel, Cast"]}
        self.assertEqual(self.codes(lib, {"mass": "46.9"}), set())                     # 0.2 % < 0.5 %
        self.assertEqual(self.codes(lib, {"mass": "48"}), {"W_MASS"})                  # 11-28: drawing mass warns
        self.assertEqual(self.codes(lib, {"mass": "48", "mass_tol_rel": 0.05}), set())
        self.assertEqual(self.codes(missing, {"mass": "48"}), {"V_MATERIAL"})           # no mass check without it
        self.assertEqual(self.codes(None), {"V_MATERIAL"})
        # a drawing's mass is checked on the part as drawn and restored, not edited; a formula in every state
        self.assertEqual(self.codes(lib, {"mass": "48"}, edit=True), {"W_MASS", "W_EDIT_MASS"})
        self.assertEqual(self.states(lib, {"mass": "48"}), {"base", "restored"})
        self.assertEqual(self.states(lib, {"mass": "A * 4.8"}), {"base", "edit", "restored"})


if __name__ == "__main__":
    unittest.main()
