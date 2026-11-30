"""Countersunk holes (Faz 5B.2): spec rules, the DXF converter's --countersink option and the verifier.
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v

tests/spec_cases/havsali_plaka_valid.json: the rounded test plate, two of its four Ø3.2 holes countersunk
(Ø6.4, 90 deg) on the top face. tests/verify_cases/havsali_plaka.result.json: its real Fusion build
(build_part.py ... --no-expected --edit Havsa_Aci=82 --save-result ...).
"""
import copy
import json
import math
import unittest
from pathlib import Path

from scripts import dxf_to_spec
from specs import dxf_reader
from specs import expressions as ex
from specs import validator
from verify import compare as vc
from verify import expectations as ve

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "tests" / "spec_cases" / "havsali_plaka_valid.json").read_text(encoding="utf-8"))
RECORD = json.loads((ROOT / "tests" / "verify_cases" / "havsali_plaka.result.json").read_text(encoding="utf-8"))
FIXTURE = ROOT / "tests" / "dxf_cases" / "plaka_yuvarlak.dxf"
OUTER_AREA = 60 * 40 - (4 - math.pi) * 25
SLOT_AREA = 2 * 3 * 20 + math.pi * 9


def removed(d, cd, angle_deg, t):
    """Material a through hole Ø d with a countersink Ø cd removes from a plate t thick (depth <= t)."""
    r, big = d / 2, cd / 2
    h = (big - r) / math.tan(math.radians(angle_deg) / 2)
    return math.pi * h / 3 * (big * big + big * r + r * r) + math.pi * r * r * (t - h)


def analysis(extra_circles):
    text = FIXTURE.read_text(encoding="utf-8")
    extra = []
    for x, y, radius in extra_circles:
        extra += ["0", "CIRCLE", "8", "Plaka", "10", str(x), "20", str(y), "40", str(radius)]
    parsed = dxf_reader.parse_text(text.replace("0\nENDSEC\n0\nEOF", "\n".join(extra + ["0", "ENDSEC", "0", "EOF"])))
    return dxf_reader.analyse(parsed, source={"file": "tests/dxf_cases/plaka_yuvarlak.dxf", "sha256": "test", "unit": "mm"})


def codes(issues):
    return {i.code for i in issues}


class SpecRuleTests(unittest.TestCase):
    def test_stored_spec_is_valid(self):
        report = validator.validate(SPEC)
        self.assertEqual(report.errors, [])
        self.assertEqual(codes(report.warnings), {"W_ASSUMPTIONS"})   # Havsa_Aci is an assumption

    def test_countersink_rules(self):
        def check(mutate, expected):
            spec = copy.deepcopy(SPEC)
            mutate(spec)
            self.assertEqual(codes(validator.validate(spec).errors), expected)
        hole = next(i for i, f in enumerate(SPEC["features"]) if "countersink" in f)
        check(lambda s: s["features"][hole]["countersink"].update(diameter="Delik_1_Cap"), {"E_COUNTERSINK"})
        check(lambda s: next(v for v in s["variables"] if v["name"] == "Havsa_Aci").update(value=180), {"E_COUNTERSINK"})
        check(lambda s: s["features"][hole]["countersink"].update(depth="Delik_1_Cap"), {"E_SCHEMA"})
        check(lambda s: s["features"][hole]["countersink"].pop("angle"), {"E_SCHEMA"})
        check(lambda s: s["features"][hole]["countersink"].update(angle="90"), {"E_BARE_NUMBER"})
        check(lambda s: s["features"][hole]["countersink"].update(angle="Plaka_Kalinlik * 45"), {"E_UNIT_MISMATCH"})


