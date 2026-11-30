"""part_spec 1.5 (Faz 10 C.2a): thin walls (specs/profiles.thin_bbox), open profiles, blind / counterbore holes,
angled revolve and circular pattern; validator rules, expectations and comparison rows. Pure Python; no CAD.
Reference numbers are measurements of Fusion probe_27 and SolidWorks probe_14 (identical in both CADs)."""
import copy
import json
import math
import unittest
from pathlib import Path

from specs import profiles as pf
from specs import validator
from verify import compare
from verify import expectations

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "tests" / "spec_cases" / "c15_valid.json").read_text(encoding="utf-8"))
TOL = 1e-6


def codes(issues):
    return {i.code for i in issues}


def box(*corners):
    return {"start": list(corners[0]), "segments": [["line", *c] for c in corners[1:] + corners[:1]]}


class ThinBoxTests(unittest.TestCase):
    RECT = box((0, 0), (60, 0), (60, 40), (0, 40))
    TRIANGLE = box((0, 0), (60, 0), (0, 40))
    L = {"start": [0, 0], "segments": [["line", 40, 0], ["line", 40, 30]]}

    def check(self, got, want):
        for a, b in zip(got[:4], want):
            self.assertAlmostEqual(a, b, delta=TOL)
        self.assertTrue(got[4])

    def test_closed_sides_match_both_cads(self):
        self.check(pf.thin_bbox(self.RECT, 2, "inside", True), (0, 0, 60, 40))
        self.check(pf.thin_bbox(self.RECT, 2, "outside", True), (-2, -2, 62, 42))
        self.check(pf.thin_bbox(self.RECT, 2, "mid", True), (-1, -1, 61, 41))
        # mitred corners of a 33.7-degree triangle (probe_27 / probe_14 bbox)
        self.check(pf.thin_bbox(self.TRIANGLE, 2, "outside", True), (-2, -2, 66.605551, 43.737034))
        self.check(pf.thin_bbox(self.TRIANGLE, 2, "mid", True), (-1, -1, 63.302776, 41.868517))

    def test_clockwise_loop_has_the_same_outside(self):
        cw = box((0, 0), (0, 40), (60, 40), (60, 0))
        self.check(pf.thin_bbox(cw, 2, "outside", True), (-2, -2, 62, 42))

    def test_open_chain_left_right_mid(self):
        self.check(pf.thin_bbox(self.L, 2, "left", False), (0, 0, 40, 30))      # inside the L
        self.check(pf.thin_bbox(self.L, 2, "right", False), (0, -2, 42, 30))    # SolidWorks one-direction, Fusion offset +
        self.check(pf.thin_bbox(self.L, 2, "mid", False), (0, -1, 41, 30))

    def test_circle_and_arcs(self):
        circle = pf.closed_loop({"type": "circle", "center": ["0", "0"], "diameter": "40"}, float)
        self.check(pf.thin_bbox(circle, 2, "outside", True), (-22, -22, 22, 22))
        slot = pf.closed_loop({"type": "slot", "center": ["0", "0"], "length": "40", "width": "20"}, float)
        self.check(pf.thin_bbox(slot, 3, "outside", True), (-33, -13, 33, 13))

    def test_open_profile_rules(self):
        loop, problems = pf.profile((0, 0), [("line", 40, 0), ("line", 40, 30)], closed=False)
        self.assertEqual((problems, len(loop["segments"])), ([], 2))
        _, problems = pf.profile((0, 0), [("line", 40, 0), ("line", 0, 10), ("line", 20, -10)], closed=False)
        self.assertEqual({p[0] for p in problems}, {"E_PROFILE_SELF_INTERSECT"})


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


