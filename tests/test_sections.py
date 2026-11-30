"""Faz 8: closed section profiles and the part_spec 1.3 rules (section, point, N-section loft, shell).
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v

tests/spec_cases/govde_valid.json: synthetic fuselage, 4 sections (3 superellipse, 1 fixed profile) from the tail
(-Z) to a rounded nose point (+Z), then a closed shell.
"""
import copy
import json
import math
import unittest
from pathlib import Path

from specs import sections as sec
from specs import validator

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "tests" / "spec_cases" / "govde_valid.json").read_text(encoding="utf-8"))


def codes(issues):
    return {i.code for i in issues}


def feature(spec, fid):
    return next(f for f in spec["features"] if f["id"] == fid)


class ProfileTests(unittest.TestCase):
    def test_superellipse(self):
        for n in (1.5, 2.0, 2.6, 4.0):
            with self.subTest(n=n):
                pts = sec.superellipse(n, 24)
                self.assertEqual(len(pts), 24)
                self.assertEqual(pts[0], [0.0, 0.5])            # top centre
                self.assertEqual(sec.problems(pts), [])
                for x, y in pts:
                    self.assertAlmostEqual(abs(2 * x) ** n + abs(2 * y) ** n, 1.0, places=6)
        self.assertAlmostEqual(sec.superellipse_area(50, 80, 2.0), math.pi * 50 * 80 / 4, places=9)
        # the 24-gon of an ellipse is a bit smaller than the ellipse; the spline through it is closer (probe_21)
        self.assertLess(sec.area(sec.superellipse(2.0, 24)), math.pi / 4)
        with self.assertRaises(ValueError):
            sec.superellipse(0.5)

    def test_problems(self):
        good = sec.superellipse(2.6, 24)
        cases = {
            "too few points": good[:6],
            "clockwise": [good[0]] + list(reversed(good[1:])),
            "not unit size": [[x * 0.8, y * 0.8] for x, y in good],
            "outside the unit box": [[x * 1.2, y] for x, y in good],
            "start not at the top centre": good[3:] + good[:3],
            "closing point repeated": good + [good[0]],
            "self-intersecting": [good[0], good[12], good[6], good[18]] + good[1:5],
        }
        for name, pts in cases.items():
            with self.subTest(case=name):
                found = sec.problems(pts)
                self.assertTrue(found, name)
                self.assertEqual({c for c, _ in found}, {"E_PROFILE"})

    def test_from_outline(self):
        # an ellipse 40 x 90 centred at (3, -7), sampled clockwise from an arbitrary point, 200 points
        pts = [(3 + 20 * math.cos(-t), -7 + 45 * math.sin(-t))
               for t in (2 * math.pi * k / 200 + 0.37 for k in range(200))]
        prof, (cu, cv), w, h = sec.from_outline(pts, 32)
        self.assertEqual(sec.problems(prof), [])
        self.assertEqual(len(prof), 32)
        self.assertAlmostEqual(cu, 3, places=2)
        self.assertAlmostEqual(cv, -7, places=2)
        self.assertAlmostEqual(w, 40, places=1)
        self.assertAlmostEqual(h, 90, places=1)
        for x, y in prof:
            self.assertAlmostEqual((2 * x) ** 2 + (2 * y) ** 2, 1.0, delta=2e-3)
        self.assertEqual(prof[0][0], 0.0)
        self.assertGreater(prof[0][1], 0.49)
        # the extremes are sample points: the profile spans the outline exactly, nothing is stretched
        xs, ys = [p[0] for p in prof], [p[1] for p in prof]
        self.assertAlmostEqual(max(xs) - min(xs), 1.0, places=6)
        self.assertAlmostEqual(max(ys) - min(ys), 1.0, places=6)

    def test_from_outline_does_not_widen_a_flat_sided_section(self):
        # a tall rounded rectangle (superellipse n = 6), 50 x 80: equal arc-length samples miss the flat sides'
        # extremes; the profile must still be exactly 1 wide, and no sample may lie outside the outline's box
        dense = [(25 * x * 2, 40 * y * 2) for x, y in sec.superellipse(6, 400)]
        prof, _, w, h = sec.from_outline([(u + 0.13, v) for u, v in dense], 24)
        self.assertAlmostEqual(w, 50, places=6)
        xs = [p[0] for p in prof]
        self.assertAlmostEqual(max(xs) - min(xs), 1.0, places=6)
        self.assertLessEqual(max(abs(x) for x in xs), 0.5 + 1e-9)
        self.assertEqual(sec.problems(prof), [])

    def test_resolve(self):
        fixed = {"A": sec.superellipse(2, 16)}
        self.assertEqual(sec.resolve("A", fixed), fixed["A"])
        self.assertEqual(len(sec.resolve({"superellipse": 3}, fixed)), sec.DEFAULT_POINTS)
        self.assertEqual(len(sec.resolve({"superellipse": 3, "points": 12}, fixed)), 12)


