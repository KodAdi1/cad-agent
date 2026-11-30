"""Spec solid features -> SolidWorks features (probe_06..09, 11-22). Each function selects what the API needs,
creates the feature and returns it with the dimensions to bind: (feature, [(name prefix, rhs, expected[, unit])],
{name prefix: (cad default role, default SI value or None = any)}); unit 'mm' (default) or 'adet'.

Directions (probe_08): FeatureExtrusion3 Dir=False extrudes ALONG the sketch normal, FeatureCut4 Dir=False cuts
AGAINST it (Flip of both = flip the side to cut, never used). Hole Wizard (probe_09): on a plane RevDir=False drills
along the plane normal; on a face RevDir=False drills into the material (against the outward normal).
Dimension names (probe_07/08/09): extrude/cut/revolve/fillet D1; chamfer distance-distance D1 + D3; linear pattern
D1 count1, D2 count2, D3 spacing1, D4 spacing2; circular pattern D1 count, D3 total angle; Hole Wizard profile
sketch 'Thru Hole Dia.' / 'Thru Hole Depth'.
Marks: revolve axis 16; linear pattern direction 1 / 2, seeds 4; circular pattern axis 1, seeds 4; mirror plane 2,
seeds 1.
"""
import math

import pythoncom
from win32com.client import VARIANT

from specs import geometry as g
from sw import com, constants, measure, session, units
from sw import expr as swx

C = constants.SW
M = units.mm_to_m
EDGE_TOL_MM = 0.01
EMPTY_R8 = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [])
AXIS_PLANES = {"X": ("XY", "XZ"), "Y": ("XY", "YZ"), "Z": ("XZ", "YZ")}
FULL_TURN = 2 * math.pi


class FeatureError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def along_sketch_normal(spec_direction, normal_sign):
    return ((spec_direction or "normal") == "normal") == (normal_sign > 0)


def _fm(model, *names):
    return com.flag(model.FeatureManager, *names)


def extrude(model, f, sketch_feat, normal_sign, ev, face=None, face_side=None):
    """Boss (new_body / join) or cut; distance one way, symmetric (total), through_all (cut only); 1.4 to_face: up to
    the given face (selected with mark 1 after the sketch, swEndCondUpToSurface, probe_13), side 'normal' / 'reverse'
    from where the face point lies."""
    ext = f["extent"]
    along = along_sketch_normal(face_side if ext["type"] == "to_face" else ext.get("direction"), normal_sign)
    is_cut = f["operation"] == "cut"
    if ext["type"] == "two_sides":
        return _two_sides(model, f, sketch_feat, normal_sign, ev)
    taper = ev(f["taper_angle"]) if "taper_angle" in f else None   # 1.6 (probe_20/21): Ddir1 True = grows, D3
    if ext["type"] == "to_face" and face is not None:
        end, depth = C["swEndCondUpToSurface"], 0.0
    elif ext["type"] == "distance":
        end, depth = C["swEndCondBlind"], M(ev(ext["distance"]))
    elif ext["type"] == "symmetric":
        end, depth = C["swEndCondMidPlane"], M(ev(ext["distance"]))
    elif ext["type"] == "through_all" and is_cut:
        end, depth = C["swEndCondThroughAll"], 0.0
    else:
        raise FeatureError("E_EXTENT", f"{f['id']}: desteklenmeyen extent {ext['type']} ({f['operation']})")
    model.ClearSelection2(True)
    sketch_feat.Select2(False, 0)
    if end == C["swEndCondUpToSurface"]:
        session.select(face, True, 1, model)
    dchk = taper is not None
    grow = bool(taper and taper > 0)
    dang = math.radians(abs(taper)) if dchk else 0.0
    if is_cut:
        feat = _fm(model, "FeatureCut4").FeatureCut4(
            True, False, along, end, 0, depth, 0.0, dchk, False, grow, False, dang, 0.0, False, False, False, False,
            False, True, True, True, True, False, C["swStartSketchPlane"], 0.0, False, False)
    else:
        feat = _fm(model, "FeatureExtrusion3").FeatureExtrusion3(
            True, False, not along, end, 0, depth, 0.0, dchk, False, grow, False, dang, 0.0, False, False, False,
            False, f["operation"] == "join", True, True, C["swStartSketchPlane"], 0.0, False)
    binds = [] if end in (C["swEndCondThroughAll"], C["swEndCondUpToSurface"]) else \
        [("D1@", swx.to_sw(ext["distance"]), units.m_to_mm(depth))]
    if dchk:
        binds.append(("D3@", swx.magnitude(f["taper_angle"], taper), abs(taper), "deg"))
    return feat, binds, {}


