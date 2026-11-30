"""Tests for verify/step_compare.py with recorded data (no Fusion needed):
- tests/verify_cases/podracer_step.measure.json: measurements of the bodies of the PodRacer assembly STEP
  (scripts/compare_to_step.py ... --save-measure)
- tests/verify_cases/podracer_measured.json: measurements of our own builds of the same plates (from DXF)
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v
"""
import copy
import json
import math
import unittest
from pathlib import Path

from verify import step_compare as sc

CASES = Path(__file__).resolve().parents[1] / "tests" / "verify_cases"
STEP = json.loads((CASES / "podracer_step.measure.json").read_text(encoding="utf-8"))
OURS = json.loads((CASES / "podracer_measured.json").read_text(encoding="utf-8"))
# one 90 degree countersink from Ø2 to Ø4, 1 mm deep: cone frustum minus the Ø2 cylinder it replaces
COUNTERSINK_MM3 = math.pi / 3 * 1.0 * (2 ** 2 + 2 * 1 + 1 ** 2) - math.pi * 1 ** 2 * 1.0


def codes(rows):
    return {r["code"] for r in rows if r["code"]}


def body(name):
    return sc.find_body(STEP, name)["measured"]


class StepCompareTests(unittest.TestCase):
    def test_step_holds_the_expected_bodies(self):
        self.assertEqual(STEP["docs_before_after"][0], STEP["docs_before_after"][1])
        self.assertEqual(sorted(b["component"] for b in STEP["bodies"]),
                         ["Source_PodRacer_v1.0_Pod FIXED v1"] + ["arm_5_inch_5mm"] * 4 + ["bottom", "top"])
        self.assertTrue(all("measured" in b for b in STEP["bodies"]))

    def test_top_plate_and_arm_equal_the_step_bodies(self):
        for ours, theirs in (("podracer_ust_plaka", "top"), ("podracer_kol_5inc", "arm_5_inch_5mm")):
            with self.subTest(part=ours):
                ok, rows = sc.compare(OURS[ours], body(theirs))
                self.assertTrue(ok, rows)
                self.assertEqual(codes(rows), set())
                self.assertGreaterEqual(len(rows), 4)
        ok, rows = sc.compare(OURS["podracer_ust_plaka"], body("top"))
        self.assertEqual([(r["check"], r["measured"], r["expected"]) for r in rows[2:]],
                         [("Ø2 delik sayısı", 12, 12), ("Ø4 delik sayısı", 8, 8), ("Ø15 delik sayısı", 1, 1)])

    def test_bottom_plate_without_countersinks_differs_by_exactly_their_volume(self):
        ok, rows = sc.compare(OURS["podracer_alt_plaka"], body("bottom"))
        self.assertFalse(ok)
        self.assertEqual(codes(rows), {"S_VOLUME", "S_COUNTERSINK_COUNT"})
        last = rows[-1]
        self.assertEqual((last["check"], last["measured"], last["expected"]), ("90° Ø4 havşa sayısı", 0, 8))
        diff = OURS["podracer_alt_plaka"]["volume_mm3"] - body("bottom")["volume_mm3"]
        self.assertAlmostEqual(diff, 8 * COUNTERSINK_MM3, places=3)

    def test_countersinks_open_on_the_outer_face_of_the_bottom_plate(self):
        m = body("bottom")
        self.assertEqual((m["bbox"]["min"][2], m["bbox"]["max"][2]), (-6.5, -5.0))   # plate: z from -6.5 to -5
        cones = [c for c in m["cones"] if c["concave"] is True]
        self.assertEqual(len(cones), 8)
        self.assertEqual({(c["axis"], c["angle_deg"], c["max_diameter"], c["min_diameter"], tuple(c["range_mm"]))
                          for c in cones}, {("Z", 90.0, 4.0, 2.0, (-6.5, -5.5))})

    def test_differences_report_exactly_their_code(self):
        ours = copy.deepcopy(OURS["podracer_ust_plaka"])
        ours["cylinders"] = [c for c in ours["cylinders"] if not (c["diameter"] == 4.0 and c["at"] == ours["cylinders"][
            next(i for i, x in enumerate(ours["cylinders"]) if x["diameter"] == 4.0)]["at"])]
        ok, rows = sc.compare(ours, body("top"))
        self.assertEqual(codes(rows), {"S_HOLE_COUNT"})
        self.assertEqual([(r["measured"], r["expected"]) for r in rows if r["code"]], [(7, 8)])

        ours = copy.deepcopy(OURS["podracer_ust_plaka"])
        ours["bbox"]["max"][1] += 0.5   # 2 mm thick instead of 1.5
        self.assertEqual(codes(sc.compare(ours, body("top"))[1]), {"S_BBOX"})

        ours = copy.deepcopy(OURS["podracer_kol_5inc"])
        ours["volume_mm3"] *= 1.002     # 0.2 % off: outside the 0.1 % tolerance
        self.assertEqual(codes(sc.compare(ours, body("arm_5_inch_5mm"))[1]), {"S_VOLUME"})
        ours["volume_mm3"] = OURS["podracer_kol_5inc"]["volume_mm3"] * 1.0005   # 0.05 % off: inside
        self.assertTrue(sc.compare(ours, body("arm_5_inch_5mm"))[0])

        self.assertEqual(codes(sc.compare(OURS["podracer_kol_5inc"], body("top"))[1]),
                         {"S_VOLUME", "S_BBOX", "S_HOLE_COUNT"})

    def test_orientation_does_not_matter(self):
        """The STEP is Z-up (plates in XY), our builds are Y-up (plates in XZ)."""
        ours, theirs = OURS["podracer_ust_plaka"], body("top")
        self.assertEqual({c["axis"] for c in ours["cylinders"] if c["diameter"] == 4.0}, {"Y"})
        self.assertEqual({c["axis"] for c in theirs["cylinders"] if c["diameter"] == 4.0}, {"Z"})
        self.assertTrue(sc.compare(ours, theirs)[0])

    def test_find_body(self):
        self.assertEqual(sc.find_body(STEP, "TOP")["component"], "top")
        self.assertEqual(sc.find_body(STEP, "arm")["component"], "arm_5_inch_5mm")
        self.assertEqual(sc.find_body(STEP, "arm_5_inch_5mm:3")["occurrence"], "arm_5_inch_5mm:3")
        self.assertEqual(sc.find_body(STEP, None, 1415.0)["component"], "bottom")
        with self.assertRaises(sc.StepBodyError):
            sc.find_body(STEP, "yok")
        with self.assertRaises(sc.StepBodyError):
            sc.find_body(STEP, None, None)


if __name__ == "__main__":
    unittest.main()