class SpecRuleTests(unittest.TestCase):
    def test_stored_spec_is_valid_without_warnings(self):
        report = validator.validate(SPEC)
        self.assertEqual((report.errors, report.warnings), ([], []))
        self.assertEqual(SPEC["spec_version"], "1.3")

    def check(self, mutate, errors, warnings=frozenset()):
        spec = copy.deepcopy(SPEC)
        mutate(spec)
        report = validator.validate(spec)
        self.assertEqual((codes(report.errors), codes(report.warnings)), (set(errors), set(warnings)))

    def test_rules(self):
        sect = lambda s, fid: feature(s, fid)["entities"][0]   # noqa: E731
        loft = lambda s: feature(s, "Govde")                   # noqa: E731

        def point_in_the_middle(s):
            s["variables"].append({"name": "Ara_Z", "value": 50, "unit": "mm", "source": "verildi"})
            s["features"].insert(4, {"id": "Ara_Nokta", "type": "sketch",
                                     "plane": {"ref": "offset", "base": "XY", "distance": "Ara_Z"},
                                     "entities": [{"type": "point", "at": ["0", "0"]}]})
            loft(s)["sections"].insert(3, "Ara_Nokta")

        def swap(s):
            secs = loft(s)["sections"]
            secs[1], secs[2] = secs[2], secs[1]

        def extrude_a_point(s):
            s["features"].insert(6, {"id": "Cikinti", "type": "extrude", "sketch": "Burun", "operation": "join",
                                     "extent": {"type": "distance", "distance": "Kabuk_Kalinlik"}})

        cases = [
            ("unknown fixed profile", lambda s: sect(s, "K2_Kesit").update(profile="Yok"), {"E_FIXED_REF"}, {"W_UNUSED_FIXED"}),
            ("clockwise fixed profile", lambda s: s["fixed_geometry"]["sections"].update(
                Orta_Kesit=[s["fixed_geometry"]["sections"]["Orta_Kesit"][0]]
                + list(reversed(s["fixed_geometry"]["sections"]["Orta_Kesit"][1:]))), {"E_PROFILE"}, set()),
            ("superellipse below 1", lambda s: sect(s, "K1_Kesit").update(profile={"superellipse": 0.5}), {"E_SCHEMA"}, set()),
            ("negative width", lambda s: sect(s, "K1_Kesit").update(width="-K1_En"), {"E_NON_POSITIVE"}, set()),
            ("section not alone", lambda s: feature(s, "K1_Kesit")["entities"].append(
                {"type": "circle", "center": ["0", "0"], "diameter": "K1_En"}), {"E_FIXED_MIXED"}, set()),
            ("point in the middle", point_in_the_middle, {"E_LOFT_SECTIONS"}, set()),
            ("end condition on a profile", lambda s: loft(s).update(ends={"start": "tangent"}), {"E_LOFT_END"}, set()),
            ("sections out of order", swap, {"E_LOFT_ORDER"}, set()),
            ("two sections on one plane", lambda s: feature(s, "K2_Kesit")["plane"].update(distance="K1_Z"),
             {"E_LOFT_ORDER"}, {"W_UNUSED_VAR"}),
            ("sections not parallel", lambda s: feature(s, "K1_Kesit").update(plane={"ref": "offset", "base": "XZ", "distance": "K1_Z"}),
             {"E_LOFT_SECTIONS"}, set()),
            ("a point sketch extruded", extrude_a_point, {"E_REF_TYPE"}, set()),
            ("zero shell", lambda s: feature(s, "Kabuk").update(thickness="0"), {"E_NON_POSITIVE"}, {"W_UNUSED_VAR"}),
            ("shell before any body", lambda s: s["features"].insert(0, s["features"].pop()), {"E_FIRST_BODY"}, set()),
        ]
        for name, mutate, errors, warnings in cases:
            with self.subTest(case=name):
                self.check(mutate, errors, warnings)

    def test_inner_loft_shell(self):
        inner = lambda s: feature(s, "Kabuk").update(method="inner_loft")   # noqa: E731
        self.check(inner, set())
        # K0 is 10 high: a 6 mm wall leaves nothing
        self.check(lambda s: (inner(s), s["variables"].append(
            {"name": "Kalin_Et", "value": 6, "unit": "mm", "source": "verildi"}),
            feature(s, "Kabuk").update(thickness="Kalin_Et")), {"E_SHELL"}, {"W_UNUSED_VAR"})
        # the body is not a loft of sections (the flat plate is an extrude)
        plate = json.loads((ROOT / "tests" / "spec_cases" / "sabit_plaka_valid.json").read_text(encoding="utf-8"))
        plate["spec_version"] = "1.3"
        plate["features"].append({"id": "Kabuk", "type": "shell", "thickness": "Plaka_Kalinlik", "method": "inner_loft"})
        self.assertEqual(codes(validator.validate(plate).errors), {"E_SHELL"})

    def test_unused_fixed_section_warns(self):
        self.check(lambda s: s["fixed_geometry"]["sections"].update(Yedek=sec.superellipse(2, 16)), set(), {"W_UNUSED_FIXED"})

    def test_older_specs_unchanged(self):
        for name in ("kanat_naca_valid.json", "sabit_plaka_valid.json", "havsali_plaka_valid.json"):
            with self.subTest(spec=name):
                spec = json.loads((ROOT / "tests" / "spec_cases" / name).read_text(encoding="utf-8"))
                self.assertEqual(validator.validate(spec).errors, [])


