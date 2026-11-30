"""Tests for specs/geometry.py and verify/ (expectations derived from the spec; comparison with measurements).
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v
"""
import copy
import json
import math
import unittest
from pathlib import Path

from specs import expressions as sx
from specs import geometry as g
from verify import compare as vc
from verify import expectations as ve
from verify import report as vr

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "tests" / "reference_parts"
CASES = ROOT / "tests" / "verify_cases"  # raw Fusion results: build_part.py <spec> --save-result <file>
PARTS = ["taban_plaka", "l_braket", "flans", "kademeli_mil", "cepli_blok"]


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def part(name):
    return load(REFERENCE / name / "spec.json"), load(REFERENCE / name / "expected.json")


def hole_keys(holes):
    return sorted((h["axis"], tuple(round(v, 6) + 0.0 for _, v in sorted(h["at"].items())), round(h["diameter"], 6))
                  for h in holes)


class GeometryTests(unittest.TestCase):
    def test_frames_match_docs(self):
        self.assertEqual(g.model_mm("XY", 0, 1, 2), [1, 2, 0])
        self.assertEqual(g.model_mm("XZ", 0, 1, 2), [1, 0, -2])
        self.assertEqual(g.model_mm("YZ", 0, 1, 2), [0, 2, -1])
        self.assertEqual(g.model_mm("XZ", 5, 1, 2), [1, 5, -2])
        self.assertEqual([g.normal_axis(f) for f in ("XY", "XZ", "YZ")], ["Z", "Y", "X"])

    def test_face_plane_uses_parallel_origin_frame(self):
        ev = lambda e: sx.evaluate(e, {"H": 7.0})  # noqa: E731
        self.assertEqual(g.plane_frame({"ref": "face", "point": ["0", "H", "0"], "normal": "-Y"}, ev), ("XZ", 7.0, (0, -1, 0)))
        self.assertEqual(g.plane_frame({"ref": "face", "point": ["H", "0", "0"], "normal": "+X"}, ev), ("YZ", 7.0, (1, 0, 0)))
        self.assertEqual(g.plane_frame({"ref": "offset", "base": "XZ", "distance": "H"}, ev), ("XZ", 7.0, (0, 1, 0)))


