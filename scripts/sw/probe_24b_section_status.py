"""SolidWorks probe 24b (11-28, A.2): why is a 1.3 section sketch under-defined? SketchBuilder.section on Front with
a 24-point superellipse, then: sketch status, spline point count, which sketch points are not fully defined
(ISketchPoint ... status via ISketch.GetSketchPoints2 + IsFixed / relations), and the status after making each
construction line end coincident with the anchor / fit point. Own new document, closed at the end."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sw import com, constants, session, sketcher  # noqa: E402

SPEC = {"type": "section", "profile": {"superellipse": 2.5, "points": 24}, "center": ["0", "0"], "width": "60",
        "height": "40"}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sw = session.connect()
    tid = constants.SW["swInputDimValOnCreate"]
    old = sw.GetUserPreferenceToggle(tid)
    model, title = session.new_part(sw)
    try:
        sw.SetUserPreferenceToggle(tid, False)
        plane = sketcher.resolve_plane(model, None, {"ref": "XY"}, float, "P", lambda *a: None)
        plane.select(model)
        sm = com.flag(model.SketchManager, "InsertSketch")
        sm.InsertSketch(True)
        sk = sm.ActiveSketch
        sb = sketcher.SketchBuilder(sw, model, sk, plane, lambda e: float(eval(e)))
        sm.AddToDB = True
        sb.section(SPEC)
        sm.AddToDB = False
        print("status", sb.status(), sb.stats)
        sk = com.flag(sk, "GetSketchPoints2", "GetSketchSegments")
        pts = list(sk.GetSketchPoints2() or [])
        segs = list(sk.GetSketchSegments() or [])
        print("sketch points", len(pts), "segments", len(segs), [com.flag(s, "GetType").GetType() for s in segs])
        for s in segs:
            s = com.flag(s, "GetType", "ConstructionGeometry")
            if s.GetType() == 0:   # line
                ln = com.flag(s, "GetStartPoint2", "GetEndPoint2")
                a, b = ln.GetStartPoint2(), ln.GetEndPoint2()
                print("  line", round(a.X * 1000, 3), round(a.Y * 1000, 3), "->", round(b.X * 1000, 3), round(b.Y * 1000, 3))
        sm.InsertSketch(True)
    finally:
        sw.SetUserPreferenceToggle(tid, old)
        session.close_own(sw, title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
