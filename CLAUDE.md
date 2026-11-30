# cad-agent

An agent that models parametric parts with an **editable feature tree** in SolidWorks from images and dimensions. Python (pywin32) → SolidWorks COM API; **no MCP**. Fusion is the second CAD: in-project bridge `fusion_addin/CadAgentBridge`, job queue `outputs/_bridge/`.
Talk to the user in Turkish. Code identifiers are English; docs, notes and reports may be Turkish. The agent prompts (image-analyst, verifier), the docs they read and the skills exist in Turkish and English, chosen per run with the UI's **Agent language** setting; when one changes, its other-language twin changes in the same commit. CAD feature and global variable names are ASCII, in the run's language (`Taban_Plaka` / `Base_Plate`).

## Commands (all with `.venv/Scripts/python.exe`; details in `docs/workflow.md`, codes in `docs/verification.md`)
| Task | Command |
|---|---|
| Fusion job (only those under `scripts/fusion/`) | `scripts/fusion_run.py <job> [--arg k=v]` / `--status` / `--diagnose` (diagnosis, sends no job) |
| Build, verify, export a part | `scripts/build_part.py <spec.json> [--cad solidworks] [--edit Variable=value] [--export] [--until <feature>] [--keep-last]` (prints the slowest steps; SolidWorks runs in a subprocess, `E_SW_TIMEOUT`) |
| Re-verify without a CAD | `scripts/verify_part.py <build_log.json>` |
| Save a spec | `scripts/save_spec.py <part> <spec.json>`; the agent's change list: `scripts/apply_spec_changes.py <part> <spec> <list.json>` |
| Preview (no CAD) | `scripts/sketch_preview.py <spec.json> [--edit Name=value] [--show Name …]` → `outputs/<part>/onizleme{suffix}/*.png` (in the UI at the approval gate) |
| DXF → plate spec | `scripts/dxf_to_spec.py <dxf> <part> --thickness <mm> [--countersink bottom|top]` |
| Measure from views | `scripts/measure_views.py <image> --part <part> --known width=<mm> [--crop x0,y0,x1,y1] [--stations N]` (overlay PNG in `outputs/<part>/olcum/`) |
| Compare with a STEP | `scripts/compare_to_step.py <build_log> <step|measurement.json> [--body NAME] [--sections …]` |
| Body outer surface ↔ ground truth | `scripts/compare_surface.py <build_log> <truth.f3d|measurement.json> [--truth-before Shell2] [--criteria altin|ajan] [--align bbox|none]` |
| Assembly (1.1 mates) | `scripts/build_assembly.py <assembly.json> [--cad solidworks] [--export]`; `scripts/compare_assembly_to_step.py` |
| End to end | the user types `/model-part <part> [inputs]` (`.claude/skills/model-part/SKILL.md`) |
| Tests | `-m unittest discover -s tests` |
| Regression (end of every phase) | `scripts/regression.py [--cad solidworks] [--only …]` (default fusion) (exit 2 if the CAD is closed) |

## At the start of a session
1. Apply the rules of tasks/lessons.md below.
2. Find the phase, the open items and the resume point in tasks/todo.md.

## Way of working
- Work with 3+ steps or an architectural decision: plan mode first; the plan goes into tasks/todo.md as checkable items; nothing is implemented without approval.
- If it goes wrong, STOP, write down why, re-plan. If the same error repeats twice, stop trial and error and ask the user.
- Find the root cause; no temporary patches; minimal changes. For a non-trivial change ask "is there a more elegant solution?".
- After every step a short summary (what was done, how it was verified). A user correction → one rule in lessons.md.
- Research / exploration goes to subagents (one task each). If unsure of an API signature, verify it with a probe or ask.
- **Done** = the command that was run + its output (measured values, a clean rebuild, file paths). A short Review at the end of a phase.

## Safety (hard rules)
- Work only inside this project folder. Do not try to access files outside it.
- In SolidWorks work only with NEW documents you created yourself. Never close, save or change the user's open documents. CloseAllDocuments and similar bulk commands are FORBIDDEN.
- If SolidWorks is not running, do not start it; ask the user to open it.
- In Fusion, too, work only with documents the bridge created itself; never touch the user's documents. No cloud saves; only local exports under outputs/ (f3d, STEP, PNG). Never start Fusion yourself.
- Write only under outputs/<part_name>/; the single exception (user decision 2026-11-22): the f3d/STEP folder the user explicitly chose in the UI or with `--model-dir`. Never overwrite an existing file; use a new version name (_v2, _v3).
- No package installs (pip), no network access (curl, wget, Invoke-WebRequest) and no git push. Ask the user when needed. Exception (user decision 2026-11-29/30): help.solidworks.com and help.autodesk.com may be read with WebFetch only, to extract skills and API notes (help.solidworks.com loads through JavaScript and is unreadable in practice; SolidWorks content comes as PDFs in `inputs/egitim/solidworks/`).
- Never delete files; tell the user about unneeded ones.
- Do not try to change the .claude/ settings (settings*.json). `.claude/agents/` and `.claude/skills/` may be edited with the user's permission (2026-11-09): agents are read-only (`tools: Read, Grep, Glob`), skills use no `allowed-tools`, `/model-part` is started only by the user (`disable-model-invocation: true`).
- inputs/ is read-only; never change files there.

## Environment
Git (user decision 11-30): the public branch `public` → GitHub `KodAdi1/cad-agent` `main` (MIT); development happens on this branch, the commit email is the GitHub no-reply address (repository setting), `push.default upstream`. `master` is the private archive of the full pre-release history; no commits on it, never pushed. The user does the pushing.
Windows, native Claude Code, Git Bash syntax. Python 3.13.5 venv, always `.venv/Scripts/python.exe` (no activation); dependencies in requirements.txt (the user installs them). The SolidWorks UI is English (warn if not). Discovered API behaviour: docs/environment.md. No non-ASCII characters or spaces in file and folder names.

## Folders
`sw/` SolidWorks helpers · `skills/<cad>/` CAD recipes attached to a run (chosen in the UI, Turkish and `_en` English versions; uploaded ones in `skills_local/`, .gitignore) · `fusion/` Fusion helpers (Fusion's Python, internal unit cm) · `fusion_addin/CadAgentBridge/` the bridge · `scripts/` tools (shared helpers `_common.py`; `scripts/fusion/` Fusion jobs, one-off probes in `scripts/fusion/_arsiv/` (move up one folder to run); `scripts/sw/`) · `specs/` part_spec and assembly_spec schemas, validators, expressions, geometry, DXF reader, `airfoil.py`, `sections.py`, `assembly.py`, `sketch_preview.py` · `verify/` CAD-independent verification and comparisons · `inputs/<project>/` (the user's; read-only) · `outputs/<part>/` · `tests/` (reference parts, spec and verification records) · `.claude/agents/` (`*-en.md`: English agents), `.claude/skills/model-part/` · `docs/` (`docs/en/`: the English docs the agent reads) · `tasks/` (todo, lessons; `tasks/archive/` is local only).

## SolidWorks builder rules
@docs/solidworks-builder-rules.md

## Lessons learned
@tasks/lessons.md
