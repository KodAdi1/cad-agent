"""Step 5.1 — Fixed (non-parametric) sketch geometry: lines + three-point arcs from specs.loops, fixing,
multi-profile cuts, fixed points for holes. Runs inside Fusion via CadAgentBridge, in a TEMPORARY document
that is closed unsaved at the end.

Answers:
  1 addByThreePoints: are start/end sketch points in input order or always counter-clockwise?
    does it accept an existing SketchPoint (shared end points)?
  2 a closed loop of 4 lines + 4 arcs: one profile? volume of the extrusion = formula?
  3 isFixed on curves (and points): does sketch.isFullyConstrained become True?
  4 thickness as a user parameter: edit -> volume scales, shape unchanged; restore
  5 one sketch with two separate closed loops: profile count; cut through all with both profiles
  6 fixed sketch points -> hole feature through all
  7 outer loop + inner loop in ONE sketch: how many profiles, with which areas?
  8 time to draw and fix a 64-piece loop
Every experiment has its own sketch; experiments 2-6 share one plate on purpose (they are the steps of
one build), 1, 7 and 8 are separate. Lengths are in mm here and converted with fusion.units.
"""
import math
import time

import adsk
import adsk.core
import adsk.fusion

from fusion import measure
from fusion import units
from specs import loops as lp

VI = adsk.core.ValueInput
P3 = adsk.core.Point3D.create
Q = math.tan(math.pi / 8)
NEW_BODY = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
CUT = adsk.fusion.FeatureOperations.CutFeatureOperation
POSITIVE = adsk.fusion.ExtentDirections.PositiveExtentDirection
NEGATIVE = adsk.fusion.ExtentDirections.NegativeExtentDirection

W, H, R = 60.0, 40.0, 5.0          # rounded rectangle
SLOT_L, SLOT_R = 20.0, 3.0         # slot (stadium)
HOLE_D = 3.2
HOLES = [(22.0, 12.0), (-22.0, 12.0), (-22.0, -12.0), (22.0, -12.0)]
PLATE_AREA = W * H - (4 - math.pi) * R * R
SLOT_AREA = 2 * SLOT_R * SLOT_L + math.pi * SLOT_R ** 2
HOLE_AREA = math.pi * (HOLE_D / 2) ** 2


def rounded_rectangle(dx=0.0, dy=0.0):
    x, y = W / 2, H / 2
    pts = [(-x + R, -y), (x - R, -y), (x, -y + R), (x, y - R), (x - R, y), (-x + R, y), (-x, y - R), (-x, -y + R)]
    segs = []
    for i in range(8):
        nx, ny = pts[(i + 1) % 8]
        segs.append(["arc", nx + dx, ny + dy, Q] if i % 2 else ["line", nx + dx, ny + dy])
    return {"start": [pts[0][0] + dx, pts[0][1] + dy], "segments": segs}


def stadium(dx=0.0, dy=0.0):
    a, r = SLOT_L / 2, SLOT_R
    return {"start": [-a + dx, -r + dy],
            "segments": [["line", a + dx, -r + dy], ["arc", a + dx, r + dy, 1.0],
                         ["line", -a + dx, r + dy], ["arc", -a + dx, -r + dy, 1.0]]}


def many_pieces(n=64, radius=30.0, dx=0.0):
    pts = [(radius * math.cos(2 * math.pi * i / n) + dx, radius * math.sin(2 * math.pi * i / n)) for i in range(n)]
    segs = []
    for i in range(n):
        x, y = pts[(i + 1) % n]
        segs.append(["arc", x, y, 0.2] if i % 2 else ["line", x, y])
    return {"start": list(pts[0]), "segments": segs}


def _pt(p):
    return P3(units.mm_to_cm(p[0]), units.mm_to_cm(p[1]), 0)


def _mm(point3d):
    return [round(units.cm_to_mm(point3d.x), 6), round(units.cm_to_mm(point3d.y), 6)]


def _near(sketch_point, p):
    g = sketch_point.geometry
    return math.hypot(units.cm_to_mm(g.x) - p[0], units.cm_to_mm(g.y) - p[1]) < 1e-4


def draw_loop(sk, loop):
    """Draw a specs.loops loop in sketch space with shared end points. Returns (curves, how)."""
    lines, arcs = sk.sketchCurves.sketchLines, sk.sketchCurves.sketchArcs
    gc = sk.geometricConstraints
    how = {"arc_direct": 0, "arc_coincident": 0, "arc_order_swapped": 0}
    curves = []
    first = prev_end = None
    es = lp.edges(loop)
    for i, (p0, p1, bulge) in enumerate(es):
        start = prev_end if prev_end is not None else _pt(p0)
        end = first if i == len(es) - 1 else _pt(p1)
        if not bulge:
            c = lines.addByTwoPoints(start, end)
        else:
            mid = _pt(lp.arc_mid(p0, p1, bulge))
            try:
                c = arcs.addByThreePoints(start, mid, end)
                how["arc_direct"] += 1
            except Exception:
                c = arcs.addByThreePoints(_pt(p0), mid, _pt(p1))
                how["arc_coincident"] += 1
                for given, p in ((start, p0), (end, p1)):
                    if isinstance(given, adsk.fusion.SketchPoint):
                        own = c.startSketchPoint if _near(c.startSketchPoint, p) else c.endSketchPoint
                        gc.addCoincident(own, given)
        a, b = c.startSketchPoint, c.endSketchPoint
        if _near(a, p0):
            sp0, sp1 = a, b
        else:
            sp0, sp1 = b, a
            how["arc_order_swapped"] += 1
        if first is None:
            first = sp0
        prev_end = sp1
        curves.append(c)
    return curves, how


