"""Regression: build every reference / regression case and compare the verification codes with the expected set.

Usage: .venv/Scripts/python.exe scripts/regression.py [--cad fusion|solidworks] [--only NAME ...] [--timeout S]
- Parts through scripts/build_part.py (export-free), assemblies (assembly_spec 1.1, mates) through
  scripts/build_assembly.py, both with --cad; an invalid assembly spec also prints a SONUÇ line (its codes).
- A case passes when its SONUÇ codes equal the expected set exactly (lessons 11-08). Cases the chosen CAD cannot
  build yet are listed as skipped, never as passed.
Exit codes: 0 all run cases as expected, 1 otherwise, 2 the chosen CAD is not running (nothing is run).
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PY = sys.executable
BOTH, FUSION = ("fusion", "solidworks"), ("fusion",)
# (name, kind, path, expected codes, CADs that can build it). Known warnings: FVS60 trailing-edge trim and the
# loft bulge of fuselages, in the built and in the edited state (Faz 8.7 / 9.6).
CASES = [
    ("taban_plaka", "part", "tests/reference_parts/taban_plaka/spec.json", set(), BOTH),
    ("cepli_blok", "part", "tests/reference_parts/cepli_blok/spec.json", set(), BOTH),
    ("flans", "part", "tests/reference_parts/flans/spec.json", set(), BOTH),
    ("kademeli_mil", "part", "tests/reference_parts/kademeli_mil/spec.json", set(), BOTH),
    ("l_braket", "part", "tests/reference_parts/l_braket/spec.json", set(), BOTH),
    ("yuvarlak_kutu", "part", "tests/reference_parts/yuvarlak_kutu/spec.json", set(), BOTH),
    ("kanalli_kol", "part", "tests/reference_parts/kanalli_kol/spec.json", set(), BOTH),
    ("egik_kollu_plaka", "part", "tests/reference_parts/egik_kollu_plaka/spec.json", set(), BOTH),
    ("pirinc_flans", "part", "tests/reference_parts/pirinc_flans/spec.json", set(), BOTH),        # 1.5 malzeme (C.2m)
    ("ince_kolon", "part", "tests/reference_parts/ince_kolon/spec.json", set(), BOTH),            # 1.5 C.2a
    ("ince_kase", "part", "tests/reference_parts/ince_kase/spec.json", set(), BOTH),
    ("kademeli_delikli_flans", "part", "tests/reference_parts/kademeli_delikli_flans/spec.json", set(), BOTH),
    ("c15_karma", "part", "tests/spec_cases/c15_valid.json", set(), BOTH),     # 1.5 hepsi bir arada
    ("egimli_kutu", "part", "tests/reference_parts/egimli_kutu/spec.json", set(), BOTH),            # 1.6 C.2b
    ("draftli_kutu", "part", "tests/reference_parts/draftli_kutu/spec.json", set(), BOTH),
    ("boru_dirsek", "part", "tests/reference_parts/boru_dirsek/spec.json", set(), BOTH),
    ("nervurlu_kose", "part", "tests/reference_parts/nervurlu_kose/spec.json", set(), BOTH),
    ("sabit_plaka", "part", "tests/spec_cases/sabit_plaka_valid.json", set(), BOTH),
    ("havsali_plaka", "part", "tests/spec_cases/havsali_plaka_valid.json", set(), BOTH),
    ("fvs60_kanat", "part", "outputs/fvs60_kanat/spec_v2.json", {"W_BBOX_SMALLER_THAN_SPEC", "W_EDIT_BBOX_SMALLER_THAN_SPEC"}, BOTH),
    ("govde_valid", "part", "tests/spec_cases/govde_valid.json", {"W_BBOX_LOFT_BULGE", "W_EDIT_BBOX_LOFT_BULGE"}, BOTH),
    ("govde_ic_valid", "part", "tests/spec_cases/govde_ic_valid.json", {"W_BBOX_LOFT_BULGE", "W_EDIT_BBOX_LOFT_BULGE"},
     BOTH),
    ("elips_kol", "part", "tests/spec_cases/elips_kol_valid.json", set(), BOTH),   # 11-29 CAD ellipse, axes swap in edit
    # assemblies: assembly_spec 1.1 (mates; 1.0 placements stay as unit-test records)
    ("montaj_hizali", "assembly", "tests/assembly_cases/iki_plaka_mate_hizali.json", set(), BOTH),
    ("montaj_ic_ice", "assembly", "tests/assembly_cases/iki_plaka_mate_ic_ice.json", {"V_INTERFERENCE"}, BOTH),
    ("montaj_catisma", "assembly", "tests/assembly_cases/iki_plaka_mate_catisma.json", {"E_ASM_MATE_CONFLICT"}, BOTH),
    ("montaj_podracer", "assembly", "tests/assembly_cases/podracer_govde_mate.json", set(), BOTH),
]
# editability test of cases without an expected.json edit_test (reference parts take theirs from expected.json)
EDITS = {"c15_karma": "Plaka_Kalinlik=22", "sabit_plaka": "Plaka_Kalinlik=3", "havsali_plaka": "Plaka_Kalinlik=3", "fvs60_kanat": "Uc_Veter=200",
         "govde_valid": "K1_En=50", "govde_ic_valid": "K1_En=50", "elips_kol": "Kol_Kalinlik=40"}
RESULT = re.compile(r"^SONUÇ: (OK|BAŞARISIZ)\s+\((\d+) hata, (\d+) uyarı(?:: ([^)]*))?\)", re.M)


def run_case(name, kind, path, cad, timeout):
    script = "build_part.py" if kind == "part" else "build_assembly.py"
    cmd = [PY, str(ROOT / "scripts" / script), str(ROOT / path), "--timeout", str(timeout), "--cad", cad]
    if kind == "part":
        if name in EDITS:
            cmd += ["--edit", EDITS[name]]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout + 60)
    except subprocess.TimeoutExpired:
        return None, f"zaman aşımı ({timeout + 60:.0f} s)", time.perf_counter() - t0
    m = RESULT.search(proc.stdout)
    if not m:
        tail = [ln for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()][-3:]
        return None, " | ".join(tail), time.perf_counter() - t0
    codes = {c.strip() for c in (m.group(4) or "").split(",") if c.strip()}
    return codes, m.group(0), time.perf_counter() - t0


def cad_running(cad):
    """(running, message) without starting anything."""
    if cad == "solidworks":
        from sw import connection
        s = connection.status()
        return s["running"], "SolidWorks açık değil (ve VPN bağlı olmalı); kendim başlatmıyorum."
    sys.path.insert(0, str(ROOT / "scripts"))
    import fusion_run
    alive, _, _ = fusion_run.bridge_alive()
    return alive, "Fusion köprüsü çalışmıyor: Fusion'ı açıp CadAgentBridge'i Run yapın (fusion_run.py --diagnose)."


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Referans ve regresyon vakalarını kur, kodları beklenenle karşılaştır.")
    p.add_argument("--cad", choices=BOTH, default="fusion")
    p.add_argument("--only", nargs="*", help="yalnızca bu vakalar")
    p.add_argument("--timeout", type=float, default=900.0)
    a = p.parse_args()
    cases = [c for c in CASES if not a.only or c[0] in a.only]
    running, message = cad_running(a.cad)
    if not running:
        print(message)
        return 2
    passed = failed = skipped = 0
    for name, kind, path, expected, cads in cases:
        if a.cad not in cads:
            print(f"ATLANDI {name:<20} ({a.cad} bu vakayı henüz kuramıyor)")
            skipped += 1
            continue
        codes, line, seconds = run_case(name, kind, path, a.cad, a.timeout)
        ok = codes is not None and codes == expected
        passed += ok
        failed += not ok
        want = ", ".join(sorted(expected)) or "kod yok"
        print(f"{'OK     ' if ok else 'FARK   '} {name:<20} {seconds:6.1f} s  {line}  (beklenen: {want})")
    print(f"\n{a.cad}: {passed} beklendiği gibi, {failed} farklı, {skipped} atlandı")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
