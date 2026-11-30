"""scripts/apply_spec_changes.py: value-only change lists from the image-analyst (no file is written here)."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import apply_spec_changes as asc  # noqa: E402

SPEC = json.loads((ROOT / "tests" / "spec_cases" / "govde_valid.json").read_text(encoding="utf-8"))


def spec_from_images():
    s = copy.deepcopy(SPEC)
    for v in s["variables"]:
        if v["name"].startswith(("K0_", "K1_")):
            v["source"] = "gorselden"
    s["variables"].append({"name": "K0_Yari_En", "expr": "K0_En / 2", "unit": "mm", "source": "turetildi"})
    s["features"][0]["description"] = "kuyruk kesiti, z = -150, süperelips 3"
    return s


class ApplyTest(unittest.TestCase):
    def test_values_exponent_and_description(self):
        s = spec_from_images()
        before = copy.deepcopy(s)
        new, log, stale = asc.apply(s, {"degisiklikler": {
            "variables": [{"name": "K0_En", "value": 32.5, "source": "gorselden", "note": "yeni not"}],
            "superellipse": [{"sketch": "K1_Kesit", "n": 4.5}],
            "features": [{"id": "Govde", "description": "yeni açıklama"}]}})
        self.assertEqual(s, before)                       # input untouched
        v = {x["name"]: x for x in new["variables"]}
        self.assertEqual((v["K0_En"]["value"], v["K0_En"]["note"]), (32.5, "yeni not"))
        f = {x["id"]: x for x in new["features"]}
        self.assertEqual(f["K1_Kesit"]["entities"][0]["profile"]["superellipse"], 4.5)
        self.assertEqual(f["Govde"]["description"], "yeni açıklama")
        self.assertEqual(log, ["K0_En: 30 -> 32.5", "K1_Kesit üs: 2.4 -> 4.5", "Govde açıklaması güncellendi"])
        self.assertEqual(stale, [])

    def test_stale_description_reported(self):
        s = spec_from_images()
        changes = {"variables": [{"name": "K0_Z", "value": -140, "note": "n"}],
                   "superellipse": [{"sketch": "K0_Kesit", "n": 3.5}]}
        _, _, stale = asc.apply(s, changes)
        self.assertEqual(stale, ["K0_Kesit"])
        changes["features"] = [{"id": "K0_Kesit", "description": "kuyruk kesiti, z = -140, süperelips 3.5"}]
        self.assertEqual(asc.apply(s, changes)[2], [])

    def test_mentions_whole_numbers_only(self):
        self.assertTrue(asc._mentions("süperelips 2.5, z = 3", 2.5))
        self.assertTrue(asc._mentions("z = 3, en 20", 3))
        self.assertFalse(asc._mentions("süperelips 12.5", 2.5))
        self.assertFalse(asc._mentions("süperelips 2.55", 2.5))
        self.assertFalse(asc._mentions("z = 3.5", 3))
        self.assertTrue(asc._mentions("süperelips 3.0 (yumuşak)", 3))
        self.assertTrue(asc._mentions("z = -150", -150))
        self.assertFalse(asc._mentions("K01 kesiti", 1))

    def test_refused_changes(self):
        s = spec_from_images()
        bad = {
            "verildi": {"variables": [{"name": "K2_En", "value": 60, "note": "n"}]},
            "türetilmiş": {"variables": [{"name": "K0_Yari_En", "value": 16, "note": "n"}]},
            "bilinmeyen değişken": {"variables": [{"name": "Yok", "value": 1, "note": "n"}]},
            "sayı değil": {"variables": [{"name": "K0_En", "value": "32", "note": "n"}]},
            "nokta sketch'i": {"superellipse": [{"sketch": "Burun", "n": 3}]},
            "ölçülmüş profil": {"superellipse": [{"sketch": "K2_Kesit", "n": 3}]},
            "bilinmeyen feature": {"features": [{"id": "Yok", "description": "x"}]},
            "bilinmeyen anahtar": {"loft": []},
        }
        for label, changes in bad.items():
            with self.assertRaises(asc.ChangeError, msg=label):
                asc.apply(s, changes)


if __name__ == "__main__":
    unittest.main()
