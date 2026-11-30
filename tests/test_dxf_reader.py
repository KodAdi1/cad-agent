"""Tests for specs/dxf_reader.py with small hand-built drawings whose areas are known from formulas.
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v

The plate: 60 x 40 mm, corner radius 5, a 20 mm long slot of radius 3 in the middle, four Ø3.2 holes.
"""
import math
import unittest
from pathlib import Path

from specs import dxf_reader as dr
from specs import loops as lp

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "dxf_cases" / "plaka_yuvarlak.dxf"
Q = math.tan(math.pi / 8)
OUTER_AREA = 60 * 40 - (4 - math.pi) * 25
SLOT_AREA = 2 * 3 * 20 + math.pi * 9
HOLE_AREA = 4 * math.pi * 1.6 ** 2


def line(x0, y0, x1, y1, layer="0"):
    return ["0", "LINE", "8", layer, "10", str(x0), "20", str(y0), "11", str(x1), "21", str(y1)]


def arc(cx, cy, r, a0, a1, layer="0"):
    return ["0", "ARC", "8", layer, "10", str(cx), "20", str(cy), "40", str(r), "50", str(a0), "51", str(a1)]


def circle(cx, cy, r, layer="0"):
    return ["0", "CIRCLE", "8", layer, "10", str(cx), "20", str(cy), "40", str(r)]


def polyline(vertices, closed=True, layer="0"):
    out = ["0", "LWPOLYLINE", "8", layer, "90", str(len(vertices)), "70", "1" if closed else "0"]
    for x, y, bulge in vertices:
        out += ["10", str(x), "20", str(y)]
        if bulge:
            out += ["42", repr(bulge)]
    return out


def dxf(entities, insunits="4"):
    out = []
    if insunits is not None:
        out += ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", insunits, "0", "ENDSEC"]
    out += ["0", "SECTION", "2", "ENTITIES"]
    for e in entities:
        out += e
    out += ["0", "ENDSEC", "0", "EOF"]
    return "\n".join(out) + "\n"


OUTLINE = polyline([(-25, -20, 0), (25, -20, Q), (30, -15, 0), (30, 15, Q),
                    (25, 20, 0), (-25, 20, Q), (-30, 15, 0), (-30, -15, Q)])
SLOT = polyline([(-10, -3, 0), (10, -3, 1.0), (10, 3, 0), (-10, 3, 1.0)])
HOLES = [circle(22, 12, 1.6), circle(-22, 12, 1.6), circle(-22, -12, 1.6), circle(22, -12, 1.6)]
# the same outline as loose pieces: out of order, two lines drawn backwards
PIECES = [arc(25, 15, 5, 0, 90), line(-30, -15, -30, 15), arc(-25, -15, 5, 180, 270), line(-25, -20, 25, -20),
          arc(-25, 15, 5, 90, 180), line(30, -15, 30, 15), line(-25, 20, 25, 20), arc(25, -15, 5, 270, 360)]


def run(entities, **kw):
    return dr.analyse(dr.parse_text(dxf(entities, kw.pop("insunits", "4"))), **kw)


def codes(items):
    return {c for c, _ in items}


