"""Spec sketch planes -> Fusion planes / faces, and spec (u, v) -> model / sketch coordinates. Runs inside Fusion.

Spec frames (docs/part-spec.md): XY u=+X v=+Y n=+Z; XZ u=+X v=-Z n=+Y; YZ u=-Z v=+Y n=+X.
Offset and face planes use the frame of the parallel origin plane; (u, v) = (0, 0) is the projection of
the model origin. 1.4 angled planes: constructionPlanes.setByAngle(origin axis, angle, base) (probe_26: the base
normal turns right-handed about +axis, which is specs.geometry.angled_frame; checked after creation). Fusion's own sketch axes are NOT assumed (probe_03: face sketches have face-dependent
x/y axes); points go through sketch.modelToSketchSpace and the sketch axis that carries u or v is measured.
"""
import adsk.core
import adsk.fusion

from fusion import expr as fx
from fusion import units
from specs import geometry
from specs.geometry import AXIS_VEC, FRAMES

ON_PLANE_TOL_CM = 1e-6
DIR_TOL = 1e-6


class FrameError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


_dot = geometry.dot


def _vec(v):
    return (v.x, v.y, v.z)


def origin_plane(root, name):
    return {"XY": root.xYConstructionPlane, "XZ": root.xZConstructionPlane, "YZ": root.yZConstructionPlane}[name]


class PlaneFrame:
    """A resolved spec plane: Fusion entity to sketch on + spec frame (a name, or (u, v, n) vectors for an angled
    plane) + offset along the frame normal."""

    def __init__(self, frame_name, offset_mm, entity, spec_normal, kind):
        self.frame_name = frame_name
        self.u, self.v, self.n = geometry.frame_vectors(frame_name)
        self.offset_mm = offset_mm
        self.entity = entity
        self.spec_normal = spec_normal  # direction 'normal' refers to this vector
        self.kind = kind

    def model_mm(self, u, v):
        return geometry.model_mm(self.frame_name, self.offset_mm, u, v)

    def model_point(self, u, v):
        x, y, z = (units.mm_to_cm(c) for c in self.model_mm(u, v))
        return adsk.core.Point3D.create(x, y, z)

    def describe(self):
        return {"kind": self.kind, "frame": geometry.frame_label(self.frame_name), "offset_mm": self.offset_mm,
                "spec_normal": list(self.spec_normal),
                "entity": getattr(self.entity, "name", None) or self.entity.objectType}


def _planar_faces_on(body, normal, point_cm):
    """Planar faces of body whose outward normal is `normal` and whose plane contains point_cm."""
    out = []
    for i in range(body.faces.count):
        f = body.faces.item(i)
        if f.geometry.objectType != adsk.core.Plane.classType():
            continue
        ok, n = f.evaluator.getNormalAtPoint(f.pointOnFace)  # outward normal
        if not ok or _dot(_vec(n), normal) < 1 - DIR_TOL:
            continue
        origin = _vec(f.geometry.origin)
        if abs(_dot([p - o for p, o in zip(point_cm, origin)], normal)) <= ON_PLANE_TOL_CM:
            out.append(f)
    return out


def find_face(root, body, point_mm, normal_key):
    """The planar face for a spec `face` plane. Preferred: the face that contains the point.
    The spec point only identifies the plane, so if it lies in a void (e.g. inside an earlier hole)
    the largest coplanar face with the same outward normal is used. Returns (face, method)."""
    normal = AXIS_VEC[normal_key]
    p = adsk.core.Point3D.create(*(units.mm_to_cm(c) for c in point_mm))
    candidates = _planar_faces_on(body, normal, _vec(p))
    if not candidates:
        raise FrameError("E_FACE_NOT_FOUND",
                         f"nokta {point_mm} mm ve normal {normal_key} ile düzlem yüz bulunamadı")
    found = root.findBRepUsingPoint(p, adsk.fusion.BRepEntityTypes.BRepFaceEntityType, ON_PLANE_TOL_CM, True)
    containing = {adsk.fusion.BRepFace.cast(found.item(i)).tempId for i in range(found.count)}
    for f in candidates:
        if f.tempId in containing:
            return f, "contains_point"
    return max(candidates, key=lambda f: f.area), "largest_coplanar"


def faces_at(root, body, point_mm, normal_key=None):
    """Faces of `body` that contain the point (any surface type); with normal_key only planar faces whose outward
    normal is that axis. Used where exactly one face must be meant (shell remove_faces, to_face): no fallback."""
    p = adsk.core.Point3D.create(*(units.mm_to_cm(c) for c in point_mm))
    own = {body.faces.item(i).tempId for i in range(body.faces.count)}
    found = root.findBRepUsingPoint(p, adsk.fusion.BRepEntityTypes.BRepFaceEntityType, ON_PLANE_TOL_CM, True)
    out = []
    for i in range(found.count):
        f = adsk.fusion.BRepFace.cast(found.item(i))
        if f.tempId not in own:
            continue
        if normal_key is not None:
            ok, n = f.evaluator.getNormalAtPoint(f.pointOnFace)
            if (f.geometry.objectType != adsk.core.Plane.classType() or not ok
                    or _dot(_vec(n), AXIS_VEC[normal_key]) < 1 - DIR_TOL):
                continue
        out.append(f)
    return out


