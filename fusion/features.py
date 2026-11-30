"""Spec solid features -> Fusion features. Runs inside Fusion.

Directions (probe_03): extrude PositiveExtentDirection = sketch normal. A spec direction refers to the
spec plane normal; the builder passes normal_sign = sketch normal . spec normal (+1 / -1).
"""
import adsk.core
import adsk.fusion

from fusion import expr as fx
from fusion import units

OPERATIONS = {
    "new_body": adsk.fusion.FeatureOperations.NewBodyFeatureOperation,
    "join": adsk.fusion.FeatureOperations.JoinFeatureOperation,
    "cut": adsk.fusion.FeatureOperations.CutFeatureOperation,
}
POSITIVE = adsk.fusion.ExtentDirections.PositiveExtentDirection
NEGATIVE = adsk.fusion.ExtentDirections.NegativeExtentDirection
EDGE_TOL_CM = units.mm_to_cm(0.01)  # spec length tolerance


class FeatureError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def value_input(expr):
    return adsk.core.ValueInput.createByString(fx.to_fusion(expr))


def along_sketch_normal(spec_direction, normal_sign):
    """True if the spec direction ('normal' / 'reverse', default 'normal') points along the sketch normal."""
    return ((spec_direction or "normal") == "normal") == (normal_sign > 0)


def sketch_profiles(sketch, feature_id, expected=1):
    """The sketch's profile, or all of them as a collection when it holds several separate fixed loops
    (part_spec 1.1 cutouts; probe_06). The count must be exactly what the spec drew."""
    if sketch.profiles.count != expected:
        raise FeatureError("E_PROFILE_COUNT",
                           f"{feature_id}: sketch {sketch.name} {sketch.profiles.count} profil içeriyor, {expected} bekleniyor")
    if expected == 1:
        return sketch.profiles.item(0)
    coll = adsk.core.ObjectCollection.create()
    for i in range(sketch.profiles.count):
        coll.add(sketch.profiles.item(i))
    return coll


# 1.5 thin extrude wall location (probe_27 E1): closed profile Side1 = inside, Side2 = outside. An open chain's
# Side1 does not follow the drawing direction: the builder checks the side on the body (THIN_OPEN_FIRST, then the other).
THIN_CLOSED = {"inside": adsk.fusion.ThinExtrudeWallLocation.Side1, "outside": adsk.fusion.ThinExtrudeWallLocation.Side2,
               "mid": adsk.fusion.ThinExtrudeWallLocation.Center}
THIN_OPEN = (adsk.fusion.ThinExtrudeWallLocation.Side1, adsk.fusion.ThinExtrudeWallLocation.Side2)


def extrude(root, f, sketch, normal_sign, profile_count=1, face=None, face_direction=None, profile=None,
            thin_location=None):
    """face / face_direction ('normal' | 'reverse', from where the face point lies): 1.4 to_face (probe_26 E5:
    ToEntityExtentDefinition works on planar and cylindrical faces). 1.5: profile = an open profile
    (root.createOpenProfile), thin_location = ThinExtrudeWallLocation for f["thin"]."""
    ext = f["extent"]
    prof = profile if profile is not None else sketch_profiles(sketch, f["id"], profile_count)
    ei = root.features.extrudeFeatures.createInput(prof, OPERATIONS[f["operation"]])
    if "thin" in f:
        ei.setThinExtrude(thin_location, value_input(f["thin"]["thickness"]))
    spec_direction = face_direction if ext["type"] == "to_face" else ext.get("direction")
    direction = POSITIVE if along_sketch_normal(spec_direction, normal_sign) else NEGATIVE
    # 1.6 taper (probe_29 E1): a positive taperAngle grows the profile along the extrusion, as in the spec
    taper = value_input(f["taper_angle"]) if "taper_angle" in f else value_input("0")
    if ext["type"] == "distance":
        ei.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(value_input(ext["distance"])), direction, taper)
    elif ext["type"] == "symmetric":
        ei.setSymmetricExtent(value_input(ext["distance"]), True, taper)  # True: distance is the full length
    elif ext["type"] == "two_sides":   # 1.6 (probe_29 E2): side one goes along the sketch normal
        along, against = (ext["distance"], ext["distance2"]) if normal_sign > 0 else (ext["distance2"], ext["distance"])
        ei.setTwoSidesExtent(adsk.fusion.DistanceExtentDefinition.create(value_input(along)),
                             adsk.fusion.DistanceExtentDefinition.create(value_input(against)))
    elif ext["type"] == "through_all":
        ei.setOneSideExtent(adsk.fusion.ThroughAllExtentDefinition.create(), direction)
    elif ext["type"] == "to_face" and face is not None:
        ei.setOneSideExtent(adsk.fusion.ToEntityExtentDefinition.create(face, False), direction)
    else:
        raise FeatureError("E_EXTENT", f"{f['id']}: bilinmeyen extent {ext['type']}")
    return root.features.extrudeFeatures.add(ei)


