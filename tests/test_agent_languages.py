"""11-30 (user): the agent runs in Turkish or English. Every agent definition, every doc the analyst reads, every project
skill and every pipeline text sent to the agent has a twin in the other language; the twins must not drift apart in
what the code depends on (JSON keys, identifiers, placeholders)."""
import re
import string
import unittest
from pathlib import Path

from ui import pipeline as pl
from ui import skills as sk

ROOT = Path(__file__).resolve().parents[1]
ANALYST_KEYS = ("ozet", "okunan_dosyalar", "gorsel_bulgular", "olcum_istekleri", "notlar", "modelleme_plani",
                "degisiklikler", "verildi", "gorselden", "turetildi", "VARSAYIM", "uncertainties", "edit_test")
VERIFIER_KEYS = ("verdict", "items", "sonuc", "ek_bulgular", "onem", "onerilen_spec_degisiklikleri", "okunan_dosyalar",
                 "uyumlu", "farklı", "belirsiz", "görüldü", "görünmüyor", "önemli", "küçük")


def agent_file(name):
    return ROOT / ".claude" / "agents" / f"{name}.md"


class AgentTwins(unittest.TestCase):
    def test_every_agent_has_an_english_twin_with_the_same_keys(self):
        for base, keys in (("image-analyst", ANALYST_KEYS), ("verifier", VERIFIER_KEYS)):
            tr, en = pl.AGENTS["tr"][base], pl.AGENTS["en"][base]
            tr_text, en_text = agent_file(tr).read_text(encoding="utf-8"), agent_file(en).read_text(encoding="utf-8")
            self.assertIn(f"name: {en}", en_text)
            self.assertIn("tools: Read, Grep, Glob", en_text)   # read-only like the Turkish one (CLAUDE.md)
            for key in keys:
                with self.subTest(agent=en, key=key):
                    self.assertEqual(key in tr_text, key in en_text)

    def test_the_english_analyst_reads_only_english_docs(self):
        en_text = agent_file("image-analyst-en").read_text(encoding="utf-8")
        self.assertNotIn("spec-hizli", en_text)
        for doc in pl.ANALYST_DOCS_BY_LANG["en"]:
            with self.subTest(doc=doc):
                self.assertTrue((ROOT / doc).is_file())
        self.assertEqual(len(pl.ANALYST_DOCS_BY_LANG["en"]), len(pl.ANALYST_DOCS_BY_LANG["tr"]))


class SkillTwins(unittest.TestCase):
    def test_every_project_skill_has_a_twin_in_the_other_language(self):
        project = [s for s in sk.catalog(ROOT) if s["source"] == "proje"]
        by_cad = {}
        for s in project:
            by_cad.setdefault(s["cad"], set()).add(s["lang"])
        self.assertTrue(project)
        for cad, langs in by_cad.items():
            with self.subTest(cad=cad):
                self.assertEqual(langs, set(sk.LANGS))


class PromptTwins(unittest.TestCase):
    def test_both_languages_have_the_same_texts_and_placeholders(self):
        fields = lambda text: sorted(f for _, f, _, _ in string.Formatter().parse(text) if f)   # noqa: E731
        self.assertEqual(set(pl.PROMPTS["tr"]), set(pl.PROMPTS["en"]))
        for key in pl.PROMPTS["tr"]:
            with self.subTest(key=key):
                self.assertEqual(fields(pl.PROMPTS["tr"][key]), fields(pl.PROMPTS["en"][key]))

    def test_identifiers_survive_the_translation(self):
        """A backticked identifier in a Turkish prompt (`ozet`, `verildi`…) is in its English twin too."""
        for key, tr in pl.PROMPTS["tr"].items():
            for ident in re.findall(r"`([A-Za-z_]+)`", tr):
                with self.subTest(key=key, ident=ident):
                    self.assertIn(ident, pl.PROMPTS["en"][key])


if __name__ == "__main__":
    unittest.main()
