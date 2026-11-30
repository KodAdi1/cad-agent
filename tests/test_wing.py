"""Faz 7: airfoil sections, polygon, loft (part_spec 1.2) — spec rules, expectations, a real build, section
comparison. Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v

tests/spec_cases/kanat_naca_valid.json: NACA 2410 wing (formula profile), root 200, tip 120, half span 500,
tip 40 mm back, 30 mm cut off the trailing edge. tests/verify_cases/kanat_naca_olcekli.result.json: its real
Fusion build (build_part.py ... --no-expected --edit Uc_Veter=150 --save-result ...), sections drawn at the
reference chord and scaled (probe_18).
"""
import copy
import json
import unittest
from pathlib import Path

from specs import airfoil as af
from specs import validator
from verify import compare as vc
from verify import expectations as ve
from verify import step_compare as sc

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "tests" / "spec_cases" / "kanat_naca_valid.json").read_text(encoding="utf-8"))
RECORD = json.loads((ROOT / "tests" / "verify_cases" / "kanat_naca_olcekli.result.json").read_text(encoding="utf-8"))


def codes(issues):
    return {i.code for i in issues}


def feature(spec, fid):
    return next(f for f in spec["features"] if f["id"] == fid)


class SpecRuleTests(unittest.TestCase):
    def test_stored_spec_is_valid_without_warnings(self):
        report = validator.validate(SPEC)
        self.assertEqual((report.errors, report.warnings), ([], []))
        self.assertEqual(SPEC["spec_version"], "1.2")

    def test_rules(self):
        def check(mutate, expected):
            spec = copy.deepcopy(SPEC)
            mutate(spec)
            self.assertEqual(codes(validator.validate(spec).errors), expected)

        root_entity = lambda s: feature(s, "Kok_Kesit")["entities"][0]   # noqa: E731
        check(lambda s: root_entity(s).pop("reference_chord"), {"E_SCHEMA"})
        check(lambda s: root_entity(s).update(profile="Yok_Profil"), {"E_FIXED_REF"})
        check(lambda s: s["fixed_geometry"]["profiles"].update(
            NACA_2410=list(reversed(s["fixed_geometry"]["profiles"]["NACA_2410"]))), {"E_PROFILE"})
        check(lambda s: s["fixed_geometry"]["profiles"].update(NACA_2410=[[0, 0]] * 5), {"E_SCHEMA"})
        check(lambda s: feature(s, "Kok_Kesit")["entities"].append(
            {"type": "circle", "center": ["0", "0"], "diameter": "Firar_Kesme"}), {"E_FIXED_MIXED"})
        check(lambda s: feature(s, "Uc_Kesit").update(plane={"ref": "XZ"}), {"E_LOFT_SECTIONS"})
        check(lambda s: feature(s, "Kanat").update(sections=["Kok_Kesit", "Firar_Kesimi"]), {"E_REF_ORDER"})
        check(lambda s: feature(s, "Kanat").update(sections=["Kok_Kesit"]), {"E_SCHEMA"})
        poly = lambda s: feature(s, "Firar_Kesimi_Sketch")["entities"][0]["points"]   # noqa: E731
        check(lambda s: poly(s).insert(1, list(poly(s)[0])), {"E_POLYLINE_DEGENERATE"})
        check(lambda s: root_entity(s).update(reference_chord="0"), {"E_NON_POSITIVE"})

    def test_same_section_twice_is_reported_once(self):
        spec = copy.deepcopy(SPEC)
        feature(spec, "Kanat")["sections"] = ["Kok_Kesit", "Kok_Kesit"]
        report = validator.validate(spec)
        self.assertEqual(codes(report.errors), {"E_LOFT_SECTIONS"})
        self.assertEqual(codes(report.warnings), {"W_UNUSED_SKETCH"})   # Uc_Kesit is no longer used


class ExpectationTests(unittest.TestCase):
    def test_loft_box_is_the_union_of_the_sections(self):
        d = ve.derive(SPEC)
        prof = SPEC["fixed_geometry"]["profiles"]["NACA_2410"]
        u0, v0, u1, v1 = af.section_box(prof, 200.0)
        lo, hi = d["bbox_bound"]["min"], d["bbox_bound"]["max"]
        for got, want in zip(lo + hi, [u0, v0, 0.0, u1, v1, 500.0]):
            self.assertAlmostEqual(got, want, places=9)
        self.assertAlmostEqual(d["bbox_margin"], af.spline_margin(200.0))
        self.assertEqual(d["holes"], [])
        # a larger tip than root widens the box at the tip side
        e = ve.derive(SPEC, {"Uc_Veter": 300, "Uc_Kayma": 0})
        self.assertAlmostEqual(e["bbox_bound"]["max"][0], 300.0, places=9)
        self.assertAlmostEqual(e["bbox_margin"], af.spline_margin(300.0))


def without_edit(result):
    out = copy.deepcopy(result)
    out["edit"] = None
    return out