def sweep(root, f, profile_sketch, path_curves):
    """1.6 (probe_29 E4): the profile sketch's single profile along the open chain (createPath of its first curve,
    chained), perpendicular orientation."""
    path = root.features.createPath(path_curves[0], True)
    si = root.features.sweepFeatures.createInput(sketch_profiles(profile_sketch, f["id"]), path, OPERATIONS[f["operation"]])
    si.orientation = adsk.fusion.SweepOrientationTypes.PerpendicularOrientationType
    return root.features.sweepFeatures.add(si)


def draft(root, f, faces, neutral_entity, pull_vector):
    """1.6 (probe_29 E3): isDirectionFlipped False narrows the drafted outer walls going along the neutral plane's
    normal; the spec's positive angle narrows them going along `pull` -> flipped when pull is against the normal."""
    n = neutral_entity.geometry.normal
    flip = (n.x * pull_vector[0] + n.y * pull_vector[1] + n.z * pull_vector[2]) < 0
    di = root.features.draftFeatures.createInput(faces, neutral_entity, True)
    di.setSingleAngle(False, value_input(f["angle"]))
    di.isDirectionFlipped = flip
    return root.features.draftFeatures.add(di), flip


def rib(root, f, curves, body):
    """1.6 (probe_29 E5): ribFeatures.createInput(curves, thickness, target body); symmetric about the sketch plane,
    up to the next faces."""
    ri = root.features.ribFeatures.createInput(list(curves), value_input(f["thickness"]), body)
    return root.features.ribFeatures.add(ri)


def scale_sketch(root, sketch, base_point, factor_expr):
    """Uniform ScaleFeature on a sketch about base_point. probe_18: ValueInput.createByString keeps only the value
    of the factor, so the expression is written into the feature's parameter afterwards (else the scale does not
    follow the chord and the parameter is unbound)."""
    coll = adsk.core.ObjectCollection.create()
    coll.add(sketch)
    si = root.features.scaleFeatures.createInput(coll, base_point, value_input(factor_expr))
    sc = root.features.scaleFeatures.add(si)
    if sc is not None:
        sc.scaleFactor.expression = fx.to_fusion(factor_expr)
    return sc


def loft(root, f, sections):
    """Loft through sections in order; each is (sketch, point): the sketch's single profile, or a sketch point
    for a point end (1.3). Two profile sections: ruled (probe_12); more: smooth. ends: {"start"|"end": "sharp" |
    "tangent"} -> setPointSharpEndCondition / setPointTangentEndCondition(1.0) on that point section (probe_21)."""
    li = root.features.loftFeatures.createInput(OPERATIONS[f["operation"]])
    added = [li.loftSections.add(pt if pt is not None else sketch_profiles(sk, f["id"])) for sk, pt in sections]
    for key, section in (("start", added[0]), ("end", added[-1])):
        condition = f.get("ends", {}).get(key)
        if condition == "tangent":
            section.setPointTangentEndCondition(adsk.core.ValueInput.createByReal(1.0))
        elif condition == "sharp":
            section.setPointSharpEndCondition()
    return root.features.loftFeatures.add(li)