def _two_sides(model, f, sketch_feat, normal_sign, ev):
    """1.6 (probe_20/21): Sd False, D1 along the sketch normal (Dir False), D2 the other way; the spec's distance is
    along the SPEC normal, so the two swap when the sketch normal points against it."""
    ext = f["extent"]
    along, against = (ext["distance"], ext["distance2"]) if normal_sign > 0 else (ext["distance2"], ext["distance"])
    d1, d2 = ev(along), ev(against)
    model.ClearSelection2(True)
    sketch_feat.Select2(False, 0)
    feat = _fm(model, "FeatureExtrusion3").FeatureExtrusion3(
        False, False, False, C["swEndCondBlind"], C["swEndCondBlind"], M(d1), M(d2), False, False, False, False, 0.0,
        0.0, False, False, False, False, f["operation"] == "join", True, True, C["swStartSketchPlane"], 0.0, False)
    return feat, [("D1@", swx.to_sw(along), d1), ("D2@", swx.to_sw(against), d2)], {}


def sweep(model, f, profile_feat, path_feat):
    """1.6 (probe_20): profile sketch mark 1, path sketch mark 4; InsertProtrusionSwept4 / InsertCutSwept5. No
    dimensions of its own (the sketches carry them)."""
    model.ClearSelection2(True)
    for feat, mark in ((profile_feat, 1), (path_feat, 4)):
        data = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
        data.Mark = mark
        com.flag(feat, "Select4").Select4(True, data)
    if f["operation"] == "cut":
        out = _fm(model, "InsertCutSwept5").InsertCutSwept5(
            False, False, 0, False, False, 0, 0, False, 0.0, 0.0, 0, 0, True, True, 0.0, True, False, True, False,
            False, 0.0, 0)
    else:
        out = _fm(model, "InsertProtrusionSwept4").InsertProtrusionSwept4(
            False, False, 0, False, False, 0, 0, False, 0.0, 0.0, 0, 0, f["operation"] == "join", True, True, 0.0,
            True, False, 0.0, 0)
    return out, [], {}


def draft(model, f, faces, plane, ev):
    """1.6 (probe_20/21): neutral plane mark 1, faces mark 2, InsertMultiFaceDraft; FlipDir False narrows the drafted
    outer walls going along the plane's normal (Front +Z, Top +Y, Right +X = the spec frames' normals); the spec's
    positive angle narrows them going along `pull`. D1 = angle."""
    a = ev(f["angle"])
    flip = (g.dot(plane.spec_normal, g.AXIS_VEC[f["pull"]]) < 0) != (a < 0)
    model.ClearSelection2(True)
    plane.select(model, False, 1)
    for face in faces:
        data = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
        data.Mark = 2
        com.flag(face, "Select4").Select4(True, data)
    feat = _fm(model, "InsertMultiFaceDraft").InsertMultiFaceDraft(math.radians(abs(a)), flip, False, 0, False, False)
    return feat, [("D1@", swx.magnitude(f["angle"], a), abs(a), "deg")], {}


