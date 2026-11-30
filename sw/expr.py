"""Spec expression -> SolidWorks equation text. Pure Python (no COM), testable in the venv.

SolidWorks equations quote names ('"Plaka_En" - 2 * "Delik_Kenar"'), know `pi`, and call the square root `sqr`.
Plain numbers take the document units (MMGS: mm, deg; probe_06: "Kutu_En" = 40 drove a 40 mm dimension).
The builder reads every global variable and every bound dimension back and compares it with the spec value,
so a translation that SolidWorks evaluates differently (e.g. trig angle units) stops the build (E_PARAM_VALUE).
"""
import re

from specs import expressions as sx

ZERO_MM = 1e-9
_IDENT = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")
_FUNCTIONS = {"sqrt": "sqr", "sin": "sin", "cos": "cos", "tan": "tan",
              "asin": "arcsin", "acos": "arccos", "atan": "atn"}   # probe_22 (11-28): degrees, like the spec


def quote(name):
    return f'"{name}"'


def to_sw(expr):
    """Spec expression -> right-hand side of a SolidWorks equation."""
    def repl(m):
        word = m.group(0)
        if word in _FUNCTIONS:
            return _FUNCTIONS[word]
        if word in sx.CONSTANTS:
            return word
        return quote(word)
    return _IDENT.sub(repl, expr.strip())


def negated(expr):
    """SolidWorks rejects an equation whose right side starts with a unary minus ('= -"K2_Z"', A.2 11-28):
    a leading minus is written as '0 - ...'."""
    text = to_sw(sx.negate(expr))
    return f"0 - {text[1:]}" if text.startswith("-") else text


def magnitude(expr, value):
    """SolidWorks distance dimensions are positive: a negative coordinate is dimensioned with the negated
    expression (the geometry is drawn on the negative side)."""
    return to_sw(expr) if value > 0 else negated(expr)


def literal(value):
    return repr(value) if isinstance(value, float) else str(value)


def variable_equation(variable):
    """'"Name" = <value or derived expression>' of a spec variable (global variable)."""
    rhs = to_sw(variable["expr"]) if "expr" in variable else literal(variable["value"])
    return f"{quote(variable['name'])} = {rhs}"


def dimension_equation(dim_name, rhs):
    """'"D1@Sketch" = <rhs>' binding a dimension (short name 'D1@Feature') to an expression."""
    return f"{quote(dim_name)} = {rhs}"
