"""Unit conversion for the SolidWorks builder. This is the ONLY place where SolidWorks unit math happens.

SolidWorks API units: SI (length = m, angle = rad).
Specs use mm and degrees.
"""
import math

MM_PER_M = 1000.0


def mm_to_m(mm: float) -> float:
    return mm / MM_PER_M


def m_to_mm(m: float) -> float:
    return m * MM_PER_M


def mm3_to_m3(mm3: float) -> float:
    return mm3 / MM_PER_M ** 3


def m3_to_mm3(m3: float) -> float:
    return m3 * MM_PER_M ** 3


def deg_to_rad(deg: float) -> float:
    return math.radians(deg)


def rad_to_deg(rad: float) -> float:
    return math.degrees(rad)
