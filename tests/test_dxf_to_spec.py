"""Tests for scripts/dxf_to_spec.py and the part_spec 1.1 fixed-geometry rules in specs/validator.py.
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v

The drawing is tests/dxf_cases/plaka_yuvarlak.dxf: 60 x 40 mm plate, corner radius 5, one slot, four Ø3.2 holes.
"""
import copy
import json
import math
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts import dxf_to_spec
from specs import dxf_reader
from specs import expressions as ex
from specs import validator
from verify import compare as vc
from verify import expectations as ve
from verify import report as vr

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "dxf_cases" / "plaka_yuvarlak.dxf"
GOLDEN = ROOT / "tests" / "spec_cases" / "sabit_plaka_valid.json"
OUTER_AREA = 60 * 40 - (4 - math.pi) * 25
SLOT_AREA = 2 * 3 * 20 + math.pi * 9
HOLE_AREA = 4 * math.pi * 1.6 ** 2
FIXED_CODES = {"E_FIXED_REF", "E_FIXED_LOOP", "E_FIXED_MIXED"}


def analysis():
    a = dxf_reader.read(FIXTURE)
    a["source"]["file"] = "tests/dxf_cases/plaka_yuvarlak.dxf"
    a["source"]["sha256"] = "test"  # the real hash depends on the checkout's line endings
    return a


def base():
    return dxf_to_spec.spec_from_analysis(analysis(), "sabit_plaka", 2.0)


def codes(issues):
    return {i.code for i in issues}


class ConverterTests(unittest.TestCase):
    def test_spec_is_valid_without_warnings(self):
        spec = base()
        report = validator.validate(spec)
        self.assertEqual((report.errors, report.warnings), ([], []))
        self.assertEqual(spec["spec_version"], "1.1")
        self.assertEqual(spec["part"]["name"], "Sabit_Plaka")
        self.assertEqual([(v["name"], v["value"], v["source"]) for v in spec["variables"]],
                         [("Plaka_Kalinlik", 2, "verildi"), ("Delik_1_Cap", 3.2, "verildi")])
        self.assertEqual([(f["id"], f["type"]) for f in spec["features"]],
                         [("Dis_Hat_Sketch", "sketch"), ("Plaka", "extrude"), ("Bosaltma_Sketch", "sketch"),
                          ("Bosaltma", "extrude"), ("Delik_1", "hole")])
        self.assertEqual(sorted(spec["fixed_geometry"]["loops"]), ["Bosaltma_1", "Dis_Hat"])
        self.assertEqual(sorted(map(tuple, spec["fixed_geometry"]["points"]["Delik_1_Konum"])),
                         [(-22.0, -12.0), (-22.0, 12.0), (22.0, -12.0), (22.0, 12.0)])
        self.assertNotIn("uncertainties", spec)

    def test_checks_match_the_formulas(self):
        spec = base()
        values, errors = ex.resolve_variables(spec["variables"])
        self.assertEqual(errors, [])
        self.assertAlmostEqual(ex.evaluate(spec["checks"]["volume"], values),
                               (OUTER_AREA - SLOT_AREA - HOLE_AREA) * 2, places=6)
        # plate on XZ: DXF x -> X, DXF y -> -Z, thickness along +Y
        got_min = [ex.evaluate(e, values) for e in spec["checks"]["bbox_min"]]
        got_max = [ex.evaluate(e, values) for e in spec["checks"]["bbox_max"]]
        for got, want in zip(got_min + got_max, [-30, 0, -20, 30, 2, 20]):
            self.assertAlmostEqual(got, want, places=9)
        # the checks follow the variables: thicker plate, larger holes
        values["Plaka_Kalinlik"], values["Delik_1_Cap"] = 3.0, 4.0
        self.assertAlmostEqual(ex.evaluate(spec["checks"]["volume"], values),
                               (OUTER_AREA - SLOT_AREA - 4 * math.pi * 4) * 3, places=6)

    def test_matches_the_stored_spec(self):
        """tests/spec_cases/sabit_plaka_valid.json is the spec the builder and verifier tests use."""
        self.assertEqual(base(), json.loads(GOLDEN.read_text(encoding="utf-8")))

    def test_left_out_circles_and_extra_layers_become_questions(self):
        text = FIXTURE.read_text(encoding="utf-8")
        extra = "\n".join(["0", "CIRCLE", "8", "Isaret", "10", "22.0", "20", "12.0", "40", "3.0", "0", "ENDSEC", "0", "EOF"])
        parsed = dxf_reader.parse_text(text.replace("0\nENDSEC\n0\nEOF", extra))
        a = dxf_reader.analyse(parsed, source={"file": "x.dxf", "unit": "mm"})
        spec = dxf_to_spec.spec_from_analysis(a, "sabit_plaka", 2.0)
        self.assertEqual(validator.validate(spec).errors, [])
        self.assertEqual([u["about"] for u in spec["uncertainties"]], ["Plaka", "Dis_Hat_Sketch"])
        self.assertIn("1 adet Ø6 daire (katman Isaret)", spec["uncertainties"][0]["question"])
        self.assertEqual(len(spec["fixed_geometry"]["points"]["Delik_1_Konum"]), 4)

    def test_no_spec_from_a_drawing_with_errors(self):
        a = analysis()
        a["errors"].append(("E_DXF_OPEN", "x"))
        with self.assertRaises(ValueError):
            dxf_to_spec.spec_from_analysis(a, "sabit_plaka", 2.0)

    def test_preview_is_well_formed(self):
        root = ET.fromstring(dxf_to_spec.svg_preview(analysis(), "Sabit_Plaka"))
        ns = "{http://www.w3.org/2000/svg}"
        group = root.find(f"{ns}g")
        self.assertEqual(len(group.findall(f"{ns}path")), 2)     # outline + slot
        self.assertEqual(len(group.findall(f"{ns}circle")), 4)   # holes
        d = group.find(f"{ns}path").get("d")
        self.assertEqual((d.count(" L "), d.count(" A "), d.endswith("Z")), (4, 4, True))

    def test_report_lists_every_entity(self):
        text = "\n".join(dxf_to_spec.report_lines(analysis()))
        for expected in ("Dış hat: 8 parça, alan 2378.540 mm²", "Boşaltmalar: 1 adet", "Delik_1: 4 adet Ø3.2",
                         "dış hat: 1", "boşaltma 1: 1", "delik grubu 1: 4", "yok sayıldı: çizim öğesi değil (TEXT): 1"):
            self.assertIn(expected, text)


