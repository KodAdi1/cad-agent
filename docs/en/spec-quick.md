# part_spec quick reference (for image-analyst-en; 1.0–1.6)
English twin of `docs/spec-hizli.md`; keep both in step. This page is enough to write a spec. Rules and detail: `docs/en/part-spec.md`. Open the schema (`specs/part_spec.schema.json`) only for a rare field missing here. The validator reports every error with a code and a JSON path. Expressions are strings: variables, numbers, `pi`, `+ - * / ( )`, `sqrt`, `sin/cos/tan` (degrees), `asin/acos/atan` (return degrees; when an angle follows from two dimensions do not measure it, write `atan(Opposite / Adjacent)`); the only bare number is `"0"`.

## Top level
```json
{"spec_version": "1.4", "part": {"name": "Gear_Wheel", "description": "...", "material": "info"},
 "inputs": ["outputs/gear_wheel/girdi/front.png"],
 "variables": [{"name": "Plate_Width", "value": 120, "unit": "mm", "source": "verildi", "note": "120 in the front view"},
               {"name": "Hole_Edge", "expr": "Plate_Width / 2 - 15", "unit": "mm", "source": "turetildi"}],
 "features": [], "uncertainties": [{"about": "Arm_Width", "question": "The arm width is not on the drawing; is 5 mm right?"}],
 "checks": {"bbox_min": ["-Plate_Width / 2", "0", "-Plate_Length / 2"], "bbox_max": ["...", "...", "..."], "volume": "..."}}
```
- `spec_version`: the smallest version needed. 1.0 basic; 1.1 `fixed_geometry`, countersinks; 1.2 `polygon`, `airfoil`, two-section loft; 1.3 `section`, `point`, N-section loft, closed `shell`; 1.4 `corner_radius`, `slot`, `profile`, `angled`, `to_face`, `remove_faces`; 1.5 `thin`, open `profile`, blind/counterbore holes, `material`, `checks.mass`; 1.6 `sweep`, `draft`, `rib`, `taper_angle`, `two_sides`.
- `unit`: `mm` | `deg` | `adet` (a count). `source` (fixed identifiers): `verildi` (given) | `gorselden` (measured or scaled from an image) | `VARSAYIM` (assumed; asked at the approval gate) | `turetildi` (derived, with `expr`).
- Names: `Word_Word`, ASCII, starting with a capital letter; variable and feature names unique together. `part.name` = the folder name (`gear_wheel` → `Gear_Wheel`).

## Planes (`plane`)
| Pattern | (u, v) | normal |
|---|---|---|
| `{"ref": "XY"}` | (+X, +Y) | +Z |
| `{"ref": "XZ"}` | (+X, −Z) | +Y |
| `{"ref": "YZ"}` | (−Z, +Y) | +X |
| `{"ref": "offset", "base": "XY", "distance": "D"}` | the base's | the base's (D away) |
| `{"ref": "face", "point": ["x", "y", "z"], "normal": "+Z"}` | that of the origin plane perpendicular to the normal | outwards |
| `{"ref": "angled", "base": "XZ", "axis": "X", "angle": "A"}` (1.4) | u = +axis, v = n × u | the base normal turned about +axis, right hand |

`direction`: `normal` | `reverse` (relative to the plane normal). Down from the top face: `face` normal `+Y`, `reverse`.

## Sketch entities (`{"id", "type": "sketch", "plane", "entities": [...]}`)
- `{"type": "rectangle_center", "center": ["u", "v"], "width": "W", "height": "H"}`; `rectangle_corner` the same, `corner` = the smallest corner. 1.4: `"corner_radius": "R"`.
- `{"type": "circle", "center": ["u", "v"], "diameter": "D"}`
- `{"type": "polyline_closed", "points": [["u", "v"], ...]}`: edges parallel to u/v; no two consecutive edges in the same direction.
- `{"type": "polygon", "points": [["u", "v"], ...]}` (1.2): closed line with free angles (e.g. a tooth trapezoid).
- `{"type": "slot", "center": ["u", "v"], "length": "L", "width": "W", "orientation": "u"}` (1.4): length = between the arc centres.
- `{"type": "profile", "start": ["u", "v"], "segments": [["line", "u", "v"], ["arc", "u", "v", "R", "ccw"], ["tangent_arc", "u", "v"]]}` (1.4): closed; arc is the minor arc; tangent_arc is tangent to the previous segment and cannot be first.
- `{"type": "point", "at": ["u", "v"]}` (1.3, loft ends only), `section` (1.3 body section; `{"superellipse": 2}` alone and outside a loft is built as a native CAD ellipse), `airfoil` (1.2 wing), `fixed_loop` (1.1 DXF): `docs/en/part-spec.md`.
- One design intent per sketch; several closed entities are not nested.

