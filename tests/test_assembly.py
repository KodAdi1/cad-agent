"""Faz 5B.3: assembly_spec 1.0 — rules, placement math, real builds, broken builds. Run from the project root:
.venv/Scripts/python.exe -m unittest discover -s tests -v

tests/assembly_cases/iki_plaka_*.json: two sabit_plaka parts (60 x 2 x 40, 4x Ø3.2), the upper one turned 180°
about Y. tests/verify_cases/montaj_*_v2.result.json: their real Fusion builds
(build_assembly.py <case> --save-result ...): aligned, shifted 1 mm in X, half a thickness into each other.
Older records (first builder): montaj_iki_plaka_hizali.result.json (build failed: Occurrence not hashable),
montaj_ic_ice.result.json (identity instance copied the source's matrix, probe_19).
The part info comes from the stored plan, so the tests do not need outputs/ (not in git).
"""
import copy
import json
import unittest
from pathlib import Path

from specs import assembly as asm
from verify import assembly_compare as ac
from verify import compare as vc

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests" / "assembly_cases"
RECORDS = ROOT / "tests" / "verify_cases"
PLATE_LOG = "outputs/sabit_plaka/build_log.json"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


SPEC = load_json(CASES / "iki_plaka_hizali.json")
RECORD = load_json(RECORDS / "montaj_hizali_v2.result.json")
PLATE = RECORD["plan"]["parts"]["Plaka"]


def fake_load(rel, root):
    if rel != PLATE_LOG:
        raise asm.AssemblyError("E_ASM_PART_FILE", f"build_log bulunamadı: {rel!r}")
    return copy.deepcopy(PLATE)


def codes(issues):
    return {i.code for i in issues}


class SpecRuleTests(unittest.TestCase):
    def test_cases_are_valid_without_warnings(self):
        for name in ("iki_plaka_hizali", "iki_plaka_kaydirilmis", "iki_plaka_ic_ice"):
            with self.subTest(case=name):
                report = asm.validate(load_json(CASES / f"{name}.json"), load=fake_load)
                self.assertEqual((report.errors, report.warnings), ([], []))

    def test_rules(self):
        def check(mutate, errors, warnings=frozenset(), load=fake_load):
            spec = copy.deepcopy(SPEC)
            mutate(spec)
            report = asm.validate(spec, load=load)
            self.assertEqual((codes(report.errors), codes(report.warnings)), (set(errors), set(warnings)))

        pl = lambda s, i: s["placements"][i]   # noqa: E731
        mate = lambda s, i: s["mates"][i]      # noqa: E731
        check(lambda s: s["placements"].append(dict(pl(s, 1), id="Alt_Plaka")), {"E_NAME_DUPLICATE"})
        check(lambda s: pl(s, 1).update(id="ust_plaka"), {"E_NAME_FORMAT"})
        check(lambda s: pl(s, 1).update(part="Kol"), {"E_ASM_REF"})
        check(lambda s: mate(s, 0).update(b="Orta_Plaka"), {"E_ASM_REF"})
        check(lambda s: mate(s, 1).update(b="Alt_Plaka"), {"E_ASM_REF"})
        check(lambda s: mate(s, 1).update(count=5), {"E_ASM_MATE_HOLES"})
        check(lambda s: mate(s, 1).update(diameter_b=6.0), {"E_ASM_MATE_HOLES"})   # slot ends are not holes
        check(lambda s: pl(s, 1)["rotate"][0].update(axis="W"), {"E_SCHEMA"})
        check(lambda s: pl(s, 1).update(translate=[0, 2]), {"E_SCHEMA"})
        check(lambda s: mate(s, 0).update(axis="Y"), {"E_SCHEMA"})
        check(lambda s: s["parts"][0].update(build_log="outputs/yok/build_log.json"), {"E_ASM_PART_FILE"})
        check(lambda s: None, {"E_ASM_PART_NOT_VERIFIED"}, load=lambda rel, root: dict(fake_load(rel, root), verified=False))
        check(lambda s: pl(s, 1)["rotate"].append({"axis": "Z", "deg": 45}), set(), {"W_ASM_ROTATION"})
        check(lambda s: s.pop("mates"), set(), {"W_NO_MATES"})
        check(lambda s: s["parts"].append({"id": "Kol", "build_log": PLATE_LOG}), set(), {"W_UNUSED_PART"})

    def test_part_info_reads_real_files(self):
        for rel in ("../disarida/build_log.json", "tests/yok/build_log.json",
                    "tests/verify_cases/sabit_plaka.result.json"):   # last: a build record without an export
            with self.subTest(path=rel):
                with self.assertRaises(asm.AssemblyError) as cm:
                    asm.part_info(rel, ROOT)
                self.assertEqual(cm.exception.code, "E_ASM_PART_FILE")

    def test_stored_plan_is_what_resolve_gives(self):
        for name in ("hizali", "kaydirilmis", "ic_ice"):
            with self.subTest(case=name):
                record = load_json(RECORDS / f"montaj_{name}_v2.result.json")
                spec = load_json(CASES / f"iki_plaka_{name}.json")
                self.assertEqual(asm.resolve(spec, load=fake_load), record["plan"])


