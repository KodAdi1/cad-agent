"""Tests for specs/validator.py and the reference parts. Run from the project root:
.venv/Scripts/python.exe -m unittest discover -s tests -v
"""
import copy
import json
import math
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from specs import expressions as ex
from specs import validator

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "tests" / "reference_parts"
PARTS = ["taban_plaka", "l_braket", "flans", "kademeli_mil", "cepli_blok",
         "yuvarlak_kutu", "kanalli_kol", "egik_kollu_plaka",   # part_spec 1.4 (Faz 10 C.1)
         "ince_kolon", "ince_kase", "kademeli_delikli_flans", "pirinc_flans"]   # 1.5 (C.2a, C.2m)
FEATURE_TYPES = {"sketch", "extrude", "revolve", "hole", "pattern_rectangular", "pattern_circular",
                 "mirror", "fillet", "chamfer", "shell"}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


BASE = load(ROOT / "tests" / "spec_cases" / "kutu_valid.json")


def codes(issues):
    return {i.code for i in issues}


class SchemaTests(unittest.TestCase):
    def test_schema_is_valid_draft_2020_12(self):
        Draft202012Validator.check_schema(validator.load_schema())


class ReferencePartTests(unittest.TestCase):
    def test_reference_specs_are_valid(self):
        for part in PARTS:
            with self.subTest(part=part):
                report = validator.validate(load(REFERENCE / part / "spec.json"))
                self.assertEqual(report.errors, [], f"{part}: {report.errors}")

    def test_expected_volume_formula_matches_value(self):
        for part in PARTS:
            with self.subTest(part=part):
                spec, exp = load(REFERENCE / part / "spec.json"), load(REFERENCE / part / "expected.json")
                values, errors = ex.resolve_variables(spec["variables"])
                self.assertEqual(errors, [])
                got = ex.evaluate(exp["volume_mm3"]["formula"], values)
                self.assertTrue(math.isclose(got, exp["volume_mm3"]["value"], rel_tol=1e-9),
                                f"{part}: formula={got} stored={exp['volume_mm3']['value']}")

    def test_edit_test_changes_a_fixed_variable_and_the_volume(self):
        for part in PARTS:
            with self.subTest(part=part):
                spec, exp = load(REFERENCE / part / "spec.json"), load(REFERENCE / part / "expected.json")
                edit = exp["edit_test"]
                var = next((v for v in spec["variables"] if v["name"] == edit["variable"]), None)
                self.assertIsNotNone(var, f"{part}: {edit['variable']} spec'te yok")
                self.assertIn("value", var, f"{part}: düzenlenen değişken sabit değerli olmalı")
                self.assertNotEqual(var["value"], edit["value"])
                edited = [dict(v, value=edit["value"]) if v is var else v for v in spec["variables"]]
                values_new, errors = ex.resolve_variables(edited)
                self.assertEqual(errors, [])
                values_old, _ = ex.resolve_variables(spec["variables"])
                new = ex.evaluate(exp["volume_mm3"]["formula"], values_new)
                old = ex.evaluate(exp["volume_mm3"]["formula"], values_old)
                self.assertGreater(new, 0)
                self.assertFalse(math.isclose(new, old, rel_tol=1e-3), f"{part}: hacim değişmiyor ({old} → {new})")

    def test_expected_feature_order_matches_spec(self):
        for part in PARTS:
            with self.subTest(part=part):
                spec, exp = load(REFERENCE / part / "spec.json"), load(REFERENCE / part / "expected.json")
                self.assertEqual([f["id"] for f in spec["features"]], exp["features_in_order"])

    def test_every_feature_type_is_covered(self):
        used = {f["type"] for part in PARTS for f in load(REFERENCE / part / "spec.json")["features"]}
        self.assertEqual(used, FEATURE_TYPES)


def _set(path, value):
    def apply(spec):
        node = spec
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value
    return apply


def _append_feature(*features):
    return lambda spec: spec["features"].extend(copy.deepcopy(list(features)))


def _append_var(*variables):
    return lambda spec: spec["variables"].extend(copy.deepcopy(list(variables)))


def _both(*fns):
    def apply(spec):
        for fn in fns:
            fn(spec)
    return apply


