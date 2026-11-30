---
name: SolidWorks modelling
cad: solidworks
lang: en
description: Recipes for parts built in SolidWorks - loft and shell notes, Hole Wizard, material names, manual fixes
---
# SolidWorks modelling recipes (for image-analyst-en; source: SolidWorks probe_06–25 and `docs/environment.md`)
English twin of `skills/solidworks/solidworks_modelleme.md`; keep both in step. Attach this skill when the part is built in SolidWorks. There is no training video behind it; the rules come from the builder's verified behaviour in SolidWorks. The general order and the shape recipes are in `docs/en/spec-quick.md` "Modelling strategy". Do not build a step by another route than the recipe below; without a recipe go back to the general strategy, and if that has none, `uncertainties`.

## Coverage
- Every element of part_spec 1.0–1.6 is built in SolidWorks, including `loft` (two / many sections, point ends), `section`, `point`, `airfoil`, `shell` `method: inner_loft`, `fixed_geometry` (`fixed_loop`, `fixed_points`, DXF, countersinks). Assemblies with assembly_spec 1.1 (mates).
- The short-route recipes still apply: a hopper sloped on four sides = plain box `extrude` → `draft` on the side faces (or extrude `taper_angle`) → `shell`; a conical tube = open `profile` `revolve` + `thin`; a straight spout = `extrude join symmetric`. Use a loft only when the sections really differ in shape.

## Lofts and shells (result differences specific to SolidWorks)
- Spline sections are dimensioned from every fit point with variables (fully defined); the more sections, the slower the sketch (the fvs60 wing took ~8 min). Do not add unnecessary stations.
- A SolidWorks loft may differ in volume from Fusion's by ~0.1–1.4 % (spline parametrisation); that difference is not a spec error, the box bulge is a warning.
- An `inner_loft` shell is built with SolidWorks' own `Shell` command (thickness perpendicular to the surface; in Fusion in the section plane).

## Holes (Hole Wizard)
- **Standard bolt hole:** `"standard": {"designation": "M8", "fit": "clearance_normal"}` + `diameter` ISO 273 normal (M3 3.4, M4 4.5, M5 5.5, M6 6.6, M8 9, M10 11, M12 13.5, M16 17.5, M20 22). Hole Wizard builds it with the standard data.
- **Blind hole** (`blind`, `tip_angle`), **counterbore** (`counterbore`), **countersink** (`countersink`): built with Hole Wizard. The dimensions may be non-standard; write the drawing's value, do not force it to a table.
- A plain `through_all` hole without a standard is a circular cut; name the hole type in the feature name (`M8_Holes`).
- For a blind hole without a tip angle on the drawing do not write `tip_angle` (118°). For a flat bottom `"tip_angle": "180"` with a variable.

## Material (SolidWorks library; the name EXACT and case-sensitive)
- **SOLIDWORKS Materials:** `Cast Carbon Steel`, `Plain Carbon Steel`, `AISI 1020`, `AISI 304`, `Gray Cast Iron`, `6061 Alloy`, `6061-T6 (SS)`, `1060 Alloy`, `Brass`, `Copper`, `ABS`, `Nylon 6/10`.
- **SOLIDWORKS DIN Materials:** DIN-numbered names, e.g. `1.0038 (S235JRG2)` (spelled exactly as on the drawing).
- If the name is not found, the builder assigns nothing and reports `V_MATERIAL`. If unsure, write the drawing's name and add "SolidWorks name to be confirmed" to `notlar`.
- If Fusion spells it differently (`Steel, Cast`), add `material.fusion`; `material.name` stays the SolidWorks name.

## SolidWorks behaviour (the builder handles it; what to write in the spec)
- Angled revolve and pattern: write "positive angle = right hand about +axis"; the builder turns it according to the axis feature's direction.
- Thin wall: on a closed profile `inside` / `outside` / `mid` are independent of the drawing direction. On an open profile `left` / `right` are written in the spec's (u, v) frame; the builder flips them if the sketch is mirrored.
- The template may be Turkish (plane names "Ön/Üst/Sağ Düzlem"). Always write planes as `XY` / `XZ` / `YZ` in the spec.

## SolidWorks commands not yet in the spec (not written into the spec; put "by hand in SolidWorks" into `notlar`)
- (In the spec since 1.6: `draft`, `rib`, `sweep`, extrude `taper_angle`.) `Wrap`, `Dome`, sheet metal (`Base Flange`, `Edge Flange`), weldments (`Weldments`), `Split`, `Combine`.

## When suggesting manual fixes in SolidWorks to the user
- Changing a dimension: `Tools → Equations` (Global Variables, the same names as the spec variables). After a change, `Ctrl+Q` (full rebuild).
- Fixing a feature: in the FeatureManager, the feature (named by its spec id) → `Edit Feature` / `Edit Sketch`. The rollback bar goes back to an earlier state.
- Hole Wizard position: the `<hole>_Sketch` sub-sketch; its dimensions are in `<hole>_Profil`.
- Material: in the FeatureManager `Material` → `Edit Material`; mass: `Evaluate → Mass Properties`.