## Features
```json
{"id": "Body", "type": "extrude", "sketch": "Body_Sketch", "operation": "new_body",
 "extent": {"type": "distance", "distance": "H", "direction": "normal"}}
```
- `extrude` extent: `distance` (+`direction`) | `symmetric` (total) | `through_all` (`cut` only) | `to_face` `{"face": {"point": [x, y, z]}}` (1.4). `operation`: `new_body` (first and only) | `join` | `cut`.
- `{"id", "type": "revolve", "sketch", "axis": "Y", "operation", "angle": "A"}`: sketch on an origin plane, axis in that plane, profile on one side of the axis; no `angle` = full turn, positive = right hand about +axis.
- Thin wall (1.5, `new_body`/`join` extrude and revolve): `"thin": {"thickness": "T", "side": "inside"}`; closed profile `inside`/`outside`/`mid`, open profile (`{"type": "profile", "closed": false, ...}`, only with thin) `left`/`right`/`mid` (relative to the drawing direction). Tube, bowl, box wall, sheet section → a single line/profile + thin.
- `{"id", "type": "hole", "plane", "positions": [["u", "v"]], "diameter": "D", "direction": "reverse", "depth": {"type": "through_all"}, "countersink": {"diameter": "Dc", "angle": "Ac"}, "standard": {"designation": "M8", "fit": "clearance_normal"}}`. `countersink` and `standard` are optional. ISO 273 normal: M6 6.6, M8 9, M10 11. 1.5 blind hole `"depth": {"type": "blind", "depth": "L", "tip_angle": "118"}` (depth from the start face to the end of the cylinder, counterbore included; `tip_angle` 180 = flat bottom, otherwise 118); counterbore `"counterbore": {"diameter": "Dk", "depth": "Lk"}` (not together with a countersink).
- `{"id", "type": "pattern_circular", "features": ["Seed"], "axis": "Z", "count": "N", "angle": "A"}`: no angle = equal spacing over a full turn.
- `{"id", "type": "pattern_rectangular", "features": [...], "dir1": {"axis": "+X", "count": "N", "spacing": "S"}, "dir2": {...}}`
- `{"id", "type": "mirror", "features": [...], "plane": "YZ"}`: only `extrude`, `revolve`, `hole` can be patterned/mirrored (a pattern feature cannot be a source).
- `{"id", "type": "fillet", "edges": {"by": "points", "points": [["x", "y", "z"]], "expect_count": 4}, "radius": "R"}`; `chamfer` the same with `distance`. Point = the middle of the edge (model coordinates).
- `{"id", "type": "shell", "thickness": "T", "remove_faces": [{"point": [x, y, z], "normal": "+Y"}]}` (1.4 open; without `remove_faces` closed, 1.3).
- `{"id", "type": "loft", "sections": ["S1", "S2"], "operation", "ends": {"end": "tangent"}}` (1.2/1.3).
- 1.6 (`spec_version: "1.6"`): extrude `"taper_angle": "A"` (degrees; positive grows the profile along the extrude, negative shrinks it; only `distance`/`symmetric`, without thin); extent `two_sides` `{"type": "two_sides", "distance": "L1", "distance2": "L2"}` (L1 along the normal, L2 against it).
- `{"id", "type": "sweep", "profile": "Section_Sketch", "path": "Path_Sketch", "operation"}` (1.6): the path is one open `profile` (line/arc/tangent_arc); the profile sketch is at the start of the path, on a plane perpendicular to it, and passes through the start point (e.g. a path in XY starting along +X → the profile in YZ, centred on the start point); arc radius > profile radius. Tubes, handles, arms, wire.
- `{"id", "type": "draft", "faces": [{"point": [x, y, z], "normal": "+X"}], "neutral": {"ref": "XZ"}, "pull": "+Y", "angle": "A"}` (1.6): draft; with a positive angle outer walls narrow in the `pull` direction; neutral plane origin/offset; before shell and fillet.
- `{"id", "type": "rib", "sketch": "Rib_Sketch", "thickness": "T", "direction": "in_plane"}` (1.6): the sketch is one open `profile` (usually one line) on an origin/offset plane, extended up to the body; thickness symmetric about the sketch plane.

