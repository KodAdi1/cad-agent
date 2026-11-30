"""part_spec 1.6 (Faz 10 C.2b): taper / two-sides extrude, sweep, draft, rib — validator rules, version gate and the
derived boxes, compared with what both CADs built in probe_29 (Fusion) and probe_20 (SolidWorks). Pure Python."""
import copy
import math
import unittest

from specs import validator
from verify import expectations as ve

VARS = [{"name": "En", "value": 60, "unit": "mm", "source": "verildi"},
        {"name": "Boy", "value": 40, "unit": "mm", "source": "verildi"},
        {"name": "Yukseklik", "value": 30, "unit": "mm", "source": "verildi"},
        {"name": "Alt", "value": 10, "unit": "mm", "source": "verildi"},
        {"name": "Egim", "value": 5, "unit": "deg", "source": "verildi"},
        {"name": "Boru_R", "value": 5, "unit": "mm", "source": "verildi"},
        {"name": "Duz", "value": 50, "unit": "mm", "source": "verildi"},
        {"name": "Yay_R", "value": 30, "unit": "mm", "source": "verildi"},
        {"name": "Et", "value": 4, "unit": "mm", "source": "verildi"}]
BOX_SK = {"id": "Kutu_Sketch", "type": "sketch", "plane": {"ref": "XY"},
          "entities": [{"type": "rectangle_corner", "corner": ["0", "0"], "width": "En", "height": "Boy"}]}


def spec(*features, version="1.6"):
    return {"spec_version": version, "part": {"name": "C16"}, "variables": copy.deepcopy(VARS),
            "features": [copy.deepcopy(BOX_SK)] + list(features)}


def box(**extra):
    return dict({"id": "Kutu", "type": "extrude", "sketch": "Kutu_Sketch", "operation": "new_body",
                 "extent": {"type": "distance", "distance": "Yukseklik", "direction": "normal"}}, **extra)


SWEEP = [{"id": "Kesit", "type": "sketch", "plane": {"ref": "YZ"},
          "entities": [{"type": "circle", "center": ["0", "0"], "diameter": "2 * Boru_R"}]},
         {"id": "Yol", "type": "sketch", "plane": {"ref": "XY"},
          "entities": [{"type": "profile", "closed": False, "start": ["0", "0"],
                        "segments": [["line", "Duz", "0"], ["arc", "Duz + Yay_R", "Yay_R", "Yay_R", "ccw"]]}]},
         {"id": "Boru", "type": "sweep", "profile": "Kesit", "path": "Yol", "operation": "new_body"}]


def issues(s):
    r = validator.validate(s)
    return {i.code for i in r.errors}, {i.code for i in r.warnings}


def derived_box(s):
    return ve.derive(s)["bbox_bound"]


