"""Validate a part spec and print errors, warnings and the variable table (approval-gate view).

Usage: .venv/Scripts/python.exe specs/validate_spec.py <spec.json> [--json]
Exit codes: 0 valid, 1 invalid, 2 file cannot be read or is not JSON.
"""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from specs import validator  # noqa: E402


def print_report(spec, report, label):
    """Approval-gate view: status, errors, warnings, variable table, uncertainties."""
    print(f"Spec: {label}")
    print(f"Durum: {'GEÇERLİ' if report.ok else 'GEÇERSİZ'} ({len(report.errors)} hata, {len(report.warnings)} uyarı)")
    for title, issues in (("Hatalar", report.errors), ("Uyarılar", report.warnings)):
        if issues:
            print(f"\n{title}:")
            for x in issues:
                print(f"  [{x.code}] {x.path}: {x.message}")
    if report.variables:
        print("\nDeğişkenler:")
        print(f"  {'Ad':<22}{'Değer':>12}  {'Birim':<6}{'Kaynak':<11}Not / ifade")
        for v in report.variables:
            value = "-" if v["value"] is None else f"{v['value']:g}"
            extra = v["expr"] or v["note"]
            print(f"  {v['name']:<22}{value:>12}  {v['unit']:<6}{v['source']:<11}{extra}")
    if spec.get("uncertainties"):
        print("\nBelirsizlikler (onay kapısında sorulacak):")
        for u in spec["uncertainties"]:
            print(f"  - {u['about']}: {u['question']}")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="part_spec doğrulayıcı")
    parser.add_argument("spec")
    parser.add_argument("--json", action="store_true", help="raporu JSON olarak yazdır")
    a = parser.parse_args()
    try:
        spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"Spec okunamadı: {e}")
        return 2
    report = validator.validate(spec)

    if a.json:
        print(json.dumps({"ok": report.ok, "errors": [asdict(x) for x in report.errors],
                          "warnings": [asdict(x) for x in report.warnings], "variables": report.variables},
                         ensure_ascii=False, indent=2))
        return 0 if report.ok else 1
    print_report(spec, report, a.spec)
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