class FixedGeometryValidatorTests(unittest.TestCase):
    def check(self, mutate, expected):
        spec = copy.deepcopy(base())
        mutate(spec)
        report = validator.validate(spec)
        self.assertEqual(codes(report.errors), expected, report.errors)

    def test_unknown_loop_or_points(self):
        self.check(lambda s: s["features"][0]["entities"][0].update(loop="Yok_Hat"), {"E_FIXED_REF"})
        self.check(lambda s: s["features"][4]["positions"].update(fixed_points="Yok_Konum"), {"E_FIXED_REF"})

    def test_broken_loops(self):
        def open_loop(s):
            s["fixed_geometry"]["loops"]["Dis_Hat"]["segments"].pop()
        def zero_length(s):
            segs = s["fixed_geometry"]["loops"]["Dis_Hat"]["segments"]
            segs.insert(1, list(segs[0]))
        self.check(open_loop, {"E_FIXED_LOOP"})
        self.check(zero_length, {"E_FIXED_LOOP"})

    def test_fixed_loop_cannot_share_a_sketch_with_other_entities(self):
        circle = {"type": "circle", "center": ["0", "0"], "diameter": "Delik_1_Cap"}
        self.check(lambda s: s["features"][2]["entities"].append(circle), {"E_FIXED_MIXED"})

    def test_every_fixed_code_is_tested(self):
        self.assertEqual(FIXED_CODES, {"E_FIXED_REF", "E_FIXED_LOOP", "E_FIXED_MIXED"})

    def test_schema_rules(self):
        self.check(lambda s: s.update(spec_version="1.0"), {"E_SCHEMA"})                      # fixed geometry needs 1.1
        self.check(lambda s: s["fixed_geometry"]["loops"]["Dis_Hat"]["segments"].append(["curve", 1, 2]), {"E_SCHEMA"})
        self.check(lambda s: s["fixed_geometry"]["loops"].update({"dis hat": s["fixed_geometry"]["loops"]["Dis_Hat"]}),
                   {"E_NAME_FORMAT"})
        self.check(lambda s: s["features"][4].update(positions={"fixed_points": "Delik_1_Konum", "x": 1}), {"E_SCHEMA"})

    def test_unused_fixed_geometry_is_a_warning(self):
        spec = base()
        spec["fixed_geometry"]["points"]["Bos_Konum"] = [[0, 0]]
        spec["fixed_geometry"]["loops"]["Bos_Hat"] = copy.deepcopy(spec["fixed_geometry"]["loops"]["Bosaltma_1"])
        report = validator.validate(spec)
        self.assertEqual(report.errors, [])
        self.assertEqual([(w.code, w.path) for w in report.warnings],
                         [("W_UNUSED_FIXED", "fixed_geometry/loops/Bos_Hat"), ("W_UNUSED_FIXED", "fixed_geometry/points/Bos_Konum")])

    def test_old_specs_stay_valid(self):
        kutu = json.loads((ROOT / "tests" / "spec_cases" / "kutu_valid.json").read_text(encoding="utf-8"))
        self.assertEqual(kutu["spec_version"], "1.0")
        self.assertEqual(validator.validate(kutu).errors, [])



