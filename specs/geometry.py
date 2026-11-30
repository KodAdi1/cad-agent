"""Spec plane frames and (u, v) -> model coordinates in mm. Pure Python (stdlib only).

Single source of truth for the frame rules in docs/part-spec.md; used by both builders (fusion/frames.py,
sw/sketcher.py) and the verifier (verify/).
  XY: u=+X v=+Y n=+Z    XZ: u=+X v=-Z n=+Y    YZ: u=-Z v=+Y n=+X
Offset and face planes use the frame of the parallel origin plane; (u, v) = (0, 0) is the projection
of the model origin, so u and v are model coordinates.
1.4 angled plane: the base origin plane turned about an origin axis lying in it by `angle` (right-hand rule
about +axis); u = +axis, n = rotated base normal, v = n x u (probe_26 / probe_13: what Fusion and SolidWorks
build). Its frame is a (u, v, n) vector tuple instead of a name; frame_vectors() accepts both.
"""
import math

AXES = "XYZ"
FRAMES = {  # name -> (u, v, n) as model unit vectors
    "XY": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "XZ": ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
    "YZ": ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
}
FACE_FRAME = {"X": "YZ", "Y": "XZ", "Z": "XY"}  # face normal axis -> frame of the parallel origin plane
AXIS_VEC = {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0), "+Z": (0, 0, 1), "-Z": (0, 0, -1)}
UNIT = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}
PLANE_AXES = {"XY": ("X", "Y"), "XZ": ("X", "Z"), "YZ": ("Y", "Z")}   # origin axes lying in each origin plane


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def rotate(p, axis, deg):
    """Rotation of a vector about an origin axis letter (right-hand rule)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    x, y, z = p
    if axis == "X":
        return (x, y * c - z * s, y * s + z * c)
    if axis == "Y":
        return (x * c + z * s, y, -x * s + z * c)
    return (x * c - y * s, x * s + y * c, z)


def angled_frame(base, axis, angle_deg):
    """(u, v, n) of the 1.4 angled plane."""
    u = UNIT[axis]
    n = rotate(FRAMES[base][2], axis, angle_deg)
    return u, cross(n, u), n


def frame_vectors(frame):
    """(u, v, n) of a frame name or of an already given vector tuple."""
    return FRAMES[frame] if isinstance(frame, str) else frame


def frame_label(frame):
    return frame if isinstance(frame, str) else "angled(" + ", ".join(
        "[" + ", ".join(f"{c:.6g}" for c in vec) + "]" for vec in frame) + ")"


def plane_frame(plane_spec, evaluate):
    """Spec plane -> (frame, offset along the frame normal in mm, spec normal vector).
    frame is an origin plane name, or a (u, v, n) tuple for an angled plane (offset 0: it passes through the
    origin). evaluate(expr) -> number in mm / deg. 'direction: normal' in features refers to the spec normal."""
    ref = plane_spec["ref"]
    if ref in FRAMES:
        return ref, 0.0, FRAMES[ref][2]
    if ref == "offset":
        base = plane_spec["base"]
        return base, evaluate(plane_spec["distance"]), FRAMES[base][2]
    if ref == "face":
        point = [evaluate(e) for e in plane_spec["point"]]
        frame = FACE_FRAME[plane_spec["normal"][1]]
        return frame, dot(point, FRAMES[frame][2]), AXIS_VEC[plane_spec["normal"]]
    if ref == "angled":
        frame = angled_frame(plane_spec["base"], plane_spec["axis"], evaluate(plane_spec["angle"]))
        return frame, 0.0, frame[2]
    raise ValueError(f"bilinmeyen düzlem: {ref}")


def model_mm(frame, offset_mm, u, v):
    """(u, v) on a plane of the given frame, offset_mm along its normal -> model [x, y, z] in mm."""
    fu, fv, fn = frame_vectors(frame)
    return [u * a + v * b + offset_mm * c for a, b, c in zip(fu, fv, fn)]


def normal_axis(frame):
    """Model axis letter of a frame's normal, e.g. 'XZ' -> 'Y'; None if the normal is not axis-aligned."""
    n = frame_vectors(frame)[2]
    for i, c in enumerate(n):
        if abs(abs(c) - 1) < 1e-9:
            return AXES[i]
    return None
