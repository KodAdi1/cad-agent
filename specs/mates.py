"""assembly_spec 1.1: mates -> component placements. Pure Python (docs/assembly-spec.md).

References are in the part's own coordinates (mm): a face by a point on it and its outward normal, a cylinder by a
point on its axis, the axis direction and the diameter. Each mate between components a and b:
  coincident  faces: n_b = -n_a (align opposed: the faces touch) or +n_a (aligned: flush); n_a . (p_b - p_a) = offset
  concentric  cylinders: d_b = +d_a (aligned) / -d_a (opposed) / either (no align); p_b lies on the axis of a
A component is placed from its mates to components already placed, starting with the fixed one: the rotation from
pairs of directions (face normals, axes; when all are parallel, the offset between two concentric axes gives the
second pair), then the translation by linear least squares. world = R . local + t (as specs/assembly).
The solver never guesses:
  E_ASM_UNDERDEFINED    the mates leave the component free to turn or slide
  E_ASM_MATE_CONFLICT   the mates cannot all hold (directions or positions)
  E_ASM_MATE_AMBIGUOUS  the sign of an axis without align changes the result
  W_ASM_REDUNDANT_MATE  a mate removes no freedom (SolidWorks may call it over-defining)
Only components whose mates reach already placed components are solved (one at a time, in spec order).
"""
import itertools
import math

AXES = "XYZ"
DIR_TOL = 1e-6            # unit vectors
PARALLEL_TOL = 1e-6       # |u x v| below this: parallel
POSITION_TOL_MM = 1e-4    # mate residual (inputs carry 6 decimals)
PIVOT_TOL = 1e-9
MAX_FREE_SIGNS = 6


class MateError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# --- vectors -----------------------------------------------------------------------------------------------------
def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def sub(a, b):
    return [x - y for x, y in zip(a, b)]


def add(a, b):
    return [x + y for x, y in zip(a, b)]


def scale(a, k):
    return [x * k for x in a]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def norm(a):
    return math.sqrt(dot(a, a))


def unit(a):
    n = norm(a)
    return [x / n for x in a]


def perp(v, axis):
    """v without its component along the unit vector axis."""
    return sub(v, scale(axis, dot(v, axis)))


def matvec(m, v):
    return [dot(row, v) for row in m]


def transpose(m):
    return [[m[q][r] for q in range(3)] for r in range(3)]


def matmul(a, b):
    return [[sum(a[r][k] * b[k][q] for k in range(3)) for q in range(3)] for r in range(3)]


def direction(spec):
    """'+Y' / '-Y' / 'Y' or [x, y, z] -> unit vector. Raises ValueError for a zero vector."""
    if isinstance(spec, str):
        v = [0.0, 0.0, 0.0]
        v[AXES.index(spec[-1])] = -1.0 if spec.startswith("-") else 1.0
        return v
    v = [float(c) for c in spec]
    if norm(v) <= 1e-12:
        raise ValueError("sıfır vektör")
    return unit(v)


def _clean(x, places):
    return round(x, places) + 0.0


# --- references --------------------------------------------------------------------------------------------------
def reference(ref):
    """Spec reference -> {component, kind, point, dir, diameter?} in part coordinates."""
    kind = "face" if "face" in ref else "cylinder"
    g = ref[kind]
    out = {"component": ref["component"], "kind": kind, "point": [float(c) for c in g["point"]],
           "dir": direction(g["normal" if kind == "face" else "axis"])}
    if kind == "cylinder":
        out["diameter"] = float(g["diameter"])
    return out


def normalized(mates):
    """Spec mates -> [{type, a, b, align, offset}] with references resolved (align may be None for concentric)."""
    out = []
    for m in mates:
        align = m.get("align", "opposed" if m["type"] == "coincident" else None)
        out.append({"type": m["type"], "a": reference(m["a"]), "b": reference(m["b"]), "align": align,
                    "offset": float(m.get("offset", 0.0))})
    return out