class ReaderTests(unittest.TestCase):
    def assert_plate(self, r):
        self.assertEqual(r["errors"], [])
        self.assertAlmostEqual(r["area"]["outer"], OUTER_AREA, places=6)
        for got, want in zip(r["outer"]["bbox"], (-30, -20, 30, 20)):
            self.assertAlmostEqual(got, want, places=6)
        self.assertGreater(lp.signed_area(r["outer"]["loop"]), 0)
        self.assertEqual(lp.problems(r["outer"]["loop"]), [])

    def test_polyline_plate_with_slot_and_holes(self):
        r = run([OUTLINE, SLOT] + HOLES)
        self.assert_plate(r)
        self.assertEqual(r["warnings"], [])
        self.assertEqual(len(r["cutouts"]), 1)
        self.assertAlmostEqual(r["cutouts"][0]["area"], SLOT_AREA, places=6)
        self.assertEqual([(round(g["diameter"], 6), len(g["points"])) for g in r["hole_groups"]], [(3.2, 4)])
        self.assertEqual(sorted(map(tuple, r["hole_groups"][0]["points"])),
                         [(-22.0, -12.0), (-22.0, 12.0), (22.0, -12.0), (22.0, 12.0)])
        self.assertAlmostEqual(r["area"]["net"], OUTER_AREA - SLOT_AREA - HOLE_AREA, places=6)
        self.assertEqual(r["accounting"], {"dış hat": 1, "boşaltma 1": 1, "delik grubu 1": 4})
        self.assertEqual(sum(r["accounting"].values()), r["entity_count"])

    def test_loose_lines_and_arcs_give_the_same_outline(self):
        r = run(PIECES + [SLOT] + HOLES)
        self.assert_plate(r)
        self.assertEqual(r["warnings"], [])
        self.assertEqual(r["outer"]["segments"], 8)
        self.assertAlmostEqual(r["area"]["net"], OUTER_AREA - SLOT_AREA - HOLE_AREA, places=6)
        self.assertEqual(r["accounting"], {"dış hat": 8, "boşaltma 1": 1, "delik grubu 1": 4})

    def test_clockwise_polyline_is_turned_counter_clockwise(self):
        # written clockwise: start at (-25, -20) and go up the left side
        cw = polyline([(-25, -20, -Q), (-30, -15, 0), (-30, 15, -Q), (-25, 20, 0),
                       (25, 20, -Q), (30, 15, 0), (30, -15, -Q), (25, -20, 0)])
        self.assert_plate(run([cw]))

    def test_open_outline_is_an_error(self):
        r = run(PIECES[:-1])
        self.assertEqual(codes(r["errors"]), {"E_DXF_OPEN", "E_DXF_NO_OUTER"})
        self.assertIsNone(r["outer"])
        self.assertEqual(r["accounting"], {"kullanılmadı: açık hat": 7})

    def test_small_gap_is_joined_and_large_gap_is_not(self):
        nudged = [line(-25.004, -20.003, 25, -20) if e == line(-25, -20, 25, -20) else e for e in PIECES]
        r = run(nudged)
        self.assertEqual(r["errors"], [])
        self.assertAlmostEqual(r["max_joined_gap"], 0.005, places=6)
        self.assertAlmostEqual(r["area"]["outer"], OUTER_AREA, delta=0.2)
        far = [line(-24.9, -20, 25, -20) if e == line(-25, -20, 25, -20) else e for e in PIECES]
        self.assertEqual(codes(run(far)["errors"]), {"E_DXF_OPEN", "E_DXF_NO_OUTER"})

    def test_units(self):
        self.assertEqual(codes(run([OUTLINE], insunits="1")["errors"]), {"E_DXF_UNITS"})
        self.assertEqual(codes(run([OUTLINE], insunits=None)["errors"]), {"E_DXF_UNITS"})
        r = run([OUTLINE], insunits=None, assume_mm=True)
        self.assertEqual(r["errors"], [])
        self.assertEqual(codes(r["warnings"]), {"W_DXF_UNITS"})
        self.assertEqual(codes(run([OUTLINE], insunits="1", assume_mm=True)["errors"]), {"E_DXF_UNITS"})

    def test_duplicates_are_dropped_and_counted(self):
        r = run(PIECES + [line(25, -20, -25, -20), SLOT] + HOLES + [circle(22, 12, 1.6)])
        self.assert_plate(r)
        self.assertEqual(r["duplicates"], 2)
        self.assertEqual(len(r["hole_groups"][0]["points"]), 4)
        self.assertEqual(r["accounting"], {"dış hat": 8, "boşaltma 1": 1, "delik grubu 1": 4,
                                           "yok sayıldı: aynı parça iki kez çizilmiş": 1,
                                           "yok sayıldı: aynı daire iki kez çizilmiş": 1})

    def test_concentric_and_misplaced_circles_are_left_out_with_a_warning(self):
        r = run([OUTLINE, SLOT] + HOLES + [circle(22, 12, 3.0), circle(40, 0, 1.0), circle(0, 0, 1.0)])
        self.assertEqual(r["errors"], [])
        self.assertEqual(codes(r["warnings"]), {"W_DXF_CIRCLE_EXCLUDED"})
        self.assertEqual(len(r["warnings"]), 3)
        self.assertEqual([(round(g["diameter"], 6), len(g["points"])) for g in r["hole_groups"]], [(3.2, 4)])
        self.assertEqual(sorted(x["reason"] for x in r["excluded_circles"]),
                         ["Bosaltma_1 içinde", "dış hattın dışında", "Ø3.200 delikle eş merkezli"])
        self.assertAlmostEqual(r["area"]["net"], OUTER_AREA - SLOT_AREA - HOLE_AREA, places=6)

    def test_hole_groups_are_split_by_diameter(self):
        r = run([OUTLINE] + HOLES + [circle(0, 0, 2.5), circle(0, 10, 2.5)])
        self.assertEqual(r["errors"], [])
        self.assertEqual([(g["name"], round(g["diameter"], 6), len(g["points"])) for g in r["hole_groups"]],
                         [("Delik_1", 3.2, 4), ("Delik_2", 5.0, 2)])

    def test_two_outlines_or_an_island_are_errors(self):
        second = polyline([(100, 0, 0), (110, 0, 0), (110, 10, 0), (100, 10, 0)])
        self.assertEqual(codes(run([OUTLINE, second])["errors"]), {"E_DXF_MULTI_OUTER"})
        window = polyline([(-20, -10, 0), (20, -10, 0), (20, 10, 0), (-20, 10, 0)])
        island = polyline([(-5, -5, 0), (5, -5, 0), (5, 5, 0), (-5, 5, 0)])
        self.assertEqual(codes(run([OUTLINE, window, island])["errors"]), {"E_DXF_ISLAND"})

    def test_overlaps_are_errors(self):
        self.assertEqual(codes(run([OUTLINE, circle(29, 0, 3)])["errors"]), {"E_DXF_OVERLAP"})
        self.assertEqual(codes(run([OUTLINE, circle(0, 0, 3), circle(4, 0, 3)])["errors"]), {"E_DXF_OVERLAP"})
        self.assertEqual(codes(run([OUTLINE, SLOT, circle(0, 4, 2)])["errors"]), {"E_DXF_OVERLAP"})

    def test_layers(self):
        marks = [circle(22, 12, 1.6, "Isaret"), circle(-22, 12, 1.6, "Isaret")]
        r = run([OUTLINE] + marks, layers=["0"])
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["hole_groups"], [])
        self.assertEqual(r["accounting"], {"dış hat": 1, "yok sayıldı: katman Isaret": 2})
        self.assertEqual(r["layers"], {"0": {"LWPOLYLINE": 1}, "Isaret": {"CIRCLE": 2}})
        self.assertEqual(len(run([OUTLINE] + marks)["hole_groups"][0]["points"]), 2)
        self.assertEqual(codes(run([OUTLINE], layers=["0", "Yok"])["errors"]), {"E_DXF_LAYER"})

    def test_unsupported_entities(self):
        text = ["0", "TEXT", "8", "0", "10", "0", "20", "0", "40", "2.5", "1", "2mm"]
        r = run([OUTLINE, text])
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["accounting"], {"dış hat": 1, "yok sayıldı: çizim öğesi değil (TEXT)": 1})
        spline = ["0", "SPLINE", "8", "0", "10", "0", "20", "0"]
        r = run([OUTLINE, spline])
        self.assertEqual(codes(r["errors"]), {"E_DXF_UNSUPPORTED"})
        self.assertEqual(run([OUTLINE, ["0", "SPLINE", "8", "Not", "10", "0", "20", "0"]], layers=["0"])["errors"], [])

    def test_mirrored_entities_are_converted_to_world_coordinates(self):
        """Extrusion (0, 0, -1): the entity's x axis is the world's -x and arcs turn the other way.
        A quarter disc of radius 10 drawn in the entity's +x/+y quadrant lands in the world's -x/+y quadrant.
        If the arc direction were not reversed the area would be 100 - 25*pi instead of 25*pi."""
        down = ["210", "0.0", "220", "0.0", "230", "-1.0"]
        want_bbox = (-10, 0, 0, 10)
        as_polyline = polyline([(0, 0, 0), (10, 0, Q), (0, 10, 0)]) + down
        as_arc = [line(0, 0, -10, 0), line(0, 10, 0, 0), arc(0, 0, 10, 0, 90) + down]
        for entities in ([as_polyline], as_arc):
            r = run(entities)
            self.assertEqual(r["errors"], [])
            self.assertAlmostEqual(r["area"]["outer"], 25 * math.pi, places=6)
            for got, want in zip(r["outer"]["bbox"], want_bbox):
                self.assertAlmostEqual(got, want, places=6)
        r = run([OUTLINE, circle(-22, 12, 1.6) + down])
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["hole_groups"][0]["points"], [[22.0, 12.0]])

    def test_tilted_entity_is_rejected(self):
        tilted = circle(0, 0, 1) + ["210", "0.0", "220", "1.0", "230", "0.0"]
        with self.assertRaises(dr.DxfError) as ctx:
            run([OUTLINE, tilted])
        self.assertEqual(ctx.exception.code, "E_DXF_EXTRUSION")

    def test_branch_is_an_error(self):
        r = run(PIECES + [line(30, 0, 40, 0), line(30, -15, 40, -15)])
        # the stray lines break the chain, so the outline is also reported as open and missing
        self.assertEqual(codes(r["errors"]), {"E_DXF_BRANCH", "E_DXF_OPEN", "E_DXF_NO_OUTER"})
        self.assertEqual(r["accounting"], {"kullanılmadı: açık hat": 10})

    def test_fixture_file(self):
        r = dr.read(FIXTURE)
        self.assert_plate(r)
        self.assertEqual(r["warnings"], [])
        self.assertEqual(len(r["source"]["sha256"]), 64)
        self.assertTrue(r["source"]["file"].endswith("tests/dxf_cases/plaka_yuvarlak.dxf"))
        self.assertAlmostEqual(r["area"]["net"], OUTER_AREA - SLOT_AREA - HOLE_AREA, places=6)
        self.assertEqual(r["layers"], {"Not": {"TEXT": 1}, "Plaka": {"LWPOLYLINE": 2, "CIRCLE": 4}})
        self.assertEqual(r["accounting"], {"dış hat": 1, "boşaltma 1": 1, "delik grubu 1": 4,
                                           "yok sayıldı: çizim öğesi değil (TEXT)": 1})


if __name__ == "__main__":
    unittest.main()
