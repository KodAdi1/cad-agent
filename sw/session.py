"""Own SolidWorks part documents and the model-level helpers the builder uses (probe_06, 11-22).

- A part document is created from the user's default template and closed only by its own title.
- Default planes are found by RefPlane order (1 Front, 2 Top, 3 Right); the template's plane names are Turkish.
- The model origin point = the only sketch point of the OriginProfileFeature's sketch; dimensions and relations
  to it work from sketches on any plane or face (probe_06 B).
- Sketch coordinates: ISketch.ModelToSketchTransform (a PROPERTY: never flag it) through IMathUtility.
- Feature dimensions: GetFirstDisplayDimension / GetNextDisplayDimension -> IDimension.FullName 'D1@Feature@Doc'.
"""
import pythoncom
from win32com.client import VARIANT

from sw import com, connection, constants

MODEL_METHODS = ("GetTitle", "FirstFeature", "GetEquationMgr", "ClearSelection2", "ForceRebuild3", "AddDimension2",
                 "AddHorizontalDimension2", "AddVerticalDimension2", "SketchAddConstraints", "Parameter",
                 "FeatureByPositionReverse", "GetBodies2", "InsertAxis2", "EditRebuild3")
PLANE_ORDER = {"XY": 0, "XZ": 1, "YZ": 2}   # RefPlane index: Front, Top, Right


def connect():
    return com.flag(connection.connect(), "NewDocument", "GetUserPreferenceToggle", "SetUserPreferenceToggle",
                    "GetMathUtility", "CloseDoc", "GetExecutablePath", "GetUserPreferenceStringValue")


def new_part(sw):
    """New part from the user's default template, MMGS units. Returns (model, title)."""
    template = sw.GetUserPreferenceStringValue(constants.SW["swDefaultTemplatePart"])
    model = sw.NewDocument(template, 0, 0, 0)
    if model is None:
        raise RuntimeError(f"yeni parça belgesi açılamadı (şablon {template!r})")
    model = com.flag(model, *MODEL_METHODS)
    title = model.GetTitle()
    ext = com.flag(model.Extension, "SetUserPreferenceInteger", "GetUserPreferenceInteger", "GetWhatsWrongCount")
    ext.SetUserPreferenceInteger(constants.SW["swUnitSystem"], 0, constants.SW["swUnitSystem_MMGS"])
    if ext.GetUserPreferenceInteger(constants.SW["swUnitSystem"], 0) != constants.SW["swUnitSystem_MMGS"]:
        raise RuntimeError("belge birim sistemi MMGS yapılamadı")
    return model, title


def close_own(sw, title):
    """Close exactly the document we created (never CloseAllDocuments)."""
    sw.CloseDoc(title)


# -- 11-29 (user): the last built part stays open; the next build closes it only if the user did not change it ----
def fingerprint(model):
    """What a user edit changes: feature count, every equation (global variables), the file path and the dirty
    flag (after the export's SaveAs a saved document is clean; any later change, even an appearance, sets it)."""
    model = com.flag(model, "GetEquationMgr", "GetFeatureCount", "GetPathName", "GetSaveFlag")
    eq = com.flag(model.GetEquationMgr(), "GetCount")
    return [model.GetFeatureCount(), model.GetPathName(), bool(model.GetSaveFlag()),
            [eq.Equation(i) for i in range(eq.GetCount())]]


def open_by_title(sw, title):
    """The open document with this title, or None. probe_27 (11-30): GetOpenDocumentByName does not find an unsaved
    document by its title ('Part1'), so the open documents are walked instead."""
    for doc in com.flag(sw, "GetDocuments").GetDocuments() or []:
        doc = com.flag(doc, "GetTitle")
        if doc.GetTitle() == title:
            return doc
    return None


def release_kept(sw, kept):
    """kept = {"title", "fingerprint"} that the previous keep-last build recorded. The document is closed if it is
    still open and unchanged ("closed"); changed by the user -> left open, never touched ("handed_over"); not open
    any more ("gone")."""
    doc = open_by_title(sw, kept["title"])
    if doc is None:
        return "gone"
    if fingerprint(doc) != kept["fingerprint"]:
        return "handed_over"
    close_own(sw, kept["title"])
    return "closed"


def feature(f):
    return com.flag(f, "GetTypeName2", "GetNextFeature", "Select2", "GetSpecificFeature2",
                    "GetFirstDisplayDimension", "GetNextDisplayDimension", "GetErrorCode2")


def features(model):
    out, f = [], model.FirstFeature()
    while f is not None:
        f = feature(f)
        out.append(f)
        f = f.GetNextFeature()
    return out


def ref_planes(model):
    return [f for f in features(model) if f.GetTypeName2() == "RefPlane"]


def origin_plane(model, name):
    """Front / Top / Right by RefPlane order (names are not trusted)."""
    planes = ref_planes(model)
    if len(planes) < 3:
        raise RuntimeError(f"şablonda 3 varsayılan düzlem yok ({len(planes)})")
    return planes[PLANE_ORDER[name]]


def origin_point(model):
    of = next(f for f in features(model) if f.GetTypeName2() == "OriginProfileFeature")
    pts = list(com.flag(of.GetSpecificFeature2(), "GetSketchPoints2").GetSketchPoints2() or [])
    if len(pts) != 1:
        raise RuntimeError(f"orijin noktası bulunamadı ({len(pts)})")
    return pts[0]


def last_feature(model):
    return feature(model.FeatureByPositionReverse(0))


def math_point(sw, xyz):
    mu = com.flag(sw.GetMathUtility(), "CreatePoint")
    return com.flag(mu.CreatePoint(VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(c) for c in xyz])),
                    "MultiplyTransform")


def to_sketch(sw, sketch, xyz_m):
    """Model point (m) -> sketch coordinates (m) of the given sketch."""
    return list(math_point(sw, xyz_m).MultiplyTransform(sketch.ModelToSketchTransform).ArrayData)


def dimensions(feat):
    """[(IDimension, short name 'D1@Feature')] of a feature (sketch or solid feature)."""
    out = []
    dd = feat.GetFirstDisplayDimension()
    while dd is not None:
        d = com.flag(dd, "GetDimension2").GetDimension2(0)
        out.append((d, "@".join(d.FullName.split("@")[:2])))
        dd = feat.GetNextDisplayDimension(dd)
    return out


def select(obj, append=True, mark=0, model=None):
    """Select an entity (edge, face, sketch point/segment) with a selection mark."""
    obj = com.flag(obj, "Select4")
    if mark == 0 or model is None:
        return obj.Select4(append, com.NOTHING)
    data = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
    data.Mark = mark
    return obj.Select4(append, data)


def whats_wrong_count(model):
    return com.flag(model.Extension, "GetWhatsWrongCount").GetWhatsWrongCount()