def rib(model, f, sketch_feat, ev, reverse):
    """1.6 (probe_20/21): two-sided rib in the sketch plane; InsertRib returns no feature (the last feature is the
    Rib) and a wrong material side adds nothing without an error (the builder checks the volume). D1 = thickness."""
    t = ev(f["thickness"])
    model.ClearSelection2(True)
    sketch_feat.Select2(False, 0)
    _fm(model, "InsertRib").InsertRib(True, False, M(t), 0, reverse, False, False, 0.0, False, False)
    feat = session.last_feature(model)
    if feat.GetTypeName2() != "Rib":
        return None, [], {}
    return feat, [("D1@", swx.to_sw(f["thickness"]), t)], {}


def thin_extrude(model, f, sketch_feat, normal_sign, ev, wall_type, face=None, face_side=None):
    """1.5 thin boss (new_body / join; probe_14, probe_17). FeatureExtrusionThin2 builds the wall one way (closed
    profile: outside whatever the drawing direction; open chain: right of travel in the sketch frame); RevThinDir has
    no effect, so another wall type (swThinWallOppDirection / MidPlane) is set through the feature definition.
    Dimensions: D1 depth, D5 thickness."""
    ext = f["extent"]
    along = along_sketch_normal(face_side if ext["type"] == "to_face" else ext.get("direction"), normal_sign)
    if ext["type"] == "to_face" and face is not None:
        end, depth = C["swEndCondUpToSurface"], 0.0
    elif ext["type"] in ("distance", "symmetric"):
        end = C["swEndCondBlind"] if ext["type"] == "distance" else C["swEndCondMidPlane"]
        depth = M(ev(ext["distance"]))
    else:
        raise FeatureError("E_EXTENT", f"{f['id']}: ince extrude için desteklenmeyen extent {ext['type']}")
    t = ev(f["thin"]["thickness"])
    model.ClearSelection2(True)
    sketch_feat.Select2(False, 0)
    if end == C["swEndCondUpToSurface"]:
        session.select(face, True, 1, model)
    feat = _fm(model, "FeatureExtrusionThin2").FeatureExtrusionThin2(
        True, False, not along, end, 0, depth, 0.0, False, False, False, False, 0.0, 0.0, False, False, False, False,
        f["operation"] == "join", M(t), M(t), 0.0, False, False, False, 0.0, True, True, C["swStartSketchPlane"], 0.0,
        False)
    if feat is not None and wall_type != C["swThinWallOneDirection"]:
        feat = session.feature(feat)
        d = com.flag(feat, "GetDefinition").GetDefinition()
        com.flag(d, "AccessSelections", "ReleaseSelectionAccess")
        d.AccessSelections(model, com.NOTHING)
        d.ThinWallType = wall_type
        if not feat.ModifyDefinition(d, model, com.NOTHING):
            raise FeatureError("E_FEATURE_FAILED", f"{f['id']}: ince cidar tarafı değiştirilemedi (ThinWallType {wall_type})")
    binds = [("D5@", swx.to_sw(f["thin"]["thickness"]), t)]
    if end != C["swEndCondUpToSurface"]:
        binds.insert(0, ("D1@", swx.to_sw(ext["distance"]), units.m_to_mm(depth)))
    return feat, binds, {}


