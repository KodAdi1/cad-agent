"""Step 0.8 — Smoke test 4: editability. Kutu_En 20 -> 25 mm -> measure -> restore (always) -> measure."""
from fusion import measure, session, units

EDITED_EN = 25.0
BOY, YUKSEKLIK, EN = 30.0, 10.0, 20.0


def _state(ctx, design, en):
    design.computeAll()
    root = design.rootComponent
    _, axes = session.ground_plane(ctx.app, root)
    body = measure.find_body(root, "Kutu_Govde")  # look up again after recompute
    tl = session.timeline_health(design)
    return {"rows": measure.box_rows(body, axes, en, BOY, YUKSEKLIK), "timeline_healthy": session.all_healthy(tl),
            "timeline": tl}


def run_job(ctx):
    ev = ctx.evidence
    doc, design = session.get_owned(ctx, "kutu")
    param = design.userParameters.itemByName("Kutu_En")
    original = param.expression
    ev["original_expression"] = original
    try:
        param.expression = units.mm_expr(EDITED_EN)
        ev["edited_expression"] = param.expression
        ev["edited"] = _state(ctx, design, EDITED_EN)
    finally:
        param.expression = original
    ev["restored_expression"] = param.expression
    ev["restored"] = _state(ctx, design, EN)
    checks = {
        "edited_measurements": measure.all_ok(ev["edited"]["rows"]),
        "edited_healthy": ev["edited"]["timeline_healthy"],
        "restored_expression": ev["restored_expression"] == original,
        "restored_measurements": measure.all_ok(ev["restored"]["rows"]),
        "restored_healthy": ev["restored"]["timeline_healthy"],
    }
    ev["checks"] = checks
    failed = [k for k, ok in checks.items() if not ok]
    if failed:
        raise AssertionError(f"checks failed: {failed}")
    return {"passed": True, "checks": checks}
