"""SolidWorks equation text (sw/expr.py), shared negation (specs.expressions.negate) and the hole method choice
(sw/features.hole_wizard_size). Pure Python: no SolidWorks needed."""
import math
import re
import unittest

from specs import expressions as sx
from sw import constants
from sw import expr as swx
from sw import features


def sw_eval(text, values):
    """Evaluate a SolidWorks equation right-hand side the way SolidWorks would (names quoted, sqr = sqrt)."""
    py = re.sub(r'"([^"]+)"', lambda m: repr(values[m.group(1)]), text).replace("sqr(", "sqrt(")
    return sx.evaluate(py, {})


class SwExprTest(unittest.TestCase):
    VALUES = {"Plaka_En": 120.0, "Delik_Kenar": 15.0, "Aci": 30.0}

    def test_names_are_quoted_functions_and_pi_kept(self):
        self.assertEqual(swx.to_sw("Plaka_En - 2 * Delik_Kenar"), '"Plaka_En" - 2 * "Delik_Kenar"')
        self.assertEqual(swx.to_sw("sqrt(Plaka_En) + pi"), 'sqr("Plaka_En") + pi')
        self.assertEqual(swx.to_sw(" cos(Aci) * 1e3 "), 'cos("Aci") * 1e3')
        # 11-28 probe_22: SolidWorks spells inverse trig atn / arcsin / arccos (results in degrees, like the spec)
        self.assertEqual(swx.to_sw("atan(H / W) + asin(R) - acos(R)"), 'atn("H" / "W") + arcsin("R") - arccos("R")')

    def test_translation_keeps_the_value(self):
        for e in ("Plaka_En / 2 - Delik_Kenar", "sqrt(Plaka_En * Delik_Kenar)", "-(Plaka_En - Delik_Kenar) / 2",
                  "pi * Delik_Kenar"):
            with self.subTest(e=e):
                self.assertTrue(math.isclose(sw_eval(swx.to_sw(e), self.VALUES), sx.evaluate(e, self.VALUES)))

    def test_negate_is_readable_and_equal_in_value(self):
        cases = {"-A / 2": "A / 2", "-A": "A", "A": "-A", "A - B": "-(A - B)", "-A * B": "A * B", "3": "-3"}
        values = {"A": 7.0, "B": 2.0}
        for e, want in cases.items():
            with self.subTest(e=e):
                self.assertEqual(sx.negate(e), want)
                self.assertTrue(math.isclose(sx.evaluate(sx.negate(e), values), -sx.evaluate(e, values)))

    def test_magnitude_is_positive(self):
        self.assertEqual(swx.magnitude("-Plaka_En / 2", -60.0), '"Plaka_En" / 2')
        self.assertEqual(swx.magnitude("Plaka_En / 2", 60.0), '"Plaka_En" / 2')
        self.assertEqual(swx.magnitude("K2_Z", -40.0), '0 - "K2_Z"')       # A.2: no leading unary minus

    def test_equations(self):
        self.assertEqual(swx.variable_equation({"name": "Plaka_En", "value": 120}), '"Plaka_En" = 120')
        self.assertEqual(swx.variable_equation({"name": "R", "value": 2.5}), '"R" = 2.5')
        self.assertEqual(swx.variable_equation({"name": "Aralik", "expr": "Plaka_En - 2 * Delik_Kenar"}),
                         '"Aralik" = "Plaka_En" - 2 * "Delik_Kenar"')
        self.assertEqual(swx.dimension_equation("D1@Taban_Sketch", '"Plaka_En"'), '"D1@Taban_Sketch" = "Plaka_En"')


class HoleMethodTest(unittest.TestCase):
    """probe_10: Hole Wizard accepts only table sizes; ISO screw clearance (normal fit) = ISO 273 normal."""

    def test_standard_normal_fit_uses_screw_clearance_table(self):
        f = {"standard": {"designation": "M8", "fit": "clearance_normal"}}
        self.assertEqual(features.hole_wizard_size(f, 9.0), (constants.SW["swStandardISOScrewClearances"], "M8"))

    def test_other_fit_uses_drill_size(self):
        f = {"standard": {"designation": "M8", "fit": "clearance_close"}}
        self.assertEqual(features.hole_wizard_size(f, 8.4), (constants.SW["swStandardISODrillSizes"], "Ø8.4"))

    def test_no_standard_is_a_cut(self):
        self.assertIsNone(features.hole_wizard_size({}, 40.0))


if __name__ == "__main__":
    unittest.main()
