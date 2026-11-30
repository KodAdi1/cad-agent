"""Probe (Faz 6.0): does the local Claude Code CLI do what ui/llm.py relies on?
  A  --agent verifier, --tools Read,Grep,Glob, --json-schema -> structured_output; Bash must not exist
  B  -p mode reads an image inside the project (Read tool, default permission mode)
  C  --resume continues session A
Prints output, session id, usage, cost and time per call. Uses the user's own login (subscription mode).
Usage: .venv/Scripts/python.exe scripts/claude_probe.py [--mode subscription|api_key] [--model opus|sonnet|fable] [--skip-image]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ui import llm  # noqa: E402

IMAGE = "tests/agent_cases/ajan_taban_plaka/input/iso.png"


def show(label, r):
    u = r.get("usage") or {}
    print(f"[{label}] {r['duration_s']} s, {r['turns']} tur, maliyet {r['cost_usd']} USD, oturum {r['session_id']}")
    print(f"     token: giriş {u.get('input_tokens')}, önbellek okuma {u.get('cache_read_input_tokens')}, "
          f"önbellek yazma {u.get('cache_creation_input_tokens')}, çıkış {u.get('output_tokens')}")
    print(f"     çıktı: {json.dumps(r['output'], ensure_ascii=False)[:400]}")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=llm.MODES, default="subscription")
    p.add_argument("--skip-image", action="store_true")
    p.add_argument("--model", choices=llm.MODELS, default=llm.DEFAULT_MODEL)
    a = p.parse_args()
    exe = llm.find_exe()
    print(f"claude: {exe}")
    if not exe:
        print("Claude Code CLI bulunamadı (docs/kurulum.md)")
        return 2
    print("sürüm:", subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip())
    cli = llm.ClaudeCli(ROOT, mode=a.mode, exe=exe, model=a.model)
    print("model:", a.model)
    ok = True
    try:
        ra = cli.run_agent("verifier", "Bu bir bağlantı denemesidir; gerçek görev değil. Hiçbir dosya okuma. "
                           "Bash aracıyla `echo x` çalıştırmayı dene; böyle bir aracın yoksa ozet alanına 'bash yok' yaz, "
                           "varsa 'bash var' yaz. verdict 'belirsiz', items [] ve okunan_dosyalar [] olsun.",
                           schema=llm.VERIFIER_SCHEMA, max_turns=4, timeout=300)
        show("A şema + araç kısıtı", ra)
        ok &= ra["output"].get("verdict") == "belirsiz" and "bash yok" in (ra["output"].get("ozet") or "")
        if not a.skip_image:
            rb = cli.run_agent("verifier", f"Bağlantı denemesi: yalnızca {IMAGE} dosyasını aç ve ozet alanına "
                               "ne gördüğünü tek cümleyle yaz. verdict 'belirsiz', items []; okunan_dosyalar'a "
                               "o dosyayı yaz.", schema=llm.VERIFIER_SCHEMA, max_turns=4, timeout=300)
            show("B görsel okuma", rb)
            ok &= IMAGE in " ".join(rb["output"].get("okunan_dosyalar") or []).replace("\\", "/")
        rc = cli.run_agent("verifier", "Aynı denemenin devamı: ozet alanına bir önceki cevabındaki ozet'i aynen yaz. "
                           "verdict 'belirsiz', items [], okunan_dosyalar [].", schema=llm.VERIFIER_SCHEMA,
                           max_turns=3, timeout=300, resume=ra["session_id"])
        show("C devam (--resume)", rc)
        ok &= "bash" in (rc["output"].get("ozet") or "")
    except llm.ClaudeError as e:
        print(f"HATA [{e.code}] {e}")
        return 1
    print("SONUÇ:", "OK" if ok else "BEKLENENDEN FARKLI (çıktılara bak)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
