# cad-agent

An AI agent that turns a drawing, a photo or a written description into a **parametric part with an editable feature tree** in SolidWorks or Autodesk Fusion, and only hands it over once independent checks have measured it.

Most "AI for CAD" demos produce either dead geometry or a script nobody can verify. I wanted something an engineer can open and keep editing: named features, global variables, fully defined sketches, and a report that says what was measured and what was assumed.

> **Status: early.** It builds real parts in both CADs and has a solid test suite, and a lot more CAD coverage is on the way (see [Coming soon](#coming-soon)). The internal docs and working notes are in Turkish; this README and the UI are in English.

## How it works

```
 inputs (image / PDF / text)
        │
        ▼
 image-analyst (LLM, read-only)  ──►  part_spec (typed JSON: variables + features)
        │                                   │  schema + rule validator
        ▼                                   ▼
 approval gate (you)  ◄── sketch preview, every value with its source (given / measured / ASSUMED)
        │
        ▼
 deterministic builders: SolidWorks (COM, pywin32)  |  Fusion (in-app bridge add-in)
        │
        ▼
 independent checks: volume, bounding box, holes, fully defined sketches,
 feature order, unbound parameters, an edit test (change a variable → rebuild → re-measure)
        │
        ├── pass ──► SLDPRT / f3d + STEP + views + report
        └── fail ──► the failure goes back to the agent as evidence (max. 3 rounds)
```

The language model never touches the CAD. It proposes a spec; Python builders turn the spec into features; the checks decide. A result is never accepted because the agent says it worked.

## What it can build today

Both CADs build the same spec (part_spec 1.0–1.6):

- **Sketches:** rectangles (with corner radius), circles, slots, polygons, closed and open profiles with arcs and tangent arcs, ellipses, splines and airfoil sections, fixed geometry from DXF.
- **Features:** extrude (distance, symmetric, through all, up to face, two sides, taper, thin wall), revolve, loft (2…N sections, point ends), sweep, shell (incl. inner-loft shells), draft, rib, Hole Wizard holes (through, blind, counterbore, countersink), linear / circular patterns, mirror, fillet, chamfer, offset and angled planes.
- **Engineering data:** material by library name, mass properties, a drawing's mass as a check.
- **Assemblies (CLI):** mates between part faces and axes (SolidWorks mates, Fusion joints), interference check.

The full coverage table, feature by feature, is in [`docs/feature_kapsami.md`](docs/feature_kapsami.md).

## Coming soon

Planned CAD features, roughly in the order I expect to add them. Each one lands in both SolidWorks and Fusion, behind an API probe, a reference part and the regression suite:

- **Lofts and sections:** twisted sections (a dimensioned rotation per section), guide curves, boundary features.
- **Smarter repair:** a fillet, chamfer, shell or draft that fails on difficult geometry (e.g. a sharp airfoil trailing edge) goes back to the agent as evidence instead of stopping the run; edge selection by whole loops.
- **Fillets and chamfers:** variable-radius and face fillets, angle-distance and two-distance chamfers.
- **Bodies:** multi-body parts, combine (add / subtract / intersect), split, move and copy bodies, body patterns.
- **Sketches:** sketch patterns and mirrors, offset curves, projected edges, text.
- **Extrudes and references:** up to next face, offset start, different distances per side; reference axes, points, three-point and normal planes.
- **Patterns:** along a curve and driven by sketch points.
- **Threads and gears:** cosmetic threads with thread data, modelled threads, helices and springs, real involute gear teeth.
- **Surfaces:** surface extrude, revolve and loft, fill, knit, trim and thicken.
- **Sheet metal and weldments:** base and edge flanges, bends, flat patterns; structural members and cut lists.
- **Assemblies in the UI:** sub-assemblies, angle / parallel / tangent mates, gear and rack mates, motion, and parts brought in as STEP, f3d or SLDPRT.
- **Drawings and variants:** 2D drawing views with dimensions, BOM, configurations and design tables.

It runs on Windows only for now (SolidWorks COM API, Fusion add-in).

## Requirements

- Windows 10/11, Python 3.13
- Autodesk Fusion and/or SolidWorks 2024 (the tool never starts a CAD itself; open it first)
- [Claude Code](https://claude.com/claude-code) for the agent steps (your own login, or an API key)

## Quick start

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt

# tests (no CAD needed)
.venv\Scripts\python.exe -m unittest discover -s tests

# build a reference part from its spec (Fusion: install the add-in first, see docs/kurulum.md)
.venv\Scripts\python.exe scripts\build_part.py tests\reference_parts\taban_plaka\spec.json --cad solidworks

# the UI (opens in your browser, 127.0.0.1 only)
.venv\Scripts\python.exe -m ui.server
```

Setup details (Fusion add-in, Claude Code login) are in [`docs/kurulum.md`](docs/kurulum.md); the command list is in [`CLAUDE.md`](CLAUDE.md).

## Safety rules the tool keeps

- It only works with CAD documents it created itself; it never closes, saves or edits yours.
- It writes only under `outputs/<part>/` (or a folder you pick), never overwrites a file, never deletes one.
- The UI listens on 127.0.0.1 only.

## Repository layout

| Folder | What is in it |
|---|---|
| `specs/` | part and assembly spec schemas, validators, expressions, geometry, the sketch preview |
| `sw/`, `fusion/` | the two builders (Fusion code runs inside Fusion through `fusion_addin/CadAgentBridge`) |
| `verify/` | CAD-independent checks and reports |
| `ui/` | the browser UI and the run pipeline (agent calls, approval gate, correction rounds) |
| `scripts/` | command-line tools; `scripts/sw/` and `scripts/fusion/` hold the API probes behind every builder decision |
| `skills/` | CAD-specific modelling recipes the agent can be given |
| `tests/` | unit tests, reference parts and recorded CAD results |
| `docs/`, `tasks/` | specs, environment notes and working notes (Turkish) |

## How it was built

Developed with [Claude Code](https://claude.com/claude-code). `CLAUDE.md`, `tasks/lessons.md` and `.claude/` are the working rules and lessons the assistant follows in this repository; they are kept in the open on purpose.

## License

[MIT](LICENSE)