RECT = ["features", 0, "entities", 0]
HOLE = {"id": "Delik", "type": "hole", "plane": {"ref": "face", "point": ["0", "Kutu_Yukseklik", "0"], "normal": "+Y"},
        "positions": [["0", "0"]], "diameter": "Kutu_Yukseklik / 2", "direction": "reverse",
        "depth": {"type": "through_all"}}
FILLET = {"id": "Kose", "type": "fillet", "radius": "Kutu_Yukseklik / 10",
          "edges": {"by": "points", "expect_count": 1, "points": [["Kutu_En / 2", "Kutu_Yukseklik / 2", "Kutu_Boy / 2"]]}}

# (expected error code, description, mutation of the valid base spec)
INVALID = [
    ("E_SCHEMA", "features eksik", lambda s: s.pop("features")),
    ("E_SCHEMA", "through_all yalnızca cut", _set(["features", 1, "extent"], {"type": "through_all"})),
    ("E_SCHEMA", "türetilmiş değişkenin kaynağı turetildi olmalı",
     _append_var({"name": "Yarim_En", "expr": "Kutu_En / 2", "unit": "mm", "source": "verildi"})),
    ("E_NAME_FORMAT", "boşluklu ad", _set(["variables", 0, "name"], "kutu en")),
    ("E_NAME_FORMAT", "Türkçe karakter", _set(["features", 1, "id"], "Kutu_Gövde")),
    ("E_NAME_DUPLICATE", "feature adı değişkenle aynı", _set(["features", 1, "id"], "Kutu_En")),
    ("E_EXPR_SYNTAX", "eksik operand", _set(RECT + ["width"], "Kutu_En /")),
    ("E_EXPR_FORBIDDEN", "fonksiyon çağrısı", _set(RECT + ["width"], "__import__('os')")),
    ("E_EXPR_UNKNOWN_VAR", "tanımsız değişken", _set(RECT + ["width"], "Kutu_Genislik")),
    ("E_EXPR_MATH", "sıfıra bölme", _append_var({"name": "Bozuk", "expr": "Kutu_En / 0", "unit": "mm", "source": "turetildi"})),
    ("E_VAR_CYCLE", "döngüsel türetme", _append_var(
        {"name": "Dongu_A", "expr": "Dongu_B + 1", "unit": "mm", "source": "turetildi"},
        {"name": "Dongu_B", "expr": "Dongu_A + 1", "unit": "mm", "source": "turetildi"})),
    ("E_BARE_NUMBER", "çıplak sayı", _set(RECT + ["width"], "20")),
    ("E_UNIT_MISMATCH", "uzunlukta açı değişkeni", _both(
        _append_var({"name": "Aci", "value": 90, "unit": "deg", "source": "verildi"}),
        _set(RECT + ["width"], "Aci"))),
    ("E_NON_POSITIVE", "negatif genişlik", _set(RECT + ["width"], "Kutu_En - 25")),
    ("E_NON_POSITIVE", "tam sayı olmayan adet", _both(
        _append_var({"name": "Adet", "value": 2.5, "unit": "adet", "source": "verildi"}),
        _append_feature(HOLE, {"id": "Desen", "type": "pattern_rectangular", "features": ["Delik"],
                               "dir1": {"axis": "+X", "count": "Adet", "spacing": "Kutu_En / 4"}}))),
    ("E_REF_UNKNOWN", "olmayan sketch", _set(["features", 1, "sketch"], "Yok_Sketch")),
    ("E_REF_ORDER", "extrude sketch'ten önce", lambda s: s["features"].reverse()),
    ("E_REF_TYPE", "sketch yerine extrude", _append_feature(
        {"id": "Ek", "type": "extrude", "sketch": "Kutu_Govde", "operation": "join",
         "extent": {"type": "distance", "distance": "Kutu_Yukseklik", "direction": "normal"}})),
    ("E_FIRST_BODY", "ilk gövde cut", _set(["features", 1, "operation"], "cut")),
    ("E_FIRST_BODY", "ikinci new_body", _append_feature(
        {"id": "Ek", "type": "extrude", "sketch": "Kutu_Govde_Sketch", "operation": "new_body",
         "extent": {"type": "distance", "distance": "Kutu_Yukseklik", "direction": "reverse"}})),
    ("E_FINISH_ORDER", "fillet'ten sonra delik", _append_feature(FILLET, HOLE)),
    ("E_POLYLINE_NOT_ORTHO", "eğik kenar", _set(RECT, {"type": "polyline_closed", "points": [
        ["0", "0"], ["Kutu_En", "0"], ["Kutu_En", "Kutu_Boy"], ["Kutu_En / 2", "Kutu_Boy / 2"]]})),
    ("E_POLYLINE_DEGENERATE", "ardışık aynı doğrultu", _set(RECT, {"type": "polyline_closed", "points": [
        ["0", "0"], ["Kutu_En / 2", "0"], ["Kutu_En", "0"], ["Kutu_En", "Kutu_Boy"], ["0", "Kutu_Boy"]]})),
    ("E_REVOLVE_AXIS", "eksen sketch düzleminde değil", _set(["features", 1],
        {"id": "Kutu_Govde", "type": "revolve", "sketch": "Kutu_Govde_Sketch", "axis": "Y", "operation": "new_body"})),
    ("E_REVOLVE_AXIS", "profil eksenin iki tarafında", _set(["features", 1],
        {"id": "Kutu_Govde", "type": "revolve", "sketch": "Kutu_Govde_Sketch", "axis": "X", "operation": "new_body"})),
]

