"""Spec expression -> Fusion parameter expression. Pure Python (no adsk), testable in the venv.

probe_03_builder_followup: Fusion evaluates every spec expression form exactly like specs.expressions
(20/20: bare numbers take the document default unit - mm in length, deg in angle and trig arguments -
unitless parameters mix freely). The only difference is the constant: spec `pi`, Fusion `PI`.
"""
import re

from specs import expressions as sx

FUSION_UNIT = {"mm": "mm", "deg": "deg", "adet": ""}  # spec unit -> Fusion parameter unit ("" = unitless)
ZERO_MM = 1e-9

_PI = re.compile(r"\bpi\b")  # spec names start with an upper-case letter, so `pi` is never part of a name


def to_fusion(expr):
    return _PI.sub("PI", expr.strip())


def negated(expr):
    """-(expr) in Fusion syntax, written the way a user reads it (specs.expressions.negate)."""
    return to_fusion(sx.negate(expr))


def magnitude(expr, value):
    """Fusion distance dimensions are positive magnitudes: a coordinate whose value is negative is
    dimensioned with the negated expression (the geometry is drawn on the negative side)."""
    return to_fusion(expr) if value > 0 else negated(expr)


def literal(value, unit):
    """Fusion expression for a fixed spec value, e.g. 20 mm -> '20 mm', 6 adet -> '6'."""
    text = repr(value) if isinstance(value, float) else str(value)
    fusion_unit = FUSION_UNIT[unit]
    return f"{text} {fusion_unit}" if fusion_unit else text


def variable_expression(variable):
    """Fusion expression of a spec variable: its literal value, or its derived expression."""
    if "expr" in variable:
        return to_fusion(variable["expr"])
    return literal(variable["value"], variable["unit"])
