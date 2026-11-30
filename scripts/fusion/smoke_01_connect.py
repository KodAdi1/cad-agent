"""Step 0.5 — Smoke test 1: bridge round trip and environment. Read only; touches no document."""
import sys

from fusion import session


def run_job(ctx):
    ev = ctx.evidence
    before = ctx.app.documents.count
    ev.update(session.env_info(ctx.app))
    ev["fusion_python"] = sys.version.split()[0]
    ev["owned_docs"] = sorted(ctx.state["owned_docs"])
    ev["warnings"] = []
    if ev["language"] != "EnglishLanguage":
        ev["warnings"].append(f"Fusion UI language is {ev['language']}, expected English")
    after = ctx.app.documents.count
    ev["documents_before_after"] = [before, after]
    if before != after:
        raise AssertionError(f"document count changed: {before} -> {after}")
    return {"passed": True, "fusion_version": ev["fusion_version"], "language": ev["language"],
            "orientation": ev["orientation"], "warnings": ev["warnings"]}
