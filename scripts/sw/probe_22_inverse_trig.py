"""SolidWorks probe 22 (11-28): inverse trig in equations. Global variables in an own new part, one candidate
function name per spelling (atn / arctan, arcsin / asin, arccos / acos); prints each equation's value and whether
SolidWorks accepted it (document angular unit: degrees in MMGS?).
Usage: .venv/Scripts/python.exe scripts/sw/probe_22_inverse_trig.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sw import com, session  # noqa: E402

CASES = ['"P1" = atn(1)', '"P2" = arctan(1)', '"P3" = arcsin(0.5)', '"P4" = asin(0.5)', '"P5" = arccos(0.5)',
         '"P6" = acos(0.5)', '"P7" = 60 * tan(atn(0.5))', '"P8" = sin(30)']


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    model, title = session.new_part(sw)
    try:
        eq = com.flag(model.GetEquationMgr(), "Add2", "EvaluateAll", "GetCount")
        for text in CASES:
            i = eq.Add2(-1, text, True)
            eq.EvaluateAll()
            value = eq.Value(i) if i is not None and i >= 0 else None
            print(f"{text:<32} index {i}  value {value}")
    finally:
        session.close_own(sw, title)
    print("expected: atan(1)=45 deg, asin(0.5)=30, acos(0.5)=60, 60*tan(atan(0.5))=30, sin(30)=0.5")
    return 0


if __name__ == "__main__":
    sys.exit(main())