class ConverterTests(unittest.TestCase):
    def test_concentric_circles_become_countersinks_on_the_chosen_face(self):
        a = analysis([(22.0, 12.0, 3.2), (-22.0, -12.0, 3.2)])
        for face, plane, direction in (("bottom", {"ref": "XZ"}, "normal"),
                                       ("top", {"ref": "offset", "base": "XZ", "distance": "Plaka_Kalinlik"}, "reverse")):
            with self.subTest(face=face):
                spec = dxf_to_spec.spec_from_analysis(a, "havsali_plaka", 2.0, None, face, 90.0)
                report = validator.validate(spec)
                self.assertEqual((report.errors, codes(report.warnings)), ([], {"W_ASSUMPTIONS"}))
                holes = {f["id"]: f for f in spec["features"] if f["type"] == "hole"}
                self.assertEqual(sorted(holes), ["Delik_1", "Delik_1_Havsali"])
                sunk = holes["Delik_1_Havsali"]
                self.assertEqual((sunk["plane"], sunk["direction"], sunk["diameter"]), (plane, direction, "Delik_1_Cap"))
                self.assertEqual(sunk["countersink"], {"diameter": "Havsa_1_Cap", "angle": "Havsa_Aci"})
                self.assertEqual(sorted(map(tuple, spec["fixed_geometry"]["points"]["Delik_1_Havsali_Konum"])),
                                 [(-22.0, -12.0), (22.0, 12.0)])
                self.assertEqual(sorted(map(tuple, spec["fixed_geometry"]["points"]["Delik_1_Konum"])),
                                 [(-22.0, 12.0), (22.0, -12.0)])
                values, errors = ex.resolve_variables(spec["variables"])
                want = (OUTER_AREA - SLOT_AREA) * 2 - 2 * math.pi * 1.6 ** 2 * 2 - 2 * removed(3.2, 6.4, 90, 2)
                self.assertAlmostEqual(ex.evaluate(spec["checks"]["volume"], values), want, places=6)
                values["Havsa_Aci"] = 82.0
                want = (OUTER_AREA - SLOT_AREA) * 2 - 2 * math.pi * 1.6 ** 2 * 2 - 2 * removed(3.2, 6.4, 82, 2)
                self.assertAlmostEqual(ex.evaluate(spec["checks"]["volume"], values), want, places=6)
                self.assertEqual([u["about"] for u in spec["uncertainties"]], ["Havsa_Aci", "Plaka"])

    def test_without_the_option_the_circles_stay_a_question(self):
        spec = dxf_to_spec.spec_from_analysis(analysis([(22.0, 12.0, 3.2)]), "havsali_plaka", 2.0)
        self.assertNotIn("countersink", json.dumps(spec["features"]))
        self.assertIn("modele alınmadı", spec["uncertainties"][0]["question"])

    def test_countersink_deeper_than_the_plate_is_reported(self):
        spec = dxf_to_spec.spec_from_analysis(analysis([(22.0, 12.0, 3.2)]), "havsali_plaka", 1.0, None, "bottom", 90.0)
        self.assertIn("Havşa plakadan derin", spec["uncertainties"][-1]["question"])

    def test_stored_spec_comes_from_the_converter(self):
        spec = dxf_to_spec.spec_from_analysis(analysis([(22.0, 12.0, 3.2), (-22.0, -12.0, 3.2)]),
                                              "havsali_plaka", 2.0, None, "top", 90.0)
        spec["part"]["description"] = SPEC["part"]["description"]
        self.assertEqual(spec, SPEC)


class ExpectationTests(unittest.TestCase):
    def test_countersinks_open_on_the_hole_start_plane(self):
        d = ve.derive(SPEC)
        sunk = sorted((h["at"]["x"], h["at"]["z"], h["countersink"]["opening"], h["countersink"]["diameter"],
                       h["countersink"]["angle"]) for h in d["holes"] if "countersink" in h)
        self.assertEqual(sunk, [(-22.0, 12.0, 2.0, 6.4, 90.0), (22.0, -12.0, 2.0, 6.4, 90.0)])
        self.assertEqual(sum(1 for h in d["holes"] if "countersink" not in h), 2)
        edited = ve.derive(SPEC, {"Havsa_Aci": 82, "Plaka_Kalinlik": 3})
        self.assertEqual({(h["countersink"]["opening"], h["countersink"]["angle"]) for h in edited["holes"] if "countersink" in h},
                         {(3.0, 82.0)})

    def test_mirror_and_pattern_copies_keep_the_countersink(self):
        spec = copy.deepcopy(SPEC)
        # mirrored across YZ the countersunk holes land on the two plain holes: those become countersunk too
        spec["features"].append({"id": "Ayna", "type": "mirror", "plane": "YZ", "features": ["Delik_1_Havsali"]})
        spec["features"].append({"id": "Desen", "type": "pattern_rectangular", "features": ["Delik_1_Havsali"],
                                 "dir1": {"axis": "+X", "count": "Adet", "spacing": "Delik_1_Cap"}})
        spec["variables"].append({"name": "Adet", "value": 2, "unit": "adet", "source": "verildi"})
        self.assertEqual(validator.validate(spec).errors, [])
        d = ve.derive(spec)
        on_plate = [h for h in d["holes"] if abs(abs(h["at"]["x"]) - 22) < 1e-9]
        self.assertEqual(len(on_plate), 4)
        self.assertEqual({(h["countersink"]["opening"], h["countersink"]["diameter"]) for h in on_plate}, {(2.0, 6.4)})
        copies = [h for h in d["holes"] if h["source"] == "Desen"]
        self.assertEqual(sorted((h["at"]["x"], h["at"]["z"]) for h in copies), [(-18.8, 12.0), (25.2, -12.0)])
        self.assertTrue(all(h["countersink"]["diameter"] == 6.4 for h in copies))