def fix(curves):
    for c in curves:
        c.isFixed = True


def constrained(sk, curves):
    return {"sketch": sk.isFullyConstrained, "curves_all": all(c.isFullyConstrained for c in curves),
            "curves_fixed": all(c.isFixed for c in curves), "profiles": sk.profiles.count}


def row(name, measured, expected):
    tol = measure.VOLUME_REL_TOL * expected
    return {"quantity": name, "measured": round(measured, 6), "expected": round(expected, 6),
            "ok": abs(measured - expected) <= tol}


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    x = ev["exp"] = {}
    rows = ev["rows"] = []

    def step(name, fn):
        t0 = time.perf_counter()
        try:
            x[name] = {"ok": True, "value": fn()}
        except Exception as e:
            x[name] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        x[name]["seconds"] = round(time.perf_counter() - t0, 3)
        return x[name].get("value")

    ev["docs_before"] = app.documents.count
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        doc.name = "Probe_Sabit_Hat"
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        root = design.rootComponent
        feats = root.features
        plane = root.xZConstructionPlane

        # 1 -- arc API ---------------------------------------------------------------------------------
        def arc_api():
            sk = root.sketches.add(plane)
            sk.name = "E1_Yay"
            arcs = sk.sketchCurves.sketchArcs
            out = {}
            ccw = arcs.addByThreePoints(_pt((210, 0)), _pt(lp.arc_mid((210, 0), (200, 10), Q)), _pt((200, 10)))
            out["input_ccw"] = {"start": _mm(ccw.startSketchPoint.geometry), "end": _mm(ccw.endSketchPoint.geometry)}
            cw = arcs.addByThreePoints(_pt((200, 30)), _pt(lp.arc_mid((200, 30), (210, 20), -Q)), _pt((210, 20)))
            out["input_cw"] = {"start": _mm(cw.startSketchPoint.geometry), "end": _mm(cw.endSketchPoint.geometry)}
            ln = sk.sketchCurves.sketchLines.addByTwoPoints(_pt((200, 50)), _pt((210, 50)))
            points_before = sk.sketchPoints.count
            try:
                shared = arcs.addByThreePoints(ln.endSketchPoint, _pt(lp.arc_mid((210, 50), (220, 60), Q)), _pt((220, 60)))
                out["sketch_point_as_start"] = {"accepted": True, "new_points": sk.sketchPoints.count - points_before,
                                                "start": _mm(shared.startSketchPoint.geometry),
                                                "end": _mm(shared.endSketchPoint.geometry)}
            except Exception as e:
                out["sketch_point_as_start"] = {"accepted": False, "error": f"{type(e).__name__}: {e}"}
            return out
        step("1_arc_api", arc_api)

        # 2-6 -- one plate, built step by step -----------------------------------------------------------
        state = {}

        def plate_sketch():
            sk = root.sketches.add(plane)
            sk.name = "E2_Dis_Hat"
            curves, how = draw_loop(sk, rounded_rectangle())
            state.update(sk=sk, curves=curves)
            return {"how": how, "free": constrained(sk, curves)}
        step("2_plate_sketch", plate_sketch)

        def fix_plate():
            sk, curves = state["sk"], state["curves"]
            fix(curves)
            after_curves = constrained(sk, curves)
            points_fixed = None
            if not after_curves["sketch"]:
                for i in range(sk.sketchPoints.count):
                    sk.sketchPoints.item(i).isFixed = True
                points_fixed = constrained(sk, curves)
            return {"after_fixing_curves": after_curves, "after_fixing_points_too": points_fixed}
        step("3_fix", fix_plate)

        def extrude_plate():
            param = design.userParameters.add("Probe_Kalinlik", VI.createByString("2 mm"), "mm", "")
            state["param"] = param
            ei = feats.extrudeFeatures.createInput(state["sk"].profiles.item(0), NEW_BODY)
            ei.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("Probe_Kalinlik")), POSITIVE)
            body = feats.extrudeFeatures.add(ei).bodies.item(0)
            state["body"] = body
            rows.append(row("2_plate_volume_mm3", measure.volume_mm3(body), PLATE_AREA * 2))
            return {"bbox": measure.bbox_mm(body)}
        step("2_extrude", extrude_plate)

        def edit():
            param, body = state["param"], state["body"]
            param.expression = "3 mm"
            design.computeAll()
            rows.append(row("4_edited_volume_mm3", measure.volume_mm3(body), PLATE_AREA * 3))
            edited = constrained(state["sk"], state["curves"])
            param.expression = "2 mm"
            design.computeAll()
            rows.append(row("4_restored_volume_mm3", measure.volume_mm3(body), PLATE_AREA * 2))
            return {"sketch_while_edited": edited}
        step("4_edit", edit)

        def two_slots():
            sk = root.sketches.add(plane)
            sk.name = "E5_Bosaltma"
            curves = []
            for dy in (-10.0, 10.0):
                c, _ = draw_loop(sk, stadium(dy=dy))
                curves += c
            fix(curves)
            info = constrained(sk, curves)
            coll = adsk.core.ObjectCollection.create()
            for i in range(sk.profiles.count):
                coll.add(sk.profiles.item(i))
            ei = feats.extrudeFeatures.createInput(coll, CUT)
            ei.setOneSideExtent(adsk.fusion.ThroughAllExtentDefinition.create(), POSITIVE)
            feat = feats.extrudeFeatures.add(ei)
            info["health"] = feat.healthState
            info["bodies"] = root.bRepBodies.count
            rows.append(row("5_after_slots_mm3", measure.volume_mm3(state["body"]), (PLATE_AREA - 2 * SLOT_AREA) * 2))
            return info
        step("5_two_slots_cut", two_slots)

        def holes():
            sk = root.sketches.add(plane)
            sk.name = "E6_Delik"
            coll = adsk.core.ObjectCollection.create()
            pts = []
            for p in HOLES:
                sp = sk.sketchPoints.add(_pt(p))
                sp.isFixed = True
                pts.append(sp)
                coll.add(sp)
            info = {"sketch_fully_constrained": sk.isFullyConstrained, "points_fixed": all(p.isFixed for p in pts)}
            hi = feats.holeFeatures.createSimpleInput(VI.createByString(f"{HOLE_D} mm"))
            hi.setPositionBySketchPoints(coll)
            hi.setAllExtent(NEGATIVE)  # the hole's natural direction is opposite the sketch normal (probe_03)
            feat = feats.holeFeatures.add(hi)
            info["health"] = feat.healthState
            rows.append(row("6_after_holes_mm3", measure.volume_mm3(state["body"]),
                            (PLATE_AREA - 2 * SLOT_AREA - 4 * HOLE_AREA) * 2))
            info["cylinders"] = [(c["axis"], c["diameter"], c["concave"]) for c in measure.cylinder_groups(state["body"])]
            return info
        step("6_fixed_points_hole", holes)

        # 7 -- nested loops in one sketch ----------------------------------------------------------------
        def nested():
            sk = root.sketches.add(plane)
            sk.name = "E7_Ic_Ice"
            curves, _ = draw_loop(sk, rounded_rectangle(dx=-100.0))
            inner, _ = draw_loop(sk, stadium(dx=-100.0))
            fix(curves + inner)
            profiles = []
            for i in range(sk.profiles.count):
                pr = sk.profiles.item(i)
                area_cm2 = pr.areaProperties(adsk.fusion.CalculationAccuracy.HighCalculationAccuracy).area
                profiles.append({"loops": pr.profileLoops.count, "area_mm2": round(area_cm2 * 100.0, 4)})
            return {"profiles": profiles, "expected_ring_mm2": round(PLATE_AREA - SLOT_AREA, 4),
                    "expected_slot_mm2": round(SLOT_AREA, 4), "constrained": constrained(sk, curves + inner)}
        step("7_nested_profiles", nested)

        # 8 -- timing ------------------------------------------------------------------------------------
        def timing():
            sk = root.sketches.add(plane)
            sk.name = "E8_Cok_Parca"
            loop = many_pieces(dx=100.0)
            t0 = time.perf_counter()
            curves, how = draw_loop(sk, loop)
            t1 = time.perf_counter()
            fix(curves)
            t2 = time.perf_counter()
            info = constrained(sk, curves)
            info.update(pieces=len(curves), draw_seconds=round(t1 - t0, 3), fix_seconds=round(t2 - t1, 3), how=how)
            ei = feats.extrudeFeatures.createInput(sk.profiles.item(0), NEW_BODY)
            ei.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(VI.createByString("2 mm")), POSITIVE)
            body = feats.extrudeFeatures.add(ei).bodies.item(0)
            rows.append(row("8_many_pieces_mm3", measure.volume_mm3(body), lp.area(loop) * 2))
            return info
        step("8_timing_64_pieces", timing)
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count

    failed = sorted(k for k, v in x.items() if not v["ok"])
    return {"failed_experiments": failed, "rows_ok": all(r["ok"] for r in rows) and bool(rows), "rows": rows,
            "fully_constrained_after_fix": (x.get("3_fix", {}).get("value") or {}),
            "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
