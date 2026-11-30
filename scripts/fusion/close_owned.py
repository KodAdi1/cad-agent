"""Close the bridge's own documents without saving (they are rebuilt from the spec; local f3d exports exist).

args: keep  comma-separated owned keys to leave open (e.g. "L_Braket"), optional
      only  close just this owned key (build_part closes its document after the run, 11-28)
Only documents in ctx.state["owned_docs"] are touched. Other open documents (the user's, or ours from before
an add-in restart, which the bridge no longer knows) are only listed.
"""
from fusion import session


def _open_names(app):
    return [app.documents.item(i).name for i in range(app.documents.count)]


def run_job(ctx):
    keep = {k.strip() for k in ctx.args.get("keep", "").split(",") if k.strip()}
    owned = ctx.state["owned_docs"]
    only = ctx.args.get("only")
    if only:
        keep |= {k for k in owned if k != only}
    before = _open_names(ctx.app)
    closed, kept, invalid = [], [], []
    for key in list(owned):
        doc = owned[key]
        if doc is None or not doc.isValid:
            owned.pop(key, None)
            invalid.append(key)
        elif key in keep:
            kept.append(key)
        else:
            closed.append({"key": key, "name": doc.name, "closed": session.close_owned(ctx, key)})
    after = _open_names(ctx.app)
    return {"open_before": before, "closed": closed, "kept": kept, "already_gone": invalid,
            "open_after": after, "not_ours_or_unknown": len(after) - len(kept)}
