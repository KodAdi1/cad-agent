"""Send a job to the CadAgentBridge Fusion add-in and print its result.

Usage:
  .venv/Scripts/python.exe scripts/fusion_run.py <job_name> [--arg key=value ...] [--timeout SECONDS]
  .venv/Scripts/python.exe scripts/fusion_run.py --status
  .venv/Scripts/python.exe scripts/fusion_run.py --diagnose   (no job is sent: heartbeat, queued/running jobs,
        add-in error log tail, recent failed jobs and builds)

<job_name> is a file name (without .py) inside scripts/fusion/.
Exit codes: 0 ok, 1 job failed, 2 bridge not running, 3 timeout, 4 invalid job name.
Standard library only.
"""
import argparse
import json
import re
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOBS_DIR = ROOT / "scripts" / "fusion"
BRIDGE = ROOT / "outputs" / "_bridge"
HEARTBEAT = BRIDGE / "heartbeat.json"
HEARTBEAT_MAX_AGE_S = 10.0


def read_json(path, retries=20):
    for _ in range(retries):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (PermissionError, json.JSONDecodeError):
            time.sleep(0.05)  # add-in is replacing the file at this moment
    return None


def bridge_alive():
    """Returns (alive, age_seconds, heartbeat_dict)."""
    hb = read_json(HEARTBEAT)
    if not hb:
        return False, None, None
    age = time.time() - float(hb.get("time", 0))
    return hb.get("status") == "running" and age <= HEARTBEAT_MAX_AGE_S, age, hb


def _failure(r):
    """(job, error text) if a result file is a failed job or a job whose build failed, else None."""
    if not r.get("ok"):
        return r.get("job"), str(r.get("error"))
    build = (r.get("result") or {}).get("build") if isinstance(r.get("result"), dict) else None
    if isinstance(build, dict) and build.get("ok") is False and build.get("error"):
        e = build["error"]
        return r.get("job"), f"build {e.get('code')} @ {e.get('feature')}: {e.get('message')}"
    return None


def diagnose(bridge=None, failures=3, scan=50, log_lines=20):
    """Bridge state without sending a job. Returns a dict (see print_diagnosis)."""
    bridge = Path(bridge or BRIDGE)
    hb = read_json(bridge / "heartbeat.json")
    age = None if not hb else time.time() - float(hb.get("time", 0))
    log = bridge / "addin_errors.log"
    results = sorted((bridge / "results").glob("*.json"), reverse=True)
    failed = []
    for p in results[:scan]:
        r = read_json(p)
        f = _failure(r) if isinstance(r, dict) else None
        if f:
            failed.append({"id": p.stem, "job": f[0], "error": f[1][:300], "elapsed_s": r.get("elapsed_s")})
            if len(failed) == failures:
                break
    return {
        "alive": bool(hb) and hb.get("status") == "running" and age <= HEARTBEAT_MAX_AGE_S,
        "heartbeat_age_s": None if age is None else round(age, 1), "heartbeat": hb,
        "inbox": sorted(p.stem for p in (bridge / "inbox").glob("*.json")),
        "running": sorted(p.stem for p in (bridge / "running").glob("*.json")),
        "results_count": len(results),
        "error_log_tail": log.read_text(encoding="utf-8", errors="replace").splitlines()[-log_lines:] if log.is_file() else [],
        "recent_failures": failed, "scanned": min(scan, len(results)),
    }