# --- one component -----------------------------------------------------------------------------------------------
def _triad(u1, u2, v1, v2):
    """Rotation taking u1 to v1 and the plane (u1, u2) to (v1, v2)."""
    e1 = unit(u1)
    e2 = unit(perp(u2, e1))
    f1 = unit(v1)
    f2 = unit(perp(v2, f1))
    e = [e1, e2, cross(e1, e2)]
    f = [f1, f2, cross(f1, f2)]
    # R = F . E^T with E, F holding the frames as columns
    return [[sum(f[k][r] * e[k][q] for k in range(3)) for q in range(3)] for r in range(3)]


def _constraints(cid, uses, placed):
    """For component cid: direction pairs [(u local, v world, free_sign, mate index)] and the concentric axes
    [(p local, q world on the partner's axis, axis world, mate index)]."""
    pairs, axes = [], []
    for i, m, side in uses:
        mine, other = m[side], m["b" if side == "a" else "a"]
        r_o, t_o = placed[other["component"]]
        v_o = matvec(r_o, other["dir"])
        p_o = add(matvec(r_o, other["point"]), t_o)
        if m["type"] == "coincident":
            pairs.append((mine["dir"], v_o if m["align"] == "aligned" else scale(v_o, -1.0), False, i))
        else:
            sign = {"aligned": 1.0, "opposed": -1.0, None: 1.0}[m["align"]]
            pairs.append((mine["dir"], scale(v_o, sign), m["align"] is None, i))
            axes.append((mine["point"], p_o, v_o, i))
    return pairs, axes


def _rotation(pairs, axes):
    if not pairs:
        raise MateError("E_ASM_UNDERDEFINED", "yön veren mate yok: döndürme serbest")
    u1, v1 = pairs[0][0], pairs[0][1]
    for u, v, _, _ in pairs[1:]:
        if norm(cross(u1, u)) > PARALLEL_TOL:
            rot = _triad(u1, u, v1, v)
            break
    else:   # all directions parallel: the offset between two concentric axes turns the component
        rot = None
        for (p1, q1, _, _), (p2, q2, _, _) in itertools.combinations(axes, 2):
            u2, v2 = perp(sub(p2, p1), unit(u1)), perp(sub(q2, q1), unit(v1))
            if norm(u2) > PARALLEL_TOL and norm(v2) > PARALLEL_TOL:
                rot = _triad(u1, u2, v1, v2)
                break
        if rot is None:
            raise MateError("E_ASM_UNDERDEFINED",
                            f"bütün yönler {[_clean(c, 6) for c in v1]} doğrultusunda: bu eksen etrafında döndürme serbest "
                            "(ikinci bir eş eksen ya da yön veren yüz gerekli)")
    for u, v, _, i in pairs:
        if norm(sub(matvec(rot, u), v)) > DIR_TOL:
            raise MateError("E_ASM_MATE_CONFLICT", f"mates/{i}: yönler birbirini tutmuyor")
    return rot


def _rows(cid, uses, placed, rot):
    """Linear rows a . t = b for the translation t."""
    rows = []
    for i, m, side in uses:
        mine, other = m[side], m["b" if side == "a" else "a"]
        r_o, t_o = placed[other["component"]]
        p_o = add(matvec(r_o, other["point"]), t_o)
        rp = matvec(rot, mine["point"])
        if m["type"] == "coincident":
            if side == "b":     # n_a . (R p_b + t - p_a) = offset
                n_a = matvec(r_o, other["dir"])
                rows.append((n_a, m["offset"] - dot(n_a, sub(rp, p_o)), i))
            else:               # (R n_a) . (p_b - R p_a - t) = offset
                n_a = matvec(rot, mine["dir"])
                rows.append((n_a, dot(n_a, sub(p_o, rp)) - m["offset"], i))
        else:                   # (I - d d^T)(R p + t - q) = 0
            d = unit(matvec(r_o, other["dir"]))
            w = sub(p_o, rp)
            for k in range(3):
                e = [1.0 if q == k else 0.0 for q in range(3)]
                a = perp(e, d)
                rows.append((a, dot(a, w), i))
    return rows


