"""Tests for fusion/expr.py (pure Python; the Fusion side is checked by probe_03 and the builds)."""
import unittest

from fusion import expr as fx


class FusionExprTests(unittest.TestCase):
    def test_pi_becomes_PI_only_as_a_whole_word(self):
        self.assertEqual(fx.to_fusion("pi * Cap / 4"), "PI * Cap / 4")
        self.assertEqual(fx.to_fusion("Kapi_En + pi"), "Kapi_En + PI")
        self.assertEqual(fx.to_fusion("(pi)"), "(PI)")
        self.assertEqual(fx.to_fusion("Pin_Cap"), "Pin_Cap")

    def test_magnitude_negates_negative_values(self):
        self.assertEqual(fx.magnitude("Plaka_En / 2", 60.0), "Plaka_En / 2")
        self.assertEqual(fx.magnitude("-Delik_Z", -10.0), "Delik_Z")
        self.assertEqual(fx.magnitude("-Plaka_En / 2", -60.0), "Plaka_En / 2")

    def test_negated_is_readable_and_equal_in_value(self):
        from specs import expressions as sx
        values = {"A": 7.0, "B": 3.0, "C_D": 2.0}
        cases = {"A": "-A", "-A": "A", "-A / 2": "A / 2", "-A * B": "A * B", "A + B": "-(A + B)",
                 "-A * B / 2": "-(-A * B / 2)", "pi * A": "-(PI * A)", "-(A - C_D)": "A - C_D", "2": "-2"}
        for spec_expr, want in cases.items():
            with self.subTest(expr=spec_expr):
                got = fx.negated(spec_expr)
                self.assertEqual(got, want)
                self.assertAlmostEqual(sx.evaluate(got.replace("PI", "pi"), values), -sx.evaluate(spec_expr, values))

    def test_literals_carry_the_fusion_unit(self):
        self.assertEqual(fx.literal(20, "mm"), "20 mm")
        self.assertEqual(fx.literal(6.6, "mm"), "6.6 mm")
        self.assertEqual(fx.literal(30, "deg"), "30 deg")
        self.assertEqual(fx.literal(6, "adet"), "6")

    def test_variable_expression(self):
        self.assertEqual(fx.variable_expression({"name": "A_B", "value": 9, "unit": "mm"}), "9 mm")
        self.assertEqual(fx.variable_expression({"name": "A_B", "expr": "pi * Cap", "unit": "mm"}), "PI * Cap")


if __name__ == "__main__":
    unittest.main()
