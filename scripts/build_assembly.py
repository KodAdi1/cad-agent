"""Validate an assembly_spec, build it from verified parts in Fusion (CadAgentBridge) or SolidWorks, verify, export.

Usage:
  .venv/Scripts/python.exe scripts/build_assembly.py <assembly.json> [--cad fusion|solidworks] [--export]
        [--save-result PATH] [--timeout S] [--json]
- parts: build_logs of verified, exported parts (scripts/build_part.py --export), per CAD in 1.1.
- 1.1 (mates): Fusion rigid joints / SolidWorks mates; the spec's edit_test runs in the CAD and is put back.
  1.0 (placements): Fusion only.
- export: only if verification passed: model (f3d / SLDASM), STEP, views + build_log.json + report.md in
  outputs/<assembly>/.
Exit codes: 0 built and verified; 1 invalid spec, failed build or verification error; 2 CAD not running /
bridge down, 3 timeout, 4 invalid job. An invalid spec also prints a SONUÇ line (codes for scripts/regression.py).
Codes: docs/verification.md (montaj); spec: docs/assembly-spec.md.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fusion_run  # noqa: E402  (scripts/ is on sys.path when this file runs)
from _common import rel, write_new  # noqa: E402
from specs import assembly as asm  # noqa: E402
from verify import assembly_compare as ac  # noqa: E402

MARK = {"ok": "OK   ", "error": "HATA ", "warning": "UYARI", "info": "BİLGİ"}
SW_JOBS = ROOT / "outputs" / "_sw_jobs"


def _result_line(v):
    return (f"SONUÇ: {'OK' if v['ok'] else 'BAŞARISIZ'}  "
            f"({v['errors']} hata, {v['warnings']} uyarı{': ' + ', '.join(v['codes']) if v['codes'] else ''})")


def print_summary(plan, result, v):
    print(f"Montaj: {plan['name']}  ({result['cad']['name']} {result['cad']['version']})")
    build = result["build"]
    if not build["ok"]:
        e = build["error"]
        print(f"BUILD HATASI {e['code']} @ {e['placement']}: {e['message']}\n  son başarılı adım: {e['last_ok']}")
    if plan.get("assembly_version") == "1.1":
        print("\nAdımlar")
        for s in build["steps"]:
            print(f"  {s['step']:<22} {s['part']:<16} {s['how']:<28} {s['occurrence']:<24} {s['seconds']} s")
        print("\nBileşenler (konum mate çözümünden)")
        for pl in plan["placements"]:
            c = result.get("components", {}).get(pl["id"], {})
            print(f"  {pl['id']:<20} öteleme {c.get('matrix', {}).get('t_mm')}  (plan {pl['translation']})  "
                  f"{'sabit' if pl['fixed'] else 'mate ' + ', '.join(map(str, pl['mates']))}")
    else:
        print("\nYerleşimler")
        for s in build["steps"]:
            m = result["placements"].get(s["step"], {})
            print(f"  {s['step']:<20} {s['part']:<18} {s['how']:<9} {s['occurrence']:<22} öteleme "
                  f"{m.get('translation_mm')}  {s['seconds']} s")
    if result.get("interference") is not None:
        print(f"  çakışma analizi: {len(result['interference'])} sonuç ({result.get('interference_seconds', 0)} s)")
    print("\nDoğrulama")
    for row in v["rows"]:
        tol = "" if row["tol"] is None else f"  ±{row['tol']:g}"
        code = f" [{row['code']}]" if row["code"] else ""
        print(f"  {MARK[row['severity']]} {row['check']}{code}\n"
              f"        ölçülen: {ac._text(row['measured'])}   beklenen: {ac._text(row['expected'])}{tol}   ({row['source']})")
    for note in v["notes"]:
        print(f"  not: {note}")
    print("\n" + _result_line(v))


def solidworks_job(plan, export, timeout, name):
    """scripts/sw/build_assembly.py in a subprocess (COM calls cannot be timed out in-process). Returns (code, record
    or None, message, job id, seconds); the record holds result, verification and export."""
    SW_JOBS.mkdir(parents=True, exist_ok=True)
    job_id = f"{time.strftime('%Y%m%d-%H%M%S')}_asm_{name}"
    out = SW_JOBS / f"{job_id}.json"
    n = 2
    while out.exists():
        out = SW_JOBS / f"{job_id}_{n}.json"
        n += 1
    plan_path = out.with_name(out.stem + "_plan.json")
    write_new(plan_path, json.dumps(plan, ensure_ascii=False, indent=1))
    cmd = [sys.executable, str(ROOT / "scripts" / "sw" / "build_assembly.py"), str(plan_path), "--out", str(out)]
    if export:
        cmd.append("--export")
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return 3, None, (f"E_SW_TIMEOUT: SolidWorks {timeout:.0f} s içinde bitirmedi. SolidWorks ekranına bakın "
                         "(açık bir pencere ya da lisans/VPN uyarısı?); belgeler açık kalmış olabilir."), out.stem, timeout
    seconds = time.perf_counter() - t0
    if proc.returncode == 2:
        return 2, None, proc.stdout.strip() or "SolidWorks çalışmıyor.", out.stem, seconds
    if not out.is_file():
        tail = (proc.stderr or proc.stdout)[-2000:]
        return 1, None, f"SolidWorks işi kayıt yazmadı (çıkış {proc.returncode}):\n{tail}", out.stem, seconds
    return 0, json.loads(out.read_text(encoding="utf-8")), "", out.stem, seconds


def _print_export(exp):
    print(f"\nExport ({exp['folder']}, ek '{exp['suffix']}'):")
    for path, size in exp["files"].items():
        print(f"  {size:>9} B  {path}")
    print(f"  build_log: {exp['build_log']}\n  rapor:     {exp['report']}")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="assembly_spec → CAD: doğrula, kur, ölç, doğrula, (export).")
    parser.add_argument("assembly")
    parser.add_argument("--cad", choices=("fusion", "solidworks"), default="fusion")
    parser.add_argument("--export", action="store_true", help="doğrulama geçerse outputs/<montaj>/ altına export + build_log")
    parser.add_argument("--save-result", help="plan + ham sonucu bu dosyaya yaz (proje içinde, üzerine yazmaz)")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--json", action="store_true")
    a = parser.parse_args()

    spec_path = Path(a.assembly).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    report = asm.validate(spec, cad=a.cad)
    if report.errors:
        print(f"Montaj spec'i geçersiz ({len(report.errors)} hata); CAD'e gönderilmedi:")
        for e in report.errors:
            print(f"  {e.code} {e.path}: {e.message}")
        for w in report.warnings:
            print(f"  uyarı {w.code} {w.path}: {w.message}")
        found = sorted({i.code for i in report.errors + report.warnings})
        print("\n" + _result_line({"ok": False, "errors": len(report.errors), "warnings": len(report.warnings),
                                   "codes": found}))
        return 1
    for w in report.warnings:
        print(f"Uyarı {w.code} {w.path}: {w.message}")
    plan = asm.resolve(spec, cad=a.cad)
    try:
        return _build(a, spec_path, plan)
    finally:
        if a.cad == "fusion":
            # 11-29: like build_part, the bridge's assembly document is closed unsaved after the run (it is exported
            # or failed); before, every regression left one Fusion document open per assembly case
            fusion_run.submit_job("close_owned", {"only": plan["name"]}, 60)


def _build(a, spec_path, plan):
    if a.cad == "solidworks":
        code, record, message, job_id, roundtrip = solidworks_job(plan, a.export, a.timeout, plan["name"].lower())
        if record is None:
            print(message)
            return code
        result, v = record["result"], record["verification"]
    else:
        code, job, message, job_id, roundtrip = fusion_run.submit_job("build_assembly", {"plan": plan}, a.timeout)
        if job is None:
            print(message)
            return code
        if not job.get("ok"):
            print(f"İş hatası: {job.get('error')}\n{job.get('traceback', '')}")
            return 1
        result = job["result"]
        v = ac.verify(plan, result)
        record = {"plan": plan, "result": result, "verification": v}
    record.update({"assembly_spec": rel(spec_path), "job_id": job_id, "created_iso": time.strftime("%Y-%m-%dT%H:%M:%S")})
    if a.save_result:
        write_new(a.save_result, json.dumps(
            {k: record[k] for k in ("assembly_spec", "plan", "result")}, ensure_ascii=False, indent=1))
    if a.json:
        print(json.dumps(record, ensure_ascii=False, indent=2, default=str))
    else:
        print_summary(plan, result, v)
    print(f"\n[build_assembly] {a.cad}, süre {roundtrip:.1f} s, iş {job_id}")
    if not v["ok"]:
        if a.export:
            print("Export yapılmadı: doğrulama hataları var.")
        return 1

    if a.export and a.cad == "solidworks":
        exp = record.get("export")
        if not exp:
            print("Export başarısız: SolidWorks işi export kaydı vermedi.")
            return 1
        write_new(exp["build_log"], json.dumps(record, ensure_ascii=False, indent=1, default=str))
        write_new(exp["report"], ac.render(record))
        _print_export(exp)
        return 1 if exp.get("failed") else 0
    if a.export:
        code, job, message, _, _ = fusion_run.submit_job("export_part", {"part": plan["name"]}, a.timeout)
        if job is None or not job.get("ok"):
            print(f"Export işi başarısız: {message or (job or {}).get('error')}")
            return code or 1
        exp = job["result"]
        record["export"] = exp
        write_new(exp["build_log"], json.dumps(record, ensure_ascii=False, indent=1, default=str))
        write_new(exp["report"], ac.render(record))
        _print_export(exp)
        if exp["failed"]:
            print(f"  BAŞARISIZ: {exp['failed']}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