KOLON, KASE_ENT, KASE, DELIK = ["features", 3], ["features", 4, "entities", 0], ["features", 5], ["features", 6]
INVALID = [
    ("E_SPEC_VERSION", "1.4 ile 1.5 alanları", _set(["spec_version"], "1.4")),
    ("E_THIN_THICKNESS", "içe cidar kolonu kapatıyor", _set(KOLON + ["thin", "thickness"], "Kolon_Boy / 2")),
    ("E_THIN_PROFILE", "kapalı profilde left", _set(KOLON + ["thin", "side"], "left")),
    ("E_THIN_PROFILE", "açık profilde inside", _set(KASE + ["thin", "side"], "inside")),
    ("E_THIN_PROFILE", "ince kesme", _set(KOLON + ["operation"], "cut")),
    ("E_PROFILE_OPEN", "açık profil thin'siz", _drop(KASE + ["thin"])),
    ("E_REVOLVE_AXIS", "eksen üstündeki parçanın ortalı cidarı eksene taşıyor", lambda s: (
        _set(KASE_ENT + ["start"], ["0", "Plaka_Kalinlik"])(s),
        _set(KASE_ENT + ["segments"], [["line", "0", "Plaka_Kalinlik + Kase_Yukseklik"],
                                       ["line", "Kase_R", "Plaka_Kalinlik + Kase_Yukseklik"]])(s),
        _set(KASE + ["thin", "side"], "mid")(s))),
    ("E_HOLE_TIP", "uç açısı 180'den büyük", _set(DELIK + ["depth", "tip_angle"], "Uc_Aci * 2")),
    ("E_HOLE_COUNTERBORE", "kademe çapı delik çapı", _set(DELIK + ["counterbore", "diameter"], "Delik_Cap")),
    ("E_HOLE_COUNTERBORE", "kademe derinliği delik derinliği", _set(DELIK + ["counterbore", "depth"], "Delik_Derinlik")),
    ("E_HOLE_COUNTERBORE", "kademe + havşa", _set(DELIK + ["countersink"], {"diameter": "Kademe_Cap", "angle": "Uc_Aci"})),
    ("E_SCHEMA", "boydan boya delikte uç açısı", _set(DELIK + ["depth"], {"type": "through_all", "tip_angle": "Uc_Aci"})),
    ("E_SCHEMA", "bilinmeyen side", _set(KOLON + ["thin", "side"], "both")),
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
        spec["spec_version"] = "1.4"
        paths = sorted(i.path for i in validator.validate(spec).errors)
        self.assertEqual(paths, ["features/3/thin", "features/4/entities/0/closed", "features/5/thin",
                                 "features/6/counterbore", "features/6/depth/tip_angle"])

    def test_open_profile_must_be_alone(self):
        spec = copy.deepcopy(BASE)
        spec["features"][4]["entities"].append({"type": "circle", "center": ["Kase_R", "0"], "diameter": "Cidar"})
        self.assertIn("E_THIN_PROFILE", codes(validator.validate(spec).errors))


def mini(entities, feature, plane="XY", variables=None):
    """A one-feature spec: sketch on an origin plane + the given feature using it."""
    return {"spec_version": "1.5", "part": {"name": "Mini"},
            "variables": variables or [{"name": "A", "value": 10, "unit": "mm", "source": "verildi"}],
            "features": [{"id": "S", "type": "sketch", "plane": {"ref": plane}, "entities": entities},
                         dict({"id": "F", "sketch": "S", "operation": "new_body"}, **feature)]}


class ExpectationTests(unittest.TestCase):
    def test_base_holes_and_angled_pattern(self):
        d = expectations.derive(copy.deepcopy(BASE))
        self.assertTrue(d["holes_complete"])
        holes = {(h["diameter"], h["at"]["x"], h["at"]["y"]): h for h in d["holes"]}
        self.assertEqual(len(holes), 6)                                  # (hole + counterbore) x 3
        main = holes[(8, 35, 0)]
        self.assertEqual((main["depth"], main["tip"]), (11, 118))      # 15 - 4 counterbore
        self.assertEqual((holes[(14, 35, 0)]["depth"], "tip" in holes[(14, 35, 0)]), (4, False))
        r45 = round(35 * math.cos(math.radians(45)), 9)
        self.assertIn((8, r45, r45), holes)                              # right-hand about +Z
        self.assertIn((14, 0.0, 35.0), holes)

    def test_angled_revolve_box_matches_both_cads(self):
        # probe_27 E5 / probe_14: square x 10..20, z 0..10 in the XZ plane, 90 deg about Z -> (0,0,0)..(20,20,10)
        spec = mini([{"type": "rectangle_corner", "corner": ["A", "-A"], "width": "A", "height": "A"}],
                    {"type": "revolve", "axis": "Z", "angle": "B"}, plane="XZ",
                    variables=[{"name": "A", "value": 10, "unit": "mm", "source": "verildi"},
                               {"name": "B", "value": 90, "unit": "deg", "source": "verildi"}])
        self.assertEqual(validator.validate(spec).errors, [])
        bound = expectations.derive(spec)["bbox_bound"]
        for got, want in zip(bound["min"] + bound["max"], [0, 0, 0, 20, 20, 10]):
            self.assertAlmostEqual(got, want, delta=TOL)

    def test_thin_revolve_box_matches_both_cads(self):
        # probe_27 E7 / probe_14: open L (10,0)->(40,0)->(40,30) about Y, 2 mm right of travel -> r 42, y -2..30
        spec = mini([{"type": "profile", "closed": False, "start": ["A", "0"], "segments": [["line", "4 * A", "0"],
                                                                                         ["line", "4 * A", "3 * A"]]}],
                    {"type": "revolve", "axis": "Y", "thin": {"thickness": "A / 5", "side": "right"}})
        self.assertEqual(validator.validate(spec).errors, [])
        bound = expectations.derive(spec)["bbox_bound"]
        for got, want in zip(bound["min"] + bound["max"], [-42, -2, -42, 42, 30, 42]):
            self.assertAlmostEqual(got, want, delta=TOL)

    def test_thin_tube_bore_is_a_hole(self):
        for side, inner, outer in (("inside", 36, 20), ("mid", 38, 21), ("outside", 40, 22)):
            spec = mini([{"type": "circle", "center": ["0", "0"], "diameter": "4 * A"}],
                        {"type": "extrude", "extent": {"type": "distance", "distance": "3 * A"},
                         "thin": {"thickness": "A / 5", "side": side}})
            d = expectations.derive(spec)
            self.assertEqual([(h["axis"], h["diameter"]) for h in d["holes"]], [("Z", inner)], side)
            self.assertAlmostEqual(d["bbox_bound"]["max"][0], outer, delta=TOL)


def snapshot(cylinders, cones):
    return {"timeline_healthy": True, "bodies": 1, "volume_mm3": 1.0,
            "bbox": {"min": [0, 0, 0], "max": [60, 40, 30]}, "cylinders": cylinders, "cones": cones}


def cyl(d, length):
    return {"axis": "Z", "at": {"x": 30.0, "y": 20.0}, "diameter": d, "concave": True, "coverage": 1.0,
            "length_mm": length}


TIP = {"axis": "Z", "at": {"x": 30.0, "y": 20.0}, "angle_deg": 118.0, "max_diameter": 10.0, "min_diameter": 0.0,
       "range_mm": [6.9957, 10.0], "concave": True}


class CompareTests(unittest.TestCase):
    """Blind hole Ø10 x 20 with a 118-degree tip (probe_27 E4): depth and tip rows."""

    def rows(self, snap, tip=118.0):
        derived = {"bbox_bound": {"min": [0, 0, 0], "max": [60, 40, 30]}, "bbox_exact": True,
                   "holes": [expectations._hole("Z", [30, 20, 30], 10.0, "Delik", depth=20.0, tip=tip)],   # noqa: SLF001
                   "holes_complete": True, "notes": [], "revolve_axes": []}
        r = compare._Rows()   # noqa: SLF001
        compare._check_state(r, "base", snap, derived, {"volume": [], "bbox": [], "holes": []})   # noqa: SLF001
        return {row["code"] for row in r.rows if row["code"]}

    def test_correct_blind_hole(self):
        self.assertEqual(self.rows(snapshot([cyl(10.0, 20.0)], [TIP])), set())
        self.assertEqual(self.rows(snapshot([cyl(10.0, 20.0)], [dict(TIP, min_diameter=10.0)])), set())   # SolidWorks

    def test_wrong_depth_missing_tip_extra_cone(self):
        self.assertEqual(self.rows(snapshot([cyl(10.0, 15.0)], [TIP])), {"V_HOLE_DEPTH"})
        self.assertEqual(self.rows(snapshot([cyl(10.0, 20.0)], [])), {"V_HOLE_TIP"})
        self.assertEqual(self.rows(snapshot([cyl(10.0, 20.0)], [TIP]), tip=None), {"V_COUNTERSINK_EXTRA"})

    def test_cone_on_the_revolve_axis_is_no_countersink(self):
        # 11-28 tractor front rim: the sloped inner wall of a thin revolve is a cone on the revolve axis
        wall = {"axis": "Z", "at": {"x": 0.0, "y": 0.0}, "angle_deg": 143.13, "max_diameter": 319.675,
                "min_diameter": 199.675, "range_mm": [31.0, 51.0], "concave": True}
        derived = {"bbox_bound": {"min": [0, 0, 0], "max": [60, 40, 30]}, "bbox_exact": True,
                   "holes": [expectations._hole("Z", [30, 20, 30], 10.0, "Delik", depth=20.0, tip=118.0)],   # noqa: SLF001
                   "holes_complete": True, "notes": [], "revolve_axes": ["Z"]}
        r = compare._Rows()   # noqa: SLF001
        compare._check_state(r, "base", snapshot([cyl(10.0, 20.0)], [TIP, wall]), derived,   # noqa: SLF001
                             {"volume": [], "bbox": [], "holes": []})
        self.assertEqual({row["code"] for row in r.rows if row["code"]}, {"I_REVOLVE_CONE"})
        derived["revolve_axes"] = []                                    # not a revolve axis: still an extra cone
        r = compare._Rows()   # noqa: SLF001
        compare._check_state(r, "base", snapshot([cyl(10.0, 20.0)], [TIP, wall]), derived,   # noqa: SLF001
                             {"volume": [], "bbox": [], "holes": []})
        self.assertEqual({row["code"] for row in r.rows if row["code"]}, {"V_COUNTERSINK_EXTRA"})


class ConcaveTests(unittest.TestCase):
    def test_cone_apex_first(self):
        # SolidWorks drill tip (11-27): the tessellation starts at the apex, on the axis; the rim decides
        from specs import faces as sf
        s = math.sin(math.radians(59))
        verts = [(0.0, 0.0, 5.0), (4.0, 0.0, 7.4), (0.0, 4.0, 7.4)]
        inward = [(-math.cos(math.radians(59)), 0.0, s), (-math.cos(math.radians(59)), 0.0, s), (0.0, -0.515, s)]
        self.assertFalse(sf.concave_at((0, 0, 1), (0, 0, 0), verts[0], inward[0]))
        self.assertTrue(sf.concave_of((0, 0, 1), (0, 0, 0), verts, inward))
        self.assertFalse(sf.concave_of((0, 0, 1), (0, 0, 0), verts, [tuple(-c for c in n) for n in inward]))


if __name__ == "__main__":
    unittest.main()
