# SolidWorks builder rules

Goal: a clean, parametric feature tree that the user can open in SolidWorks and adjust by hand.

## 1. Parametric structure
- Every meaningful dimension is bound to a global variable (Equations), e.g. `"Base_Width" = 120`. Sketch dimensions are linked to these variables by equations; no dimension stays a bare number.
- Variable names are ASCII in `Word_Word` form: `Base_Width`, `Hole_Diameter`, `Hole_Spacing_X`.
- Dimensions defined as derived in the spec are written as equations (e.g. `Hole_Edge = Base_Width / 2 - 10`), not as constants computed by hand.
- The document unit system is set explicitly to MMGS (mm, g, s).

## 2. Naming
- Every feature and sketch is renamed right after it is created: `Base_Plate`, `Base_Plate_Sketch`, `M8_Holes`, `Edge_Chamfer`.
- The code never relies on SolidWorks' automatic names (Sketch1, Boss-Extrude1); they depend on creation order and mean nothing to the user. Dimension references (`D1@...`) use the names we gave.

## 3. Sketches
- Every sketch must be FULLY DEFINED. Check its status through the API before closing it; if it is not fully defined, do not create the feature, report the error.
- Sketches are tied to the origin and the reference planes. Symmetric parts are centred on the origin.
- One sketch = one design intent. Do not pile complex profiles into one sketch.
- Automatic relations / snapping must be off while geometry is added; otherwise the API may add unwanted relations.
- Prevent the "Modify" dialog from opening while dimensions are added: switch the user preference off temporarily and restore its OLD VALUE afterwards.

## 4. Feature order
1. Base body (the largest, simplest form)
2. Additional bodies (bosses)
3. Cuts and pockets
4. Holes: prefer Hole Wizard (it carries standard hole data). If it is unreliable through the API, use a circular cut, name the hole type in the feature name (`M8_Holes`) and record it in tasks/lessons.md.
5. Patterns and mirrors: a repeated feature is patterned, not copied.
6. Fillets and chamfers LAST.
- Use mid-plane / symmetric extrusions where appropriate.

## 5. Selection
- Default planes are found by their RefPlane order in the feature tree (1: Front, 2: Top, 3: Right), not by name. Even with an English UI the template may rename the planes; the order does not change.
- For edges and faces, objects returned by the API are used first. If selection by coordinates is needed, the coordinates come from the spec, and the number and type of the selected objects are checked afterwards.
- Standard views are opened by ID, not by name.

## 6. Units and pywin32
- The SolidWorks API uses SI units: metres and radians. The spec holds mm and degrees. Conversion happens in ONE helper module (`sw/units.py`); `/1000` is written nowhere else.
- The default part template path is not hard-coded; it is read from the user preferences.
- Known pywin32 traps (verified in phase 0, results in docs/environment.md):
  - Some parameters need a VARIANT (e.g. an empty dispatch VARIANT for the Callout parameter of SelectByID2).
  - Methods with byref outputs (e.g. save error / warning codes) need `VARIANT(VT_BYREF | VT_I4, 0)`.

## 7. Checks after every feature
- Is the returned feature object not None?
- Are there errors or warnings after the rebuild?
- On an error STOP: report the error and the last successful step. Do not retry by changing parameters at random.

## 8. Verification and output
- After the build, volume, bounding box and critical dimensions are read from the API and compared with the spec. Tolerance: length ±0.01 mm, volume ±0.01 % relative.
- Front, top, right and isometric view images go under `outputs/<part>/views/`.
- Saved as `outputs/<part>/<part>.SLDPRT` and `<part>.step`. No overwriting.
- `outputs/<part>/report.md`: global variables, feature list, measured vs expected values, assumptions.
- Editability test: at least one global variable is changed → rebuild → the expected new volume is verified → the value is restored.

## 9. Repeatability
- The builder reads the spec file and builds the model FROM SCRATCH. Same spec → same model.
- The builder never tries to "patch" an open document: the spec is corrected and the model is rebuilt.
