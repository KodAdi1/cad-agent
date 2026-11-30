"""SolidWorks probe 27 (11-29, user: the last built part stays open): plays the user between keep-last builds
(build_part.py --cad solidworks --keep-last). Only the document a build left open (newest outputs/_sw_jobs record,
document_kept) is touched; every step printed at once.
  --step list     open document titles; the kept title; its fingerprint read twice (equal?) and vs the recorded one
  --step touch    the kept document's first global variable + 1 (a user edit): fingerprint before / after (differ?)
  --step cleanup  --titles A,B: closes exactly these documents (the probe's own builds), nothing else
Usage: .venv/Scripts/python.exe scripts/sw/probe_27_keep_last.py --step list
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts" / "sw"))

from sw import com, session  # noqa: E402
import build_spec  # noqa: E402


def log(key, value):
    print(json.dumps({key: value}, ensure_ascii=False, default=str)[:3000], flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser()
    p.add_argument("--step", choices=("list", "touch", "cleanup"), default="list")
    p.add_argument("--titles", default="")
    a = p.parse_args()
    sw = com.flag(session.connect(), "GetDocuments", "GetOpenDocumentByName")
    kept = build_spec.last_kept(ROOT / "outputs" / "_sw_jobs")
    log("kept", kept and kept["title"])
    if kept:
        log("found_by_GetOpenDocumentByName", sw.GetOpenDocumentByName(kept["title"]) is not None)
    doc = session.open_by_title(sw, kept["title"]) if kept else None
    if a.step == "list" and doc is not None:
        fp1, fp2 = session.fingerprint(doc), session.fingerprint(doc)
        log("fingerprint_stable", fp1 == fp2)
        log("fingerprint_equals_recorded", fp1 == kept["fingerprint"])
        if fp1 != kept["fingerprint"]:
            log("fingerprint_now", fp1)
            log("fingerprint_recorded", kept["fingerprint"])
    elif a.step == "touch":
        if doc is None:
            raise SystemExit("bırakılmış (kept) belge açık değil")
        before = session.fingerprint(doc)
        eq = com.flag(com.flag(doc, "GetEquationMgr").GetEquationMgr(), "EvaluateAll", "GetCount")
        old = eq.Equation(0)
        log("equation_before", old)
        lhs, rhs = old.split("=", 1)
        com.set_equation(eq, 0, f"{lhs.strip()} = {rhs.strip()} + 1")
        eq.EvaluateAll()
        com.flag(doc, "ForceRebuild3").ForceRebuild3(False)
        log("equation_after", eq.Equation(0))
        log("fingerprint_changed", session.fingerprint(doc) != before)
    elif a.step == "cleanup":
        for title in [t for t in a.titles.split(",") if t]:
            open_ = session.open_by_title(sw, title) is not None
            if open_:
                session.close_own(sw, title)
            log(f"closed {title}", open_)
    docs = sw.GetDocuments() or []
    log("open", [com.flag(d, "GetTitle").GetTitle() for d in docs])
    return 0


if __name__ == "__main__":
    sys.exit(main())
