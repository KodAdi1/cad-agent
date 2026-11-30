"""Tests for specs/expressions.py. Run from the project root:
.venv/Scripts/python.exe -m unittest discover -s tests -v
"""
import math
import unittest

from specs import expressions as ex


class EvaluateTests(unittest.TestCase):
    def test_arithmetic_and_precedence(self):
        self.assertEqual(ex.evaluate("Plaka_En / 2 - 10", {"Plaka_En": 120}), 50.0)
        self.assertEqual(ex.evaluate("2 + 3 * 4", {}), 14.0)
        self.assertEqual(ex.evaluate("(2 + 3) * 4", {}), 20.0)
        self.assertEqual(ex.evaluate("-A + +B", {"A": 1, "B": 5}), 4.0)

    def test_functions_use_degrees(self):
        self.assertAlmostEqual(ex.evaluate("sin(30)", {}), 0.5, places=12)
        self.assertAlmostEqual(ex.evaluate("cos(60)", {}), 0.5, places=12)
        self.assertAlmostEqual(ex.evaluate("tan(45)", {}), 1.0, places=12)
        self.assertEqual(ex.evaluate("sqrt(R * R)", {"R": 4}), 4.0)

    def test_names(self):
        self.assertEqual(ex.names("A_B * 2 + sqrt(C) - sin(D)"), {"A_B", "C", "D"})
        self.assertEqual(ex.names("12.5"), set())
        self.assertEqual(ex.names("pi * R * R"), {"R"})

    def test_names_by_context(self):
        self.assertEqual(ex.names_by_context("PCD / 2 * cos(Aci * 2) + sqrt(sin(B))"), ({"PCD"}, {"Aci", "B"}, set()))
        self.assertEqual(ex.names_by_context("L * tan(atan(H / W))"), ({"L"}, set(), {"H", "W"}))
        self.assertAlmostEqual(ex.evaluate("atan(1) + asin(0.5) + acos(0.5)", {}), 45 + 30 + 60)

    def test_pi_constant(self):
        self.assertTrue(math.isclose(ex.evaluate("pi * R * R", {"R": 2}), 4 * math.pi))
        self.assertTrue(ex.is_bare_number("2 * pi"))

    def test_bare_number(self):
        for e in ("0", "12.5", "-3", "2 * 3"):
            self.assertTrue(ex.is_bare_number(e), e)
        self.assertFalse(ex.is_bare_number("A / 2"))


class RejectTests(unittest.TestCase):
    def assertCode(self, code, fn, *args):
        with self.assertRaises(ex.ExprError) as cm:
            fn(*args)
        self.assertEqual(cm.exception.code, code, str(cm.exception))

    def test_forbidden_constructs(self):
        for e in ("__import__('os')", "open('x')", "a.b", "x ** 2", "[1, 2]", "True", "'abc'",
                  "lambda: 1", "sqrt(1, 2)", "sqrt(x=1)", "x if y else z", "a < b", "x // 2", "x % 2"):
            self.assertCode("E_EXPR_FORBIDDEN", ex.parse, e)

    def test_syntax_errors(self):
        for e in ("Plaka_En /", "", "   ", None, 12):
            self.assertCode("E_EXPR_SYNTAX", ex.parse, e)

    def test_unknown_variable(self):
        self.assertCode("E_EXPR_UNKNOWN_VAR", ex.evaluate, "A + B", {"A": 1})

    def test_math_errors(self):
        self.assertCode("E_EXPR_MATH", ex.evaluate, "A / 0", {"A": 1})
        self.assertCode("E_EXPR_MATH", ex.evaluate, "sqrt(-1)", {})


class ResolveVariablesTests(unittest.TestCase):
    def test_chain_in_any_order(self):
        values, errors = ex.resolve_variables([
            {"name": "C", "expr": "B + A"},
            {"name": "B", "expr": "A * 2"},
            {"name": "A", "value": 10},
        ])
        self.assertEqual(errors, [])
        self.assertEqual(values, {"A": 10.0, "B": 20.0, "C": 30.0})

    def test_cycle(self):
        _, errors = ex.resolve_variables([
            {"name": "A", "expr": "B + 1"},
            {"name": "B", "expr": "A + 1"},
        ])
        self.assertTrue(errors)
        self.assertTrue(all(e.code == "E_VAR_CYCLE" for e in errors), [e.code for e in errors])

    def test_self_cycle(self):
        _, errors = ex.resolve_variables([{"name": "A", "expr": "A * 2"}])
        self.assertEqual([e.code for e in errors], ["E_VAR_CYCLE"])

    def test_unknown_in_derived(self):
        _, errors = ex.resolve_variables([{"name": "A", "expr": "Yok + 1"}])
        self.assertEqual([(e.code, e.name) for e in errors], [("E_EXPR_UNKNOWN_VAR", "A")])

    def test_float_values(self):
        values, _ = ex.resolve_variables([{"name": "R", "value": 4.5}, {"name": "Alan", "expr": "R * R"}])
        self.assertTrue(math.isclose(values["Alan"], 20.25))


if __name__ == "__main__":
    unittest.main()