class DerivedExpectationTests(unittest.TestCase):
    def test_derived_holes_equal_expected_json(self):
        for name in PARTS:
            with self.subTest(part=name):
                spec, exp = part(name)
                d = ve.derive(spec)
                self.assertEqual(hole_keys(d["holes"]), hole_keys(ve.explicit(spec, exp, d["values"])["holes"]))
                self.assertTrue(d["holes_complete"])
                self.assertEqual(d["notes"], [])

    def test_derived_bbox_equals_expected_json(self):
        for name in PARTS:
            with self.subTest(part=name):
                spec, exp = part(name)
                bb = ve.derive(spec)["bbox_bound"]
                for key in ("min", "max"):
                    for got, want in zip(bb[key], exp["bbox_mm"][key]):
                        self.assertAlmostEqual(got, want, places=9, msg=f"{name} {key}")
        kutu = load(ROOT / "tests" / "spec_cases" / "kutu_valid.json")
        d = ve.derive(kutu)
        box = ve.explicit(kutu, None, d["values"])["bbox"][0]
        self.assertEqual([round(c, 9) for c in d["bbox_bound"]["min"]], [round(c, 9) for c in box["min"]])
        self.assertEqual([round(c, 9) for c in d["bbox_bound"]["max"]], [round(c, 9) for c in box["max"]])

    def test_expected_json_volume_formula_is_used(self):
        spec, exp = part("flans")
        vol = ve.explicit(spec, exp, ve.derive(spec)["values"])["volume"]
        self.assertEqual([v["source"] for v in vol], ["expected.json"])
        self.assertTrue(math.isclose(vol[0]["value"], exp["volume_mm3"]["value"], rel_tol=1e-9))

    def test_edited_values_move_holes_and_bbox(self):
        spec, _ = part("taban_plaka")
        d = ve.derive(spec, {"Plaka_En": 140})
        self.assertEqual(sorted({h["at"]["x"] for h in d["holes"]}), [-55.0, 55.0])
        self.assertEqual((d["bbox_bound"]["min"][0], d["bbox_bound"]["max"][0]), (-70.0, 70.0))
        spec, _ = part("flans")
        self.assertEqual(len(ve.derive(spec, {"Delik_Sayisi": 8})["holes"]), 9)
        spec, _ = part("kademeli_mil")
        self.assertAlmostEqual(ve.derive(spec, {"Boy_2": 70})["bbox_bound"]["max"][0], 140.0)
        spec, _ = part("l_braket")
        holes = ve.derive(spec, {"Kalinlik": 10})["holes"]
        self.assertEqual(sorted({h["at"].get("x") for h in holes if h["axis"] == "Y"}), [35.0])
        self.assertEqual(sorted({h["at"].get("y") for h in holes if h["axis"] == "X"}), [30.0])

    def test_mirror_of_a_pattern_chain(self):
        # taban_plaka with one pattern direction + a mirror of seed and pattern about XY: the same 4 holes
        spec, exp = part("taban_plaka")
        chained = copy.deepcopy(spec)
        feats = chained["features"]
        pattern = next(f for f in feats if f["id"] == "M8_Delik_Desen")
        del pattern["dir2"]
        feats.insert(feats.index(pattern) + 1, {"id": "M8_Ayna", "type": "mirror",
                                                "features": ["M8_Delik", "M8_Delik_Desen"], "plane": "XY"})
        d = ve.derive(chained)
        self.assertEqual(hole_keys(d["holes"]), hole_keys(ve.explicit(spec, exp, d["values"])["holes"]))

    def test_angled_circular_pattern_copies_are_derived(self):
        # 1.5: n copies spread evenly from 0 to the angle, right-hand about +axis (probe_27 / probe_14):
        # 6 holes over 300 deg = the full-turn flange; over 180 deg they are 36 deg apart
        spec, _ = part("flans")
        full = {(h["at"]["x"], h["at"]["z"]) for h in ve.derive(spec)["holes"]}
        for angle, step in ((300, 60), (180, 36)):
            angled = copy.deepcopy(spec)
            angled["variables"].append({"name": "Desen_Aci", "value": angle, "unit": "deg", "source": "verildi"})
            next(f for f in angled["features"] if f["type"] == "pattern_circular")["angle"] = "Desen_Aci"
            d = ve.derive(angled)
            self.assertTrue(d["holes_complete"])
            self.assertEqual(len(d["holes"]), 7)  # centre + 6
            got = {(h["at"]["x"], h["at"]["z"]) for h in d["holes"]}
            if step == 60:
                self.assertEqual(got, full)
            else:   # about +Y: +Z turns toward +X; the seed is at x = 45
                self.assertIn((round(45 * math.cos(math.radians(36)), 9) + 0.0,
                               round(-45 * math.sin(math.radians(36)), 9) + 0.0), got)

    def test_revolve_axis_is_recorded(self):
        spec, _ = part("kademeli_mil")
        self.assertEqual(ve.derive(spec)["revolve_axes"], ["X"])


def fixture(name):
    """(spec, raw builder result) recorded from a real Fusion build."""
    rec = load(CASES / f"{name}.result.json")
    return load(ROOT / rec["spec"]), rec["result"]


def without_edit(result):
    out = copy.deepcopy(result)
    out["edit"] = None
    return out


def set_var(spec, name, value):
    out = copy.deepcopy(spec)
    next(v for v in out["variables"] if v["name"] == name)["value"] = value
    return out


def drop_cylinder(snapshot, axis, **at):
    snapshot["cylinders"] = [c for c in snapshot["cylinders"]
                             if not (c["axis"] == axis and all(abs(c["at"][k] - v) < 1e-6 for k, v in at.items()))]


def add_cylinder(snapshot, axis, at, diameter, concave=True, coverage=1.0):
    snapshot["cylinders"].append({"axis": axis, "axis_vector": list(g.UNIT[axis]), "at": at, "diameter": diameter,
                                  "concave": concave, "coverage": coverage, "length_mm": 10.0, "faces": 1})


