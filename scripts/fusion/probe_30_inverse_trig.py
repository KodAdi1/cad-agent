"""Fusion probe 30 (11-28): inverse trig in parameter expressions. User parameters in a new own document:
deg parameters = atan(1), asin(0.5), acos(0.5), atan(30 mm / 60 mm); a mm parameter = 60 mm * tan(atan(0.5)).
Records each parameter's value (cm / rad internally) and whether the expression is accepted."""
import math

import adsk.core

from fusion import session

CASES = (("P_Atan", "atan(1)", "deg"), ("P_Asin", "asin(0.5)", "deg"), ("P_Acos", "acos(0.5)", "deg"),
         ("P_Oran", "atan(30 mm / 60 mm)", "deg"), ("P_Boy", "60 mm * tan(atan(0.5))", "mm"))


def run_job(ctx):
    doc, design = session.new_owned_design(ctx, "Probe30")
    out = {}
    try:
        for name, expr, unit in CASES:
            try:
                p = design.userParameters.add(name, adsk.core.ValueInput.createByString(expr), unit, "")
                out[name] = {"expression": p.expression, "value": p.value,
                             "as_deg": math.degrees(p.value) if unit == "deg" else None,
                             "as_mm": p.value * 10 if unit == "mm" else None}
            except Exception as e:  # noqa: BLE001
                out[name] = f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        session.close_owned(ctx, "Probe30")
    out["expected_deg"] = {"P_Atan": 45, "P_Asin": 30, "P_Acos": 60, "P_Oran": round(math.degrees(math.atan(0.5)), 6)}
    out["expected_mm"] = {"P_Boy": 30}
    return out