## Material and mass (1.5, `spec_version: "1.5"`)
```json
"material": {"name": "Cast Carbon Steel"},
"part": {"name": "...", "number": "GW-001"},
"checks": {"mass": "636.48", "mass_tol_rel": 0.01}
```
- Only if written on the drawing or given by the user. `name` = the drawing's material name, spelled as in the CAD library (English: "cast carbon steel" → `Cast Carbon Steel`). No density: the builder assigns the material from the library BY NAME; if the library does not have it, it assigns nothing and the report says so (`V_MATERIAL`). Do not read the library list.
- No material on the drawing → no `material`; add "No material on the drawing: is there a material to assign?" to `uncertainties` (no answer → nothing assigned).
- `checks.mass` in grams (the drawing's mass); `mass_tol_rel` default 0.005. A mass needs a `material`.

## Fewest features (speed and editability)
- A repeated thing is drawn once: tooth, hole, pocket, arm → seed + `pattern_circular` / `pattern_rectangular` / `mirror`.
- A rotationally symmetric body (hub, rim, shaft, flange) → half-section sketch + one `revolve`.
- Symmetric extrude → `symmetric`. Cuts of the same depth in the same sketch.
- If the drawing says "can be built with N features", that is the target; justify any more in `notlar`.
- A protrusion added to a body (tooth, lug) is not drawn as a shape that runs into the body: its base sits on the body's circle with `profile` + `["arc", u, v, R, "ccw"]`; the intersection of its side edge with the circle is a derived variable (L = b - sqrt(b*b - (a*a + R1*R1 - R0*R0)), b = R1*cos(h) - a*sin(h); a half tip width, h half angle, R1 tip radius, R0 root radius).
- The part is ONE body after every feature: a `join` / pattern must touch the existing body. Pieces that connect only through another feature (a rim and a hub joined by arms) are added AFTER that connecting feature: rim → arm + pattern → hub (`E_BODY_COUNT`).
- Dimensioned geometry is drawn, undimensioned gaps are not invented: if the arm width says `C*2`, draw the arm rectangle + pattern (the pockets remain between the arms by themselves), not a pocket profile.

## Modelling strategy (CAD-independent)
The plan follows this order and these recipes; no route outside the recipes is invented; when unsure, `uncertainties`.
- Order: main load-carrying body (`new_body`) → secondary bodies (`join`) → protrusions/channels the shell must wrap (`join`/`cut`) → `shell` → holes/cuts through the wall and ribs → patterns/mirrors → fillets/chamfers last.
- Rotational parts on one axis: axis Y, sketch XY (u = radius, v = height).
- A dimension that sits against a neighbouring surface is not guessed as a number: a derived variable or `to_face`. Inner size = outer − 2·T, inner corner R = R − T, fit = opening − 2·clearance (clearance a separate variable; asked if not on the drawing).
- Identical holes: one diameter variable, one `hole` (positions) or seed + pattern. A texture with a fixed pitch: `pattern_rectangular` `spacing`; a centred seed u0 = −(N−1)·S/2.
- A transition from a straight line to a curve is a `tangent_arc` (an `arc` without tangency leaves a kink). If a fillet will not compute, its radius is not blindly reduced: the profile is smoothed.
- Junction edges to be filleted later are drawn aligned on the same variable (handle top edge = cup top edge).
- A box/tube open at both ends: `shell` + both end faces in `remove_faces`.
- A closed pocket that cannot come out of a mould (undercut): `uncertainties`.
- On a part that looks symmetric, a drawing dimensions a feature (corner radius, slope, chamfer, flange) on ONE side only: apply it to the other side too (symmetric profile, same variable). Do not if the other side clearly differs in the view; if unsure, `uncertainties` (tractor front rim: R9/R12 on one side only, the other side drawn sharp → +6 % volume).

**Shape recipes** (T = wall, R = corner radius):
- Open-ended housing: `rectangle_center` + `corner_radius` → `extrude symmetric` → `shell` T, `remove_faces` both ends.
- Tower/box open at the bottom: `face` sketch `rectangle` + `corner_radius` → `extrude` → `shell` T, `remove_faces` bottom.
- Snap-in end cap: tab (opening − 2·clearance, R − T) `extrude join` inwards → outer plate `join` → step `join` → `shell`, `remove_faces` the tab's inner face.
- Thin rotational cup/funnel/bowl: open `profile` in XY (`tangent_arc`) → `revolve` Y + `thin` T `inside` (or a closed half section `revolve` + `shell` open at the top).
- Conical tube/chimney: open `profile` with a sloped line → `revolve` + `thin`; a bottom hole as a `cut` after shell/thin.
- Grooved base: base `extrude symmetric` → one groove `slot` `cut` → `pattern_rectangular` `spacing` → `shell` open at the bottom → the part on top `join` → trim what runs inside with a `revolve cut`.
- Rotational lid + top socket: section + lip (inner diameter = mouth + clearance) `revolve` → top block `join` → U-channel `cut` (BEFORE the shell) → `shell` open at the bottom → fillet.
- Perforated tube: `extrude symmetric` → `shell` both ends open → `hole` with N positions, one diameter, `through_all` → fillet.
- Handle: after the cup body, a `profile` on a side plane → `extrude join symmetric` → finger gap `cut` → the end running inside trimmed with a `revolve cut` → fillet.
- Jug/cup with a spout: half section (`tangent_arc`) `revolve` → mouth/spout `extrude join symmetric` (BEFORE the shell) → `shell`, `remove_faces` top + spout top → V-notch `cut` → fillet.
- Lid + inner tube in one section: one closed `profile` (concave top `tangent_arc` + tube) → one `revolve`.
- Plate with a seat: `rectangle_center` + `corner_radius` `extrude` → `circle` (seated diameter + clearance) `cut` to a depth → fillet.
- Shell + ribs: body → `shell` → `rib` (one-line open `profile`, between two walls touching the body) → pattern/`mirror` → fillet.
- Cable pass-through in a wall: inner footprint (outer − 2·T, R − T) `rectangle_center` `cut` through one wall thickness or `to_face`.
- Sloped wall (1.6): a protrusion/recess sloped in one direction → extrude `taper_angle` (a lid boss at −4°, for example); the side faces of a moulded body → `draft` (neutral plane = parting face, `pull` = mould opening direction, never on contact/seating faces); conical rotational → `revolve`.
- Steering wheel / wheel spoke, flattened bar (traktor steering wheel ↔ CATIA): two different dimensions in two views are not a contradiction (wide "Ø35" in the top view, thin "Ø15" in the section): the section is a flattened ELLIPSE.
  - **Section:** a lone `section` `{"superellipse": 2}`, `width` = the wide dimension, `height` = the thin one.
  - **Spoke:** `extrude join` on an angled plane perpendicular to its axis (`angled`, axis = the horizontal width direction).
  - **Ends:** the spoke starts INSIDE the hub (its start face touches the hub bottom: start height = thickness/2 · cos angle). It ends at the centre of the rim tube (its end stays inside the tube).
  - **Angle:** not measured; derived with `atan` from two points of the spoke axis: the axis height at the hub edge (in the section, the vertical dimension at the hub edge without Ø; on the tractor "12": not the thickness, the thickness is "Ø15") and the centre of the rim tube.
  - **Rim height:** check in the view whether the top line of the height dimension goes to the centre line of the tube or to its top (tractor "100" = hub bottom → tube centre, 110 overall; verified against CATIA).
  - **Then:** circular pattern → hub `revolve join`.
- Tube, handle, arm, wire, elbow (1.6): section + path → `sweep` (the path a planar open `profile`, arc radius > section radius; a hollow tube → an outer-diameter `sweep` + a second inner-diameter `sweep` `cut` along the same path; verified in both CADs).

## Common errors
`E_BARE_NUMBER` (a number instead of a variable), `E_UNIT_MISMATCH` (`deg` on a length), `E_REF_ORDER` (a reference must be defined first), `E_REF_TYPE` (the source of a pattern/mirror), `E_FINISH_ORDER` (fillets/chamfers last), `E_FIRST_BODY`, `E_POLYLINE_NOT_ORTHO` (a sloped edge → `polygon` or `profile`), `E_REVOLVE_AXIS`, `E_PART_NAME`.
