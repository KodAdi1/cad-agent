"""Fusion session helpers. Runs inside Fusion (needs adsk).

Only documents created by new_owned_design() are ever modified or closed.
They are tracked in ctx.state["owned_docs"] (lives as long as the CadAgentBridge add-in).
"""
import adsk.core
import adsk.fusion


def enum_name(enum_cls, value):
    for k in dir(enum_cls):
        if not k.startswith("_") and getattr(enum_cls, k) == value:
            return k
    return value


def env_info(app):
    gp = app.preferences.generalPreferences
    return {
        "fusion_version": app.version,
        "language": enum_name(adsk.core.UserLanguages, gp.userLanguage),
        "orientation": enum_name(adsk.core.DefaultModelingOrientations, gp.defaultModelingOrientation),
        "documents_open": app.documents.count,
    }


def _design_of(doc):
    return adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))


def new_owned_design(ctx, key):
    """New parametric mm design registered as owned_docs[key].
    A previous owned document with the same key is closed without saving (it is ours; we rebuild from scratch);
    if it is the kept one (11-29), only while the user has not changed it (release_kept)."""
    owned = ctx.state["owned_docs"]
    kept = ctx.state.get("kept")
    if kept and kept["key"] == key:
        release_kept(ctx)
    old = owned.pop(key, None)
    if old is not None and old.isValid:
        old.close(False)  # never close(True): it opens a modal save prompt
        ctx.log(f"closed previous owned document {key!r}")
    doc = ctx.app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    # Unsaved documents can be named (probe_04): the tab shows the part instead of "Untitled(n)".
    # The root component keeps "(Unsaved)" until a save, which we never do (local export only).
    doc.name = key
    design = _design_of(doc)
    design.designType = adsk.fusion.DesignTypes.ParametricDesignType
    design.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
    owned[key] = doc
    return doc, design


def get_owned(ctx, key):
    doc = ctx.state["owned_docs"].get(key)
    if doc is None or not doc.isValid:
        raise RuntimeError(f"no owned document {key!r} (was the add-in restarted?); run its build job first")
    return doc, _design_of(doc)


def close_owned(ctx, key):
    doc = ctx.state["owned_docs"].pop(key, None)
    if doc is not None and doc.isValid:
        return doc.close(False)
    return False


# -- 11-29 (user): the last built part stays open; the next build closes it only if the user did not change it ----
def fingerprint(design):
    """What a user edit changes: timeline length and marker, every parameter's expression, the body count.
    (An appearance-only change is not seen; such a document is closed, its f3d / STEP are already exported.)"""
    tl, params = design.timeline, design.allParameters
    exprs = sorted([params.item(i).name, params.item(i).expression] for i in range(params.count))
    return [tl.count, tl.markerPosition, design.rootComponent.bRepBodies.count, exprs]


def keep(ctx, key):
    """Leave owned_docs[key] open as the kept document (the one the next keep-last build releases)."""
    doc = ctx.state["owned_docs"].get(key)
    if doc is None or not doc.isValid:
        return None
    if ctx.state.get("kept") and ctx.state["kept"]["key"] != key:
        release_kept(ctx)
    ctx.state["kept"] = {"key": key, "doc": doc, "fingerprint": fingerprint(_design_of(doc))}
    return key


def release_kept(ctx):
    """The kept document: closed unsaved if unchanged ("closed"); changed by the user -> left open and forgotten,
    never touched again ("handed_over"); already closed by the user ("gone"); none (None)."""
    kept = ctx.state.pop("kept", None)
    if not kept:
        return None
    owned, doc, key = ctx.state["owned_docs"], kept["doc"], kept["key"]
    if owned.get(key) is doc:
        owned.pop(key)
    if doc is None or not doc.isValid:
        return "gone"
    if fingerprint(_design_of(doc)) == kept["fingerprint"]:
        doc.close(False)
        ctx.log(f"closed the kept document {key!r} (unchanged)")
        return "closed"
    ctx.log(f"the kept document {key!r} was changed by the user: left open, no longer ours")
    return "handed_over"


def ground_plane(app, root):
    """Returns (plane, axes). axes maps sketch/model directions as model axis indices (0=X, 1=Y, 2=Z).
    Verified in probe_01_api: XZ plane normal +Y, sketch X = +X, sketch Y = -Z; XY plane normal +Z."""
    orient = app.preferences.generalPreferences.defaultModelingOrientation
    if orient == adsk.core.DefaultModelingOrientations.ZUpModelingOrientation:
        return root.xYConstructionPlane, {"plane": "XY", "sketch_x": 0, "sketch_y": 1, "up": 2}
    return root.xZConstructionPlane, {"plane": "XZ", "sketch_x": 0, "sketch_y": 2, "up": 1}


def timeline_health(design):
    tl = design.timeline
    items = []
    for i in range(tl.count):
        t = tl.item(i)
        items.append({
            "name": t.name,
            "health": enum_name(adsk.fusion.FeatureHealthStates, t.healthState),
            "message": t.errorOrWarningMessage,
        })
    return items


def all_healthy(items):
    return all(t["health"] == "HealthyFeatureHealthState" for t in items)
