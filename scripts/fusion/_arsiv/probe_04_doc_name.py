"""Step 2.9a — Can an unsaved document get a name without saving to the cloud? Runs inside Fusion.
Temporary document, closed unsaved at the end. Records every attempt; nothing is guessed."""
import adsk.core
import adsk.fusion


def run_job(ctx):
    app = ctx.app
    ev = ctx.evidence
    ev["docs_before"] = app.documents.count
    tries = ev["tries"] = {}
    doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    try:
        design = adsk.fusion.Design.cast(doc.products.itemByProductType("DesignProductType"))
        root = design.rootComponent
        tries["initial"] = {"doc.name": doc.name, "root.name": root.name, "isSaved": doc.isSaved}
        for label, fn in [("doc.name = 'Probe_Ad'", lambda: setattr(doc, "name", "Probe_Ad")),
                          ("root.name = 'Probe_Kok'", lambda: setattr(root, "name", "Probe_Kok"))]:
            try:
                fn()
                tries[label] = {"ok": True}
            except Exception as e:
                tries[label] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        tries["after"] = {"doc.name": doc.name, "root.name": root.name, "isSaved": doc.isSaved,
                          "isModified": doc.isModified}
        ev["doc_name_doc"] = " ".join((adsk.core.Document.name.__doc__ or "").split())[:400]
    finally:
        ev["close_result"] = doc.close(False)
        ev["docs_after"] = app.documents.count
    return {"tries": tries, "docs_before_after": [ev["docs_before"], ev["docs_after"]]}
