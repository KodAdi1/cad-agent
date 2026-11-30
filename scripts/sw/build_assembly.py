"""Build a resolved assembly_spec 1.1 plan in SolidWorks (sw/assembly.py), verify it (verify/assembly_compare), and
optionally export after verification. SolidWorks must already be open (never started here); only the assembly
created here and the parts opened read-only here are touched, and closed by their own titles at the end.
scripts/build_assembly.py --cad solidworks runs this in a subprocess (timeout there).

Usage:
  .venv/Scripts/python.exe scripts/sw/build_assembly.py <plan.json> --out <outputs/_sw_jobs/x.json> [--export]
- --out: new JSON file (never overwritten): {"plan", "result", "verification"[, "export"]}.
- --export: only if verification passes: SLDASM + STEP + 7 views in outputs/<assembly>/ (the parts are not saved).
Exit codes: 0 record written, 2 SolidWorks not running.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from _common import write_new  # noqa: E402
from sw import assembly, connection, session  # noqa: E402
from verify import assembly_compare as ac  # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="assembly_spec 1.1 planı → SolidWorks: kur, ölç, doğrula, (export).")
    p.add_argument("plan")
    p.add_argument("--out", required=True)
    p.add_argument("--export", action="store_true")
    a = p.parse_args()
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    try:
        sw = session.connect()   # never starts SolidWorks (GetActiveObject)
    except connection.SolidWorksUnavailable as e:
        print(e)
        return 2
    job = assembly.AssemblyJob(sw, plan, ROOT)
    try:
        result = job.run()
        v = ac.verify(plan, result)
        record = {"plan": plan, "result": result, "verification": v}
        if a.export and v["ok"]:
            record["export"] = job.export(ROOT / "outputs")
    finally:
        job.close()
    write_new(a.out, json.dumps(record, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
