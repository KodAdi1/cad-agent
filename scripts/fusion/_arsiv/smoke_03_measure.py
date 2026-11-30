"""Step 0.7 — Smoke test 3: measure the owned "kutu" box (built by smoke_02_box). Read only."""
from fusion import measure, session

EXPECTED = {"en": 20.0, "boy": 30.0, "yukseklik": 10.0}  # mm, from the Faz 0 spec


def run_job(ctx):
    ev = ctx.evidence
    doc, design = session.get_owned(ctx, "kutu")
    root = design.rootComponent
    _, axes = session.ground_plane(ctx.app, root)
    body = measure.find_body(root, "Kutu_Govde")
    ev["axes"] = axes
    ev["rows"] = measure.box_rows(body, axes, EXPECTED["en"], EXPECTED["boy"], EXPECTED["yukseklik"])
    ev["bbox_mm"] = measure.bbox_mm(body)
    failed = [r["quantity"] for r in ev["rows"] if not r["ok"]]
    if failed:
        raise AssertionError(f"measurements out of tolerance: {failed}")
    return {"passed": True, "rows": ev["rows"]}
