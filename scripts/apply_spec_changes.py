"""Apply an agent's value-only change list to a spec and save the result as the next spec version.

Usage: .venv/Scripts/python.exe scripts/apply_spec_changes.py <parca> <spec.json> <changes.json>
changes.json (image-analyst correction round, /model-part):
  {"degisiklikler": {
     "variables":    [{"name": "K01_En", "value": 32, "source": "gorselden", "note": "..."}],
     "superellipse": [{"sketch": "K08_Kesit", "n": 4.5}],
     "features":     [{"id": "K08_Kesit", "description": "..."}]}}
Rules: only fixed-value variables change ("expr" ones are derived); a 'verildi' variable (user or drawing) is never
changed; ids must exist. Feature descriptions that still mention a replaced value are reported (stale text).
Saving goes through save_spec.save (validation, next free version, never overwrites).
Exit codes: 0 saved, 1 invalid change list or invalid spec, 2 unreadable JSON.
"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import save_spec  # noqa: E402  (scripts/ is on sys.path when this file runs)
from specs.validate_spec import print_report  # noqa: E402


class ChangeError(ValueError):
    pass


def _num_text(x):
    return f"{x:g}" if isinstance(x, (int, float)) else str(x)


_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.]*\d)")


def _mentions(text, value):
    """True if text contains a stand-alone number equal to value ('3.0' and '3' match 3; '12.5', 'K01' do not)."""
    return any(abs(float(m) - float(value)) < 1e-9 for m in _NUMBER.findall(text or ""))


def apply(spec, changes, allow_given=False):
    """Returns (new spec, log lines, stale-description warnings). Raises ChangeError; the input is not modified.
    allow_given: the change comes from the user at the approval gate, so 'verildi' values may change too
    (an agent never changes them)."""
    ch = changes.get("degisiklikler", changes) if isinstance(changes, dict) else None
    if not isinstance(ch, dict) or not set(ch) <= {"variables", "superellipse", "features"}:
        raise ChangeError("değişiklik listesi {'variables', 'superellipse', 'features'} anahtarlarından oluşmalı")
    out = copy.deepcopy(spec)
    log, replaced = [], []   # replaced: (feature ids that use it, old value)
    variables = {v["name"]: v for v in out["variables"]}
    features = {f["id"]: f for f in out["features"]}

    for c in ch.get("variables", []):
        v = variables.get(c.get("name"))
        if v is None:
            raise ChangeError(f"bilinmeyen değişken: {c.get('name')!r}")
        if "expr" in v:
            raise ChangeError(f"{v['name']}: türetilmiş değişken (expr); değeri değiştirilemez")
        if v["source"] == "verildi" and not allow_given:
            raise ChangeError(f"{v['name']}: 'verildi' değişkeni değiştirilmez (kullanıcı ya da çizim verdi)")
        if not isinstance(c.get("value"), (int, float)) or isinstance(c.get("value"), bool):
            raise ChangeError(f"{v['name']}: value bir sayı olmalı")
        old = v["value"]
        v["value"] = c["value"]
        v["source"] = c.get("source", v["source"])
        if "note" in c:
            v["note"] = c["note"]
        users = [fid for fid, f in features.items()
                 if re.search(rf"\b{re.escape(v['name'])}\b", json.dumps(f, ensure_ascii=False))]
        replaced.append((users, old))
        log.append(f"{v['name']}: {_num_text(old)} -> {_num_text(c['value'])}")

    for c in ch.get("superellipse", []):
        f = features.get(c.get("sketch"))
        ents = f.get("entities", []) if f and f["type"] == "sketch" else []
        prof = ents[0].get("profile") if len(ents) == 1 and ents[0].get("type") == "section" else None
        if not isinstance(prof, dict) or "superellipse" not in prof:
            raise ChangeError(f"{c.get('sketch')!r}: süperelips profilli bir section sketch'i değil")
        old = prof["superellipse"]
        prof["superellipse"] = c["n"]
        replaced.append(([f["id"]], old))
        log.append(f"{f['id']} üs: {_num_text(old)} -> {_num_text(c['n'])}")

    described = set()
    for c in ch.get("features", []):
        f = features.get(c.get("id"))
        if f is None or not isinstance(c.get("description"), str):
            raise ChangeError(f"bilinmeyen feature ya da description metin değil: {c.get('id')!r}")
        f["description"] = c["description"]
        described.add(f["id"])
        log.append(f"{f['id']} açıklaması güncellendi")

    stale = sorted({fid for users, old in replaced for fid in users
                    if fid not in described and _mentions(features[fid].get("description"), old)})
    return out, log, stale


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Ajanın değişiklik listesini spec'e uygula ve yeni sürüm olarak kaydet.")
    parser.add_argument("parca")
    parser.add_argument("spec")
    parser.add_argument("changes")
    a = parser.parse_args()
    try:
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
        changes = json.loads(Path(a.changes).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"JSON okunamadı: {e}")
        return 2
    try:
        new, log, stale = apply(spec, changes)
    except ChangeError as e:
        print(f"Değişiklik listesi geçersiz: {e}\nKAYDEDİLMEDİ")
        return 1
    print("Değişiklikler:\n" + "\n".join(f"  {line}" for line in log))
    if stale:
        print("Uyarı: açıklaması eski değeri anıyor olabilir: " + ", ".join(stale))
    path, sfx, report, problems = save_spec.save(new, a.parca, ROOT / "outputs")
    print_report(new, report, f"{a.spec} + {a.changes}")
    for p in problems:
        print(f"  [E_PART_NAME] {p}")
    if path is None:
        print("\nKAYDEDİLMEDİ")
        return 1
    print(f"\nKAYDEDİLDİ: {path.relative_to(ROOT).as_posix()}  (sürüm eki: '{sfx}')")
    return 0


if __name__ == "__main__":
    sys.exit(main())
