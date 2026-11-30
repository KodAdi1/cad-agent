"""part_spec 1.4 (Faz 10 C.1): parametric arcs (specs/profiles.py), angled plane frames (specs/geometry.py),
validator rules and CAD-independent expectations. Pure Python; no CAD."""
import copy
import json
import math
import unittest
from pathlib import Path

from specs import geometry as g
from specs import loops as lp
from specs import profiles as pf
from specs import validator
from verify import expectations

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "tests" / "spec_cases" / "c14_valid.json").read_text(encoding="utf-8"))
TOL = 1e-6


def codes(issues):
    return {i.code for i in issues}


class ProfileTests(unittest.TestCase):
    def test_rounded_rectangle_area_and_box(self):
        loop, problems = pf.rounded_rectangle(10, 10, 60, 40, 4)
        self.assertEqual(problems, [])
        self.assertAlmostEqual(lp.area(loop), 60 * 40 - (4 - math.pi) * 16, delta=TOL)   # probe_26 E1: 2386.2655
        self.assertEqual(lp.bbox(loop), (10, 10, 70, 50))
        self.assertGreater(lp.signed_area(loop), 0)                                      # counter-clockwise

    def test_corner_radius_limit(self):
        loop, problems = pf.rounded_rectangle(0, 0, 60, 40, 20)
        self.assertIsNone(loop)
        self.assertEqual([p[0] for p in problems], ["E_CORNER_RADIUS"])

    def test_slot_both_orientations(self):
        for orientation, box in (("u", (-30, -10, 30, 10)), ("v", (-10, -30, 10, 30))):
            loop, problems = pf.slot(0, 0, 40, 20, orientation)
            self.assertEqual(problems, [])
            self.assertAlmostEqual(lp.area(loop), 40 * 20 + math.pi * 100, delta=TOL)
            self.assertEqual(tuple(round(c, 9) for c in lp.bbox(loop)), box)

    def test_profile_arc_and_tangent_arc(self):
        # probe_26 E2 / probe_13 profile: the same shape built in both CADs, area 2294.2227
        loop, problems = pf.profile((0, 0), [("line", 60, 0), ("arc", 60, 30, 20, "ccw"), ("line", 0, 30),
                                             ("tangent_arc", 0, 0)])
        self.assertEqual(problems, [])
        seg = 400 * math.asin(15 / 20) - 15 * math.sqrt(175)
        self.assertAlmostEqual(lp.area(loop), 60 * 30 + seg + math.pi * 225 / 2, delta=TOL)
        (cx, cy), r, _, _ = lp.arc_geometry((0, 30), (0, 0), loop["segments"][3][3])
        self.assertAlmostEqual(r, 15, delta=TOL)
        self.assertAlmostEqual(cx, 0, delta=TOL)
        self.assertAlmostEqual(cy, 15, delta=TOL)

    def test_cw_arc_goes_inward(self):
        out, _ = pf.profile((0, 0), [("line", 60, 0), ("arc", 60, 30, 20, "ccw"), ("line", 0, 30), ("line", 0, 0)])
        inward, _ = pf.profile((0, 0), [("line", 60, 0), ("arc", 60, 30, 20, "cw"), ("line", 0, 30), ("line", 0, 0)])
        self.assertAlmostEqual(lp.area(out) - lp.area(inward), 2 * (400 * math.asin(0.75) - 15 * math.sqrt(175)),
                               delta=TOL)

    def test_problems(self):
        cases = [
            ("E_ARC_RADIUS", [("line", 60, 0), ("arc", 60, 30, 10, "ccw"), ("line", 0, 30), ("line", 0, 0)]),
            ("E_ARC_RADIUS", [("tangent_arc", 60, 0), ("line", 60, 30), ("line", 0, 0)]),
            ("E_ARC_RADIUS", [("line", 60, 0), ("tangent_arc", 80, 0), ("line", 0, 30), ("line", 0, 0)]),
            ("E_PROFILE_SELF_INTERSECT", [("line", 60, 0), ("line", 0, 30), ("line", 60, 30), ("line", 0, 0)]),
            ("E_PROFILE_OPEN", [("line", 60, 0), ("line", 60, 30), ("line", 0, 31)]),
            ("E_POLYLINE_DEGENERATE", [("line", 60, 0), ("line", 60, 0), ("line", 0, 0)]),
        ]
        for code, segs in cases:
            with self.subTest(segs=segs):
                _, problems = pf.profile((0, 0), segs)
                self.assertEqual({p[0] for p in problems}, {code})