def single_face(root, body, point_mm, normal_key, what):
    faces = faces_at(root, body, point_mm, normal_key)
    if len(faces) != 1:
        extra = f" ve normal {normal_key}" if normal_key else ""
        raise FrameError("E_FACE_NOT_FOUND", f"{what}: nokta {point_mm} mm{extra} ile {len(faces)} yüz bulundu, 1 bekleniyor")
    return faces[0]


def resolve_plane(root, body, plane_spec, evaluate, plane_name):
    """plane_spec -> PlaneFrame. Offset planes become named construction planes (plane_name).
    evaluate(expr) -> number in mm. body may be None until the first solid exists."""
    ref = plane_spec["ref"]
    if ref not in FRAMES and ref not in ("offset", "face", "angled"):
        raise FrameError("E_PLANE_REF", f"bilinmeyen düzlem: {ref}")
    frame_name, offset_mm, normal = geometry.plane_frame(plane_spec, evaluate)
    if ref in FRAMES:
        return PlaneFrame(frame_name, offset_mm, origin_plane(root, ref), normal, "origin")
    if ref == "angled":
        axis = {"X": root.xConstructionAxis, "Y": root.yConstructionAxis, "Z": root.zConstructionAxis}[plane_spec["axis"]]
        cpi = root.constructionPlanes.createInput()
        cpi.setByAngle(axis, adsk.core.ValueInput.createByString(fx.to_fusion(plane_spec["angle"])),
                       origin_plane(root, plane_spec["base"]))
        plane = root.constructionPlanes.add(cpi)
        if plane is None:
            raise FrameError("E_PLANE_FAILED", f"eğik düzlem oluşturulamadı: {plane_spec}")
        plane.name = plane_name
        got = _vec(plane.geometry.normal)
        if _dot(got, normal) < 1 - DIR_TOL:
            raise FrameError("E_PLANE_FAILED", f"eğik düzlem normali {got}, spec çerçevesi {normal} bekliyor")
        return PlaneFrame(frame_name, offset_mm, plane, normal, "angled")
    if ref == "offset":
        cpi = root.constructionPlanes.createInput()
        cpi.setByOffset(origin_plane(root, plane_spec["base"]),
                        adsk.core.ValueInput.createByString(fx.to_fusion(plane_spec["distance"])))
        plane = root.constructionPlanes.add(cpi)
        if plane is None:
            raise FrameError("E_PLANE_FAILED", f"offset düzlem oluşturulamadı: {plane_spec}")
        plane.name = plane_name
        return PlaneFrame(frame_name, offset_mm, plane, normal, "offset")
    if body is None:
        raise FrameError("E_FACE_NOT_FOUND", "face düzlemi için önce bir gövde olmalı")
    point = [evaluate(e) for e in plane_spec["point"]]
    face, method = find_face(root, body, point, plane_spec["normal"])
    pf = PlaneFrame(frame_name, offset_mm, face, normal, "face")
    pf.face_method = method
    return pf


def new_sketch(root, pf):
    # Faces: addWithoutEdges, otherwise the face's edges are projected into the sketch (probe_03).
    if pf.kind == "face":
        return root.sketches.addWithoutEdges(pf.entity)
    return root.sketches.add(pf.entity)


def sketch_axes(sketch, pf):
    """Which spec coordinate each sketch axis carries, and the sketch normal relative to the spec normal.
    Returns {"x": "u"|"v", "y": "u"|"v", "normal_sign": +1|-1}."""
    xd, yd = _vec(sketch.xDirection), _vec(sketch.yDirection)
    out = {}
    for axis, d in (("x", xd), ("y", yd)):
        du, dv = _dot(d, pf.u), _dot(d, pf.v)
        if abs(abs(du) - 1) <= DIR_TOL:
            out[axis] = "u"
        elif abs(abs(dv) - 1) <= DIR_TOL:
            out[axis] = "v"
        else:
            raise FrameError("E_SKETCH_AXES", f"sketch ekseni {axis}={d} spec çerçevesi "
                                              f"{geometry.frame_label(pf.frame_name)} ile hizalı değil")
    if out["x"] == out["y"]:
        raise FrameError("E_SKETCH_AXES", f"sketch eksenleri aynı spec eksenine düşüyor: {out}")
    nd = (xd[1] * yd[2] - xd[2] * yd[1], xd[2] * yd[0] - xd[0] * yd[2], xd[0] * yd[1] - xd[1] * yd[0])
    s = _dot(nd, pf.spec_normal)
    if abs(abs(s) - 1) > DIR_TOL:
        raise FrameError("E_SKETCH_AXES", f"sketch normali {nd} spec normaline {pf.spec_normal} paralel değil")
    out["normal_sign"] = 1 if s > 0 else -1
    return out
