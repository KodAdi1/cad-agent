"""CAD-independent grouping of cylindrical and conical faces (holes, fillets, countersinks). Standard library only;
used inside Fusion (fusion/measure.py) and by the SolidWorks measurer (sw/measure.py), so both builders hand
verify/ the same `cylinders` / `cones` data (docs/verification.md).

A CAD layer only extracts one record per face, in mm:
  cylinder  {"axis": unit (x, y, z), "origin": (x, y, z), "radius": r, "concave": bool, "area": mm2,
             "lo": (x, y, z), "hi": (x, y, z)}      lo/hi = the face's bounding box
  cone      {"axis", "origin", "half_angle_deg", "radii": [edge circle radii], "concave", "lo", "hi"}
concave = the outward face normal points towards the axis (hole, inner fillet, countersink).
"""
import math

AXES = "XYZ"
GROUP_TOL_MM = 1e-4    # same hole: axis position / diameter within this


def axis_index(vec):
    for i, c in enumerate(vec):
        if abs(abs(c) - 1) <= 1e-9:
            return i
    return None


def concave_at(axis, origin, point, normal):
    """True if the outward normal at a face point points towards the axis line."""
    rel = [p - o for p, o in zip(point, origin)]
    along = sum(r * c for r, c in zip(rel, axis))
    radial = [r - along * c for r, c in zip(rel, axis)]
    return sum(r * c for r, c in zip(radial, normal)) < 0


def concave_of(axis, origin, verts, norms):
    """concave_at at the tessellation vertex farthest from the axis (a cone's first vertex can be its apex, on the
    axis, where the radial direction is undefined: SolidWorks drill tips)."""
    def radial(p):
        rel = [a - o for a, o in zip(p, origin)]
        along = sum(r * c for r, c in zip(rel, axis))
        return sum((r - along * c) ** 2 for r, c in zip(rel, axis))
    k = max(range(len(verts)), key=lambda i: radial(verts[i]))
    return concave_at(axis, origin, verts[k], norms[k])


def _across(k, origin):
    return {AXES[j].lower(): origin[j] for j in range(3) if j != k} if k is not None else None


def group_cylinders(faces):
    """Cylinder face records grouped by axis line + diameter (a hole can be two half-cylinder faces).
    Per group: axis letter (None if not axis-aligned), position across the axis, diameter, concave (or "mixed"),
    coverage = area / (2*pi*r*L) with L the length along the axis that the faces actually cover (union of their
    ranges: a hole interrupted by a slot or a fork gap is still a full turn; 1 = full turn, 0.25 = quarter fillet).
    length_mm = the overall extent along the axis."""
    groups = []
    for f in faces:
        k = axis_index(f["axis"])
        across = _across(k, f["origin"])
        d = 2 * f["radius"]
        group = next((g for g in groups if g["k"] == k and k is not None and abs(g["diameter"] - d) <= GROUP_TOL_MM
                      and all(abs(g["at"][key] - across[key]) <= GROUP_TOL_MM for key in across)), None)
        if group is None:
            group = {"k": k, "at": across, "axis_vector": list(f["axis"]), "diameter": d, "radius": f["radius"],
                     "concave": [], "faces": 0, "area": 0.0, "ranges": [],
                     "lo": f["lo"][k] if k is not None else None, "hi": f["hi"][k] if k is not None else None}
            groups.append(group)
        group["concave"].append(f["concave"])
        group["faces"] += 1
        group["area"] += f["area"]
        if k is not None:
            group["lo"], group["hi"] = min(group["lo"], f["lo"][k]), max(group["hi"], f["hi"][k])
            group["ranges"].append((f["lo"][k], f["hi"][k]))
    out = []
    for g in groups:
        length = (g["hi"] - g["lo"]) if g["k"] is not None else None
        covered = _union_length(g["ranges"]) if g["k"] is not None else None
        coverage = g["area"] / (2 * math.pi * g["radius"] * covered) if covered else None
        out.append({"axis": AXES[g["k"]] if g["k"] is not None else None,
                    "axis_vector": [round(c, 9) for c in g["axis_vector"]],
                    "at": {key: round(v, 6) + 0.0 for key, v in g["at"].items()} if g["at"] else None,
                    "diameter": round(g["diameter"], 6),
                    "concave": g["concave"][0] if len(set(g["concave"])) == 1 else "mixed",
                    "coverage": round(coverage, 4) if coverage is not None else None,
                    "length_mm": round(length, 6) if length else None, "faces": g["faces"]})
    return out


def _union_length(ranges):
    total, end = 0.0, None
    for lo, hi in sorted(ranges):
        if end is None or lo > end:
            total += hi - lo
            end = hi
        elif hi > end:
            total += hi - end
            end = hi
    return total


def group_cones(faces):
    """Cone face records (countersinks, chamfers on round edges) grouped by axis line + angle (+ largest radius).
    Per group: axis letter, position across the axis, included angle (deg), largest / smallest edge diameter,
    extent along the axis and its range (which face a countersink opens on), concave (or "mixed")."""
    groups = []
    for f in faces:
        k = axis_index(f["axis"])
        across = _across(k, f["origin"])
        angle = 2 * abs(f["half_angle_deg"])
        radii = list(f["radii"])
        group = next((g for g in groups if g["k"] == k and k is not None and abs(g["angle"] - angle) <= 1e-6
                      and all(abs(g["at"][key] - across[key]) <= GROUP_TOL_MM for key in across)
                      and (not radii or not g["radii"] or abs(max(g["radii"]) - max(radii)) <= GROUP_TOL_MM)), None)
        if group is None:
            group = {"k": k, "at": across, "axis_vector": list(f["axis"]), "angle": angle, "radii": [], "concave": [],
                     "faces": 0, "lo": f["lo"][k] if k is not None else None, "hi": f["hi"][k] if k is not None else None}
            groups.append(group)
        group["radii"] += radii
        group["concave"].append(f["concave"])
        group["faces"] += 1
        if k is not None:
            group["lo"], group["hi"] = min(group["lo"], f["lo"][k]), max(group["hi"], f["hi"][k])
    out = []
    for g in groups:
        axial = g["k"] is not None
        out.append({"axis": AXES[g["k"]] if axial else None,
                    "axis_vector": [round(c, 9) for c in g["axis_vector"]],
                    "at": {key: round(v, 6) + 0.0 for key, v in g["at"].items()} if g["at"] else None,
                    "angle_deg": round(g["angle"], 6),
                    "max_diameter": round(2 * max(g["radii"]), 6) if g["radii"] else None,
                    "min_diameter": round(2 * min(g["radii"]), 6) if g["radii"] else None,
                    "length_mm": round(g["hi"] - g["lo"], 6) if axial else None,
                    "range_mm": [round(g["lo"], 6) + 0.0, round(g["hi"], 6) + 0.0] if axial else None,
                    "concave": g["concave"][0] if len(set(g["concave"])) == 1 else "mixed", "faces": g["faces"]})
    return out