def loft(model, f, section_feats, picks=None):
    """1.2 / 1.3 (probe_24): the section sketches in order with mark 1, InsertProtrusionBlend2 / InsertCutBlend. Two
    sections give a ruled loft (as Fusion); a point end with ends tangent uses end matching type 1 (a dome, like
    Fusion's point tangent end); sharp / no condition 0."""
    model.ClearSelection2(True)
    ext = com.flag(model.Extension, "SelectByID2")
    for k, s in enumerate(section_feats):
        pick = (picks or [None] * len(section_feats))[k]
        if pick is not None:
            # A.2: the loft connector goes where a closed spline section is picked; picking every section at its
            # start point (top centre, as Fusion's sections start) keeps the loft from twisting (govde: -28 %)
            if ext.SelectByID2(s.Name, "SKETCH", *(M(c) for c in pick), True, 1, com.NOTHING, 0):
                continue
        data = com.flag(model.SelectionManager, "CreateSelectData").CreateSelectData()
        data.Mark = 1
        com.flag(s, "Select4").Select4(True, data)
    ends = f.get("ends", {})
    start = 1 if ends.get("start") == "tangent" else 0
    end = 1 if ends.get("end") == "tangent" else 0
    if f["operation"] == "cut":
        feat = _fm(model, "InsertCutBlend").InsertCutBlend(False, True, False, 1.0, start, end, False, 0.0, 0.0, 0,
                                                           True, True)
    else:
        feat = _fm(model, "InsertProtrusionBlend2").InsertProtrusionBlend2(
            False, True, False, 1.0, start, end, 1.0, 1.0, False, False, False, 0.0, 0.0, 0, f["operation"] == "join",
            True, True, 0)
    return feat, [], {}


def shell(model, f, faces, ev):
    """Shell inward by thickness; the selected faces are removed (open shell), none selected = closed shell
    (ModelDoc2.InsertFeatureShell, not on FeatureManager; probe_13). Returns the Shell feature."""
    t = ev(f["thickness"])
    model.ClearSelection2(True)
    for face in faces:
        session.select(face, True)
    com.flag(model, "InsertFeatureShell").InsertFeatureShell(M(t), False)
    feat = session.last_feature(model)
    if feat.GetTypeName2() != "Shell":
        raise FeatureError("E_FEATURE_FAILED", f"{f['id']}: kabuk oluşmadı (son feature {feat.GetTypeName2()})")
    return feat, [("D1@", swx.to_sw(f["thickness"]), t)], {}


def reference_axis(model, letter, name):
    """Reference axis through the origin along X / Y / Z: intersection of two origin planes (probe_07)."""
    a, b = AXIS_PLANES[letter]
    model.ClearSelection2(True)
    session.origin_plane(model, a).Select2(False, 0)
    session.origin_plane(model, b).Select2(True, 0)
    if not model.InsertAxis2(True):
        raise FeatureError("E_FEATURE_FAILED", f"{name}: referans eksen oluşturulamadı")
    ax = session.last_feature(model)
    if ax.GetTypeName2() != "RefAxis":
        raise FeatureError("E_FEATURE_FAILED", f"{name}: son feature RefAxis değil ({ax.GetTypeName2()})")
    ax.Name = name
    p = list(com.flag(ax.GetSpecificFeature2(), "GetRefAxisParams").GetRefAxisParams())
    d = [e - s for s, e in zip(p[0:3], p[3:6])]
    sign = math.copysign(1, d["XYZ".index(letter)])
    return ax, sign   # sign: +1 if the axis feature points along +letter (probe_08: depends on plane order)


def revolve(model, f, sketch_feat, axis, ev, thin_type=None):
    """axis = (reference axis feature, sign). 1.5 angle: positive = right hand about the spec's +axis; ReverseDir
    False turns right-handed about the AXIS FEATURE's direction on every sketch plane (probe_18), so it is reversed
    when that feature points along -axis. 1.5 thin (probe_14, probe_17): ThinType 0 = outside of a closed profile /
    right of travel of an open chain, 1 = the other side, 2 = mid; D1 angle, D3 thickness."""
    axis_feat, axis_sign = axis
    angle = ev(f["angle"]) if "angle" in f else None
    t = ev(f["thin"]["thickness"]) if thin_type is not None else 0.0
    model.ClearSelection2(True)
    sketch_feat.Select2(False, 0)
    axis_feat.Select2(True, 16)
    feat = _fm(model, "FeatureRevolve2").FeatureRevolve2(
        True, True, thin_type is not None, f["operation"] == "cut", angle is not None and axis_sign < 0, False,
        C["swEndCondBlind"], 0, FULL_TURN if angle is None else math.radians(angle), 0.0, False, False, 0.0, 0.0,
        thin_type or 0, M(t), M(t), f["operation"] != "new_body", True, True)
    binds = [] if angle is None else [("D1@", swx.to_sw(f["angle"]), angle, "deg")]
    if thin_type is not None:
        binds.append(("D3@", swx.to_sw(f["thin"]["thickness"]), t))
    return feat, binds, {} if angle is not None else {"D1@": ("RevolveAngle", FULL_TURN)}


