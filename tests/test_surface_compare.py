"""Faz 8: outer-surface comparison by station sections (verify/surface_compare.py), CAD-independent.
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v

tests/verify_cases/tomstanton_truth_sections30.json: the truth fuselage (Tom Stanton RC Plane Fuselage, CC BY;
timeline rolled back to just before Shell2 = the outer surface) cut at 30 stations by measure_sections.
"""
import copy
import json
import math
import unittest
from pathlib import Path

from verify import surface_compare as sc

ROOT = Path(__file__).resolve().parents[1]
TRUTH = json.loads((ROOT / "tests" / "verify_cases" / "tomstanton_truth_sections30.json").read_text(encoding="utf-8"))


def codes(result):
    return {r["code"] for r in result["rows"] if r["code"]}


def scale_station(m, s, f):
    """Scale station s of measurement m by f about its outline centre (area x f^2)."""
    row = m["sections"][s]
    cu, cv = [(a + b) / 2 for a, b in zip(row["min"], row["max"])]
    row["outline"] = [[[cu + (u - cu) * f, cv + (v - cv) * f] for u, v in loop] for loop in row["outline"]]
    row["min"] = [cu + (a - cu) * f for a in (row["min"][0], row["min"][1])]
    row["max"] = [cu + (b - cu) * f for b in (row["max"][0], row["max"][1])]
    row["area_mm2"] *= f * f


class HausdorffTests(unittest.TestCase):
    def test_squares(self):
        sq = [[0, 0], [10, 0], [10, 10], [0, 10]]
        self.assertAlmostEqual(sc.hausdorff(sq, sq), 0.0)
        self.assertAlmostEqual(sc.hausdorff(sq, [[x + 0.3, y] for x, y in sq]), 0.3)
        # a point on the edge between vertices counts as on the polygon (point-to-segment, not point-to-point)
        self.assertAlmostEqual(sc.hausdorff([[5, 0], [10, 5], [5, 10], [0, 5]], sq), 5 / math.sqrt(2), places=9)


class CompareTests(unittest.TestCase):
    def test_truth_against_itself(self):
        for criteria in sc.CRITERIA:
            with self.subTest(criteria=criteria):
                r = sc.compare(TRUTH, TRUTH, criteria)
                self.assertTrue(r["ok"])
                self.assertEqual(codes(r), set())
                self.assertEqual((r["summary"]["deviation_mm"], r["summary"]["area_rel"]), (0.0, 0.0))

    def test_translation_is_aligned_away(self):
        ours = copy.deepcopy(TRUTH)
        for row in ours["sections"]:
            row["outline"] = [[[u + 5, v - 3] for u, v in loop] for loop in row["outline"]]
            row["min"], row["max"] = [row["min"][0] + 5, row["min"][1] - 3], [row["max"][0] + 5, row["max"][1] - 3]
        ours["bbox"] = {"min": [ours["bbox"]["min"][0] + 5, ours["bbox"]["min"][1] - 3, ours["bbox"]["min"][2]],
                        "max": [ours["bbox"]["max"][0] + 5, ours["bbox"]["max"][1] - 3, ours["bbox"]["max"][2]]}
        r = sc.compare(ours, TRUTH, "altin")
        self.assertTrue(r["ok"], [x for x in r["rows"] if not x["ok"]])
        self.assertEqual(r["summary"]["shift_mm"], [-5.0, 3.0])
        self.assertLess(r["summary"]["deviation_mm"], 1e-9)

    def test_differences_report_exactly_the_expected_codes(self):
        def bigger_station(m):     # one station 2 % larger: area +4 %, about 1 mm off the outline
            scale_station(m, 15, 1.02)

        def lost_station(m):
            m["sections"][4]["outline"] = []
            m["sections"][4]["area_mm2"] = 0.0

        def smaller_body(m):       # volume -6 %
            m["volume_mm3"] *= 0.94

        def much_bigger_station(m):   # 8 %: about 4.6 mm wider, deviation about 4.6 mm
            scale_station(m, 15, 1.08)

        cases = [("one station 2 % larger", bigger_station, {"S_SURF_AREA", "S_SURF_DEVIATION"}, set()),
                 ("a station missing", lost_station, {"S_SURF_MISSING"}, {"S_SURF_MISSING"}),
                 ("volume -6 %", smaller_body, set(), {"S_VOLUME"}),
                 ("one station 8 % larger", much_bigger_station, {"S_SURF_AREA", "S_SURF_DEVIATION"},
                  {"S_SURF_SIZE", "S_SURF_DEVIATION"})]
        for name, change, altin, ajan in cases:
            ours = copy.deepcopy(TRUTH)
            change(ours)
            for criteria, want in (("altin", altin), ("ajan", ajan)):
                with self.subTest(case=name, criteria=criteria):
                    r = sc.compare(ours, TRUTH, criteria)
                    self.assertEqual(codes(r), want)
                    self.assertEqual(r["ok"], not want)

    def test_area_comes_from_the_outline(self):
        # Fusion's face area at one truth station disagrees with the outline (z = -48.3: +1.14 %): the comparison
        # uses the outline polygon on both sides and reports the disagreement as a note, not as a difference
        # (the fixture itself carries that real case at station 10; this test uses station 5)
        ours = copy.deepcopy(TRUTH)
        truth = copy.deepcopy(TRUTH)
        truth["sections"][5]["area_mm2"] *= 1.0114
        r = sc.compare(ours, truth, "altin")
        self.assertTrue(r["ok"])
        label = f"istasyon z={TRUTH['sections'][5]['at_mm']:.1f}: ölçüm notu"
        notes = [x for x in r["rows"] if x["check"] == label]
        self.assertEqual(len(notes), 1)
        self.assertIn("doğru cevap", notes[0]["measured"])
        self.assertEqual(r["stations"][5]["area_rel"], 0.0)
        real = [x for x in r["rows"] if x["check"] == f"istasyon z={TRUTH['sections'][10]['at_mm']:.1f}: ölçüm notu"]
        self.assertEqual(len(real), 2)   # the fixture's own case, on both (identical) sides

    def test_golden_v3_build_meets_the_golden_criteria(self):
        # outputs/tomstanton_govde/spec_v3.json (27 sections, 32-point profiles from the truth outlines) built in
        # Fusion and cut at the truth's 30 stations (compare_surface.py --align none --save-ours)
        ours = json.loads((ROOT / "tests" / "verify_cases" / "tomstanton_altin_v3_sections30.json").read_text(encoding="utf-8"))
        r = sc.compare(ours, TRUTH, "altin", "none")
        self.assertTrue(r["ok"], [x for x in r["rows"] if not x["ok"]])
        self.assertLessEqual(r["summary"]["deviation_mm"], 0.5)
        self.assertLessEqual(r["summary"]["area_rel"], 0.01)
        self.assertLess(abs(r["summary"]["volume_rel"]), 0.002)
        self.assertTrue(sc.compare(ours, TRUTH, "ajan", "none")["ok"])

    def test_station_mismatch_is_refused(self):
        ours = copy.deepcopy(TRUTH)
        ours["sections"] = ours["sections"][:-1]
        with self.assertRaises(ValueError):
            sc.compare(ours, TRUTH)


if __name__ == "__main__":
    unittest.main()
