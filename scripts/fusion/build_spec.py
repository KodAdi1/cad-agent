"""Fusion job: build a part_spec from scratch and return RAW measurements (no judging; see verify/).
Started by scripts/build_part.py, which validates the spec first and verifies the result afterwards.

args (paths relative to the project root):
  spec  required, part_spec JSON
  edit  optional "Variable=value": editability snapshot (set -> recompute -> measure -> restore -> measure)
  until optional feature id: stop after it (debugging); no measurement, no edit test, result build.partial
  keep_last optional true (11-29, UI builds): first release the document the previous UI build left open
        (closed if unchanged, left to the user if changed: session.release_kept); result.released
The built document stays open (owned_docs[<part name>]) so export_part can export it after verification;
rebuilding the same part closes the previous one unsaved.
result.timing: seconds for build / measure / edit (per-step times are in build.steps[].t_s).
"""
import json
import time
from pathlib import Path

from fusion import builder
from fusion import expr as fx
from fusion import measure
from fusion import session


def _project_file(ctx, rel):
    root = Path(ctx.project_root).resolve()
    path = (root / rel).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError(f"proje içinde bir dosya olmalı: {rel!r}")
    return path


def _edit_expression(spec, text):
    name, sep, value = text.partition("=")
    var = next((v for v in spec["variables"] if v["name"] == name.strip()), None)
    if not sep or var is None or "expr" in var:
        raise ValueError(f"edit 'Degisken=deger' olmalı ve sabit değerli bir spec değişkenini göstermeli: {text!r}")
    number = float(value)
    number = int(number) if number.is_integer() else number
    return var["name"], number, fx.literal(number, var["unit"])


def run_job(ctx):
    spec = json.loads(_project_file(ctx, ctx.args["spec"]).read_text(encoding="utf-8"))
    ev = ctx.evidence
    result = {"cad": {"name": "Fusion", "version": ctx.app.version}, "part": spec["part"]["name"],
              "build": {"ok": False}, "measured": None, "edit": None, "timing": {}}
    until = ctx.args.get("until")
    if ctx.args.get("keep_last"):
        result["released"] = session.release_kept(ctx)
    b = None
    t0 = time.perf_counter()
    try:
        b = builder.Builder(ctx, spec)
        b.run(until)
        result["build"]["ok"] = True
    except builder.BuildError as e:
        result["build"]["error"] = e.to_dict()
    result["timing"]["build_s"] = round(time.perf_counter() - t0, 2)
    if b is not None and b.design is not None:
        summary = b.summary()
        unbound, defaults = b.unbound_model_parameters()
        result["build"].update({"steps": summary["steps"], "last_ok": summary["last_ok"]})
        result.update({"parameters": summary["parameters"], "model_parameters": summary["model_parameters"],
                       "unbound_parameters": unbound, "cad_defaults": defaults,
                       "timeline": summary["timeline"], "sketches_fully_constrained": summary["sketches_fully_constrained"],
                       "material": summary.get("material")})
    ev["build"] = result["build"]
    if not result["build"]["ok"]:
        return result
    if until:
        result["build"]["partial"] = until
        return result

    t0 = time.perf_counter()
    result["measured"] = measure.snapshot(b.design)
    result["timing"]["measure_s"] = round(time.perf_counter() - t0, 2)
    if ctx.args.get("edit"):
        t0 = time.perf_counter()
        variable, number, expression = _edit_expression(spec, ctx.args["edit"])
        result["edit"] = dict(measure.edit_snapshot(b.design, variable, expression), value=number)
        result["timing"]["edit_s"] = round(time.perf_counter() - t0, 2)
    return result