class GeometryTests(unittest.TestCase):
    def rotate(self, rotations, p):
        return asm.apply(asm.rotation_matrix(rotations), [0, 0, 0], p)

    def test_quarter_turns_are_exact_and_right_handed(self):
        self.assertEqual(self.rotate([{"axis": "Y", "deg": 90}], [1, 0, 0]), [0, 0, -1])   # Fusion: x' = z, z' = -x
        self.assertEqual(self.rotate([{"axis": "Y", "deg": 90}], [0, 0, 1]), [1, 0, 0])
        self.assertEqual(self.rotate([{"axis": "X", "deg": 90}], [0, 1, 0]), [0, 0, 1])
        self.assertEqual(self.rotate([{"axis": "Z", "deg": 90}], [1, 0, 0]), [0, 1, 0])
        self.assertEqual(self.rotate([{"axis": "Z", "deg": -90}], [1, 0, 0]), [0, -1, 0])
        self.assertEqual(self.rotate([{"axis": "Y", "deg": 180}], [22, 0, 12]), [-22, 0, -12])
        # in the given order: first X, then Y
        self.assertEqual(self.rotate([{"axis": "X", "deg": 90}, {"axis": "Y", "deg": 90}], [0, 1, 0]), [1, 0, 0])

    def test_any_angle(self):
        p = self.rotate([{"axis": "Z", "deg": 30}], [1, 0, 0])
        for got, want in zip(p, [3 ** 0.5 / 2, 0.5, 0.0]):
            self.assertAlmostEqual(got, want, places=12)

    def test_holes_and_boxes(self):
        hole = {"axis": "Y", "at": {"x": 22.0, "z": 12.0}, "diameter": 3.2}
        rot = asm.rotation_matrix([{"axis": "Y", "deg": 180}])
        self.assertEqual(asm.transform_hole(rot, [1, 2, 3], hole), {"axis": "Y", "at": {"x": -21.0, "z": -9.0}, "diameter": 3.2})
        flipped = asm.transform_hole(asm.rotation_matrix([{"axis": "X", "deg": 90}]), [0, 0, 0], hole)
        self.assertEqual(flipped, {"axis": "Z", "at": {"x": 22.0, "y": -12.0}, "diameter": 3.2})
        tilted = asm.transform_hole(asm.rotation_matrix([{"axis": "Z", "deg": 45}]), [0, 0, 0], hole)
        self.assertEqual((tilted["axis"], tilted["at"]), (None, None))
        box = {"min": [-30, 0, -20], "max": [30, 2, 20]}
        self.assertEqual(asm.transform_bbox(asm.rotation_matrix([{"axis": "Y", "deg": 90}]), [0, 2, 0], box),
                         {"min": [-20, 2, -30], "max": [20, 4, 30]})

    def test_hole_rule_matches_the_part_verifier(self):
        self.assertEqual(asm.HOLE_MIN_COVERAGE, vc.HOLE_MIN_COVERAGE)


