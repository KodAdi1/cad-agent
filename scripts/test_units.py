"""Checks fusion/units.py and sw/units.py. Runs in the project venv (no CAD needed).

Usage: .venv/Scripts/python.exe scripts/test_units.py
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fusion import units as fu  # noqa: E402
from sw import units as su  # noqa: E402

failures = []


def check(label, got, expected, rel=1e-12):
    ok = math.isclose(got, expected, rel_tol=rel, abs_tol=1e-15)
    print(f"{'OK  ' if ok else 'FAIL'} {label}: got={got!r} expected={expected!r}")
    if not ok:
        failures.append(label)


# Fusion: internal length unit is cm
check("fusion mm_to_cm(20)", fu.mm_to_cm(20), 2.0)
check("fusion cm_to_mm(3.0)", fu.cm_to_mm(3.0), 30.0)
check("fusion cm3_to_mm3(6.0)", fu.cm3_to_mm3(6.0), 6000.0)
check("fusion mm3_to_cm3(7500)", fu.mm3_to_cm3(7500), 7.5)
check("fusion deg_to_rad(90)", fu.deg_to_rad(90), math.pi / 2)
check("fusion rad_to_deg(pi)", fu.rad_to_deg(math.pi), 180.0)
for v in (0.01, 12.345, 1234.5):
    check(f"fusion round-trip mm {v}", fu.cm_to_mm(fu.mm_to_cm(v)), v)
    check(f"fusion round-trip mm3 {v}", fu.cm3_to_mm3(fu.mm3_to_cm3(v)), v)
expr = fu.mm_expr(20)
print(f"{'OK  ' if expr == '20.0 mm' else 'FAIL'} fusion mm_expr(20): {expr!r}")
if expr != "20.0 mm":
    failures.append("fusion mm_expr")

# SolidWorks: SI (m)
check("sw mm_to_m(20)", su.mm_to_m(20), 0.02)
check("sw m_to_mm(0.03)", su.m_to_mm(0.03), 30.0)
check("sw m3_to_mm3(6e-6)", su.m3_to_mm3(6e-6), 6000.0)
check("sw mm3_to_m3(7500)", su.mm3_to_m3(7500), 7.5e-6)
check("sw deg_to_rad(90)", su.deg_to_rad(90), math.pi / 2)
for v in (0.01, 12.345, 1234.5):
    check(f"sw round-trip mm {v}", su.m_to_mm(su.mm_to_m(v)), v)

print()
if failures:
    print(f"FAILED: {len(failures)} -> {failures}")
    sys.exit(1)
print("ALL UNIT TESTS PASSED")
