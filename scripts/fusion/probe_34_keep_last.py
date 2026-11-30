"""Fusion probe 34 (11-29, user: the last built part stays open): plays the user between keep-last builds.
step=list     open document names, owned keys, the kept key, its fingerprint read twice (must be equal)
step=touch    changes the kept document's first user parameter (+1), as a user edit would; the document is
              remembered in state["probe34"] so cleanup can close it; fingerprint before / after (must differ)
step=cleanup  closes the probe's touched documents (unsaved) and the kept / owned documents of the given keys
Usage: .venv/Scripts/python.exe scripts/fusion_run.py probe_34_keep_last --arg step=list
"""
import adsk.fusion

from fusion import session


def _names(app):
    return [app.documents.item(i).name for i in range(app.documents.count)]


def _touched(ctx):
    docs = ctx.state.get("probe34") or []
    ctx.state["probe34"] = docs if isinstance(docs, list) else [docs]
    return ctx.state["probe34"]


def _kept_design(ctx):
    kept = ctx.state.get("kept")
    if not kept or not kept["doc"].isValid:
        return None, None
    return kept, adsk.fusion.Design.cast(kept["doc"].products.itemByProductType("DesignProductType"))


def run_job(ctx):
    step = ctx.args.get("step", "list")
    out = {"step": step}
    kept, design = _kept_design(ctx)
    if step == "list":
        out["kept"] = kept["key"] if kept else None
        if design:
            a, b = session.fingerprint(design), session.fingerprint(design)
            out["fingerprint_stable"] = a == b
            out["fingerprint_equals_recorded"] = a == kept["fingerprint"]
    elif step == "touch":
        if not design:
            raise RuntimeError("bırakılmış (kept) belge yok")
        before = session.fingerprint(design)
        p = design.userParameters.item(0)
        out["parameter"] = [p.name, p.expression]
        p.expression = f"{p.expression} + 1"
        out["fingerprint_changed"] = session.fingerprint(design) != before
        _touched(ctx).append(kept["doc"])
    elif step == "cleanup":
        docs = _touched(ctx)
        ctx.state.pop("probe34")
        out["touched_closed"] = [bool(d.isValid and d.close(False)) for d in docs]
        for key in [k for k in ctx.args.get("keys", "").split(",") if k]:
            if ctx.state.get("kept", {}).get("key") == key:
                ctx.state.pop("kept")
            out[f"closed_{key}"] = session.close_owned(ctx, key)
    out["open"] = _names(ctx.app)
    out["owned"] = sorted(ctx.state["owned_docs"])
    return out
