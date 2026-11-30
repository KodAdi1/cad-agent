# part_spec 1.0–1.6
English twin of `docs/part-spec.md`; keep both in step. A CAD-independent part description that the user approves and the builder builds from scratch. Schema `specs/part_spec.schema.json`; validation `specs/validate_spec.py <spec.json>`. Examples: `tests/reference_parts/*/spec.json`, `tests/spec_cases/kutu_valid.json` (1.0), `sabit_plaka_valid.json` (1.1), `govde_valid.json` (1.3), `c14_valid.json` and `tests/reference_parts/{yuvarlak_kutu,kanalli_kol,egik_kollu_plaka}` (1.4). Each version only adds to the previous one; 1.4 fields only with `spec_version: "1.4"` (`E_SPEC_VERSION`).

## Coordinates and units
- Y is up; Front = XY, Top = XZ, Right = YZ. Lengths in mm, angles in degrees (only the builder's units module converts to CAD units). A part standing on the floor is sketched in XZ and rises along +Y.
- Sketch plane frames (the same as the technical-drawing views):

| Plane | View | u | v | Normal |
|---|---|---|---|---|
| XY | Front | +X | +Y | +Z |
| XZ | Top | +X | −Z | +Y |
| YZ | Right | −Z | +Y | +X |

- `offset`: parallel to the `base` origin plane, `distance` along its normal; the frame is the base's.
- `face`: the planar face containing `point`, `normal` pointing outwards; the frame is that of the origin plane perpendicular to the normal (±Y → XZ, ±Z → XY, ±X → YZ), and (u, v) are still model coordinates (in XZ u = x, v = −z). `point` only defines the plane; if it falls into empty space, the largest face in the same plane with the same normal is used (a point on material is still preferred).
- `direction`: `normal` / `reverse`. A hole down from the top face: `face` normal `+Y`, `reverse`.

## Variables and expressions
- Every meaningful dimension is a variable (Fusion user parameter / SolidWorks global variable). Names are ASCII `Word_Word` starting with a capital letter; variable and feature names unique together. `unit`: `mm`, `deg`, `adet` (a count).
- `source` (fixed identifiers): `verildi` (given by the user/drawing), `gorselden` (measured from an image), `VARSAYIM` (assumed; not final until asked, `W_ASSUMPTIONS`), `turetildi` (derived, with `expr`).
- Expressions are strings: numbers, variables, `pi`, `+ - * / ( )`, `sqrt`, `sin/cos/tan` (take degrees), `asin/acos/atan` (take a ratio, return degrees; e.g. `atan(Height / Length)`); nothing else.
- **Bare numbers are forbidden** (`E_BARE_NUMBER`); only `0` is free (`Plate_Width / 2 - 10` is valid, `110` is not); they are free inside `checks` and `fixed_geometry`.
- Units: length fields `mm`+`adet`, angle fields `deg`+`adet`, count fields only `adet`; trig arguments `deg`.

## Features
Order: base body → additional bodies → cuts → holes → patterns/mirrors → fillets/chamfers (last). The first solid feature is `new_body`; one body.

| Type | Note |
|---|---|
| `sketch` | `rectangle_center`, `rectangle_corner` (the smallest corner), `circle`, `polyline_closed` (edges parallel to u/v, no two consecutive edges in the same direction), `polygon` (1.2, every vertex dimensioned twice), `fixed_loop` (1.1), `airfoil` (1.2), `section`, `point` (1.3); `corner_radius`, `slot`, `profile` (1.4, below). Self-intersection is only checked for the 1.4 `profile`. |
| `extrude` | `distance` one direction, `symmetric` total, `through_all` only for `cut`; `to_face` (1.4) |
| `revolve` | the sketch and the axis on the same origin plane, the profile on one side of the axis; no `angle` = full turn |
| `hole` | `positions` in the frame (a list of expressions or `fixed_points`); `countersink: {diameter, angle}` (1.1) on the face where the hole starts; `diameter` is the real size, `standard` is information (ISO 273 normal: M6 6.6, M8 9, M10 11) |
| `pattern_rectangular` | `dir1`/`dir2` signed axis (`+X`, `-Z`), count, spacing; the seed is a separate feature |
| `pattern_circular` / `mirror` | about an origin axis (no `angle` = full turn) / about an origin plane |
| `fillet` / `chamfer` | edges selected by model points on them, `expect_count` of them; chamfers equal distance (45°) |
| `loft` | 1.2: two parallel sections with one profile each (ruled surface). 1.3: below |
| `shell` | 1.3 closed, 1.4 open (`remove_faces`): below |

## Fixed geometry (1.1)
Outline and hole positions from a DXF; **fixed** sketch geometry in the CAD that does not change with variables (to change it, fix the drawing and run `dxf_to_spec.py` again).
- `fixed_geometry.source`: file (relative to the project root), `sha256`, `unit: "mm"`, layers.
- `loops`: name → closed outline; starts at `start`, each segment from the end of the previous one: `["line", x, y]`, `["arc", x, y, bulge]` (`bulge = tan(angle/4)`, positive CCW, 1 = half circle); the last segment ends at `start`.
- `points`: name → hole centres. Coordinates are in the (u, v) frame of the sketch that uses them (`dxf_to_spec`: DXF x → X, y → −Z, thickness +Y).
- Use: `{"type": "fixed_loop", "loop": "Outline"}`; in a hole `"positions": {"fixed_points": "Hole_1_Positions"}`. `fixed_loop` does not mix with other entity types; the extrude of a multi-loop sketch uses all loops together. `fixed_geometry` names are a separate namespace with the same rules as variables.

## Airfoil (1.2)
- `fixed_geometry.profiles`: name → unit-chord `[[x/c, y/c], …]`, Selig order (trailing edge → upper → leading edge → lower → trailing edge); a `.dat` is read by `specs/airfoil.py`. With a sharp trailing edge the closing point is dropped and the trailing edge is closed with a line.
- The `airfoil` entity `{profile, chord, leading_edge: [u, v], reference_chord}`, alone in its sketch. The profile is drawn at `reference_chord` (fit points dimensioned from the leading edge as `Reference * k`) and scaled about the leading edge by `chord / reference_chord` (`<sketch>_Olcek`): Fusion refits a spline at every size, so only this gives exact copies of a section. `reference_chord` is not a dimension of the part (e.g. 100 mm).
- If the volume cannot be written as a formula, no `checks.volume`; the box, section areas and a ground-truth comparison are used.

## Body sections, multi-section loft, shell (1.3)
- **Section profile** (`specs/sections.py`): a unit-size closed outline `[[x, y], …]`, x, y ∈ −0.5…0.5; CCW, **starting at the top middle** (x = 0, y > 0; so the loft does not twist), the closing point not repeated, 8–64 points. Source: `fixed_geometry.sections.<name>` (e.g. a measured perimeter with `from_outline`) or `{"superellipse": n, "points": 24}` (n = 2 ellipse, larger = rounder square, 1 ≤ n < 2 diamond).
- **`section`** `{profile, center: [u, v], width, height}`, alone in its sketch: a closed spline, every fit point dimensioned from the centre as `width * k` / `height * k`; no scale feature.
  - **Exception:** a section with `{"superellipse": 2}` that is not a loft section is the CAD's own ellipse. The centre position and the two half axes are dimensioned (`(width) / 2`, `(height) / 2`); 3–4 dimensions, no spline, no symmetry relations. The axes may swap when edited.
  - Loft sections always stay splines.
- **`point`** `{at: [u, v]}`: only the first or last section of a loft, alone in its sketch.
- **`loft`** 2–40 sections, on parallel planes, ordered along the normal; the ends may be points, `ends: {start|end: sharp|tangent}` (tangent = a rounded nose). With 3+ sections it may bulge between sections (the box is only a lower bound).
- **`shell`** `{thickness, method}`: a closed shell inwards without removing faces. `offset` (default) is the CAD's shell; `inner_loft`: every section curve is offset inwards by `thickness` in its own plane, the end sections are moved in by `thickness`, and the inner loft is cut from the body (the thickness is measured in the section plane; it gets thinner perpendicular to a sloped wall). Fusion's shell fails on a 27-section loft, so bodies use `inner_loft`.
- **Axis rule:** length +Z (nose at +Z), up +Y, sections on offset planes parallel to XY.

## Arcs, angled planes, up to face, open shell (1.4)
Shared geometry in `specs/profiles.py` (the validator, verify and both builders see the same outline); CAD behaviour in `docs/environment.md` (probe_26 / SolidWorks probe_13).
- **`corner_radius`** (`rectangle_center` / `rectangle_corner`): sketch fillets of equal radius on all four corners; one radius dimension. < min(width, height) / 2 (`E_CORNER_RADIUS`).
- **`slot`** `{center, length, width, orientation: u|v}`: `length` between the arc centres, `width` = the end diameter; dimensions length, width, centre.
- **`profile`** `{start, segments}`: `["line", u, v]`, `["arc", u, v, R, "ccw"|"cw"]` (minor arc; R ≥ chord/2, `E_ARC_RADIUS`), `["tangent_arc", u, v]` (tangent to the previous segment; cannot be first). Every vertex is dimensioned u/v from the origin, arcs by radius, tangent arcs with a tangency relation. Not closed → `E_PROFILE_OPEN`, self-intersecting → `E_PROFILE_SELF_INTERSECT`, a zero-length segment → `E_POLYLINE_DEGENERATE`. The builders draw the vertices slightly off target and write the values afterwards (Fusion treats two dimensions with identical coordinates as over-constrained).
- **Angled plane** `{"ref": "angled", "base": XY|XZ|YZ, "axis": <an axis in base>, "angle": expression}` (`E_PLANE_AXIS`; 0 < |angle| < 180): the base normal turns about +axis by the right-hand rule; frame u = +axis, n = the turned normal, v = n × u; passes through the origin (put the part origin there if needed). Holes and loft sections are not on angled planes (`E_PLANE_UNSUPPORTED`); a circular cut on an angled plane is not derived as a hole.
- **`to_face`** `"extent": {"type": "to_face", "face": {"point": [x, y, z]}}`: up to the single face (planar or curved) containing the point; the direction follows from which side of the sketch plane the point is on (no `direction`); a body must exist first. The upper box bound is an estimate (not exact).
- **Open shell** `shell` + `"remove_faces": [{"point", "normal"}]`: each point selects exactly one planar face (outer normal = `normal`), only with `method: offset`.

## Thin walls, open profiles, blind and counterbore holes, angle direction (1.5)
The same volume in both CADs (probe_27 / SolidWorks probe_14, 17, 18; `docs/environment.md`).
- **`thin`** `{"thickness", "side"}` (`extrude` and `revolve`, only `new_body` / `join`; one entity in the sketch): closed profile `inside` / `outside` / `mid`; open profile `left` / `right` / `mid` (relative to the drawing direction, in the spec's (u, v) frame). Sharp (mitred) corners. In Fusion a thin revolve is built with an offset in the sketch (only `profile`). `E_THIN_PROFILE`, `E_THIN_THICKNESS`.
- **Open `profile`** `"closed": false`: only with `thin` (otherwise `E_PROFILE_OPEN`).
- **Blind hole** `"depth": {"type": "blind", "depth", "tip_angle"?}`: the depth runs from the start face to the end of the cylinder (counterbore included, tip cone excluded); `tip_angle` default 118, 180 = flat bottom (`E_HOLE_TIP`). **Counterbore** `"counterbore": {"diameter", "depth"}`, not together with a countersink (`E_HOLE_COUNTERBORE`). SolidWorks: Hole Wizard with dimensions bound by equations to the spec values; Fusion: hole feature.
- **Angle direction:** for an angled `revolve` and `pattern_circular`, a positive angle = right hand about +axis. The builders work out each CAD's own rule from the geometry (Fusion revolves towards the sketch normal, SolidWorks along the axis feature's direction).
- Verification: the box of a thin wall (`thin_bbox`), the tube bore, blind hole depth `V_HOLE_DEPTH`, the tip cone `V_HOLE_TIP`.

## Sweep, draft, rib, tapered and two-sided extrude (1.6)
The same volume in both CADs (probe_29 / SolidWorks probe_20, 21; `docs/environment.md`); references `egimli_kutu`, `draftli_kutu`, `boru_dirsek`, `nervurlu_kose`.
- **Extrude `taper_angle`** (degrees): positive grows the profile along the extrude, negative shrinks it; only `distance` / `symmetric`, without thin; a shrinking profile must not collapse onto itself (`E_TAPER`). Box: exact at the growing end with a mitred offset.
- **Extent `two_sides`** `{distance, distance2}`: `distance` along the spec normal, `distance2` against it.
- **`sweep`** `{profile, path, operation}`: the path is one open `profile` (planar); the profile sketch is at the start of the path, on a plane perpendicular to its tangent, and passes through the start point (`E_SWEEP_PROFILE`); the path is a single open entity (`E_SWEEP_PATH`); the arc radius is larger than the profile's reach (`E_SWEEP_RADIUS`). For a circle centred on the path, volume = π r² L and the box is exact.
- **`draft`** `{faces: [{point, normal}], neutral, pull, angle}`: the neutral plane is an origin or offset plane, `pull` parallel to its normal (`E_DRAFT`); with a positive angle the faces' outer normals lean towards `pull` (outer walls narrow in the `pull` direction). The box is not exact; checked by the volume.
- **`rib`** `{sketch, thickness, direction: in_plane}`: one open `profile` (usually one line) on an origin/offset plane, extended up to the body, thickness symmetric about the sketch plane (`E_RIB`). In SolidWorks the material direction is checked through the volume.
- In 1.6 an open `profile` may have a single segment (a sweep path, a rib line).

## Material and mass (1.5)
- `"material": {"name": name, "fusion"?: name, "solidworks"?: name}` only if written on the drawing or given by the user. `name` is the name in the CAD library; `fusion` / `solidworks` when that CAD spells it differently (e.g. SolidWorks `Cast Carbon Steel`, Fusion `Steel, Cast`). No density.
- The builder assigns the material from the library BY NAME; the density comes from the library. SolidWorks: the exact name (case-sensitive), in order the SOLIDWORKS Materials, DIN, Custom and Sustainability databases. Fusion: all libraries, exact first, then case-insensitive. If the library does not have it, nothing is assigned, the build goes on, `V_MATERIAL` + similar names (Fusion). A part without a material gets nothing; the user assigns it later in the CAD.
- If the validator cannot find the name in the Fusion catalogue (`specs/material_library/fusion.json`, `scripts/fusion/list_materials.py`), it warns `W_MATERIAL_FUSION` (information only; SolidWorks names are not listed). `part.number` and `part.description` are written into the CAD.
- Measured: mass (g), centre of mass (mm), inertia at the centre of mass (g·mm²; Ixx, Iyy, Izz and the products Pxy = Σ m·x·y). `checks.mass` (grams) ± `mass_tol_rel` (default 0.005); a fixed drawing mass is not checked in the edited state.

## Validator codes
| Code | Meaning |
|---|---|
| `E_SCHEMA` | does not match the schema (missing/extra field, wrong type, `through_all` outside `cut`…) |
| `E_NAME_FORMAT`, `E_NAME_DUPLICATE` | name format; repeated name |
| `E_EXPR_SYNTAX`, `_FORBIDDEN`, `_UNKNOWN_VAR`, `_MATH`, `E_VAR_CYCLE` | expression errors |
| `E_BARE_NUMBER`, `E_UNIT_MISMATCH`, `E_NON_POSITIVE` | dimension rules |
| `E_REF_UNKNOWN`, `E_REF_ORDER`, `E_REF_TYPE` | feature references (1.3: a point sketch in an extrude/revolve) |
| `E_FIRST_BODY`, `E_FINISH_ORDER` | feature order |
| `E_POLYLINE_NOT_ORTHO`, `E_POLYLINE_DEGENERATE`, `E_REVOLVE_AXIS` | geometry rules |
| `E_PROFILE` | 1.2 profile (< 10 points, x/c outside 0…1, not Selig, repeated points, zero area, wrong direction); 1.3 section (not 8–64 points, outside −0.5…0.5 or not unit size, not starting at the top middle, repeated closing point, CW, self-intersecting) |
| `E_LOFT_SECTIONS`, `E_LOFT_ORDER`, `E_LOFT_END` | not parallel / same sketch / a point in the middle / only two points; not ordered or the same plane; an end condition on a section that is not a point |
| `E_SHELL` | the body is not a sectioned loft or a section is smaller than 2 × thickness (`inner_loft`); `remove_faces` + `inner_loft` |
| `E_COUNTERSINK` | countersink diameter ≤ hole diameter or angle ≥ 180° |
| `E_SPEC_VERSION` | a newer field in an older spec version |
| `E_CORNER_RADIUS`, `E_ARC_RADIUS`, `E_PROFILE_OPEN`, `E_PROFILE_SELF_INTERSECT` | 1.4 arc geometry |
| `E_PLANE_AXIS`, `E_PLANE_UNSUPPORTED` | the angled plane's axis is not in the base plane; a hole/loft on an angled plane |
| `E_FIXED_REF`, `E_FIXED_LOOP`, `E_FIXED_MIXED` | unknown name; an outline that does not close / has a zero-length segment / < 2 segments; `fixed_loop` with another entity |
| `E_THIN_PROFILE`, `E_THIN_THICKNESS`, `E_HOLE_TIP`, `E_HOLE_COUNTERBORE` | 1.5 thin wall and hole rules |
| `E_TAPER`, `E_SWEEP_PROFILE`, `E_SWEEP_PATH`, `E_SWEEP_RADIUS`, `E_DRAFT`, `E_RIB` | 1.6 tapered extrude, sweep, draft, rib rules |
| `E_MATERIAL` | `checks.mass` without a material |
| `W_MATERIAL_FUSION` | the material name is not in the Fusion library (not assigned in Fusion; a close name may go into `fusion`) |
| `W_UNUSED_VAR`, `W_UNUSED_SKETCH`, `W_UNUSED_FIXED`, `W_ASSUMPTIONS` | warnings; the spec is valid |
