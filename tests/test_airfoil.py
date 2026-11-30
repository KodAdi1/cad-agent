"""Tests for specs/airfoil.py (airfoil coordinate files). Run from the project root:
.venv/Scripts/python.exe -m unittest discover -s tests -v
Profiles are generated with the NACA 4-digit formula; the real MH-45 file is used only if present
(inputs/ is not in git).
"""
import math
import unittest
from pathlib import Path

from specs import airfoil as af

ROOT = Path(__file__).resolve().parents[1]
MH45 = ROOT / "inputs" / "fvs60" / "girdi" / "mh45.dat"   # the user's input (not in git): its test is skipped without it
NACA2410 = ROOT / "tests" / "airfoil_cases" / "naca2410.dat"   # tracked fixture (954 bytes)


def naca4(code="2410", n=30, closed=True):
    m, p, t = int(code[0]) / 100.0, int(code[1]) / 10.0, int(code[2:]) / 100.0
    a4 = -0.1036 if closed else -0.1015
    xs = [(1 - math.cos(math.pi * i / n)) / 2 for i in range(n + 1)]
    upper, lower = [], []
    for x in xs:
        yt = 5 * t * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 + a4 * x ** 4)
        yc = (m / p ** 2 * (2 * p * x - x * x) if x < p else m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x * x)) if m else 0.0
        upper.append((x, yc + yt))
        lower.append((x, yc - yt))
    return upper, lower


def selig_text(upper, lower, name="NACA 2410"):
    pts = list(reversed(upper)) + lower[1:]
    return name + "\n" + "\n".join(f"  {x:.6f}  {y:.6f}" for x, y in pts) + "\n"


def lednicer_text(upper, lower, name="NACA 2410"):
    body = [f"{len(upper)}.  {len(lower)}.", ""] + [f" {x:.6f} {y:.6f}" for x, y in upper] + [""] + \
        [f" {x:.6f} {y:.6f}" for x, y in lower]
    return name + "\n" + "\n".join(body) + "\n"


class ParseTests(unittest.TestCase):
    def test_selig_and_lednicer_give_the_same_profile(self):
        up, lo = naca4()
        s = af.parse_dat(selig_text(up, lo))
        l = af.parse_dat(lednicer_text(up, lo))
        self.assertEqual((s["format"], l["format"], s["name"]), ("selig", "lednicer", "NACA 2410"))
        self.assertEqual(len(s["points"]), 61)
        self.assertEqual(s["points"], l["points"])

    def test_unit_chord_files_are_kept_as_they_are(self):
        up, lo = naca4()
        pts = af.parse_dat(selig_text(up, lo))["points"]
        shifted = [[x, y - 0.001] for x, y in pts]          # chord line below the LE: must stay where it is
        got, scale = af.normalize(shifted)
        self.assertEqual((got, scale), (shifted, 1.0))
        scaled = [[2 * x + 5, 2 * y] for x, y in pts]       # 2 units long, LE at x = 5: rescaled
        got, scale = af.normalize(scaled)
        self.assertAlmostEqual(scale, 2.0)
        self.assertAlmostEqual(min(p[0] for p in got), 0.0)
        self.assertAlmostEqual(max(p[0] for p in got), 1.0)

    def test_area_sign_thickness_and_sharp_edge(self):
        up, lo = naca4("0012", 40)
        pts = af.parse_dat(selig_text(up, lo))["points"]
        st = af.stats(pts)
        # NACA 00xx area: 0.685 * t (closed TE formula), within the polygon error
        self.assertAlmostEqual(st["area"], 0.685 * 0.12, delta=0.002)
        self.assertGreater(af.area(pts), 0)
        self.assertLess(af.area(list(reversed(pts))), 0)
        self.assertAlmostEqual(st["thickness"], 0.12, delta=0.002)
        self.assertTrue(st["sharp_te"])
        self.assertEqual(len(af.profile_points(pts)), len(pts) - 1)
        up, lo = naca4("0012", 40, closed=False)
        open_pts = af.parse_dat(selig_text(up, lo))["points"]
        self.assertFalse(af.stats(open_pts)["sharp_te"])
        self.assertEqual(len(af.profile_points(open_pts)), len(open_pts))

    def test_problems(self):
        up, lo = naca4()
        pts = af.parse_dat(selig_text(up, lo))["points"]
        self.assertEqual(af.problems(pts), [])
        self.assertEqual([c for c, _ in af.problems(pts[:5])], ["E_PROFILE"])
        self.assertEqual([c for c, _ in af.problems(list(reversed(pts)))], ["E_PROFILE"])        # lower surface first
        dup = pts[:10] + [pts[9]] + pts[10:]
        self.assertEqual([c for c, _ in af.problems(dup)], ["E_PROFILE"])
        wide = [[x * 1.2, y] for x, y in pts]
        self.assertEqual([c for c, _ in af.problems(wide)], ["E_PROFILE"])
        lednicer_order = pts[30:] + pts[:30]                                                    # starts at the LE
        self.assertIn("E_PROFILE", {c for c, _ in af.problems(lednicer_order)})

    def test_parse_errors(self):
        with self.assertRaises(af.AirfoilError) as ctx:
            af.parse_dat("NACA\n 1.0 0.0\n bozuk satır\n")
        self.assertEqual(ctx.exception.code, "E_AIRFOIL_PARSE")
        with self.assertRaises(af.AirfoilError):
            af.parse_dat("\n\n")
        with self.assertRaises(af.AirfoilError):
            af.parse_dat("X\n3. 3.\n0 0\n0.5 0.1\n1 0\n0 0\n0.5 -0.1\n")   # 5 points for 3 + 3

    def test_section_box_and_margin(self):
        up, lo = naca4()
        pts = af.parse_dat(selig_text(up, lo))["points"]
        u0, v0, u1, v1 = af.section_box(pts, 200.0, 40.0, 0.0)
        self.assertAlmostEqual(u0, 40.0)
        self.assertAlmostEqual(u1, 240.0)
        self.assertGreater(v1, 0)
        self.assertLess(v0, 0)
        self.assertAlmostEqual(af.spline_margin(200.0), 0.1)

    @unittest.skipUnless(MH45.is_file(), "inputs/fvs60/girdi/mh45.dat yok")
    def test_real_mh45_file(self):
        r = af.read(MH45)
        self.assertEqual((r["name"], r["format"], r["scale"], r["problems"]), ("MH 45  9.85%", "selig", 1.0, []))
        self.assertEqual(r["stats"]["points"], 67)
        self.assertTrue(r["stats"]["sharp_te"])
        self.assertAlmostEqual(r["stats"]["thickness"], 0.0985, delta=0.0006)   # "9.85%" in the title
        # the answer's root section spans z -10.611 .. 21.253 at 322 mm chord (probe_13; the top bulges 0.012)
        self.assertAlmostEqual(r["stats"]["y_min"] * 322, -10.611, places=3)
        self.assertAlmostEqual(r["stats"]["y_max"] * 322, 21.241, places=3)


class SizeLimitTest(unittest.TestCase):
    def test_oversized_file_is_refused(self):
        saved = af.MAX_BYTES
        af.MAX_BYTES = 100
        self.addCleanup(setattr, af, "MAX_BYTES", saved)
        with self.assertRaises(af.AirfoilError) as cm:
            af.read(NACA2410)   # 11-30: a tracked file, so the test also runs in a clean clone / CI
        self.assertEqual(cm.exception.code, "E_AIRFOIL_SIZE")


if __name__ == "__main__":
    unittest.main()