class CompareTests(unittest.TestCase):
    def test_reference_builds_verify_clean(self):
        for name in PARTS:
            spec, result = fixture(name)
            _, exp = part(name)
            with self.subTest(part=name, source="expected.json"):
                v = vc.verify(spec, result, exp)
                self.assertEqual((v["errors"], v["warnings"], v["codes"]), (0, 0, []))
            with self.subTest(part=name, source="spec only"):
                v = vc.verify(spec, result)
                self.assertEqual((v["errors"], v["warnings"], v["codes"]), (0, 0, []))
                self.assertEqual([r["code"] for r in v["rows"] if r["severity"] == "info"], ["I_NO_VOLUME_CHECK"])
        spec, result = fixture("kutu")  # spec checks give volume and bbox
        v = vc.verify(spec, result)
        self.assertEqual((v["errors"], v["warnings"]), (0, 0))
        self.assertEqual({r["source"] for r in v["rows"] if r["check"].startswith(("hacim", "bbox (mm)"))}, {"spec.checks"})

    def test_edit_state_rows_use_re_derived_expectations(self):
        spec, result = fixture("taban_plaka")
        v = vc.verify(spec, result)
        edited = [r["check"] for r in v["rows"] if r["state"] == "edit" and r["check"].startswith("delik")]
        self.assertEqual(sorted(edited), sorted(f"delik Y (x={x}, z={z}) Ø9" for x in (-55, 55) for z in (-25, 25)))

    def test_broken_builds_report_exactly_the_expected_codes(self):
        cases = []  # (name, spec, result, expected_json, codes)

        spec, result = fixture("taban_plaka")
        no_dir2 = copy.deepcopy(spec)
        del next(f for f in no_dir2["features"] if f["id"] == "M8_Delik_Desen")["dir2"]
        cases.append(("pattern dir2 missing in spec", no_dir2, without_edit(result), None, {"V_HOLE_EXTRA", "W_NO_EDIT_TEST"}))
        r = without_edit(result)
        drop_cylinder(r["measured"], "Y", x=45, z=25)
        cases.append(("hole missing in CAD", spec, r, None, {"V_HOLE_MISSING", "W_NO_EDIT_TEST"}))
        cases.append(("wrong hole diameter", set_var(spec, "Delik_Cap", 10), without_edit(result), None,
                      {"V_HOLE_MISSING", "V_HOLE_EXTRA", "V_PARAM_VALUE", "W_NO_EDIT_TEST"}))
        _, exp = part("taban_plaka")
        r = copy.deepcopy(result)
        r["edit"]["edited"]["volume_mm3"] += 50
        cases.append(("edited volume wrong", spec, r, exp, {"V_EDIT_VOLUME"}))

        spec, result = fixture("flans")
        cases.append(("bolt circle moved", set_var(spec, "Delik_Cember_Cap", 100), without_edit(result), None,
                      {"V_HOLE_MISSING", "V_HOLE_EXTRA", "V_PARAM_VALUE", "W_NO_EDIT_TEST"}))
        r = copy.deepcopy(result)
        drop_cylinder(r["edit"]["edited"], "Y", x=0, z=45)
        cases.append(("edited state lost a hole", spec, r, None, {"V_EDIT_HOLE_MISSING"}))
        angled = copy.deepcopy(spec)
        angled["variables"].append({"name": "Desen_Aci", "value": 180, "unit": "deg", "source": "verildi"})
        next(f for f in angled["features"] if f["type"] == "pattern_circular")["angle"] = "Desen_Aci"
        cases.append(("angled pattern 180: copies derived, 60-degree build differs", angled, without_edit(result), None,
                      {"V_HOLE_MISSING", "V_HOLE_EXTRA", "V_PARAM_VALUE", "W_NO_EDIT_TEST"}))

        spec, result = fixture("cepli_blok")
        cases.append(("body wider than spec", set_var(spec, "Blok_En", 90), without_edit(result), None,
                      {"V_BBOX_EXCEEDS_SPEC", "V_PARAM_VALUE", "W_NO_EDIT_TEST"}))
        cases.append(("body narrower than spec", set_var(spec, "Blok_En", 110), without_edit(result), None,
                      {"W_BBOX_SMALLER_THAN_SPEC", "V_PARAM_VALUE", "W_NO_EDIT_TEST"}))
        r = without_edit(result)
        r["measured"]["timeline_healthy"] = False
        cases.append(("timeline unhealthy", spec, r, None, {"V_TIMELINE", "W_NO_EDIT_TEST"}))
        r = without_edit(result)
        r["measured"]["bodies"] = 2
        cases.append(("two bodies", spec, r, None, {"V_BODY_COUNT", "W_NO_EDIT_TEST"}))

        spec, result = fixture("kademeli_mil")
        wrong_volume = copy.deepcopy(spec)
        wrong_volume["checks"] = {"volume": "Toplam_Boy * Cap_1 * Cap_1"}
        cases.append(("spec checks volume wrong", wrong_volume, without_edit(result), None, {"V_VOLUME", "W_NO_EDIT_TEST"}))
        r = without_edit(result)
        add_cylinder(r["measured"], "X", {"y": 0.0, "z": 0.0}, 10.0)
        cases.append(("bore on the revolve axis is not extra", spec, r, None, {"W_NO_EDIT_TEST"}))
        r = without_edit(result)
        add_cylinder(r["measured"], "X", {"y": 5.0, "z": 0.0}, 4.0)
        cases.append(("off-axis bore is extra", spec, r, None, {"V_HOLE_EXTRA", "W_NO_EDIT_TEST"}))

        spec, result = fixture("l_braket")
        r = without_edit(result)
        r["unbound_parameters"] = [{"name": "d99", "expression": "5 mm", "role": "AlongDistance", "created_by": "X"}]
        cases.append(("unbound model parameter", spec, r, None, {"V_UNBOUND_PARAM", "W_NO_EDIT_TEST"}))
        r = without_edit(result)
        r["sketches_fully_constrained"]["L_Profil_Sketch"] = False
        cases.append(("under-defined sketch", spec, r, None, {"V_SKETCH_UNDERDEFINED", "W_NO_EDIT_TEST"}))
        swapped = copy.deepcopy(spec)
        f = swapped["features"]
        i, j = [k for k, x in enumerate(f) if x["id"] in ("Yatay_Delik", "Dikey_Delik")]
        f[i], f[j] = f[j], f[i]
        cases.append(("feature order differs", swapped, without_edit(result), None, {"V_ORDER", "W_NO_EDIT_TEST"}))
        cases.append(("build failed", spec, {"build": {"ok": False, "error": {"code": "E_FEATURE_HEALTH",
                                                                               "feature": "L_Govde", "message": "x"}}},
                      None, {"V_BUILD"}))

        self.assertGreaterEqual(len(cases), 8)
        for name, spec, result, exp, want in cases:
            with self.subTest(case=name):
                v = vc.verify(spec, result, exp)
                self.assertEqual(set(v["codes"]), want)
                self.assertEqual(v["ok"], not any(c.startswith("V_") for c in want))


