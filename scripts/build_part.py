"""Validate a part_spec, build it in Fusion (CadAgentBridge) or SolidWorks, verify the raw result in the venv,
optionally export.

Usage:
  .venv/Scripts/python.exe scripts/build_part.py <spec.json> [--cad fusion|solidworks] [--expected PATH | --no-expected]
        [--edit Variable=value] [--export] [--save-result PATH] [--timeout S] [--json] [--until FEATURE_ID]
- cad: fusion (default) through the bridge; solidworks in a subprocess (scripts/sw/build_spec.py) under the timeout,
  which builds, measures and, with --export and no verification error, saves SLDPRT + STEP + views itself.
- expected: tests' expected.json next to the spec, if present (otherwise only the spec and its checks are used).
- edit: editability test; default = expected.json edit_test.
- export: only if verification passed: f3d / SLDPRT, STEP, views + build_log.json (+ report.md) here.
- until: debugging; build stops after that feature, the document stays open in Fusion, nothing is verified.
- model-dir: f3d + STEP go to this existing folder (user choice); views, build_log and report stay in outputs/<parca>/.
Exit codes: 0 built and verified (no errors); 1 invalid spec, failed build or verification error;
2 bridge / SolidWorks not running, 3 timeout (E_SW_TIMEOUT for SolidWorks), 4 invalid job (from fusion_run).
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
from specs import validator  # noqa: E402
from verify import compare  # noqa: E402
from verify import report as vreport  # noqa: E402

MARK = {"ok": "OK   ", "error": "HATA ", "warning": "UYARI", "info": "BİLGİ"}
STATE_TITLE = {"base": "Kurulan parça", "edit": "Düzenlenmiş hal", "restored": "Geri alınmış hal"}


def _text(v):
    if isinstance(v, list):
        return "; ".join(map(str, v)) if v else "—"
    return "—" if v is None else str(v)


def print_summary(result, verification, out=print):
    out(f"Parça: {result['part']}  ({result['cad']['name']} {result['cad']['version']})")
    build = result["build"]
    if not build["ok"]:
        e = build["error"]
        out(f"BUILD HATASI {e['code']} @ {e['feature']}: {e['message']}\n  son başarılı adım: {e['last_ok']}")
        if e.get("traceback"):
            out(e["traceback"])
    else:
        out("\nParametreler")
        for p in result["parameters"]:
            out(f"  {p['name']:<22} = {p['expression']:<32} → {p['value']} {p['unit']}  ({p['source']})")
        out("\nAdımlar")
        for s in build["steps"]:
            extra = {k: v for k, v in s.items() if k in ("dimensions", "alignments", "hv_constraints", "midpoints",
                                                         "fixed_curves", "fixed_points", "spline_points", "symmetries",
                                                         "profiles", "scale",
                                                         "profile_areas_mm2",
                                                         "fully_constrained", "face_method")}
            out(f"  {s['step']:<26} {extra if extra else ''}")
        if result.get("cad_defaults"):
            out("  (CAD varsayılan ayarları, ölçü değil: "
                  + "; ".join(f"{p['name']}={p['expression']} {p['role']}" for p in result["cad_defaults"]) + ")")
    state = None
    for row in verification["rows"]:
        if row["state"] != state:
            state = row["state"]
            title = STATE_TITLE[state]
            if state == "edit":
                e = result["edit"]
                title += f" ({e['variable']} = {e['expression']})"
            elif state == "restored":
                title += f" ({result['edit']['variable']} = {result['edit']['restored_expression']})"
            out(f"\nDoğrulama — {title}")
        tol = "" if row["tol"] is None else f"  ±{row['tol']:g}"
        code = f" [{row['code']}]" if row["code"] else ""
        out(f"  {MARK[row['severity']]} {row['check']}{code}\n"
              f"        ölçülen: {_text(row['measured'])}   beklenen: {_text(row['expected'])}{tol}   ({row['source']})")
    for note in verification["notes"]:
        out(f"  not: {note}")
    out(f"\nSONUÇ: {'OK' if verification['ok'] else 'BAŞARISIZ'}  "
          f"({verification['errors']} hata, {verification['warnings']} uyarı{': ' + ', '.join(verification['codes']) if verification['codes'] else ''})")


def print_timing(result, slowest=5, out=print):
    t = result.get("timing") or {}
    steps = [s for s in result["build"].get("steps", []) if "t_s" in s]
    if not t and not steps:
        return
    out("Süre: " + ", ".join(f"{k[:-2]} {v:.1f} s" for k, v in t.items()))
    for s in sorted(steps, key=lambda s: -s["t_s"])[:slowest]:
        out(f"  {s['step']:<26} {s['t_s']:.1f} s")


CADS = ("fusion", "solidworks")
SW_JOBS = ROOT / "outputs" / "_sw_jobs"


def solidworks_job(spec_path, edit, expected_path, export, until, timeout, model_dir=None, export_failed=False,
                   keep_last=False):
    """scripts/sw/build_spec.py in a subprocess (COM calls cannot be timed out in-process; a license dialog after a
    VPN drop would block). Returns (code, record or None, message, job id, seconds)."""
    SW_JOBS.mkdir(parents=True, exist_ok=True)
    job_id = f"{time.strftime('%Y%m%d-%H%M%S')}_{spec_path.parent.name}_{spec_path.stem}"
    out = SW_JOBS / f"{job_id}.json"
    n = 2
    while out.exists():
        out = SW_JOBS / f"{job_id}_{n}.json"
        n += 1
    cmd = [sys.executable, str(ROOT / "scripts" / "sw" / "build_spec.py"), str(spec_path), "--out", str(out),
           "--edit", edit]
    cmd += ["--expected", str(ROOT / expected_path)] if expected_path else ["--no-expected"]
    if export:
        cmd.append("--export")
        if export_failed:
            cmd.append("--export-failed")
        if model_dir:
            cmd += ["--model-dir", str(Path(model_dir).resolve())]
    if until:
        cmd += ["--until", until]
    if keep_last:
        cmd.append("--keep-last")
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return 3, None, (f"E_SW_TIMEOUT: SolidWorks {timeout:.0f} s içinde bitirmedi. SolidWorks ekranına bakın "
                         "(açık bir pencere ya da lisans/VPN uyarısı?); belge açık kalmış olabilir."), out.stem, timeout
    seconds = time.perf_counter() - t0
    if proc.returncode == 2:
        return 2, None, proc.stdout.strip() or "SolidWorks çalışmıyor.", out.stem, seconds
    if not out.is_file():
        tail = (proc.stderr or proc.stdout)[-2000:]
        return 1, None, f"SolidWorks işi kayıt yazmadı (çıkış {proc.returncode}):\n{tail}", out.stem, seconds
    return 0, json.loads(out.read_text(encoding="utf-8")), "", out.stem, seconds


UI_INFO = "@@UI_INFO "   # ui/pipeline.build_process reads the info dict from this line
UNVERIFIED_TAG = "_dogrulanmadi"   # 11-28: export_failed -> model files exported with errors carry this tag


def run_build(spec_path, *, edit="", expected=None, no_expected=False, export=False, until=None, timeout=300.0,
              save_result=None, as_json=False, out=print, model_dir=None, cad="fusion", export_failed=False,
              keep_open=False, keep_last=False):
    """The whole build_part flow as a function (the CLI and ui/pipeline.py use it). Text goes to out(line).
    keep_last (11-29, user; UI and /model-part builds): the built document stays open in the CAD and the next keep_last
    build first closes it, only if the user has not changed it (else it is left to the user, never touched again).
    Returns (exit code, info): info["stage"] is one of spec_invalid, bridge, job_error, partial, verify_failed,
    verified, export_failed, exported, exported_unverified (11-28: export_failed=True exports the model even with a
    build error or failed checks, file names tagged UNVERIFIED_TAG); info["record"] is the build record once the CAD
    answered (else None),
    info["spec_errors"] the validator errors (code, path, message) for spec_invalid."""
    if cad not in CADS:
        raise ValueError(f"cad {CADS} olmalı: {cad!r}")
    info = {"stage": None, "record": None, "spec_errors": [], "message": ""}
    spec_path = Path(spec_path).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    report = validator.validate(spec)
    if report.errors:
        out(f"Spec geçersiz ({len(report.errors)} hata); CAD'e gönderilmedi:")
        for e in report.errors:
            out(f"  {e.code} {e.path}: {e.message}")
        info.update(stage="spec_invalid", spec_errors=[(e.code, e.path, e.message) for e in report.errors])
        return 1, info
    for w in report.warnings:
        out(f"Uyarı {w.code} {w.path}: {w.message}")

    expected_path, expected_data = "", None
    if not no_expected:
        candidate = Path(expected) if expected else spec_path.with_name("expected.json")
        if candidate.is_file():
            expected_path = rel(candidate)
            expected_data = json.loads(candidate.read_text(encoding="utf-8"))
        elif expected:
            raise SystemExit(f"expected dosyası yok: {candidate}")
    if not edit and expected_data and expected_data.get("edit_test"):
        edit = f"{expected_data['edit_test']['variable']}={expected_data['edit_test']['value']}"

    sw_export = None
    if cad == "solidworks":
        code, sw_record, message, job_id, roundtrip = solidworks_job(spec_path, edit, expected_path, export, until,
                                                                     timeout, model_dir, export_failed, keep_last)
        job = None if sw_record is None else {"ok": True, "result": sw_record["result"]}
        sw_export = (sw_record or {}).get("export")
    else:
        args = {"spec": rel(spec_path), "edit": edit}
        if until:
            args["until"] = until
        if keep_last:
            args["keep_last"] = True
        code, job, message, job_id, roundtrip = fusion_run.submit_job("build_spec", args, timeout)
    if job is None:
        out(message)
        info.update(stage="bridge", message=message)
        return code, info
    if not job.get("ok"):
        out(f"İş hatası: {job.get('error')}\n{job.get('traceback', '')}")
        info.update(stage="job_error", message=str(job.get("error")))
        return 1, info
    result = job["result"]
    if cad == "fusion" and not result["build"].get("partial") and not keep_open:
        # 11-28: the bridge's document of this part is closed unsaved after the run (its f3d / STEP are exported or
        # it failed): otherwise every build stays open and Fusion asks to save each one when it is closed
        try:
            return _after_job(spec, spec_path, result, job_id, roundtrip, expected_path, expected_data, edit, export,
                              export_failed, save_result, as_json, out, model_dir, cad, sw_export, timeout, info)
        finally:
            if keep_last:
                fusion_run.submit_job("keep_owned", {"key": result["part"]}, 60)
            else:
                fusion_run.submit_job("close_owned", {"only": result["part"]}, 60)
    return _after_job(spec, spec_path, result, job_id, roundtrip, expected_path, expected_data, edit, export,
                      export_failed, save_result, as_json, out, model_dir, cad, sw_export, timeout, info)


def _after_job(spec, spec_path, result, job_id, roundtrip, expected_path, expected_data, edit, export, export_failed,
               save_result, as_json, out, model_dir, cad, sw_export, timeout, info):
    if result["build"].get("partial"):
        for s in result["build"]["steps"]:
            out(f"  {s['step']:<26} {s.get('t_s', 0):.1f} s")
        out(f"Kısmi build: {result['build']['partial']} sonrasında durdu; doğrulama yapılmadı, belge "
            f"{result['cad']['name']}'da açık.")
        out(f"[build_spec] süre {roundtrip:.1f} s, iş {job_id}")
        info.update(stage="partial", record={"result": result})
        return 0, info
    verification = compare.verify(spec, result, expected_data)
    record = {"spec": rel(spec_path), "expected": expected_path, "edit": edit, "job_id": job_id,
              "created_iso": time.strftime("%Y-%m-%dT%H:%M:%S"), "result": result, "verification": verification}
    info["record"] = record
    if save_result:
        write_new(save_result, json.dumps(
            {k: record[k] for k in ("spec", "expected", "edit", "result")}, ensure_ascii=False, indent=1))

    if as_json:
        out(json.dumps(record, ensure_ascii=False, indent=2))
    else:
        print_summary(result, verification, out)
    out(f"\n[build_spec] süre {roundtrip:.1f} s, iş {job_id}")
    print_timing(result, out=out)
    if not verification["ok"] and not (export and export_failed):
        if export:
            out("Export yapılmadı: doğrulama hataları var.")
        info["stage"] = "verify_failed"
        return 1, info
    info["stage"] = "verified" if verification["ok"] else "verify_failed"
    if not verification["ok"]:
        out("Hatalar var ama model yine de export ediliyor (dosya adında "
            f"{UNVERIFIED_TAG}; build hatasında o ana kadar kurulan kısım).")

    if export:
        if cad == "solidworks":
            if not sw_export:
                out("Export başarısız: SolidWorks işi export yapmadı.")
                info.update(stage="export_failed", message="SolidWorks işi export yapmadı")
                return 1, info
            exp = {k: v for k, v in sw_export.items() if k != "title"}
        else:
            exp_args = {"part": result["part"]}
            if not verification["ok"]:
                exp_args["tag"] = UNVERIFIED_TAG
            if model_dir:
                exp_args["model_dir"] = str(Path(model_dir).resolve())
            code, job, message, _, _ = fusion_run.submit_job("export_part", exp_args, timeout)
            if job is None or not job.get("ok"):
                out(f"Export işi başarısız: {message or (job or {}).get('error')}")
                info.update(stage="export_failed", message=message or str((job or {}).get("error")))
                return code or 1, info
            exp = job["result"]
        record["export"] = exp
        write_new(exp["build_log"], json.dumps(record, ensure_ascii=False, indent=1, default=str))
        write_new(exp["report"], vreport.render(record, spec, ROOT, exp["report"]))
        out(f"\nExport ({exp['folder']}, ek '{exp['suffix']}'):")
        for path, size in exp["files"].items():
            out(f"  {size:>9} B  {path}")
        out(f"  build_log: {exp['build_log']}\n  rapor:     {exp['report']}")
        if exp["failed"]:
            out(f"  BAŞARISIZ: {exp['failed']}")
            info.update(stage="export_failed", message=f"başarısız dosyalar: {exp['failed']}")
            return 1, info
        if not verification["ok"]:
            info["stage"] = "exported_unverified"
            return 1, info
        info["stage"] = "exported"
    return 0, info


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="part_spec → Fusion / SolidWorks: doğrula, kur, ölç, doğrula, (export).")
    parser.add_argument("spec")
    parser.add_argument("--cad", choices=CADS, default="fusion")
    parser.add_argument("--expected", help="expected.json yolu (varsayılan: spec'in yanındaki)")
    parser.add_argument("--no-expected", action="store_true", help="expected.json kullanma; yalnızca spec")
    parser.add_argument("--edit", default="", help="düzenleme testi, ör. Kutu_En=25 (varsayılan: expected.json edit_test)")
    parser.add_argument("--export", action="store_true", help="doğrulama geçerse outputs/<parca>/ altına export + build_log")
    parser.add_argument("--save-result", help="ham builder sonucunu bu dosyaya yaz (proje içinde, üzerine yazmaz)")
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--json", action="store_true", help="sonuç + doğrulamayı JSON olarak yazdır")
    parser.add_argument("--until", help="hata ayıklama: bu feature'dan sonra dur; belge açık kalır, doğrulama yok")
    parser.add_argument("--model-dir", help="f3d|SLDPRT/STEP bu var olan klasöre (kullanıcı seçimi); rapor ve görünüşler outputs/<parca>/")
    parser.add_argument("--ui-info", action="store_true", help=argparse.SUPPRESS)   # ui/pipeline: last line = info JSON
    parser.add_argument("--keep-open", action="store_true", help="Fusion: belgeyi iş bitince kapatma (inceleme için)")
    parser.add_argument("--keep-last", action="store_true",
                        help="11-29: belge açık kalır; sonraki --keep-last build'i önce onu kapatır (kullanıcı "
                             "değiştirdiyse dokunmaz). Arayüz ve /model-part kullanır")
    parser.add_argument("--export-failed", action="store_true",
                        help="--export ile: hata olsa da export (dosya adında _dogrulanmadi)")
    a = parser.parse_args()
    if a.until and (a.export or a.save_result):
        parser.error("--until, --export ve --save-result ile birlikte kullanılamaz")
    code, info = run_build(a.spec, edit=a.edit, expected=a.expected, no_expected=a.no_expected, export=a.export,
                           until=a.until, timeout=a.timeout, save_result=a.save_result, as_json=a.json,
                           model_dir=a.model_dir, cad=a.cad, export_failed=a.export_failed, keep_open=a.keep_open,
                           keep_last=a.keep_last)
    if a.ui_info:
        print(UI_INFO + json.dumps(info, ensure_ascii=False, default=str), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
