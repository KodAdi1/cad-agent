"""Placement-independent comparison of a build with a known answer (synthetic tests of the image-analyst).

The agent may place the part elsewhere along an axis or name its variables differently, so only intrinsic
quantities are compared with the truth (tests' expected.json):
- volume: the stored value (the truth formula uses the truth's variable names)
- bbox size per axis (X, Y, Z: the spec's Y-up conventions still apply)
- holes: axis, diameter and position across the axis measured from the bbox minimum
Pure Python. Row: {"check", "measured", "expected", "tol", "ok"}.
"""
from specs import geometry as g
from verify.compare import LENGTH_TOL_MM, VOLUME_REL_TOL, measured_holes


def _rel_holes(holes, bbox_min):
    out = []
    for h in holes:
        rel = {k: float(v) - bbox_min[g.AXES.index(k.upper())] for k, v in h["at"].items()}
        out.append({"axis": h["axis"], "diameter": float(h["diameter"]), "rel": rel})
    return out


def _same(a, b):
    return (a["axis"] == b["axis"] and abs(a["diameter"] - b["diameter"]) <= LENGTH_TOL_MM
            and all(abs(a["rel"][k] - b["rel"][k]) <= LENGTH_TOL_MM for k in a["rel"]))


def _fmt(h):
    rel = ", ".join(f"{k}-min={round(v, 6) + 0.0:g}" for k, v in sorted(h["rel"].items()))
    return f"{h['axis']} Ø{round(h['diameter'], 6):g} ({rel})"


def compare(result, truth):
    """result: builder job result (build_log 'result'); truth: expected.json. Returns (ok, rows)."""
    rows = []
    if not result.get("build", {}).get("ok"):
        e = result.get("build", {}).get("error") or {}
        rows.append({"check": "build", "measured": f"{e.get('code')} @ {e.get('feature')}", "expected": "hatasız",
                     "tol": None, "ok": False})
        return False, rows
    snap = result["measured"]
    want = float(truth["volume_mm3"]["value"])
    tol = VOLUME_REL_TOL * abs(want)
    rows.append({"check": "hacim (mm³)", "measured": snap["volume_mm3"], "expected": want, "tol": round(tol, 6),
                 "ok": abs(snap["volume_mm3"] - want) <= tol})
    t_min, t_max = [float(c) for c in truth["bbox_mm"]["min"]], [float(c) for c in truth["bbox_mm"]["max"]]
    for i, a in enumerate(g.AXES):
        got, exp = snap["bbox"]["max"][i] - snap["bbox"]["min"][i], t_max[i] - t_min[i]
        rows.append({"check": f"bbox boyu {a} (mm)", "measured": round(got, 6), "expected": round(exp, 6),
                     "tol": LENGTH_TOL_MM, "ok": abs(got - exp) <= LENGTH_TOL_MM})
    got_holes = _rel_holes(measured_holes(snap), snap["bbox"]["min"])
    want_holes = []
    for h in truth.get("holes", []):
        want_holes += _rel_holes([h], t_min)
    for w in want_holes:
        m = next((m for m in got_holes if _same(w, m)), None)
        rows.append({"check": f"delik {_fmt(w)}", "measured": _fmt(m) if m else "yok", "expected": _fmt(w),
                     "tol": LENGTH_TOL_MM, "ok": m is not None})
    for m in got_holes:
        if not any(_same(w, m) for w in want_holes):
            rows.append({"check": f"fazla delik {_fmt(m)}", "measured": _fmt(m), "expected": "yok", "tol": None, "ok": False})
    return all(r["ok"] for r in rows), rows
