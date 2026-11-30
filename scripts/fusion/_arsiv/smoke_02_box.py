"""Step 0.6 — Smoke test 2: parametric box in a new document owned by the bridge (key "kutu").

User parameters Kutu_En=20, Kutu_Boy=30, Kutu_Yukseklik=10 mm; rectangle on the ground plane, centred on the
origin, fully constrained, dimensions bound to the parameters; extrude by Kutu_Yukseklik; meaningful names.
On success the document stays open (owned_docs["kutu"]) for smoke_03..05. On failure it is closed unsaved.
"""
import adsk.core
import adsk.fusion

from fusion import session, units

DOC_KEY = "kutu"
PARAMS = [("Kutu_En", 20.0), ("Kutu_Boy", 30.0), ("Kutu_Yukseklik", 10.0)]
SKETCH_NAME = "Kutu_Govde_Sketch"
FEATURE_NAME = "Kutu_Govde"
BODY_NAME = "Kutu_Govde"


def _short_type(obj):
    return obj.objectType.split("::")[-1]


def _build(ctx, design, ev):
    app = ctx.app
    vi = adsk.core.ValueInput
    P = adsk.core.Point3D.create
    root = design.rootComponent

    params = {}
    for name, mm in PARAMS:
        params[name] = design.userParameters.add(name, vi.createByString(units.mm_expr(mm)), "mm", "")
    ev["params"] = {n: {"expression": p.expression, "value_cm": p.value} for n, p in params.items()}
    ev["steps"].append("user_params")

    plane, axes = session.ground_plane(app, root)
    ev["ground"] = axes
    sk = root.sketches.add(plane)
    sk.name = SKETCH_NAME

    # Rectangle (start size = target size so the dimensions do not move geometry)
    w, h = units.mm_to_cm(PARAMS[0][1]), units.mm_to_cm(PARAMS[1][1])
    lines = sk.sketchCurves.sketchLines
    rect = lines.addTwoPointRectangle(P(-w / 2, -h / 2, 0), P(w / 2, h / 2, 0))
    rl = [rect.item(i) for i in range(rect.count)]
    horiz = [l for l in rl if abs(l.startSketchPoint.geometry.y - l.endSketchPoint.geometry.y) < 1e-9]
    vert = [l for l in rl if abs(l.startSketchPoint.geometry.x - l.endSketchPoint.geometry.x) < 1e-9]
    if len(horiz) != 2 or len(vert) != 2:
        raise AssertionError(f"unexpected rectangle lines: {len(horiz)} horizontal, {len(vert)} vertical")

    # API rectangle has no constraints (probe_01_api): add them explicitly.
    gc = sk.geometricConstraints
    for l in horiz:
        gc.addHorizontal(l)
    for l in vert:
        gc.addVertical(l)

    # Centre on origin: construction diagonal whose midpoint is the sketch origin.
    pts = [p for l in rl for p in (l.startSketchPoint, l.endSketchPoint)]
    p_min = min(pts, key=lambda p: p.geometry.x + p.geometry.y)
    p_max = max(pts, key=lambda p: p.geometry.x + p.geometry.y)
    diag = lines.addByTwoPoints(p_min, p_max)
    diag.isConstruction = True
    gc.addMidPoint(sk.originPoint, diag)
    ev["steps"].append("rectangle_constrained")

    bottom = min(horiz, key=lambda l: l.startSketchPoint.geometry.y)
    right = max(vert, key=lambda l: l.startSketchPoint.geometry.x)
    do = adsk.fusion.DimensionOrientations
    dims = sk.sketchDimensions
    d_en = dims.addDistanceDimension(bottom.startSketchPoint, bottom.endSketchPoint,
                                     do.HorizontalDimensionOrientation, P(0, -h / 2 - 0.5, 0))
    d_boy = dims.addDistanceDimension(right.startSketchPoint, right.endSketchPoint,
                                      do.VerticalDimensionOrientation, P(w / 2 + 0.5, 0, 0))
    d_en.parameter.expression = "Kutu_En"
    d_boy.parameter.expression = "Kutu_Boy"
    ev["dim_expressions"] = {"Kutu_En": d_en.parameter.expression, "Kutu_Boy": d_boy.parameter.expression}
    ev["constraints"] = [_short_type(gc.item(i)) for i in range(gc.count)]
    ev["fully_constrained"] = sk.isFullyConstrained
    ev["steps"].append("dimensions_bound")
    if not sk.isFullyConstrained:
        raise AssertionError("sketch is not fully constrained; stopping before extrude")

    ext = root.features.extrudeFeatures.addSimple(
        sk.profiles.item(0), vi.createByString("Kutu_Yukseklik"),
        adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    if ext is None:
        raise AssertionError("extrude returned None")
    ext.name = FEATURE_NAME
    ext.bodies.item(0).name = BODY_NAME
    ev["extrude_expression"] = adsk.fusion.DistanceExtentDefinition.cast(ext.extentOne).distance.expression
    ev["steps"].append("extrude")

    design.computeAll()
    tl = session.timeline_health(design)
    ev["timeline"] = tl
    ev["dependents"] = {n: p.dependentParameters.count for n, p in params.items()}
    ev["body_names"] = [root.bRepBodies.item(i).name for i in range(root.bRepBodies.count)]
    checks = {
        "fully_constrained": ev["fully_constrained"],
        "timeline_names": [t["name"] for t in tl] == [SKETCH_NAME, FEATURE_NAME],
        "timeline_healthy": session.all_healthy(tl),
        "dim_expressions": ev["dim_expressions"] == {"Kutu_En": "Kutu_En", "Kutu_Boy": "Kutu_Boy"},
        "extrude_expression": ev["extrude_expression"] == "Kutu_Yukseklik",
        "every_param_used": all(c >= 1 for c in ev["dependents"].values()),
        "single_named_body": ev["body_names"] == [BODY_NAME],
    }
    ev["checks"] = checks
    failed = [k for k, ok in checks.items() if not ok]
    if failed:
        raise AssertionError(f"checks failed: {failed}")
    return checks


def run_job(ctx):
    ev = ctx.evidence
    ev["steps"] = []
    docs_before = ctx.app.documents.count
    doc, design = session.new_owned_design(ctx, DOC_KEY)
    ev["steps"].append("owned_doc")
    try:
        checks = _build(ctx, design, ev)
    except Exception:
        ev["doc_closed_after_failure"] = session.close_owned(ctx, DOC_KEY)
        raise
    ev["documents_before_after"] = [docs_before, ctx.app.documents.count]
    return {"passed": True, "checks": checks, "timeline": [t["name"] for t in ev["timeline"]],
            "owned_docs": sorted(ctx.state["owned_docs"])}