def _least_squares(rows):
    """t minimising sum (a . t - b)^2; None if the rows leave a direction free."""
    m = [[sum(a[r] * a[q] for a, _, _ in rows) for q in range(3)] + [sum(a[r] * b for a, b, _ in rows)]
         for r in range(3)]
    for c in range(3):
        p = max(range(c, 3), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) <= PIVOT_TOL:
            return None
        m[c], m[p] = m[p], m[c]
        for r in range(3):
            if r != c:
                k = m[r][c] / m[c][c]
                m[r] = [x - k * y for x, y in zip(m[r], m[c])]
    return [m[r][3] / m[r][r] for r in range(3)]


def solve_component(cid, uses, placed):
    """(R, t, resolved align per free-sign mate index) for component cid from `uses` [(mate index, mate, side of cid)]
    whose other side is placed. Raises MateError."""
    pairs, axes = _constraints(cid, uses, placed)
    free = [k for k, p in enumerate(pairs) if p[2]]
    if len(free) > MAX_FREE_SIGNS:
        raise MateError("E_ASM_MATE_AMBIGUOUS", f"{cid}: align'sız {len(free)} eş eksen; yönleri (align) verin")
    solutions, first_error = [], None
    for signs in itertools.product((1.0, -1.0), repeat=len(free)):
        trial = list(pairs)
        for k, s in zip(free, signs):
            u, v, _, i = trial[k]
            trial[k] = (u, scale(v, s), True, i)
        try:
            rot = _rotation(trial, axes)
        except MateError as e:
            if e.code == "E_ASM_UNDERDEFINED":
                raise
            first_error = first_error or e
            continue
        rows = _rows(cid, uses, placed, rot)
        t = _least_squares(rows)
        if t is None:
            raise MateError("E_ASM_UNDERDEFINED", f"{cid}: mate'ler ötelemeyi tam belirlemiyor (bir doğrultuda kayabilir)")
        bad = [(i, abs(dot(a, t) - b)) for a, b, i in rows if abs(dot(a, t) - b) > POSITION_TOL_MM]
        if bad:
            i, r = max(bad, key=lambda x: x[1])
            first_error = first_error or MateError(
                "E_ASM_MATE_CONFLICT", f"mates/{i}: konumlar birbirini tutmuyor ({r:.4g} mm sapma)")
            continue
        aligns = {trial[k][3]: ("aligned" if s > 0 else "opposed") for k, s in zip(free, signs)}
        solutions.append((rot, t, aligns))
    if not solutions:
        raise first_error
    rot, t, aligns = solutions[0]
    for r2, t2, _ in solutions[1:]:
        if any(abs(rot[r][q] - r2[r][q]) > DIR_TOL for r in range(3) for q in range(3)) or \
                norm(sub(t, t2)) > POSITION_TOL_MM:
            raise MateError("E_ASM_MATE_AMBIGUOUS",
                            f"{cid}: align'sız eş eksenin yönü sonucu değiştiriyor; align (aligned / opposed) verin")
    rot = [[_clean(x, 12) for x in row] for row in rot]
    return rot, [_clean(x, 9) for x in t], aligns