class AngledFrameTests(unittest.TestCase):
    # (base, axis) -> (sketch x, sketch y, normal) measured at 30 deg in Fusion (probe_26 E4); SolidWorks
    # (probe_13) gives the same normals (with OptionFlip where its axis feature points the other way)
    MEASURED = {("XY", "X"): ((1, 0, 0), (0, 0.866025, 0.5), (0, -0.5, 0.866025)),
                ("XY", "Y"): ((0, 1, 0), (-0.866025, 0, 0.5), (0.5, 0, 0.866025)),
                ("XZ", "Z"): ((0, 0, 1), (0.866025, 0.5, 0), (-0.5, 0.866025, 0)),
                ("XZ", "X"): ((1, 0, 0), (0, 0.5, -0.866025), (0, 0.866025, 0.5)),
                ("YZ", "Y"): ((0, 1, 0), (0.5, 0, 0.866025), (0.866025, 0, -0.5))}

    def test_frames_match_both_cads(self):
        for (base, axis), want in self.MEASURED.items():
            with self.subTest(base=base, axis=axis):
                got = g.angled_frame(base, axis, 30)
                for a, b in zip(got, want):
                    for x, y in zip(a, b):
                        self.assertAlmostEqual(x, y, delta=1e-6)

    def test_plane_frame_and_model_point(self):
        frame, offset, normal = g.plane_frame({"ref": "angled", "base": "XY", "axis": "X", "angle": "A"},
                                              lambda e: 30.0)
        self.assertEqual(offset, 0.0)
        x, y, z = g.model_mm(frame, offset, 10, 20)   # probe_26: circle (10, 20) mm -> (10, 17.3205, 10)
        self.assertAlmostEqual(x, 10, delta=1e-9)
        self.assertAlmostEqual(y, 17.320508, delta=1e-6)
        self.assertAlmostEqual(z, 10, delta=1e-9)
        self.assertIsNone(g.normal_axis(frame))
        self.assertEqual(g.normal_axis("XZ"), "Y")
        self.assertEqual(g.model_mm("XZ", 5, 1, 2), [1, 5, -2])          # named frames unchanged


def _set(path, value):
    def apply(spec):
        node = spec
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
    return apply


def _drop(path):
    def apply(spec):
        node = spec
        for key in path[:-1]:
            node = node[key]
        node.pop(path[-1])
    return apply


GOVDE_ENT = ["features", 0, "entities", 0]
KULAK_SEGS = ["features", 4, "entities", 0, "segments"]
KOL_PLANE = ["features", 6, "plane"]
INVALID = [
    ("E_SPEC_VERSION", "1.3 ile 1.4 alanları", _set(["spec_version"], "1.3")),
    ("E_CORNER_RADIUS", "köşe yarıçapı boyun yarısı", _set(GOVDE_ENT + ["corner_radius"], "Kutu_Boy / 2")),
    ("E_NON_POSITIVE", "sıfır köşe yarıçapı", _set(GOVDE_ENT + ["corner_radius"], "Kose_R - Kose_R")),
    ("E_ARC_RADIUS", "yay yarıçapı kirişten kısa", _set(KULAK_SEGS + [1, 3], "Kulak_En / 4")),
    ("E_PROFILE_OPEN", "profil kapanmıyor", _set(KULAK_SEGS + [3], ["line", "Kutu_En / 2 - Kose_R", "0"])),
    ("E_SCHEMA", "yay yönü yok", _set(KULAK_SEGS + [1], ["arc", "Kutu_En / 2", "Kulak_En / 2", "Kulak_En"])),
    ("E_PLANE_AXIS", "eksen taban düzleminde değil", _set(KOL_PLANE + ["axis"], "Y")),
    ("E_NON_POSITIVE", "düzlem açısı 180", _set(KOL_PLANE + ["angle"], "Kol_Aci * 6")),
    ("E_SCHEMA", "to_face ile direction", _set(["features", 7, "extent", "direction"], "normal")),
    ("E_SCHEMA", "to_face yüzsüz", _drop(["features", 7, "extent", "face"])),
    ("E_SCHEMA", "distance ile face", _set(["features", 1, "extent", "face"], {"point": ["0", "0", "0"]})),
    ("E_SHELL", "remove_faces + inner_loft", _set(["features", 8, "method"], "inner_loft")),
]


