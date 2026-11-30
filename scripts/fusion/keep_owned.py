"""Leave the bridge's document of a part open as the kept one (11-29, user: the last built part stays open; the next
keep-last build closes it only if the user did not change it, session.release_kept).

args: key  required, the owned key (part name)
Only documents in ctx.state["owned_docs"] are touched.
"""
from fusion import session


def run_job(ctx):
    key = ctx.args["key"]
    kept = session.keep(ctx, key)
    return {"kept": kept, "owned": sorted(ctx.state["owned_docs"])}
