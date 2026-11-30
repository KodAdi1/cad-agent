# cad-agent

An AI agent that turns a drawing, a photo or a written description into a **parametric part with an editable feature tree** in SolidWorks or Autodesk Fusion, and only hands it over once independent checks have measured it.

Most "AI for CAD" demos produce either dead geometry or a script nobody can verify. I wanted something an engineer can open and keep editing: named features, global variables, fully defined sketches, and a report that says what was measured and what was assumed.

> **Status: early.** It builds real parts in both CADs and has a solid test suite, but plenty of features are still missing (see [Limits](#limits)). The internal docs and working notes are in Turkish; this README and the UI are in English.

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

## Limits

Being honest about what fails today:

- No section twist parameter, no guide curves for lofts, no weldments or sheet metal, no modelled gear teeth.
- Assemblies work from the command line, not yet from the UI.
- A fillet that cannot be built on difficult geometry (e.g. a sharp airfoil trailing edge) currently stops the run instead of going back to the agent.
- Windows only (SolidWorks COM, Fusion add-in).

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