class ValidatorTests(unittest.TestCase):
    def test_base_is_valid_without_warnings(self):
        report = validator.validate(copy.deepcopy(BASE))
        self.assertEqual((report.errors, report.warnings), ([], []))

    def test_invalid(self):
        for code, desc, mutate in INVALID:
            with self.subTest(desc=desc):
                spec = copy.deepcopy(BASE)
                mutate(spec)
                self.assertEqual(codes(validator.validate(spec).errors), {code}, desc)

    def test_version_gate_lists_every_addition(self):
        spec = copy.deepcopy(BASE)
        spec["spec_version"] = "1.3"
        paths = sorted(i.path for i in validator.validate(spec).errors)
        self.assertEqual(paths, ["features/0/entities/0/corner_radius", "features/2/entities/0",
                                 "features/4/entities/0", "features/6/plane", "features/7/extent",
                                 "features/8/remove_faces"])

    def test_angled_plane_rules(self):
        hole = {"id": "Delik", "type": "hole", "plane": {"ref": "angled", "base": "XY", "axis": "X", "angle": "Kol_Aci"},
                "positions": [["0", "0"]], "diameter": "Kol_Cap", "direction": "normal", "depth": {"type": "through_all"}}
        spec = copy.deepcopy(BASE)
        spec["features"].insert(8, hole)
        self.assertEqual(codes(validator.validate(spec).errors), {"E_PLANE_UNSUPPORTED"})
        spec = copy.deepcopy(BASE)
        spec["features"][6] = dict(spec["features"][6], id="Kol_Sketch")
        spec["features"][7] = {"id": "Kol", "type": "revolve", "sketch": "Kol_Sketch", "axis": "X", "operation": "join"}
        self.assertEqual(codes(validator.validate(spec).errors), {"E_REVOLVE_AXIS"})

    def test_to_face_needs_a_body(self):
        spec = copy.deepcopy(BASE)
        spec["features"] = [spec["features"][6], dict(spec["features"][7], operation="new_body")]
        spec["variables"] = [v for v in spec["variables"] if v["name"] in ("Kol_Aci", "Kol_Cap", "Kol_Mesafe",
                                                                           "Kutu_Boy", "Kutu_Yukseklik")]
        self.assertEqual(codes(validator.validate(spec).errors), {"E_FIRST_BODY"})

    def test_older_specs_unchanged(self):
        for rel in ("tests/spec_cases/kutu_valid.json", "tests/spec_cases/govde_valid.json",
                    "tests/reference_parts/flans/spec.json"):
            with self.subTest(rel=rel):
                spec = json.loads((ROOT / rel).read_text(encoding="utf-8"))
                self.assertEqual(validator.validate(spec).errors, [])


class ExpectationTests(unittest.TestCase):
    def test_bound_and_notes(self):
        d = expectations.derive(copy.deepcopy(BASE))
        self.assertFalse(d["bbox_exact"])                       # to_face: estimated length
        self.assertTrue(any("to_face" in n for n in d["notes"]))
        # profile ear: rightmost point = arc apex at En/2 + Kulak_Boy + Kulak_En/2 = 75
        self.assertAlmostEqual(d["bbox_bound"]["max"][0], 75, delta=TOL)
        self.assertAlmostEqual(d["bbox_bound"]["min"][0], -40, delta=TOL)

    def test_cut_circle_on_angled_plane_is_not_a_hole(self):
        spec = copy.deepcopy(BASE)
        spec["features"][7] = {"id": "Kol", "type": "extrude", "sketch": "Kol_Sketch", "operation": "cut",
                               "extent": {"type": "distance", "distance": "Kol_Cap", "direction": "normal"}}
        self.assertEqual(validator.validate(spec).errors, [])
        d = expectations.derive(spec)
        self.assertEqual((d["holes"], d["holes_complete"]), ([], False))


if __name__ == "__main__":
    unittest.main()