WARNINGS = [
    ("W_UNUSED_VAR", _append_var({"name": "Kullanilmayan", "value": 5, "unit": "mm", "source": "verildi"})),
    ("W_ASSUMPTIONS", _set(["variables", 0, "source"], "VARSAYIM")),
    ("W_UNUSED_SKETCH", _append_feature({"id": "Bos_Sketch", "type": "sketch", "plane": {"ref": "XY"},
                                         "entities": [{"type": "circle", "center": ["0", "0"], "diameter": "Kutu_En"}]})),
]


class ValidatorTests(unittest.TestCase):
    def test_base_is_valid_without_warnings(self):
        report = validator.validate(copy.deepcopy(BASE))
        self.assertEqual((report.errors, report.warnings), ([], []))
        self.assertEqual([(v["name"], v["value"]) for v in report.variables],
                         [("Kutu_En", 20.0), ("Kutu_Boy", 30.0), ("Kutu_Yukseklik", 10.0)])

    def test_invalid_specs_report_expected_code(self):
        for code, desc, mutate in INVALID:
            with self.subTest(code=code, desc=desc):
                spec = copy.deepcopy(BASE)
                mutate(spec)
                report = validator.validate(spec)
                self.assertFalse(report.ok)
                # exactly the expected code: no cascading follow-up errors
                self.assertEqual(codes(report.errors), {code}, f"{desc}: {report.errors}")

    def test_every_documented_error_code_is_tested(self):
        documented = {"E_SCHEMA", "E_NAME_FORMAT", "E_NAME_DUPLICATE", "E_EXPR_SYNTAX", "E_EXPR_FORBIDDEN",
                      "E_EXPR_UNKNOWN_VAR", "E_EXPR_MATH", "E_VAR_CYCLE", "E_BARE_NUMBER", "E_UNIT_MISMATCH",
                      "E_NON_POSITIVE", "E_REF_UNKNOWN", "E_REF_ORDER", "E_REF_TYPE", "E_FIRST_BODY",
                      "E_FINISH_ORDER", "E_POLYLINE_NOT_ORTHO", "E_POLYLINE_DEGENERATE", "E_REVOLVE_AXIS"}
        self.assertEqual({c for c, _, _ in INVALID}, documented)

    def test_warnings_do_not_invalidate(self):
        for code, mutate in WARNINGS:
            with self.subTest(code=code):
                spec = copy.deepcopy(BASE)
                mutate(spec)
                report = validator.validate(spec)
                self.assertTrue(report.ok, report.errors)
                self.assertIn(code, codes(report.warnings))

    def test_rectangle_corner_and_trig_positions_are_valid(self):
        spec = copy.deepcopy(BASE)
        _set(RECT, {"type": "rectangle_corner", "corner": ["-Kutu_En / 2", "-Kutu_Boy / 2"],
                    "width": "Kutu_En", "height": "Kutu_Boy"})(spec)
        _append_var({"name": "Aci", "value": 30, "unit": "deg", "source": "verildi"})(spec)
        hole = copy.deepcopy(HOLE)
        hole["positions"] = [["Kutu_En / 4 * cos(Aci)", "Kutu_En / 4 * sin(Aci)"]]
        _append_feature(hole)(spec)
        report = validator.validate(spec)
        self.assertEqual(report.errors, [])


if __name__ == "__main__":
    unittest.main()
