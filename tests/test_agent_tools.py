"""Tests for the Faz 4 helper tools: scripts/save_spec.py (validate + version, never overwrite) and
verify/benchmark.py (placement-independent comparison with a known answer).
Files written by the save_spec tests go to outputs/_test/save_spec/<run>/ and are left in place (no deletes).
"""
import copy
import json
import time
import unittest
from pathlib import Path

from scripts import save_spec
from verify import benchmark

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "tests" / "reference_parts"
CASES = ROOT / "tests" / "verify_cases"
PARTS = ["taban_plaka", "l_braket", "flans", "kademeli_mil", "cepli_blok"]


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


KUTU = load(ROOT / "tests" / "spec_cases" / "kutu_valid.json")


class SaveSpecTests(unittest.TestCase):
    def setUp(self):
        self.root = ROOT / "outputs" / "_test" / "save_spec" / f"{time.strftime('%Y%m%d-%H%M%S')}-{self._testMethodName}"

    def test_versions_and_never_overwrites(self):
        p1, s1, report, problems = save_spec.save(KUTU, "kutu", self.root)
        p2, s2, _, _ = save_spec.save(KUTU, "kutu", self.root)
        self.assertEqual((p1.name, s1, p2.name, s2), ("spec.json", "", "spec_v2.json", "_v2"))
        self.assertEqual((report.errors, problems), ([], []))
        self.assertEqual(load(p1), KUTU)
        self.assertEqual(load(p2), KUTU)

    def test_invalid_spec_is_not_saved(self):
        bad = copy.deepcopy(KUTU)
        bad["features"][0]["entities"][0]["width"] = "120"  # bare number
        path, sfx, report, problems = save_spec.save(bad, "kutu", self.root)
        self.assertIsNone(path)
        self.assertEqual({e.code for e in report.errors}, {"E_BARE_NUMBER"})
        self.assertFalse((self.root / "kutu").exists())

    def test_part_name_must_match_folder(self):
        path, _, report, problems = save_spec.save(KUTU, "taban", self.root)
        self.assertIsNone(path)
        self.assertTrue(report.ok)
        self.assertEqual(len(problems), 1)
        path, _, _, problems = save_spec.save(KUTU, "Kutu Parca", self.root)
        self.assertIsNone(path)
        self.assertEqual(len(problems), 2)  # bad folder name + mismatch


def fixture(name):
    return load(CASES / f"{name}.result.json")["result"]


def failing(rows):
    return {r["check"] for r in rows if not r["ok"]}


class BenchmarkTests(unittest.TestCase):
    def test_reference_builds_equal_their_truth(self):
        for name in PARTS:
            with self.subTest(part=name):
                truth = load(REFERENCE / name / "expected.json")
                ok, rows = benchmark.compare(fixture(name), truth)
                self.assertTrue(ok, failing(rows))
                self.assertEqual(len(rows), 1 + 3 + len(truth["holes"]))

    def test_moved_part_still_equals_truth(self):
        result = copy.deepcopy(fixture("taban_plaka"))
        snap = result["measured"]
        snap["bbox"]["min"][0] += 7.0
        snap["bbox"]["max"][0] += 7.0
        snap["bbox"]["min"][2] -= 3.0
        snap["bbox"]["max"][2] -= 3.0
        for c in snap["cylinders"]:
            c["at"]["x"] += 7.0
            c["at"]["z"] -= 3.0
        ok, rows = benchmark.compare(result, load(REFERENCE / "taban_plaka" / "expected.json"))
        self.assertTrue(ok, failing(rows))

    def test_differences_fail_exactly_the_right_rows(self):
        truth = load(REFERENCE / "taban_plaka" / "expected.json")
        result = copy.deepcopy(fixture("taban_plaka"))
        result["measured"]["cylinders"] = [c for c in result["measured"]["cylinders"]
                                           if not (c["concave"] is True and c["at"] == {"x": 45.0, "z": 25.0})]
        self.assertEqual(failing(benchmark.compare(result, truth)[1]), {"delik Y Ø9 (x-min=105, z-min=65)"})
        result = copy.deepcopy(fixture("taban_plaka"))
        result["measured"]["volume_mm3"] += 100
        self.assertEqual(failing(benchmark.compare(result, truth)[1]), {"hacim (mm³)"})
        result = copy.deepcopy(fixture("taban_plaka"))
        result["measured"]["bbox"]["max"][1] += 2
        self.assertEqual(failing(benchmark.compare(result, truth)[1]), {"bbox boyu Y (mm)"})
        result = copy.deepcopy(fixture("taban_plaka"))
        result["measured"]["cylinders"].append({"axis": "Y", "at": {"x": 0.0, "z": 0.0}, "diameter": 5.0,
                                                "concave": True, "coverage": 1.0, "faces": 1})
        self.assertEqual(failing(benchmark.compare(result, truth)[1]), {"fazla delik Y Ø5 (x-min=60, z-min=40)"})
        ok, rows = benchmark.compare({"build": {"ok": False, "error": {"code": "E_X", "feature": "F"}}}, truth)
        self.assertEqual((ok, failing(rows)), (False, {"build"}))


if __name__ == "__main__":
    unittest.main()
