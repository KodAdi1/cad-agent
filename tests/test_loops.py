"""Tests for specs/loops.py: closed loops of lines and arcs with analytically known area and extents.
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v
"""
import math
import unittest

from specs import loops as lp

Q = math.tan(math.pi / 8)  # bulge of a quarter arc


def rounded_rectangle(w=60.0, h=40.0, r=5.0):
    """Counter-clockwise, centred on the origin. Area = w * h - (4 - pi) * r^2."""
    x, y = w / 2, h / 2
    return {"start": [-x + r, -y],
            "segments": [["line", x - r, -y], ["arc", x, -y + r, Q], ["line", x, y - r], ["arc", x - r, y, Q],
                         ["line", -x + r, y], ["arc", -x, y - r, Q], ["line", -x, -y + r], ["arc", -x + r, -y, Q]]}


def stadium(length=20.0, r=3.0):
    """Slot: two half circles joined by straight sides. Area = 2 * r * length + pi * r^2."""
    return {"start": [-length / 2, -r],
            "segments": [["line", length / 2, -r], ["arc", length / 2, r, 1.0],
                         ["line", -length / 2, r], ["arc", -length / 2, -r, 1.0]]}


class LoopTests(unittest.TestCase):
    def test_area_of_rounded_rectangle_and_slot(self):
        self.assertAlmostEqual(lp.signed_area(rounded_rectangle()), 60 * 40 - (4 - math.pi) * 25, places=9)
        self.assertAlmostEqual(lp.signed_area(stadium()), 2 * 3 * 20 + math.pi * 9, places=9)

    def test_circle_from_two_half_arcs(self):
        circle = {"start": [5, 0], "segments": [["arc", -5, 0, 1.0], ["arc", 5, 0, 1.0]]}
        self.assertAlmostEqual(lp.signed_area(circle), math.pi * 25, places=9)
        for got, want in zip(lp.bbox(circle), (-5, -5, 5, 5)):
            self.assertAlmostEqual(got, want, places=9)

    def test_bbox_includes_arc_extremes(self):
        for got, want in zip(lp.bbox(stadium()), (-13, -3, 13, 3)):
            self.assertAlmostEqual(got, want, places=9)
        for got, want in zip(lp.bbox(rounded_rectangle()), (-30, -20, 30, 20)):
            self.assertAlmostEqual(got, want, places=9)

    def test_reversed_loop_is_clockwise_with_same_shape(self):
        rev = lp.reversed_loop(rounded_rectangle())
        self.assertAlmostEqual(lp.signed_area(rev), -(60 * 40 - (4 - math.pi) * 25), places=9)
        self.assertEqual(lp.problems(rev), [])
        back = lp.counter_clockwise(rev)
        self.assertAlmostEqual(lp.signed_area(back), 60 * 40 - (4 - math.pi) * 25, places=9)
        for got, want in zip(lp.bbox(rev), (-30, -20, 30, 20)):
            self.assertAlmostEqual(got, want, places=9)

    def test_arc_geometry(self):
        # quarter arc, counter-clockwise around the origin
        centre, r, start, sweep = lp.arc_geometry((1, 0), (0, 1), Q)
        self.assertAlmostEqual(centre[0], 0, places=12)
        self.assertAlmostEqual(centre[1], 0, places=12)
        self.assertAlmostEqual(r, 1, places=12)
        self.assertAlmostEqual(sweep, math.pi / 2, places=12)
        mid = lp.arc_mid((1, 0), (0, 1), Q)
        self.assertAlmostEqual(mid[0], math.sqrt(0.5), places=12)
        self.assertAlmostEqual(mid[1], math.sqrt(0.5), places=12)
        # the same end points clockwise: centre on the other side, middle point towards the origin
        centre, r, _, sweep = lp.arc_geometry((1, 0), (0, 1), -Q)
        self.assertAlmostEqual(centre[0], 1, places=12)
        self.assertAlmostEqual(centre[1], 1, places=12)
        self.assertAlmostEqual(sweep, -math.pi / 2, places=12)
        mid = lp.arc_mid((1, 0), (0, 1), -Q)
        self.assertAlmostEqual(mid[0], 1 - math.sqrt(0.5), places=12)
        # three-quarter arc (sweep > 180 degrees)
        big = math.tan(3 * math.pi / 8)
        centre, r, _, sweep = lp.arc_geometry((1, 0), (0, -1), big)
        self.assertAlmostEqual(centre[0], 0, places=12)
        self.assertAlmostEqual(centre[1], 0, places=12)
        self.assertAlmostEqual(r, 1, places=12)
        mid = lp.arc_mid((1, 0), (0, -1), big)
        self.assertAlmostEqual(mid[0], -math.sqrt(0.5), places=12)
        self.assertAlmostEqual(mid[1], math.sqrt(0.5), places=12)

    def test_flatten_contains_distance(self):
        poly = lp.flatten(rounded_rectangle(), max_error=1e-4)
        shoelace = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                       for i in range(len(poly))) / 2
        self.assertAlmostEqual(shoelace, 60 * 40 - (4 - math.pi) * 25, delta=0.01)
        self.assertTrue(lp.contains(poly, (0, 0)))
        self.assertTrue(lp.contains(poly, (29, 0)))
        self.assertFalse(lp.contains(poly, (31, 0)))
        self.assertFalse(lp.contains(poly, (29.5, 19.5)))  # inside the bounding box, outside the rounded corner
        self.assertAlmostEqual(lp.distance_to(poly, (0, 0)), 20, places=6)
        self.assertAlmostEqual(lp.distance_to(poly, (22, 12)), 8, places=6)

    def test_problems(self):
        self.assertEqual(lp.problems(rounded_rectangle()), [])
        open_loop = {"start": [0, 0], "segments": [["line", 10, 0], ["line", 10, 10], ["line", 0, 10]]}
        self.assertEqual([p[0] for p in lp.problems(open_loop)], ["open"])
        zero = {"start": [0, 0], "segments": [["line", 10, 0], ["line", 10, 0], ["line", 0, 10], ["line", 0, 0]]}
        self.assertEqual([p[:2] for p in lp.problems(zero)], [("zero_length", 1)])
        self.assertEqual([p[0] for p in lp.problems({"start": [0, 0], "segments": [["line", 1, 0]]})], ["too_few"])


if __name__ == "__main__":
    unittest.main()