def print_diagnosis(d):
    hb = d["heartbeat"] or {}
    print(f"Köprü: {'canlı' if d['alive'] else 'ÇALIŞMIYOR'} (durum {hb.get('status')}, heartbeat yaşı "
          f"{d['heartbeat_age_s']} s); sürüm {hb.get('bridge_version')}, Fusion {hb.get('fusion_version')}, "
          f"başlama {hb.get('addin_started_iso')}, biten iş {hb.get('jobs_done')}")
    print(f"Meşgul iş: {hb.get('busy_job')}")
    print(f"inbox: {len(d['inbox'])} {d['inbox'][:5]}  running: {len(d['running'])} {d['running'][:5]}  "
          f"results/: {d['results_count']} dosya")
    print(f"addin_errors.log (son {len(d['error_log_tail'])} satır):" if d["error_log_tail"] else "addin_errors.log: boş")
    for line in d["error_log_tail"]:
        print(f"  {line}")
    print(f"Son başarısız işler / build'ler (en yeni {d['scanned']} sonuç içinde):" if d["recent_failures"]
          else f"Son {d['scanned']} sonuçta başarısız iş ya da build yok")
    for f in d["recent_failures"]:
        print(f"  {f['id']}  {f['job']}  {f['elapsed_s']} s  {f['error']}")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Run a scripts/fusion/ job through CadAgentBridge.")
    parser.add_argument("job", nargs="?")
    parser.add_argument("--arg", action="append", default=[], help="key=value passed to ctx.args")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--status", action="store_true", help="only print the bridge heartbeat")
    parser.add_argument("--diagnose", action="store_true", help="bridge diagnosis without sending a job")
    a = parser.parse_args()

    if a.diagnose:
        d = diagnose()
        print_diagnosis(d)
        return 0 if d["alive"] else 2
    alive, age, hb = bridge_alive()
    if a.status:
        print(json.dumps({"alive": alive, "heartbeat_age_s": None if age is None else round(age, 2),
                          "heartbeat": hb}, ensure_ascii=False, indent=2))
        return 0 if alive else 2

    job_args = {}
    for kv in a.arg:
        key, sep, value = kv.partition("=")
        if not sep:
            print(f"--arg key=value biçiminde olmalı: {kv!r}")
            return 4
        job_args[key] = value

    code, result, message, job_id, roundtrip = submit_job(a.job, job_args, a.timeout)
    if result is None:
        print(message)
        return code
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\n[{a.job}] ok={result.get('ok')} roundtrip={roundtrip:.2f}s "
          f"job_elapsed={result.get('elapsed_s')}s id={job_id}")
    return code


def submit_job(job, args=None, timeout=120.0):
    """Send a job to the bridge and wait. Returns (exit_code, result_or_None, message, job_id, roundtrip_s).
    exit_code: 0 ok, 1 job failed, 2 bridge not running, 3 timeout, 4 invalid job name."""
    if not job or not re.fullmatch(r"[a-z0-9_]+", job) or not (JOBS_DIR / f"{job}.py").is_file():
        return 4, None, f"Geçersiz iş adı: {job!r}. scripts/fusion/ altındaki bir dosya adı (uzantısız) olmalı.", None, 0.0
    alive, age, hb = bridge_alive()
    if not alive:
        detail = "heartbeat yok" if hb is None else f"durum={hb.get('status')}, yaş={age:.1f} s"
        return 2, None, f"Köprü çalışmıyor ({detail}). Fusion'ı açın ve CadAgentBridge add-in'ini başlatın.", None, 0.0

    job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    inbox = BRIDGE / "inbox"
    tmp = inbox / f"{job_id}.json.tmp"
    tmp.write_text(json.dumps({"id": job_id, "job": job, "args": args or {}, "submitted": time.time()}),
                   encoding="utf-8")
    tmp.replace(inbox / f"{job_id}.json")

    t0 = time.time()
    result_path = BRIDGE / "results" / f"{job_id}.json"
    while True:
        result = read_json(result_path)
        if result is not None:
            return (0 if result.get("ok") else 1), result, "", job_id, time.time() - t0
        if time.time() - t0 > timeout:
            if (BRIDGE / "running" / f"{job_id}.json").exists():
                msg = (f"Zaman aşımı ({timeout:.0f} s): iş başladı ama bitmedi. "
                       "Fusion'da açık bir diyalog ana thread'i kilitliyor olabilir.")
            else:
                msg = f"Zaman aşımı ({timeout:.0f} s): iş köprü tarafından alınmadı."
            return 3, None, msg, job_id, time.time() - t0
        alive, age, hb = bridge_alive()
        if not alive:
            # During a long Fusion API call the main thread holds the interpreter, so the poll thread
            # cannot write heartbeats. A claimed job (or one queued behind a busy job) still finishes;
            # for those only the timeout applies.
            running = hb is not None and hb.get("status") == "running"
            claimed = (BRIDGE / "running" / f"{job_id}.json").exists()
            if not running or not (claimed or hb.get("busy_job")):
                result = read_json(result_path)  # it may have finished between the two checks
                if result is not None:
                    return (0 if result.get("ok") else 1), result, "", job_id, time.time() - t0
                return 2, None, "Köprü iş sırasında durdu (heartbeat kesildi). Fusion kapanmış veya çökmüş olabilir.", \
                    job_id, time.time() - t0
        time.sleep(0.2)


if __name__ == "__main__":
    sys.exit(main())
