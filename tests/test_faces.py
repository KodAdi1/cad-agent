"""specs/faces.py: CAD-independent cylinder / cone grouping (used by the Fusion and SolidWorks measurers)."""
import math
import unittest

from specs import faces as sf


def cyl(axis, origin, r, area, lo, hi, concave=True):
    return {"axis": axis, "origin": origin, "radius": r, "area": area, "lo": lo, "hi": hi, "concave": concave}


class FacesTest(unittest.TestCase):
    def test_two_half_cylinders_are_one_full_hole(self):
        half = math.pi * 4.5 * 10            # Ø9 hole, 10 mm long, two half faces
        faces = [cyl((0, 1, 0), (-45, 0, -25), 4.5, half, (-49.5, 0, -29.5), (-45, 10, -20.5)),
                 cyl((0, -1, 0), (-45, 5, -25), 4.5, half, (-45, 0, -29.5), (-40.5, 10, -20.5))]
        g = sf.group_cylinders(faces)
        self.assertEqual(len(g), 1)
        self.assertEqual((g[0]["axis"], g[0]["at"], g[0]["diameter"], g[0]["faces"]), ("Y", {"x": -45.0, "z": -25.0}, 9.0, 2))
        self.assertAlmostEqual(g[0]["coverage"], 1.0, places=6)
        self.assertEqual((g[0]["length_mm"], g[0]["concave"]), (10.0, True))

    def test_hole_interrupted_by_a_gap_is_still_a_full_turn(self):
        # traktör kol kaliperi (C.1.7): Ø20 hole through two 12.5 mm legs with a 15 mm fork gap between them
        leg = 2 * math.pi * 10 * 12.5
        g = sf.group_cylinders([cyl((0, 1, 0), (85, 0, 0), 10, leg, (75, 0, -10), (95, 12.5, 10)),
                                cyl((0, 1, 0), (85, 0, 0), 10, leg, (75, 27.5, -10), (95, 40, 10))])
        self.assertEqual((len(g), g[0]["faces"], g[0]["length_mm"]), (1, 2, 40.0))
        self.assertAlmostEqual(g[0]["coverage"], 1.0, places=6)

    def test_quarter_fillet_and_mixed(self):
        q = sf.group_cylinders([cyl((0, 0, 1), (5, 5, 0), 5, math.pi * 5 * 20 / 2, (0, 0, 0), (5, 5, 20))])
        self.assertAlmostEqual(q[0]["coverage"], 0.25, places=6)
        m = sf.group_cylinders([cyl((1, 0, 0), (0, 0, 0), 3, 1, (0, -3, -3), (8, 3, 3), True),
                                cyl((1, 0, 0), (2, 0, 0), 3, 1, (0, -3, -3), (8, 3, 3), False)])
        self.assertEqual(m[0]["concave"], "mixed")
        tilted = sf.group_cylinders([cyl((0.6, 0.8, 0), (0, 0, 0), 2, 1, (0, 0, 0), (1, 1, 1))])
        self.assertEqual((tilted[0]["axis"], tilted[0]["at"], tilted[0]["coverage"]), (None, None, None))

    def test_countersink_cone(self):
        cone = {"axis": (0, 1, 0), "origin": (10, 0, 0), "half_angle_deg": 45.0, "radii": [3.2, 1.6], "concave": True,
                "lo": (6.8, 0, -3.2), "hi": (13.2, 1.6, 3.2)}
        g = sf.group_cones([cone, dict(cone, radii=[3.2, 1.6])])
        self.assertEqual(len(g), 1)
        self.assertEqual((g[0]["angle_deg"], g[0]["max_diameter"], g[0]["min_diameter"], g[0]["range_mm"], g[0]["faces"]),
                         (90.0, 6.4, 3.2, [0.0, 1.6], 2))

    def test_concave_at(self):
        self.assertTrue(sf.concave_at((0, 0, 1), (0, 0, 0), (5, 0, 3), (-1, 0, 0)))   # hole wall faces the axis
        self.assertFalse(sf.concave_at((0, 0, 1), (0, 0, 0), (5, 0, 3), (1, 0, 0)))   # shaft


if __name__ == "__main__":
    unittest.main()
