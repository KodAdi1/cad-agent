---
name: Fusion modelling
cad: fusion
lang: en
description: Recipes for parts built in Fusion - Fusion-specific recipes, material names, pitfalls, manual fixes in Fusion
---
# Fusion modelling recipes (for image-analyst-en; sources: training videos v1/v2 + probe_26–28)
English twin of `skills/fusion/fusion_modelleme.md`; keep both in step. Attach this skill when the part is built in Fusion. The general order and the shape recipes are in `docs/en/spec-quick.md` "Modelling strategy"; only Fusion-specific items are here. Do not build a step by another route than the recipe below; without a recipe go back to the general strategy, and if that has none, `uncertainties`.

## Lofts, sections, DXF and assemblies (in both CADs)
- `loft` (1.2 two sections, 1.3 N sections + `section` / `point`), `airfoil` (1.2), `shell` `method: inner_loft`, `fixed_geometry` / `fixed_loop` / `fixed_points` (1.1, DXF) and assemblies (assembly_spec 1.1, mates) are built in SolidWorks too.
- Use them freely; where a recipe exists (below), prefer it. In a Fusion assembly every component needs one concentric (hole) mate with its partner (the rigid joint is built from the hole edge).

## Fusion-specific recipes
- **Box / hopper sloped on four sides:** first the 1.6 `draft` (plain box `extrude` → `draft` on the side faces, neutral plane = the bottom, `pull` +Y) or extrude `taper_angle` in one step. The loft route (below) only when the top and bottom sections really differ in shape (verified, `outputs/egimli_hazne`):
  1. bottom section sketch in `XZ`: `rectangle_center` + `corner_radius`;
  2. top section sketch on `{"ref": "offset", "base": "XZ", "distance": "Height"}`, a larger `rectangle_center` + the same `corner_radius`;
  3. `loft` `new_body`;
  4. `shell` T, `remove_faces` the top face (`normal: +Y`).

  If a slope angle is given, top width = bottom width + 2·Height·tan(angle) as a derived variable.
- **Conical tube open at both ends:** two `circle` sections `loft` → `shell` T, `remove_faces` both ends. (For a rotational tube sloped in one direction the general recipe: open `profile` + `revolve` `thin`.)
- **Conical spout / mouth (jug):** body `revolve` → spout from two sections on `offset` planes, `loft` `join` (BEFORE the shell) → `shell`, `remove_faces` top + spout top → V-notch `cut` → fillet.
- **Fuselage, wing, smooth multi-section shape:** `section` sections + `loft` (ends `point` + `ends` `tangent`). With 27+ sections Fusion's `shell` fails → `shell` `method: inner_loft`.
- **Plate from a DXF:** use the output of `scripts/dxf_to_spec.py` (`fixed_loop`) as it is; holes as `fixed_points`.
- **Thin-walled revolve:** in Fusion the sketch entity must be a `profile` (not a rectangle or `circle`): the builder makes the wall with an offset in the sketch.

## Fusion pitfalls (they affect the spec directly)
- **Parameter names read as units are rejected** (`E_CAD_PARAM_NAME`): no single-letter or unit-like variable names (A, B, C, N, L, Mm, Deg, In, Ft, G…). Letter dimensions on a drawing become meaningful names: A → `Outer_Top_Diameter`, C → `Dim_C`.
- **Material names differ in the Fusion library.** If `material.name` is the SolidWorks spelling, put the Fusion name into `material.fusion`:

  | Drawing / SolidWorks | Fusion |
  |---|---|
  | Cast Carbon Steel | Steel, Cast |
  | Plain Carbon Steel | Steel, Carbon |
  | AISI 304 | Stainless Steel AISI 304 |
  | 6061 Alloy / 6061-T6 | Aluminum 6061 |
  | Gray Cast Iron | Iron, Gray |
  | ABS | ABS Plastic |
  | Brass, Copper, Steel | the same |

  For a name not in the list use the close name in the `W_MATERIAL_FUSION` warning. Fusion's density may differ ("Steel, Cast" 7850, drawing 7800): a mass difference is a `W_MASS` warning; the geometry is never changed.
- The builder works out Fusion's revolve and pattern direction: in the spec always write "positive angle = right hand about +axis".

## Fusion commands not yet in the spec (not written into the spec; put "by hand in Fusion" into `notlar`)
- (In the spec since 1.6: extrude `taper_angle`, `draft`, `sweep`, `rib` — `docs/en/spec-quick.md`.) `Coil` (cylinder diameter = the body, `Section Position: Outside`).
- `Split Body` (separating an end cap; split the profiles one by one), `Split Face` + `Appearance` (a colour band).
- `Combine` `Cut` + `Keep Tools` (a lid sitting on a sloped face with zero clearance), multiple bodies / components / joints (assembly phase).

## When suggesting manual fixes in Fusion to the user
- Changing a dimension: `Modify → Change Parameters` (the spec variables are there, with the same names).
- Fixing a feature: in the Timeline, right-click the feature → `Edit Feature` / `Edit Sketch`. Clicking a body underlines the steps that affect it.
- Remove a body with `Remove` (`Delete` breaks the history and its dependants). Drag the History Marker to go back.
- Section check: `Inspect → Section Analysis` (create it once, switch it on and off under Browser > Analysis).
- Material: `Modify → Physical Material`; mass: `Inspect → Properties`.