def shell(root, body, thickness_expr, faces=None):
    """1.3: closed shell of the body, inside (probe_21). 1.4 faces: those faces are removed (open shell; the
    collection holds the faces instead of the body, probe_26 E3)."""
    coll = adsk.core.ObjectCollection.create()
    for item in faces or [body]:
        coll.add(item)
    si = root.features.shellFeatures.createInput(coll, False)
    si.insideThickness = value_input(thickness_expr)
    return root.features.shellFeatures.add(si)


def hole(root, f, sketch_points, normal_sign):
    """Hole at the sketch points. Fusion's natural (Positive) hole direction is OPPOSITE the sketch normal
    (docstring + probe_03: YZ Positive -> -X, Negative -> +X). 1.5 blind (probe_27 E4): setDistanceExtent (depth
    = cylinder length from the start face, counterbore included), tipAngle (180 = flat), isDefaultDirection =
    opposite the sketch normal; counterbore input."""
    cs, cb = f.get("countersink"), f.get("counterbore")
    if cs:  # probe_09: the countersink opens on the face the hole starts from (the sketch plane)
        hi = root.features.holeFeatures.createCountersinkInput(value_input(f["diameter"]), value_input(cs["diameter"]),
                                                               value_input(cs["angle"]))
    elif cb:
        hi = root.features.holeFeatures.createCounterboreInput(value_input(f["diameter"]), value_input(cb["diameter"]),
                                                               value_input(cb["depth"]))
    else:
        hi = root.features.holeFeatures.createSimpleInput(value_input(f["diameter"]))
    coll = adsk.core.ObjectCollection.create()
    for p in sketch_points:
        coll.add(p)
    hi.setPositionBySketchPoints(coll)
    direction = NEGATIVE if along_sketch_normal(f["direction"], normal_sign) else POSITIVE
    if f["depth"]["type"] == "through_all":
        hi.setAllExtent(direction)
    else:
        hi.setDistanceExtent(value_input(f["depth"]["depth"]))
        hi.isDefaultDirection = direction == POSITIVE
        if "tip_angle" in f["depth"]:
            hi.tipAngle = value_input(f["depth"]["tip_angle"])
    return root.features.holeFeatures.add(hi)


AXES = {"X": "xConstructionAxis", "Y": "yConstructionAxis", "Z": "zConstructionAxis"}


def _collection(objects):
    coll = adsk.core.ObjectCollection.create()
    for o in objects:
        coll.add(o)
    return coll


def _signed_axis(root, signed, spacing_expr):
    """'+X' / '-Z' -> (construction axis, spacing expression). probe_02: a negative spacing reverses the direction."""
    axis = getattr(root, AXES[signed[1]])
    return axis, (fx.to_fusion(spacing_expr) if signed[0] == "+" else fx.negated(spacing_expr))