class VerifierExpectationTests(unittest.TestCase):
    """What the CAD-independent verifier expects from a fixed-geometry spec (verify/expectations.py)."""

    def test_holes_and_bbox_are_derived_from_the_fixed_geometry(self):
        d = ve.derive(base())
        self.assertTrue(d["holes_complete"])
        got = sorted((h["axis"], h["at"]["x"], h["at"]["z"], h["diameter"]) for h in d["holes"])
        # XZ frame: v = -Z, so the DXF point (22, 12) is the model point x = 22, z = -12
        self.assertEqual(got, [("Y", -22.0, -12.0, 3.2), ("Y", -22.0, 12.0, 3.2), ("Y", 22.0, -12.0, 3.2), ("Y", 22.0, 12.0, 3.2)])
        for got, want in zip(d["bbox_bound"]["min"] + d["bbox_bound"]["max"], [-30, 0, -20, 30, 2, 20]):
            self.assertAlmostEqual(got, want, places=9)

    def test_edited_values_move_only_what_depends_on_them(self):
        d = ve.derive(base(), {"Plaka_Kalinlik": 3, "Delik_1_Cap": 4})
        self.assertEqual(sorted({h["diameter"] for h in d["holes"]}), [4.0])
        for got, want in zip(d["bbox_bound"]["min"] + d["bbox_bound"]["max"], [-30, 0, -20, 30, 3, 20]):
            self.assertAlmostEqual(got, want, places=9)
        explicit = ve.explicit(base(), None, d["values"])
        self.assertAlmostEqual(explicit["volume"][0]["value"], (OUTER_AREA - SLOT_AREA - 4 * math.pi * 4) * 3, places=6)

    def test_bbox_uses_arc_extremes(self):
        spec = base()
        # a round disc as the outline: two half arcs; its extents come only from the arcs
        spec["fixed_geometry"]["loops"]["Dis_Hat"] = {"start": [50, 0], "segments": [["arc", -50, 0, 1.0], ["arc", 50, 0, 1.0]]}
        d = ve.derive(spec)
        for got, want in zip(d["bbox_bound"]["min"] + d["bbox_bound"]["max"], [-50, 0, -50, 50, 2, 50]):
            self.assertAlmostEqual(got, want, places=9)

    def test_checklist_names_the_fixed_hole_positions(self):
        spec = base()
        items = dict(vr.visual_checklist(spec, ve.derive(spec)))
        self.assertIn("4 × Ø3.2 delik, Y ekseni", items)
        self.assertEqual(items["Delik_1"], "Delik: Ø3.2 (Delik_1_Cap) mm, boydan boya, 4 konum (sabit konumlar), XZ düzlemi")
        self.assertIn("fixed_loop", items["Plaka"])



