"""Build a part_spec in SolidWorks (sw/builder.py), measure, and optionally export after verification.
SolidWorks must already be open (never started here); only the document created by the builder is touched.
scripts/build_part.py --cad solidworks runs this in a subprocess (timeout there); it can also run alone.

Usage:
  .venv/Scripts/python.exe scripts/sw/build_spec.py <spec.json> --out <outputs/.../x.json> [--edit Degisken=deger]
        [--expected PATH | --no-expected] [--export [--model-dir DIR]] [--until <feature id>]
- The spec must be valid (build_part.py validates it first). Default expected.json: next to the spec.
- --out: new JSON file under outputs/ (never overwritten): {"spec", "expected", "edit", "result"[, "export"]}.
- --export: only if verify.compare finds no error: SLDPRT + STEP (+ model-dir) and 7 views (sw/export.py).
- The document is closed by its own title at the end, except after --until (left open for inspection) and with
  --keep-last (11-29, UI builds): then it stays open (result.document_kept: title + fingerprint) and the next
  --keep-last build first closes it if unchanged, else leaves it to the user (session.release_kept; result.released).
  Only the newest job record is looked at: after a build without --keep-last the old document simply stays open.
Exit codes: 0 build ok, 1 build error (in the record), 2 SolidWorks not running.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from _common import rel, write_new  # noqa: E402
from sw import builder, connection, measure, session  # noqa: E402
from sw import export as sw_export  # noqa: E402
from sw import expr as swx  # noqa: E402
from verify import compare  # noqa: E402


def edit_value(spec, text):
    name, sep, value = text.partition("=")
    var = next((v for v in spec["variables"] if v["name"] == name.strip()), None)
    if not sep or var is None or "expr" in var:
        raise SystemExit(f"--edit 'Degisken=deger' olmalı ve sabit değerli bir spec değişkenini göstermeli: {text!r}")
    number = float(value)
    return var["name"], int(number) if number.is_integer() else number


UNVERIFIED_TAG = "_dogrulanmadi"   # 11-28: export_failed -> the model is saved even with errors, under this tag


def last_kept(jobs_dir):
    """The document the newest job record left open (keep-last), or None."""
    records = sorted(Path(jobs_dir).glob("*.json"), key=lambda p: p.stat().st_mtime)
    if not records:
        return None
    try:
        return json.loads(records[-1].read_text(encoding="utf-8"))["result"].get("document_kept")
    except (OSError, ValueError, KeyError, TypeError):
        return None


def build(sw, spec, edit="", until=None, export=False, expected=None, model_dir=None, export_failed=False,
          keep_last=False, release=None):
    """Returns (result in the Fusion job's shape, export dict or None). export_failed (11-28): export also when the
    build stopped with an error (the part built so far) or the verification fails, with UNVERIFIED_TAG.
    keep_last / release (11-29): see the module docstring."""
    result = {"cad": {"name": "SolidWorks", "version": connection.value(sw, "RevisionNumber")},
              "part": spec["part"]["name"], "build": {"ok": False}, "measured": None, "edit": None, "timing": {}}
    if release:
        try:
            outcome = session.release_kept(sw, release)
        except Exception as e:   # noqa: BLE001  a failed release never stops the build; that document stays open
            outcome = f"error: {e!r}"
        result["released"] = {"title": release["title"], "outcome": outcome}
    b = builder.Builder(sw, spec)
    exported, title = None, None
    t0 = time.perf_counter()
    try:
        try:
            b.run(until)
            result["build"]["ok"] = True
        except builder.BuildError as e:
            result["build"]["error"] = e.to_dict()
        title = b.title
        result["timing"]["build_s"] = round(time.perf_counter() - t0, 2)
        if b.model is not None:
            summary = b.summary()
            unbound, defaults = b.unbound_model_parameters()
            result["build"].update({"steps": summary["steps"], "last_ok": summary["last_ok"]})
            result.update({"parameters": summary["parameters"], "model_parameters": summary["model_parameters"],
                           "unbound_parameters": unbound, "cad_defaults": defaults, "timeline": summary["timeline"],
                           "sketches_fully_constrained": summary["sketches_fully_constrained"],
                           "document": summary["document"], "material": summary.get("material")})
        if not result["build"]["ok"]:
            if export and export_failed and b.model is not None and not until:
                exported = sw_export.export_part(sw, b.model, result["part"], ROOT / "outputs", model_dir, UNVERIFIED_TAG)
                title = exported["title"]
            return result, exported
        if until:
            result["build"]["partial"] = until
            return result, None
        t0 = time.perf_counter()
        result["measured"] = measure.snapshot(b.model)
        result["timing"]["measure_s"] = round(time.perf_counter() - t0, 2)
        if edit:
            t0 = time.perf_counter()
            variable, number = edit_value(spec, edit)
            result["edit"] = dict(measure.edit_snapshot(b.model, variable, swx.literal(number)), value=number)
            result["timing"]["edit_s"] = round(time.perf_counter() - t0, 2)
        ok = compare.verify(spec, result, expected)["ok"] if export else False
        if export and (ok or export_failed):
            t0 = time.perf_counter()
            exported = sw_export.export_part(sw, b.model, result["part"], ROOT / "outputs", model_dir,
                                             "" if ok else UNVERIFIED_TAG)
            title = exported["title"]
            result["timing"]["export_s"] = round(time.perf_counter() - t0, 2)
        return result, exported
    finally:
        if title and not until:
            kept = None
            if keep_last and b.model is not None:
                try:
                    kept = {"title": title, "fingerprint": session.fingerprint(b.model)}
                except Exception as e:   # noqa: BLE001  never leave an unrecorded document open
                    result["keep_error"] = repr(e)
            if kept:
                result["document_kept"] = kept
            else:
                session.close_own(sw, title)
                result["document_closed"] = title


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="part_spec'i SolidWorks'te kur, ölç, (doğrulama geçerse) export et.")
    p.add_argument("spec")
    p.add_argument("--out", required=True, help="yeni kayıt dosyası (outputs/ altında)")
    p.add_argument("--edit", default="", help="düzenleme testi, ör. Kutu_En=25 (varsayılan: expected.json edit_test)")
    p.add_argument("--expected", help="expected.json yolu (varsayılan: spec'in yanındaki)")
    p.add_argument("--no-expected", action="store_true")
    p.add_argument("--export", action="store_true", help="doğrulama geçerse SLDPRT + STEP + görünüşler")
    p.add_argument("--model-dir", help="SLDPRT/STEP bu var olan klasöre (kullanıcı seçimi)")
    p.add_argument("--until", help="bu feature'dan sonra dur (ölçüm yok, belge açık kalır)")
    p.add_argument("--export-failed", action="store_true",
                   help="11-28: hata olsa da export (adında _dogrulanmadi); build hatasında o ana kadar kurulan kısım")
    p.add_argument("--keep-last", action="store_true",
                   help="11-29: belge açık kalır; önce bir önceki --keep-last belgesini (değişmemişse) kapatır")
    a = p.parse_args()
    spec_path = Path(a.spec).resolve()
    out = Path(a.out).resolve()
    if (ROOT / "outputs") not in out.parents:
        raise SystemExit(f"--out outputs/ altında olmalı: {out}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    exp = None if a.no_expected else (Path(a.expected).resolve() if a.expected else spec_path.with_name("expected.json"))
    expected = json.loads(exp.read_text(encoding="utf-8")) if exp and exp.is_file() else None
    edit = a.edit or (f"{expected['edit_test']['variable']}={expected['edit_test']['value']}"
                      if expected and expected.get("edit_test") else "")
    try:
        sw = session.connect()
    except connection.SolidWorksUnavailable as e:
        print(f"SolidWorks bağlantısı yok: {e}")
        return 2
    release = last_kept(out.parent) if a.keep_last else None
    result, exported = build(sw, spec, edit, a.until, a.export, expected, a.model_dir, a.export_failed,
                             a.keep_last, release)
    record = {"spec": rel(spec_path), "expected": rel(exp) if expected else "", "edit": edit, "result": result}
    if exported:
        record["export"] = exported
    out.parent.mkdir(parents=True, exist_ok=True)
    write_new(out, json.dumps(record, ensure_ascii=False, indent=1, default=str))
    b = result["build"]
    err = b.get("error") or {}
    print(f"build: {'OK' if b['ok'] else 'HATA ' + str(err.get('code'))} {err.get('feature') or ''} "
          f"{err.get('message') or ''}".rstrip())
    print("süre:", result["timing"], "| kayıt:", rel(out))
    return 0 if b["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