class ValidatorTests(unittest.TestCase):
    def test_valid(self):
        draft = {"id": "Egim_Yuz", "type": "draft", "neutral": {"ref": "XY"}, "pull": "+Z", "angle": "Egim",
                 "faces": [{"point": ["En", "Boy / 2", "Yukseklik / 2"], "normal": "+X"}]}
        rib_sk = {"id": "Nervur_Sketch", "type": "sketch", "plane": {"ref": "YZ"},
                  "entities": [{"type": "profile", "closed": False, "start": ["0", "Boy"],
                                "segments": [["line", "0 - Yukseklik", "0"]]}]}
        rib = {"id": "Nervur", "type": "rib", "sketch": "Nervur_Sketch", "thickness": "Et"}
        for s in (spec(box(taper_angle="Egim")), spec(box(extent={"type": "two_sides", "distance": "Yukseklik",
                                                                   "distance2": "Alt"})),
                  {**spec(), "features": copy.deepcopy(SWEEP)},
                  spec(box(), draft), spec(box(), rib_sk, rib)):
            errors, warnings = issues(s)
            self.assertEqual(errors, set(), s["features"][-1]["id"])
            self.assertLessEqual(warnings, {"W_UNUSED_VAR", "W_UNUSED_SKETCH"})   # shared variables / box sketch

    def test_version_gate(self):
        r = validator.validate(spec(box(taper_angle="Egim"), version="1.5"))
        self.assertIn("features/1/taper_angle", {i.path for i in r.errors if i.code == "E_SPEC_VERSION"})

    def test_taper_errors(self):
        self.assertIn("E_TAPER", issues(spec(box(taper_angle="Egim", thin={"thickness": "Et", "side": "inside"})))[0])
        self.assertIn("E_TAPER", issues(spec(box(taper_angle="89")))[0])
        self.assertIn("E_TAPER", issues(spec(box(taper_angle="0 - 40")))[0])     # 30·tan40 = 25 > 20: collapses
        self.assertEqual(issues(spec(box(taper_angle="0 - Egim")))[0], set())

    def test_sweep_errors(self):
        s = {**spec(), "features": copy.deepcopy(SWEEP)}
        s["features"][0]["plane"] = {"ref": "XZ"}                                # not perpendicular to +X
        self.assertIn("E_SWEEP_PROFILE", issues(s)[0])
        s = {**spec(), "features": copy.deepcopy(SWEEP)}
        s["features"][0]["plane"] = {"ref": "offset", "base": "YZ", "distance": "Alt"}   # not through the start
        self.assertIn("E_SWEEP_PROFILE", issues(s)[0])
        s = {**spec(), "features": copy.deepcopy(SWEEP)}
        s["features"][0]["entities"][0]["diameter"] = "2 * Yukseklik + 2"         # wider than the arc radius
        self.assertIn("E_SWEEP_RADIUS", issues(s)[0])
        s = {**spec(), "features": copy.deepcopy(SWEEP)}
        s["features"][1] = dict(BOX_SK, id="Yol")                                 # closed path
        self.assertIn("E_SWEEP_PATH", issues(s)[0])

    def test_draft_and_rib_errors(self):
        draft = {"id": "D", "type": "draft", "neutral": {"ref": "XY"}, "pull": "+X", "angle": "Egim",
                 "faces": [{"point": ["En", "Boy / 2", "Yukseklik / 2"], "normal": "+X"}]}
        self.assertIn("E_DRAFT", issues(spec(box(), draft))[0])
        rib = {"id": "Nervur", "type": "rib", "sketch": "Kutu_Sketch", "thickness": "Et"}
        self.assertIn("E_RIB", issues(spec(box(), rib))[0])


class ExpectationTests(unittest.TestCase):
    """Derived boxes = what Fusion probe_29 and SolidWorks probe_20 measured."""

    def test_taper_box(self):
        b = derived_box(spec(box(taper_angle="Egim")))
        d = 30 * math.tan(math.radians(5))
        self.assertEqual([round(c, 4) for c in b["min"] + b["max"]],
                         [round(c, 4) for c in (-d, -d, 0, 60 + d, 40 + d, 30)])
        b = derived_box(spec(box(taper_angle="0 - Egim")))                     # shrinking: the base box
        self.assertEqual(b["min"] + b["max"], [0, 0, 0, 60, 40, 30])

    def test_two_sides_box(self):
        b = derived_box(spec(box(extent={"type": "two_sides", "distance": "Yukseklik", "distance2": "Alt"})))
        self.assertEqual(b["min"] + b["max"], [0, 0, -10, 60, 40, 30])

    def test_hollow_sweep_bore_is_a_hole(self):
        # 11-28 (outputs/bos_boru, both CADs): an inner circle swept as a cut along the straight stretch is a bore
        s = {**spec(), "features": copy.deepcopy(SWEEP)}
        s["features"].insert(1, {"id": "Ic", "type": "sketch", "plane": {"ref": "YZ"},
                                 "entities": [{"type": "circle", "center": ["0", "0"], "diameter": "Boru_R"}]})
        s["features"].append({"id": "Ic_Bosluk", "type": "sweep", "profile": "Ic", "path": "Yol", "operation": "cut"})
        holes = ve.derive(s)["holes"]
        self.assertEqual([(h["axis"], h["at"], h["diameter"]) for h in holes], [("X", {"y": 0.0, "z": 0.0}, 5)])

    def test_sweep_box(self):
        b = derived_box({**spec(), "features": copy.deepcopy(SWEEP)})
        self.assertEqual([round(c, 6) for c in b["min"] + b["max"]], [0, -5, -5, 85, 30, 5])


if __name__ == "__main__":
    unittest.main()