# --- assembly ----------------------------------------------------------------------------------------------------
def mate_residual(m, placed):
    """Largest violation of a mate between two placed components: (direction error, position error mm)."""
    ra, ta = placed[m["a"]["component"]]
    rb, tb = placed[m["b"]["component"]]
    da, db = matvec(ra, m["a"]["dir"]), matvec(rb, m["b"]["dir"])
    pa, pb = add(matvec(ra, m["a"]["point"]), ta), add(matvec(rb, m["b"]["point"]), tb)
    if m["type"] == "coincident":
        want = da if m["align"] == "aligned" else scale(da, -1.0)
        return norm(sub(db, want)), abs(dot(da, sub(pb, pa)) - m["offset"])
    if m["align"] is None:
        d_err = min(norm(sub(db, da)), norm(add(db, da)))
    else:
        d_err = norm(sub(db, da if m["align"] == "aligned" else scale(da, -1.0)))
    return d_err, norm(perp(sub(pb, pa), unit(da)))


def solve(components, mates, fixed_rotation, fixed_translation):
    """components: [{id, ...}] with the fixed one first; mates: normalized(). Returns
    (placed {id: (R, t)}, order [ids], used {id: [mate indices]}, aligns {mate index: align}, issues
    [(severity, code, path, message)])."""
    fixed = components[0]["id"]
    placed = {fixed: (fixed_rotation, list(fixed_translation))}
    order, used, aligns, issues = [fixed], {fixed: []}, {}, []
    by_comp = {c["id"]: [] for c in components}
    for i, m in enumerate(mates):
        by_comp[m["a"]["component"]].append((i, m, "a"))
        by_comp[m["b"]["component"]].append((i, m, "b"))
    pending = [c["id"] for c in components[1:]]
    last_error, failed = {}, set()
    progress = True
    while progress:
        progress = False
        for cid in pending:
            if cid in placed or cid in failed:
                continue
            uses = [(i, m, s) for i, m, s in by_comp[cid] if m["b" if s == "a" else "a"]["component"] in placed]
            if not uses:
                continue
            try:
                rot, t, al = solve_component(cid, uses, placed)
            except MateError as e:
                last_error[cid] = e
                if e.code != "E_ASM_UNDERDEFINED":
                    failed.add(cid)
                continue
            placed[cid] = (rot, t)
            order.append(cid)
            used[cid] = [i for i, _, _ in uses]
            aligns.update(al)
            progress = True
            break
    for cid in pending:
        if cid not in placed:
            e = last_error.get(cid) or MateError("E_ASM_UNDERDEFINED", f"{cid}: yerleşmiş bir bileşene mate'i yok")
            issues.append(("error", e.code, f"components/{cid}", str(e)))
    if issues:
        return placed, order, used, aligns, issues
    used_any = {i for ids in used.values() for i in ids}
    for i, m in enumerate(mates):   # loops: mates between components placed by other mates
        if i in used_any:
            continue
        d_err, p_err = mate_residual(m, placed)
        if d_err > DIR_TOL or p_err > POSITION_TOL_MM:
            issues.append(("error", "E_ASM_MATE_CONFLICT", f"mates/{i}",
                           f"{m['a']['component']}–{m['b']['component']}: başka mate'lerle kurulan konumda tutmuyor "
                           f"({p_err:.4g} mm)"))
        else:
            issues.append(("warning", "W_ASM_REDUNDANT_MATE", f"mates/{i}",
                           f"{m['a']['component']}–{m['b']['component']}: konum zaten başka mate'lerle belli"))
            if m["align"] is None and m["type"] == "concentric":
                aligns[i] = "aligned" if mate_residual(dict(m, align="aligned"), placed)[0] <= DIR_TOL else "opposed"
    for cid in order[1:]:   # a used mate that can be left out
        context = {k: placed[k] for k in order[:order.index(cid)]}
        uses = [(i, m, s) for i, m, s in by_comp[cid] if i in used[cid]]
        for i, _, _ in uses:
            try:
                solve_component(cid, [u for u in uses if u[0] != i], context)
            except MateError:
                continue
            issues.append(("warning", "W_ASM_REDUNDANT_MATE", f"mates/{i}",
                           f"{cid}: bu mate olmadan da konum belli (SolidWorks fazla tanımlı sayabilir)"))
    return placed, order, used, aligns, issues
