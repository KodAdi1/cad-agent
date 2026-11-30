"""Unit conversion for the Fusion builder. This is the ONLY place where Fusion unit math happens.

Fusion API internal units: length = cm, angle = rad.
Specs use mm and degrees.
Pure Python: importable both inside Fusion and from the project venv.
"""
import math

MM_PER_CM = 10.0


def mm_to_cm(mm: float) -> float:
    return mm / MM_PER_CM


def cm_to_mm(cm: float) -> float:
    return cm * MM_PER_CM


def cm2_to_mm2(cm2: float) -> float:
    return cm2 * MM_PER_CM ** 2


def mm3_to_cm3(mm3: float) -> float:
    return mm3 / MM_PER_CM ** 3


def cm3_to_mm3(cm3: float) -> float:
    return cm3 * MM_PER_CM ** 3


def deg_to_rad(deg: float) -> float:
    return math.radians(deg)


def rad_to_deg(rad: float) -> float:
    return math.degrees(rad)


def mm_expr(mm: float) -> str:
    """Expression string with explicit unit, e.g. 20 -> '20.0 mm' (for parameters / ValueInput.createByString)."""
    return f"{float(mm)!r} mm"