class BuiltAssemblyTests(unittest.TestCase):
    def verify(self, name):
        record = load_json(RECORDS / name)
        return ac.verify(record["plan"], record["result"]), record

    def test_real_builds(self):
        v, record = self.verify("montaj_hizali_v2.result.json")
        self.assertTrue(v["ok"])
        self.assertEqual((v["codes"], v["errors"], v["warnings"]), ([], 0, 0))
        result = record["result"]
        self.assertEqual([s["how"] for s in result["build"]["steps"]], ["import", "instance"])
        # both matrices were already right: setting them again leaves no pending snapshot
        self.assertEqual([t["name"] for t in result["timeline"]], ["Group1", "CopyPaste Plaka:2"])
        self.assertEqual(result["interference"], [])

        v, _ = self.verify("montaj_kaydirilmis_v2.result.json")
        self.assertEqual(v["codes"], ["V_MATE_MISALIGNED"])
        bad = [r for r in v["rows"] if r["code"]]
        self.assertEqual([r["measured"] for r in bad], ["0 delik"])   # the coaxial mate; the contact still holds

        v, record = self.verify("montaj_ic_ice_v2.result.json")
        self.assertEqual(v["codes"], ["V_INTERFERENCE"])
        # moved import (Position1) and the identity instance put back to the origin (Position2), probe_19
        self.assertEqual([t["name"] for t in record["result"]["timeline"]],
                         ["Group1", "Position1", "CopyPaste Plaka:2", "Position2"])
        [pair] = record["result"]["interference"]
        self.assertEqual((pair["a"], pair["b"]), ("Ust_Plaka", "Alt_Plaka"))
        half = PLATE["snapshot"]["volume_mm3"] / 2
        self.assertLessEqual(abs(pair["volume_mm3"] - half), vc.VOLUME_REL_TOL * half)

    def test_first_builder_records(self):
        v, _ = self.verify("montaj_iki_plaka_hizali.result.json")   # failed build: reported once, no chain
        self.assertEqual(v["codes"], ["V_ASM_BUILD"])
        v, _ = self.verify("montaj_ic_ice.result.json")   # the misplaced instance is caught by its world box
        self.assertEqual(v["codes"], ["V_INTERFERENCE", "V_PLACEMENT_BBOX"])

    def test_broken_builds_report_exactly_the_expected_codes(self):
        def moved_x(r):   # upper plate 0.5 mm off in X: its box, its holes and the coaxial mate
            m = r["placements"]["Ust_Plaka"]
            m["bbox"]["min"][0] += 0.5
            m["bbox"]["max"][0] += 0.5
            for c in m["cylinders"]:
                c["at"]["x"] += 0.5

        def lifted(r):    # upper plate 0.5 mm up: its box and the contact mate (holes run along Y)
            m = r["placements"]["Ust_Plaka"]
            m["bbox"]["min"][1] += 0.5
            m["bbox"]["max"][1] += 0.5

        def heavier(r):
            r["placements"]["Ust_Plaka"]["volume_mm3"] += 5.0

        def missing(r):
            r["placements"]["Ust_Plaka"]["bodies"] = 0

        def unhealthy(r):
            r["timeline"][1]["health"] = "ErrorFeatureHealthState"
            r["timeline_healthy"] = False

        def tiny_overlap(r):
            r["interference"] = [{"a": "Alt_Plaka", "b": "Ust_Plaka", "results": 1, "volume_mm3": 0.0005}]

        def overlap(r):
            r["interference"] = [{"a": "Alt_Plaka", "b": "Ust_Plaka", "results": 1, "volume_mm3": 0.5}]

        cases = [("moved in X", moved_x, {"V_PLACEMENT_BBOX", "V_PLACEMENT_HOLES", "V_MATE_MISALIGNED"}),
                 ("lifted", lifted, {"V_PLACEMENT_BBOX", "V_MATE_MISALIGNED"}),
                 ("heavier", heavier, {"V_PLACEMENT_VOLUME", "V_ASM_VOLUME"}),
                 ("missing placement", missing, {"V_PLACEMENT_MISSING", "V_MATE_MISALIGNED", "V_ASM_VOLUME"}),
                 ("unhealthy timeline", unhealthy, {"V_TIMELINE"}),
                 ("overlap below tolerance", tiny_overlap, set()),
                 ("overlap", overlap, {"V_INTERFERENCE"})]
        for name, change, want in cases:
            with self.subTest(case=name):
                result = copy.deepcopy(RECORD["result"])
                change(result)
                v = ac.verify(RECORD["plan"], result)
                self.assertEqual(set(v["codes"]), want)
                self.assertEqual(v["ok"], not want)

    def test_group_health_is_not_an_error(self):
        groups = [t for t in RECORD["result"]["timeline"] if t["is_group"]]
        self.assertEqual([t["health"] for t in groups], ["UnknownFeatureHealthState"])
        self.assertTrue(RECORD["result"]["timeline_healthy"])

    def test_report(self):
        v = ac.verify(RECORD["plan"], RECORD["result"])
        record = dict(RECORD, verification=v, job_id="x", created_iso="2026-11-15T00:00:00")
        text = ac.render(record)
        self.assertIn("# Iki_Plaka — montaj raporu", text)
        self.assertIn("Sonuç: **OK** (0 hata, 0 uyarı)", text)
        self.assertIn("| Ust_Plaka | Plaka | Y 180° | 0, 2, 0 | Plaka:2 |", text)