class ReportTests(unittest.TestCase):
    def _render(self, name, export=None):
        spec, result = fixture(name)
        _, exp = part(name)
        record = {"spec": f"tests/reference_parts/{name}/spec.json", "expected": f"tests/reference_parts/{name}/expected.json",
                  "edit": "x", "created_iso": "t", "result": result, "verification": vc.verify(spec, result, exp)}
        if export:
            record["export"] = export
        return vr.render(record, spec, ROOT, ROOT / "outputs" / name / "report.md")

    def test_sections_and_checklist(self):
        text = self._render("flans")
        for heading in ("## Değişkenler", "## Varsayımlar ve belirsizlikler", "## Feature ağacı", "## Doğrulama",
                        "### Kurulan parça", "### Düzenlenmiş hal", "### Geri alınmış hal", "## Görsel karşılaştırma"):
            self.assertIn(heading, text)
        self.assertIn("**Sonuç: ✔ OK** — 0 hata, 0 uyarı", text)
        self.assertIn("| 1 × Ø40 delik, Y ekseni | (x=0, z=0) |", text)
        self.assertIn("| 6 × Ø11 delik, Y ekseni |", text)
        self.assertIn("Spec'te girdi görseli yok", text)
        text = self._render("taban_plaka")
        self.assertIn("| VARSAYIM: Kose_Radius | 5 mm — görselde doğrulayın", text)

    def test_view_links_are_relative_to_the_report(self):
        out = ROOT / "outputs" / "kutu"
        export = {"files": {str(out / "views_v2" / f"{n}.png"): 1 for n in ("iso", "front_cizim")},
                  "build_log": str(out / "build_log_v2.json")}
        text = self._render("cepli_blok", export)
        self.assertIn("![iso](../kutu/views_v2/iso.png)", text)
        self.assertIn("![front_cizim](../kutu/views_v2/front_cizim.png)", text)
        self.assertIn("(teknik resim: gizli kenarlar kesik)", text)


if __name__ == "__main__":
    unittest.main()