def hole_wizard_size(f, diameter_mm):
    """(fastener table, size string) for a STANDARD hole (spec `standard`), else None (the builder cuts a circle).
    Hole Wizard accepts only sizes of the chosen table (probe_10: drill size 'Ø40' -> None): ISO screw clearance
    'M8' with the normal fit gives the ISO 273 normal diameters (M6 6.6, M8 9, M10 11); other fits use the drill size."""
    std = f.get("standard")
    if not std:
        return None
    if std.get("fit") == "clearance_normal":
        return C["swStandardISOScrewClearances"], std["designation"]
    return C["swStandardISODrillSizes"], f"Ø{diameter_mm:g}"


def hole_wizard_kind(f, diameter_mm):
    """(hole type, fastener table, size) for Hole Wizard, or None: a plain through-all hole without a standard is a
    cut. Counterbore / countersink / blind holes start from any table size and get the spec values through their
    profile-sketch dimensions afterwards (probe_14: non-standard values hold on rebuild)."""
    if f.get("countersink"):
        return C["swWzdCounterSink"], C["swStandardISOCTSKFlatHead"], "M8"
    if f.get("counterbore"):
        return C["swWzdCounterBore"], C["swStandardISOSocketHeadCap"], "M8"
    size = hole_wizard_size(f, diameter_mm)
    if size is not None:
        return (C["swWzdHole"],) + size
    if f["depth"]["type"] == "blind":
        return C["swWzdHole"], C["swStandardISODrillSizes"], "Ø10.0"
    return None


# profile-sketch dimension names of Hole Wizard holes (probe_14): spec role -> names, the first one present is used
HOLE_DIMS = {"diameter": ("Thru Hole Dia.", "Hole Dia."), "depth": ("Hole Depth",), "tip": ("Drill Angle",),
             "cb_diameter": ("C'Bore Dia.",), "cb_depth": ("C'Bore Depth",),
             "cs_diameter": ("Near C'Sink Dia.",), "cs_angle": ("Near C'Sink Angle",)}
TIP_DEFAULT_DEG = 118.0


def hole_wizard(model, f, plane, diameter_mm, kind, ev):
    """Hole Wizard hole of kind = hole_wizard_kind(); the plane (face or plane feature) is selected first; positions
    are set afterwards in the placement sub-sketch (builder)."""
    along = (f["direction"] or "normal") == "normal"
    # on a face RevDir False drills into the material = against its OUTWARD normal (probe_09); a face found in a
    # plane may face the other way than the spec normal (outward_sign -1, A.1)
    rev_dir = (along == (getattr(plane, "outward_sign", 1) > 0)) if plane.kind == "face" else not along
    blind = f["depth"]["type"] == "blind"
    depth = M(ev(f["depth"]["depth"])) if blind else 0.0
    plane.select(model)
    gtype, fastener, ssize = kind
    return _fm(model, "HoleWizard5").HoleWizard5(
        gtype, C["swStandardISO"], fastener, ssize, C["swEndCondBlind"] if blind else C["swEndCondThroughAll"],
        M(diameter_mm), depth, depth, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, "", rev_dir, True,
        True, True, True, False)