class StepCompareTests(unittest.TestCase):
    """podracer_govde (outputs/podracer_govde/montaj.json, record montaj_podracer.result.json) vs the PodRacer truth
    STEP (measured: podracer_step.measure.json, Z up). Arm placements come from hole alignment, not from the STEP."""

    def setUp(self):
        self.record = load_json(RECORDS / "montaj_podracer.result.json")
        self.step = load_json(RECORDS / "podracer_step.measure.json")

    def compare(self, result=None, up="z"):
        return ac.compare_to_step(self.record["plan"], result or self.record["result"], self.step, up)

    def test_real_build_matches_the_step(self):
        self.assertEqual(ac.verify(self.record["plan"], self.record["result"])["codes"], [])
        ok, rows = self.compare()
        self.assertTrue(ok, [r for r in rows if not r["ok"]])
        pairs = [r["check"].split(":")[0] for r in rows if "kutu" in r["check"]]
        self.assertEqual(pairs, ["Alt ↔ bottom", "Kol_1 ↔ arm_5_inch_5mm", "Kol_2 ↔ arm_5_inch_5mm",
                                 "Kol_3 ↔ arm_5_inch_5mm", "Kol_4 ↔ arm_5_inch_5mm", "Ust ↔ top"])
        info = [r for r in rows if r.get("info")]
        self.assertEqual(len(info), 1)
        self.assertIn("Pod", info[0]["check"])   # the pod is not part of the assembly

    def test_differences(self):
        def shifted(r):   # an arm 0.2 mm off: no STEP body with that box
            for k in ("min", "max"):
                r["placements"]["Kol_2"]["bbox"][k][0] += 0.2

        def lost_hole(r):
            ust = r["placements"]["Ust"]
            ust["cylinders"] = [c for c in ust["cylinders"] if not (c["diameter"] == 4.0 and c["at"]["x"] > 15)]

        for name, change, want in (("shifted", shifted, {"S_ASM_PLACEMENT"}), ("lost hole", lost_hole, {"S_ASM_HOLES"})):
            with self.subTest(case=name):
                result = copy.deepcopy(self.record["result"])
                change(result)
                ok, rows = self.compare(result)
                self.assertFalse(ok)
                self.assertEqual({r["code"] for r in rows if r["code"]}, want)

    def test_wrong_up_axis(self):
        ok, rows = self.compare(up="y")   # the STEP is Z up: read as Y up, the plates stand on edge
        self.assertFalse(ok)
        self.assertEqual({r["code"] for r in rows if r["code"]}, {"S_ASM_PLACEMENT"})


if __name__ == "__main__":
    unittest.main()