class BuiltWingTests(unittest.TestCase):
    def setUp(self):
        self.result = copy.deepcopy(RECORD["result"])

    def test_real_build(self):
        v = vc.verify(SPEC, self.result)
        self.assertEqual(v["errors"], 0)
        self.assertEqual(set(v["codes"]), {"W_BBOX_SMALLER_THAN_SPEC", "W_EDIT_BBOX_SMALLER_THAN_SPEC"})   # the cut trims the box
        steps = {s["step"]: s for s in self.result["build"]["steps"]}
        root, tip = steps["Kok_Kesit"], steps["Uc_Kesit"]
        self.assertEqual((root["scale"]["factor"], tip["scale"]["factor"]),
                         ("Kok_Veter / Profil_Ref_Veter", "Uc_Veter / Profil_Ref_Veter"))
        ratio = tip["profile_areas_mm2"][0] / root["profile_areas_mm2"][0] / (120 / 200) ** 2
        self.assertAlmostEqual(ratio, 1.0, places=6)   # exact scaled copies (probe_18)
        self.assertTrue(root["fully_constrained"] and tip["fully_constrained"])
        self.assertEqual([t["name"] for t in self.result["timeline"]],
                         ["Kok_Kesit", "Kok_Kesit_Olcek", "Uc_Kesit_Duzlem", "Uc_Kesit", "Uc_Kesit_Olcek", "Kanat",
                          "Firar_Kesimi_Sketch", "Firar_Kesimi"])
        self.assertEqual(self.result["unbound_parameters"], [])
        m = self.result["measured"]
        self.assertAlmostEqual(m["bbox"]["max"][0], 170.0, places=3)     # trailing edge cut at 200 - 30
        self.assertAlmostEqual(m["bbox"]["max"][2], 500.0, places=6)
        self.assertGreater(self.result["edit"]["edited"]["volume_mm3"], m["volume_mm3"])

    def test_broken_builds_report_exactly_the_expected_codes(self):
        def unbound_scale(r):
            r["unbound_parameters"] = [{"name": "d137", "expression": "2", "role": "ScaleFactor", "created_by": "Kok_Kesit_Olcek"}]

        def loose_section(r):
            r["sketches_fully_constrained"]["Uc_Kesit"] = False

        def too_long(r):
            r["measured"]["bbox"]["max"][0] += 50.0      # beyond the loft box (root chord 200)

        def lost_scale_feature(r):   # e.g. the scale feature failed after an edit
            r["measured"]["timeline_healthy"] = False

        warn = {"W_BBOX_SMALLER_THAN_SPEC", "W_NO_EDIT_TEST"}
        cases = [("scale factor not bound", unbound_scale, warn | {"V_UNBOUND_PARAM"}),
                 ("section not fully constrained", loose_section, warn | {"V_SKETCH_UNDERDEFINED"}),
                 ("body beyond the loft box", too_long, {"V_BBOX_EXCEEDS_SPEC", "W_NO_EDIT_TEST"}),
                 ("unhealthy scale feature", lost_scale_feature, warn | {"V_TIMELINE"})]
        for name, change, want in cases:
            with self.subTest(case=name):
                result = without_edit(self.result)
                change(result)
                v = vc.verify(SPEC, result)
                self.assertEqual(set(v["codes"]), want)
                self.assertFalse(v["ok"])


class SectionCompareTests(unittest.TestCase):
    def answer(self, root_area, tip_area):
        def body(name, area):
            return {"occurrence": f"{name}:1", "component": name, "body": "Body1", "area_mm2": area,
                    "measured": {"volume_mm3": 0.0, "bbox": {"min": [0, 0, 0], "max": [1, 0, 1]}, "cylinders": [], "cones": []}}
        return {"file": "x.f3d", "bodies": [body("kok", root_area), body("uc", tip_area)]}

    def test_sections(self):
        steps = {s["step"]: s for s in RECORD["result"]["build"]["steps"]}
        root, tip = steps["Kok_Kesit"]["profile_areas_mm2"][0], steps["Uc_Kesit"]["profile_areas_mm2"][0]
        mapping = {"Kok_Kesit": "kok", "Uc_Kesit": "uc"}
        ok, rows = sc.compare_sections(RECORD["result"], self.answer(root * 1.0009, tip * 0.9991), mapping)
        self.assertTrue(ok, rows)
        ok, rows = sc.compare_sections(RECORD["result"], self.answer(root, tip * 1.0023), mapping)   # probe_16's error
        self.assertEqual([r["code"] for r in rows], [None, "S_SECTION_AREA"])
        ok, rows = sc.compare_sections(RECORD["result"], self.answer(root, tip), {"Kok_Kesit": "yok", "Kanat": "uc"})
        self.assertEqual([r["code"] for r in rows], ["S_SECTION_MISSING", "S_SECTION_MISSING"])


class ProfileFileTests(unittest.TestCase):
    """save_spec: a profile given as the path of a .dat file is replaced by its points (the agent writes the path)."""

    def spec_with_path(self, path):
        spec = copy.deepcopy(SPEC)
        spec["fixed_geometry"]["source"] = {"file": path, "unit": "mm"}
        spec["fixed_geometry"]["profiles"]["NACA_2410"] = path
        return spec

    def test_path_is_expanded(self):
        from scripts import save_spec
        path = "tests/airfoil_cases/naca2410.dat"
        out, problems = save_spec.expand_profiles(self.spec_with_path(path))
        self.assertEqual(problems, [])
        pts = out["fixed_geometry"]["profiles"]["NACA_2410"]
        self.assertEqual(len(pts), 41)
        self.assertEqual(pts, af.read(ROOT / path)["points"])
        self.assertEqual(len(out["fixed_geometry"]["source"]["sha256"]), 64)
        report = validator.validate(out)
        self.assertEqual((report.errors, report.warnings), ([], []))

    def test_bad_paths_are_problems(self):
        from scripts import save_spec
        for path in ("tests/airfoil_cases/yok.dat", "../disarida.dat", "tests/spec_cases/kanat_naca_valid.json"):
            with self.subTest(path=path):
                out, problems = save_spec.expand_profiles(self.spec_with_path(path))
                self.assertEqual(len(problems), 1, problems)
                self.assertIsInstance(out["fixed_geometry"]["profiles"]["NACA_2410"], str)

    def test_specs_without_paths_are_untouched(self):
        from scripts import save_spec
        out, problems = save_spec.expand_profiles(SPEC)
        self.assertIs(out, SPEC)
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