class MirrorPlanTests(unittest.TestCase):
    """sec.mirror_sources: which fit points the builder ties by symmetry instead of dimensions (probe_25)."""

    def _resolved(self, pts, plan):
        """Every planned point reaches a dimensioned point in <= 2 steps, through the true mirror."""
        for i, (axis, j) in plan.items():
            x, y = pts[i]
            mx, my = (-x, y) if axis == "v" else (x, -y)
            self.assertAlmostEqual(pts[j][0], mx, places=9)
            self.assertAlmostEqual(pts[j][1], my, places=9)
            k = plan.get(j, (None, j))[1]
            self.assertNotIn(k, plan, f"{i} -> {j} -> {k}")

    def test_superellipse_24_quarter(self):
        pts = sec.superellipse(3.0, 24)
        plan = sec.mirror_sources(pts)
        axes = [a for a, _ in plan.values()]
        self.assertEqual((len(plan), axes.count("v"), axes.count("h")), (17, 11, 6))
        dimensioned = sorted(set(range(24)) - set(plan))
        self.assertEqual(dimensioned, [0, 18, 19, 20, 21, 22, 23])   # top, right, upper-right quarter
        self.assertEqual((sec.axis_point(pts, "v"), sec.axis_point(pts, "h")), (0, 18))
        self._resolved(pts, plan)

    def test_no_point_on_horizontal_axis_left_right_only(self):
        pts = sec.superellipse(2.5, 26)
        plan = sec.mirror_sources(pts)
        self.assertIsNone(sec.axis_point(pts, "h"))
        self.assertEqual({a for a, _ in plan.values()}, {"v"})
        self.assertEqual(len(plan), 12)
        self._resolved(pts, plan)

    def test_measured_outline_keeps_every_dimension(self):
        pts = copy.deepcopy(sec.superellipse(3.0, 24))
        pts[3][0] += 1e-4                       # a measured profile: mirror pairs are not exact
        self.assertEqual(sec.mirror_sources(pts), {})


class NativeEllipseTests(unittest.TestCase):
    """11-29: {"superellipse": 2} outside a loft is the CAD's own ellipse (probe_26)."""

    def test_which_profiles(self):
        self.assertTrue(sec.is_ellipse({"superellipse": 2, "points": 24}))
        self.assertTrue(sec.is_ellipse({"superellipse": 2.0}))
        for other in ({"superellipse": 2.4}, {"superellipse": 3}, "Orta_Kesit", None):
            self.assertFalse(sec.is_ellipse(other), other)

    def test_loft_sections_stay_splines_and_the_ellipse_box_is_exact(self):
        from verify import expectations
        govde = json.loads((ROOT / "tests" / "spec_cases" / "govde_valid.json").read_text(encoding="utf-8"))
        self.assertEqual(sec.loft_sketches(govde), {"K0_Kesit", "K1_Kesit", "K2_Kesit", "K3_Kesit", "Burun"})
        kol = json.loads((ROOT / "tests" / "spec_cases" / "elips_kol_valid.json").read_text(encoding="utf-8"))
        self.assertEqual(sec.loft_sketches(kol), set())
        self.assertEqual(expectations.derive(kol)["bbox_margin"], 0.0)
        self.assertGreater(expectations.derive(govde)["bbox_margin"], 0.0)


if __name__ == "__main__":
    unittest.main()