class BuiltPlateVerificationTests(unittest.TestCase):
    """tests/verify_cases/sabit_plaka.result.json is the raw result of a real Fusion build of the stored spec
    (build_part.py tests/spec_cases/sabit_plaka_valid.json --no-expected --edit Plaka_Kalinlik=3 --save-result ...)."""

    def setUp(self):
        record = json.loads((ROOT / "tests" / "verify_cases" / "sabit_plaka.result.json").read_text(encoding="utf-8"))
        self.spec = json.loads((ROOT / record["spec"]).read_text(encoding="utf-8"))
        self.result = record["result"]

    def codes(self, spec=None, result=None):
        v = vc.verify(spec or self.spec, result or self.result)
        return set(v["codes"]), v["ok"]

    def test_real_build_verifies_clean(self):
        v = vc.verify(self.spec, self.result)
        self.assertEqual((v["errors"], v["warnings"], v["codes"]), (0, 0, []))
        self.assertEqual(self.result["sketches_fully_constrained"],
                         {"Dis_Hat_Sketch": True, "Bosaltma_Sketch": True, "Delik_1_Sketch": True})
        self.assertAlmostEqual(self.result["measured"]["volume_mm3"], (OUTER_AREA - SLOT_AREA - HOLE_AREA) * 2, places=3)
        self.assertAlmostEqual(self.result["edit"]["edited"]["volume_mm3"], (OUTER_AREA - SLOT_AREA - HOLE_AREA) * 3, places=3)
        steps = {s["step"]: s for s in self.result["build"]["steps"]}
        self.assertEqual((steps["Dis_Hat_Sketch"]["fixed_curves"], steps["Bosaltma_Sketch"]["fixed_curves"],
                          steps["Delik_1"]["fixed_points"]), (8, 4, 4))
        # the slot's half-round ends and the rounded corners are cylinders too, but not holes
        self.assertEqual(sorted((c["diameter"], c["coverage"]) for c in self.result["measured"]["cylinders"]),
                         [(3.2, 1.0)] * 4 + [(6.0, 0.5)] * 2 + [(10.0, 0.25)] * 4)

    def test_broken_builds_report_exactly_the_expected_codes(self):
        def drop_hole(result):
            m = result["measured"]
            m["cylinders"] = [c for c in m["cylinders"] if not (c["diameter"] == 3.2 and c["at"] == {"x": 22.0, "z": -12.0})]

        def corners_bulge_inwards(result):  # what a wrong arc direction would do to the volume
            result["measured"]["volume_mm3"] -= 2 * (4 - math.pi) * 25

        def edit_has_no_effect(result):
            result["edit"]["edited"]["volume_mm3"] = result["measured"]["volume_mm3"]

        def sketch_not_fixed(result):
            result["sketches_fully_constrained"]["Dis_Hat_Sketch"] = False

        def lose_a_position(spec):
            spec["fixed_geometry"]["points"]["Delik_1_Konum"].pop()

        def move_a_position(spec):
            spec["fixed_geometry"]["points"]["Delik_1_Konum"][0][0] -= 2.0

        cases = [
            ("hole missing in CAD", None, drop_hole, {"V_HOLE_MISSING"}),
            ("outline area wrong in CAD", None, corners_bulge_inwards, {"V_VOLUME"}),
            ("thickness edit had no effect", None, edit_has_no_effect, {"V_EDIT_VOLUME"}),
            ("outline sketch not fixed", None, sketch_not_fixed, {"V_SKETCH_UNDERDEFINED"}),
            ("CAD has a hole the spec does not", lose_a_position, None, {"V_HOLE_EXTRA", "V_EDIT_HOLE_EXTRA"}),
            ("hole 2 mm away from the spec", move_a_position, None,
             {"V_HOLE_MISSING", "V_HOLE_EXTRA", "V_EDIT_HOLE_MISSING", "V_EDIT_HOLE_EXTRA"}),
        ]
        for name, change_spec, change_result, want in cases:
            with self.subTest(case=name):
                spec, result = copy.deepcopy(self.spec), copy.deepcopy(self.result)
                if change_spec:
                    change_spec(spec)
                if change_result:
                    change_result(result)
                got, ok = self.codes(spec, result)
                self.assertEqual(got, want)
                self.assertFalse(ok)


class SizeLimitTest(unittest.TestCase):
    def test_oversized_file_is_refused(self):
        saved = dxf_reader.MAX_BYTES
        dxf_reader.MAX_BYTES = 100
        self.addCleanup(setattr, dxf_reader, "MAX_BYTES", saved)
        with self.assertRaises(dxf_reader.DxfError) as cm:
            dxf_reader.read(FIXTURE)
        self.assertEqual(cm.exception.code, "E_DXF_SIZE")


if __name__ == "__main__":
    unittest.main()