def hole_binds(f, names, ev):
    """[(dimension name, rhs, expected[, unit])] of the profile sketch for the spec hole, and {name: (role, SI default)}
    for the dimensions left at a CAD default. names: the profile sketch's dimension names."""
    def find(role):
        for prefix in HOLE_DIMS[role]:
            hit = next((n for n in names if n.startswith(prefix + "@")), None)
            if hit:
                return hit
        raise FeatureError("E_SW_HOLE", f"{f['id']}: Hole Wizard ölçüsü yok: {HOLE_DIMS[role]} (var: {sorted(names)})")
    binds = [(find("diameter"), swx.to_sw(f["diameter"]), ev(f["diameter"]))]
    defaults = {}
    if f["depth"]["type"] == "blind":
        binds.append((find("depth"), swx.to_sw(f["depth"]["depth"]), ev(f["depth"]["depth"])))
        tip = f["depth"].get("tip_angle")
        if tip is not None:
            binds.append((find("tip"), swx.to_sw(tip), ev(tip), "deg"))
        else:
            defaults[find("tip")] = ("HoleTipAngle", math.radians(TIP_DEFAULT_DEG))
    else:
        through = next((n for n in names if n.startswith("Thru Hole Depth@")), None)
        if through:
            defaults[through] = ("HoleThroughDepth", None)
    if f.get("counterbore"):
        cb = f["counterbore"]
        binds += [(find("cb_diameter"), swx.to_sw(cb["diameter"]), ev(cb["diameter"])),
                  (find("cb_depth"), swx.to_sw(cb["depth"]), ev(cb["depth"]))]
    if f.get("countersink"):
        cs = f["countersink"]
        binds += [(find("cs_diameter"), swx.to_sw(cs["diameter"]), ev(cs["diameter"])),
                  (find("cs_angle"), swx.to_sw(cs["angle"]), ev(cs["angle"]), "deg")]
    return binds, defaults


def sub_features(feat):
    out, sub = [], com.flag(feat, "GetFirstSubFeature").GetFirstSubFeature()
    while sub is not None:
        sub = session.feature(com.flag(sub, "GetNextSubFeature"))
        out.append(sub)
        sub = sub.GetNextSubFeature()
    return out


def _flip(axis_sign, signed):
    """True if the pattern must run against the reference axis feature to go toward the spec's signed axis."""
    return (axis_sign > 0) != (signed[0] == "+")


def pattern_rectangular(model, f, seeds, axis, ev):
    """axis(letter) -> (axis feature, sign); ev(expr) -> number. Axes are resolved BEFORE selecting: creating a
    reference axis selects planes and drops the selection (probe_10)."""
    a1, s1 = axis(f["dir1"]["axis"][1])
    d2 = f.get("dir2")
    if d2:
        a2, s2 = axis(d2["axis"][1])
    model.ClearSelection2(True)
    a1.Select2(False, 1)
    if d2:
        a2.Select2(True, 2)
    for s in seeds:
        s.Select2(True, 4)
    n1, sp1 = ev(f["dir1"]["count"]), ev(f["dir1"]["spacing"])
    n2, sp2 = (ev(d2["count"]), ev(d2["spacing"])) if d2 else (1, 0.0)
    feat = _fm(model, "FeatureLinearPattern5").FeatureLinearPattern5(
        int(round(n1)), M(sp1), int(round(n2)), M(sp2), _flip(s1, f["dir1"]["axis"]),
        _flip(s2, d2["axis"]) if d2 else False, "", "", False, False, False, False, False, False, False, False,
        False, False, 0.0, 0.0, False, False)
    binds = [("D1@", swx.to_sw(f["dir1"]["count"]), n1, "adet"), ("D3@", swx.to_sw(f["dir1"]["spacing"]), sp1)]
    if d2:
        binds += [("D2@", swx.to_sw(d2["count"]), n2, "adet"), ("D4@", swx.to_sw(d2["spacing"]), sp2)]
    return feat, binds, {}