def without_edit(result):
    out = copy.deepcopy(result)
    out["edit"] = None
    return out


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(json.dumps(SPEC))
        self.result = copy.deepcopy(RECORD["result"])

    def run_case(self, spec, result):
        v = vc.verify(spec, result)
        return set(v["codes"]), v["ok"]

    def test_real_build_verifies_clean(self):
        v = vc.verify(self.spec, self.result)
        self.assertEqual((v["errors"], v["warnings"], v["codes"]), (0, 0, []))
        rows = [r for r in v["rows"] if r["check"].startswith("havşa")]
        self.assertEqual(len(rows), 6)   # 2 countersinks x 3 states
        m = self.result["measured"]
        self.assertAlmostEqual(m["volume_mm3"], (OUTER_AREA - SLOT_AREA) * 2 - 2 * math.pi * 1.6 ** 2 * 2
                               - 2 * removed(3.2, 6.4, 90, 2), places=3)
        self.assertEqual({(c["angle_deg"], c["max_diameter"], c["min_diameter"], tuple(c["range_mm"])) for c in m["cones"]},
                         {(90.0, 6.4, 3.2, (0.4, 2.0))})

    def test_broken_builds_report_exactly_the_expected_codes(self):
        def drop_cone(r):
            r["measured"]["cones"].pop()

        def extra_cone(r):
            cone = dict(r["measured"]["cones"][0], at={"x": 22.0, "z": 12.0})
            r["measured"]["cones"].append(cone)

        def through_cone(r):   # countersink as deep as the plate: no cylinder left, the cone ends at the hole diameter
            r["measured"]["cylinders"] = [c for c in r["measured"]["cylinders"]
                                          if not (c["diameter"] == 3.2 and c["at"] in ({"x": -22.0, "z": 12.0}, {"x": 22.0, "z": -12.0}))]

        def cone_not_reaching_the_hole(r):
            through_cone(r)
            for c in r["measured"]["cones"]:
                c["min_diameter"] = 4.0

        def bottom_face(s):
            f = next(f for f in s["features"] if "countersink" in f)
            f["plane"], f["direction"] = {"ref": "XZ"}, "normal"

        def wrong_angle(s):
            next(v for v in s["variables"] if v["name"] == "Havsa_Aci")["value"] = 100

        cases = [
            ("countersink missing in CAD", None, drop_cone, {"V_COUNTERSINK_MISSING", "W_NO_EDIT_TEST"}),
            ("extra cone at a plain hole", None, extra_cone, {"V_COUNTERSINK_EXTRA", "W_NO_EDIT_TEST"}),
            ("through cone still counts as the hole", None, through_cone, {"W_NO_EDIT_TEST"}),
            ("cone does not reach the hole diameter", None, cone_not_reaching_the_hole, {"V_HOLE_MISSING", "W_NO_EDIT_TEST"}),
            ("spec says bottom face", bottom_face, None, {"V_COUNTERSINK_MISSING", "V_COUNTERSINK_EXTRA", "W_NO_EDIT_TEST"}),
            ("spec angle differs", wrong_angle, None,
             {"V_PARAM_VALUE", "V_VOLUME", "V_COUNTERSINK_MISSING", "V_COUNTERSINK_EXTRA", "W_NO_EDIT_TEST"}),
        ]
        for name, change_spec, change_result, want in cases:
            with self.subTest(case=name):
                spec, result = copy.deepcopy(self.spec), without_edit(self.result)
                if change_spec:
                    change_spec(spec)
                if change_result:
                    change_result(result)
                got, ok = self.run_case(spec, result)
                self.assertEqual(got, want)
                self.assertEqual(ok, not any(c.startswith("V_") for c in want))

    def test_edited_state_follows_the_new_angle(self):
        result = copy.deepcopy(self.result)
        for c in result["edit"]["edited"]["cones"]:
            c["angle_deg"] = 90.0   # as if the angle edit had no effect
        got, _ = self.run_case(self.spec, result)
        self.assertEqual(got, {"V_EDIT_COUNTERSINK_MISSING", "V_EDIT_COUNTERSINK_EXTRA"})


if __name__ == "__main__":
    unittest.main()