def pattern_rectangular(root, f, seeds):
    a1, s1 = _signed_axis(root, f["dir1"]["axis"], f["dir1"]["spacing"])
    pi_ = root.features.rectangularPatternFeatures.createInput(
        _collection(seeds), a1, value_input(f["dir1"]["count"]), adsk.core.ValueInput.createByString(s1),
        adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
    if "dir2" in f:
        a2, s2 = _signed_axis(root, f["dir2"]["axis"], f["dir2"]["spacing"])
        pi_.setDirectionTwo(a2, value_input(f["dir2"]["count"]), adsk.core.ValueInput.createByString(s2))
    return root.features.rectangularPatternFeatures.add(pi_)


def pattern_circular(root, f, seeds):
    """About an origin axis; without 'angle' a full turn with equal spacing."""
    ci = root.features.circularPatternFeatures.createInput(_collection(seeds), getattr(root, AXES[f["axis"]]))
    ci.quantity = value_input(f["count"])
    if "angle" in f:
        ci.totalAngle = value_input(f["angle"])
    ci.isSymmetric = False
    return root.features.circularPatternFeatures.add(ci)


def mirror(root, seeds, plane):
    """Mirror features about an origin plane (probe_02: mirrorFeatures.createInput(features, xYConstructionPlane))."""
    mi = root.features.mirrorFeatures.createInput(_collection(seeds), plane)
    return root.features.mirrorFeatures.add(mi)


def revolve(root, f, sketch, profile=None):
    """About an origin axis lying in the sketch plane; without 'angle' a full turn (probe_02: X axis, 360 deg).
    A positive Fusion angle moves the profile toward the SKETCH NORMAL (probe_27 E5 + ince_kase); the spec angle
    turns right-hand about +axis, so the angle is negated where those differ. 1.5 thin: profile = the wall."""
    prof = profile if profile is not None else sketch_profiles(sketch, f["id"])
    ri = root.features.revolveFeatures.createInput(prof, getattr(root, AXES[f["axis"]]), OPERATIONS[f["operation"]])
    if "angle" in f:
        expr = fx.to_fusion(f["angle"])
        angle = adsk.core.ValueInput.createByString(f"-({expr})" if _revolve_against_normal(sketch, prof, f["axis"]) else expr)
    else:
        angle = adsk.core.ValueInput.createByString("360 deg")
    ri.setAngleExtent(False, angle)
    return root.features.revolveFeatures.add(ri)


def _revolve_against_normal(sketch, profile, axis):
    """True if turning right-hand about +axis moves the profile AGAINST the sketch normal: (axis x r) . n < 0, r the
    direction from the axis to the profile's box centre (model space)."""
    bb = profile.boundingBox
    c = sketch.sketchToModelSpace(adsk.core.Point3D.create((bb.minPoint.x + bb.maxPoint.x) / 2,
                                                           (bb.minPoint.y + bb.maxPoint.y) / 2, 0))
    p = [c.x, c.y, c.z]
    k = "XYZ".index(axis)
    r = [0.0 if i == k else p[i] for i in range(3)]
    a = [1.0 if i == k else 0.0 for i in range(3)]
    t = [a[1] * r[2] - a[2] * r[1], a[2] * r[0] - a[0] * r[2], a[0] * r[1] - a[1] * r[0]]
    n = sketch.xDirection.crossProduct(sketch.yDirection)
    return t[0] * n.x + t[1] * n.y + t[2] * n.z < 0


def edges_by_points(root, points_mm, expect_count, feature_id):
    """Spec edge selection: every point must lie on exactly one edge; the distinct edges must number expect_count.
    Returns (ObjectCollection, info list)."""
    chosen = {}
    for pt in points_mm:
        p = adsk.core.Point3D.create(*(units.mm_to_cm(c) for c in pt))
        found = root.findBRepUsingPoint(p, adsk.fusion.BRepEntityTypes.BRepEdgeEntityType, EDGE_TOL_CM, True)
        if found.count != 1:
            raise FeatureError("E_EDGE_SELECT", f"{feature_id}: nokta {pt} mm {found.count} kenar buldu, 1 bekleniyor")
        edge = adsk.fusion.BRepEdge.cast(found.item(0))
        chosen.setdefault(edge.tempId, (edge, pt))
    if len(chosen) != expect_count:
        raise FeatureError("E_EDGE_COUNT", f"{feature_id}: {len(chosen)} farklı kenar seçildi, expect_count {expect_count}")
    coll = adsk.core.ObjectCollection.create()
    info = []
    for edge, pt in chosen.values():
        coll.add(edge)
        info.append({"point_mm": pt, "curve": edge.geometry.objectType.split("::")[-1],
                     "length_mm": round(units.cm_to_mm(edge.length), 6)})
    return coll, info


def fillet(root, edges, radius_expr):
    fi = root.features.filletFeatures.createInput()
    fi.edgeSetInputs.addConstantRadiusEdgeSet(edges, value_input(radius_expr), True)  # True: tangent chain (UI default)
    return root.features.filletFeatures.add(fi)


def chamfer(root, edges, distance_expr):
    ci = root.features.chamferFeatures.createInput2()
    ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, value_input(distance_expr), True)
    return root.features.chamferFeatures.add(ci)