def pattern_circular(model, f, seeds, axis, ev):
    """1.5 angle: count copies equally spaced over the angle, first and last at its ends, right hand about the spec's
    +axis; Flip False runs right-handed about the axis feature's direction (probe_14), so flip when it points along
    -axis. D1 count, D3 total angle."""
    ax, sign = axis(f["axis"])
    angle = ev(f["angle"]) if "angle" in f else None
    model.ClearSelection2(True)
    ax.Select2(False, 1)
    for s in seeds:
        s.Select2(True, 4)
    n = ev(f["count"])
    feat = _fm(model, "FeatureCircularPattern5").FeatureCircularPattern5(
        int(round(n)), FULL_TURN if angle is None else math.radians(angle), angle is not None and sign < 0, "", False,
        True, False, False, False, False, 1, 0.0, "", False)
    binds = [("D1@", swx.to_sw(f["count"]), n, "adet")]
    if angle is None:
        return feat, binds, {"D3@": ("PatternTotalAngle", FULL_TURN)}
    return feat, binds + [("D3@", swx.to_sw(f["angle"]), angle, "deg")], {}


def mirror(model, seeds, plane_feat):
    model.ClearSelection2(True)
    plane_feat.Select2(False, 2)
    for s in seeds:
        s.Select2(True, 1)
    return _fm(model, "InsertMirrorFeature2").InsertMirrorFeature2(False, False, False, False, 0), [], {}


def edges_by_points(model, points_mm, expect_count, feature_id):
    """Spec edge selection: every point lies within 0.01 mm of exactly one edge (IEdge.GetClosestPointOn); the
    distinct edges must number expect_count. Selects them and returns the info list."""
    edges = [com.flag(e, "GetClosestPointOn", "Select4", "GetCurve")
             for e in com.flag(measure.bodies(model)[0], "GetEdges").GetEdges() or []]
    chosen = {}
    for pt in points_mm:
        hits = []
        for i, e in enumerate(edges):
            q = e.GetClosestPointOn(*(M(c) for c in pt))
            if q and math.dist([units.m_to_mm(c) for c in q[:3]], pt) <= EDGE_TOL_MM:
                hits.append(i)
        if len(hits) != 1:
            raise FeatureError("E_EDGE_SELECT", f"{feature_id}: nokta {pt} mm {len(hits)} kenar buldu, 1 bekleniyor")
        chosen.setdefault(hits[0], pt)
    if len(chosen) != expect_count:
        raise FeatureError("E_EDGE_COUNT", f"{feature_id}: {len(chosen)} farklı kenar seçildi, expect_count {expect_count}")
    model.ClearSelection2(True)
    info = []
    for i, pt in chosen.items():
        edges[i].Select4(True, com.NOTHING)
        curve = com.flag(edges[i].GetCurve(), "IsLine", "IsCircle")
        info.append({"point_mm": pt, "curve": "line" if curve.IsLine() else "circle" if curve.IsCircle() else "other"})
    return info


def fillet(model, f, ev):
    r = ev(f["radius"])
    feat = _fm(model, "FeatureFillet3").FeatureFillet3(
        C["swFeatureFilletPropagate"] | C["swFeatureFilletUniformRadius"], M(r), 0.0, 0.0, C["swConstRadiusFillet"],
        C["swFilletOverFlowType_Default"], C["swFeatureFilletCircular"], EMPTY_R8, EMPTY_R8, EMPTY_R8, EMPTY_R8,
        EMPTY_R8, EMPTY_R8, EMPTY_R8)
    return feat, [("D1@", swx.to_sw(f["radius"]), r)], {}


def chamfer(model, f, ev):
    """Equal distance as distance-distance with both distances bound (swChamferEqualDistance builds nothing,
    probe_08/09)."""
    d = ev(f["distance"])
    feat = _fm(model, "InsertFeatureChamfer").InsertFeatureChamfer(
        C["swFeatureChamferTangentPropagation"], C["swChamferDistanceDistance"], M(d), 0.0, M(d), 0.0, 0.0, 0.0)
    rhs = swx.to_sw(f["distance"])
    return feat, [("D1@", rhs, d), ("D3@", rhs, d)], {}
