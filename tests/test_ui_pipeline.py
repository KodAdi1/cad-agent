"""ui/pipeline.py with a fake Claude runner and a fake build (no Fusion, no LLM).
Run folders go to outputs/_test/ui/<run>/<parca>/ and are left in place (no deletes)."""
import copy
import json
import time
import unittest
from pathlib import Path

from scripts._common import rel
from ui import llm
from ui import pipeline as pl

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "tests" / "reference_parts" / "taban_plaka" / "spec.json").read_text(encoding="utf-8"))
SPEC["variables"] = [dict(v, source="gorselden") if v["name"] == "Delik_Kenar" else v for v in SPEC["variables"]]
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
STAMP = time.strftime("%Y%m%d-%H%M%S")


class FakeBuild:
    """Stands in for build_part.run_build: answers from a queue, writes a report file like the real export."""

    def __init__(self, folder, answers=("exported",)):
        self.folder, self.answers, self.calls = folder, list(answers), []

    def __call__(self, spec_path, *, edit="", no_expected=False, export=False, timeout=0, out=print, **kw):
        self.calls.append({"spec": Path(spec_path).name, "edit": edit, "export_failed": kw.get("export_failed", False)})
        out(f"[sahte build] {Path(spec_path).name} {edit}")
        if kw.get("export_failed") and not self.answers:   # 11-28: the stop-and-export build after a failed round
            n = len(self.calls)
            report = self.folder / f"report_fake{n}.md"
            report.write_text("# rapor (doğrulanmadı)\n", encoding="utf-8")
            model = str(self.folder / f"parca_dogrulanmadi_fake{n}.SLDPRT")
            return 1, {"stage": "exported_unverified", "message": "", "record": {
                "verification": {"ok": False, "codes": ["V_X"]}, "result": {"build": {"ok": True}},
                "export": {"report": str(report), "suffix": f"_fake{n}", "files": {model: 10}}}}
        answer = self.answers.pop(0)
        if answer == "exported":
            n = len(self.calls)
            report = self.folder / f"report_fake{n}.md"
            report.write_text("# rapor\n", encoding="utf-8")
            return 0, {"stage": "exported", "message": "", "record": {
                "verification": {"ok": True, "codes": []}, "result": {"timing": {"build_s": 1.0}},
                "export": {"report": str(report), "suffix": f"_fake{n}", "files": {}}}}
        code, stage, extra = answer
        return 1, {"stage": stage, "message": "", "record": dict({"verification": {"ok": False, "codes": []},
                                                                  "result": {"build": {"ok": True}}}, **extra)}


def analyst(run, spec=None, reads=None, **kw):
    out = {"ozet": "plaka", "spec": spec or copy.deepcopy(SPEC), "edit_test": {"variable": "Plaka_En", "value": 130},
           "okunan_dosyalar": reads or [f"{rel(run.girdi)}/on.png", "docs/part-spec.md"],
           "gorsel_bulgular": ["ön görünüş: plaka"], "notlar": []}
    out.update(kw)
    return out


def verdict(run, v="uyumlu", **kw):
    return dict({"ozet": "", "verdict": v, "items": [], "ek_bulgular": [], "onerilen_spec_degisiklikleri": [],
                 "okunan_dosyalar": [f"{rel(run.folder)}/report_fake1.md"]}, **kw)


class PipelineTest(unittest.TestCase):
    def new_run(self, name, **kw):
        out_root = ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-{name}"
        run = pl.Run("taban_plaka", runner=None, out_root=out_root, **kw)
        run.build = FakeBuild(run.folder, kw.pop("builds", ("exported",)) if "builds" in kw else ("exported",))
        run.add_input("Ön görünüş.png", PNG)
        run.add_input("olculer.md", "120 x 80 x 10 plaka, 4 delik".encode())
        return run

    def wait(self, run, statuses, timeout=10):
        t0 = time.time()
        while run.status not in statuses:
            if time.time() - t0 > timeout:
                self.fail(f"durum {run.status} ({run.message}); beklenen {statuses}\n{run.log[-5:]}")
            time.sleep(0.02)

    def test_happy_path(self):
        run = self.new_run("ok")
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run, reads=[f"{rel(run.girdi)}/On_gorunus.png"])],
                                     "verifier": [verdict(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        gate = run.state()["gate"]
        self.assertEqual([q["name"] for q in gate["questions"]], ["Kose_Radius"])
        self.assertEqual([f["id"] for f in gate["features"]][:2], ["Taban_Plaka_Sketch", "Taban_Plaka"])
        run.answer_gate("onayla", values={"Kose_Radius": "6"})
        self.wait(run, {"bitti"})
        self.assertEqual(run.build.calls, [{"spec": "spec_v2.json", "edit": "Plaka_En=130", "export_failed": False}])
        v = {x["name"]: x for x in json.loads((run.folder / "spec_v2.json").read_text(encoding="utf-8"))["variables"]}
        self.assertEqual((v["Kose_Radius"]["value"], v["Kose_Radius"]["source"]), (6, "verildi"))
        self.assertIn("onay kapısında kullanıcı verdi", v["Kose_Radius"]["note"])
        self.assertTrue((run.folder / "analysis.md").is_file())
        self.assertIn("**Karar: uyumlu**", (run.folder / "visual_review_fake1.md").read_text(encoding="utf-8"))
        self.assertEqual((run.round, run.state()["usage"]["calls"]), (1, 2))
        self.assertEqual(run.state()["inputs"], ["On_gorunus.png", "olculer.md"])
        # 11-25: the run log and one usage line per agent call stay in outputs/<parca>/
        usage = [json.loads(x) for x in (run.folder / pl.KULLANIM).read_text(encoding="utf-8").splitlines()]
        self.assertEqual([u["agent"] for u in usage], ["image-analyst", "verifier"])
        self.assertIn("image-analyst done", (run.folder / pl.KOSU_GUNLUGU).read_text(encoding="utf-8"))

    def test_plan_and_material_reach_the_gate(self):
        # 11-26: the agent's modelling plan and the spec material are shown at the approval gate and in analysis.md
        run = self.new_run("plan")
        spec = copy.deepcopy(SPEC)
        spec["spec_version"], spec["material"] = "1.5", {"name": "Cast Carbon Steel"}
        plan = ["Plaka 120 x 80 → extrude 10", "Tek delik → dikdörtgen desen 2 x 2"]
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run, spec=spec, modelleme_plani=plan)]})
        run.start()
        self.wait(run, {"bekliyor"})
        gate = run.state()["gate"]
        self.assertEqual((gate["plan"], gate["material"]), (plan, {"name": "Cast Carbon Steel"}))
        self.assertIn("1. Plaka 120 x 80 → extrude 10", (run.folder / "analysis.md").read_text(encoding="utf-8"))

    def test_one_image_is_enough(self):
        # 11-25: no measurements text -> the analysis starts; the agent is told to read the drawing, measure or ask
        run = pl.Run("taban_plaka", runner=None, out_root=ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-image-only")
        run.add_input("Ön görünüş.png", PNG)
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        self.assertIn("Ölçü metni YOK", run.runner.calls[0]["prompt"])
        with_text = self.new_run("with-text")
        with_text.runner = llm.FakeRunner({"image-analyst": [analyst(with_text)]})
        with_text.start()
        self.wait(with_text, {"bekliyor"})
        self.assertNotIn("Ölçü metni YOK", with_text.runner.calls[0]["prompt"])

    def test_pdf_drawing_is_enough(self):
        # 11-28: a PDF technical drawing (tractor parts) is accepted like an image; an empty text alone is not
        run = pl.Run("taban_plaka", runner=None, out_root=ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-pdf-only")
        run.add_input("on_jant.pdf", b"%PDF-1.4\n%%EOF\n")
        no_input = pl.Run("taban_plaka", runner=None, out_root=ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-no-input")
        no_input.add_input("olculer.md", b"  \n")
        with self.assertRaises(pl.RunError):
            no_input.start()
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run, reads=[f"{rel(run.girdi)}/on_jant.pdf"])]})
        run.start()
        self.wait(run, {"bekliyor"})
        self.assertIn("on_jant.pdf", run.runner.calls[0]["prompt"])

    def test_text_only(self):
        """11-30 (user): a part described only in words. The analyst is told to take the shape from the text and not
        to ask for measurements; the verifier judges the CAD views against the text."""
        run = pl.Run("taban_plaka", runner=None, out_root=ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-text-only")
        run.build = FakeBuild(run.folder)
        run.add_input("olculer.md", "120 x 80 x 10 dikdörtgen plaka, köşelerde 4 adet M8 delik".encode())
        text = f"{rel(run.girdi)}/olculer.md"
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run, reads=[text])],
                                     "verifier": [verdict(run, okunan_dosyalar=[f"{rel(run.folder)}/report_fake1.md"])]})
        run.start()
        self.wait(run, {"bekliyor"})
        prompt = run.runner.calls[0]["prompt"]
        self.assertIn("Görsel YOK", prompt)
        self.assertNotIn("Ölçü metni YOK", prompt)
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        self.wait(run, {"bitti"})
        verifier_prompt = [c for c in run.runner.calls if c["agent"] == "verifier"][0]["prompt"]
        self.assertIn("Girdi görseli YOK", verifier_prompt)
        self.assertIn("olculer.md", verifier_prompt)

    def test_english_agents(self):
        """11-30 (user): Agent language = English runs the English agent twins with English prompts; the English docs
        are readable, the Turkish ones are not; the gate's note on a user value is English; JSON keys unchanged."""
        run = pl.Run("taban_plaka", runner=None, out_root=ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-english")
        run.build, run.lang = FakeBuild(run.folder), "en"
        run.add_input("olculer.md", "a 120 x 80 x 10 plate with four M8 holes in the corners".encode())
        text = f"{rel(run.girdi)}/olculer.md"
        run.runner = llm.FakeRunner({"image-analyst-en": [analyst(run, reads=[text, "docs/en/spec-quick.md"])],
                                     "verifier-en": [verdict(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        first = run.runner.calls[0]
        self.assertEqual(first["agent"], "image-analyst-en")
        self.assertIn("No image:", first["prompt"])
        self.assertNotIn("Görsel YOK", first["prompt"])
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        self.wait(run, {"bitti"})
        verifier = [c for c in run.runner.calls if c["agent"] == "verifier-en"][0]
        self.assertIn("No input image", verifier["prompt"])
        v = {x["name"]: x for x in json.loads((run.folder / "spec_v2.json").read_text(encoding="utf-8"))["variables"]}
        self.assertIn("given by the user at the approval gate", v["Kose_Radius"]["note"])
        self.assertEqual(v["Kose_Radius"]["source"], "verildi")   # the identifier stays the same in both languages
        turkish_doc = pl.Run("taban_plaka", runner=None, out_root=ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-en-reads")
        turkish_doc.lang = "en"
        with self.assertRaises(pl.RunError):
            turkish_doc._check_reads({"okunan_dosyalar": ["docs/spec-hizli.md"]})

    def test_invalid_spec_is_retried_in_the_same_session(self):
        run = self.new_run("retry")
        bad = copy.deepcopy(SPEC)
        del bad["part"]
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run, spec=bad), analyst(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        calls = run.runner.calls
        self.assertEqual((len(calls), calls[1]["resume"]), (2, "fake-1"))
        self.assertIn("E_SCHEMA", calls[1]["prompt"])
        self.assertTrue((run.folder / "spec.json").is_file())

    def test_measurement_round_before_the_spec(self):
        """Faz 10 C.1.6: the analyst first asks for measurements; the pipeline measures the input image, writes
        outputs/<parca>/olcum/ and resumes the agent with the summary; a request outside girdi/ comes back as an error."""
        import io
        from PIL import Image, ImageDraw
        run = self.new_run("measure")
        img = Image.new("L", (300, 200), 255)
        ImageDraw.Draw(img).rectangle([50, 50, 249, 149], fill=0)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        run.add_input("yan.png", buf.getvalue())
        olcum = rel(run.folder / "olcum")
        request = {"ozet": "ölçü gerekli", "okunan_dosyalar": [f"{rel(run.girdi)}/yan.png"],
                   "olcum_istekleri": [{"image": f"{rel(run.girdi)}/yan.png", "known": {"width": 120}, "why": "yan"},
                                       {"image": "inputs/cofee_machine/on_gorunus.png", "known": {"width": 327}}]}
        run.runner = llm.FakeRunner({"image-analyst": [request, analyst(run, reads=[f"{olcum}/yan_overlay.png"])]})
        run.start()
        self.wait(run, {"bekliyor"})
        calls = run.runner.calls
        self.assertEqual((len(calls), calls[1]["resume"]), (2, "fake-1"))
        self.assertIn("→ 120.0 × 60.0 mm", calls[1]["prompt"])
        self.assertIn("İstek 2: HATA", calls[1]["prompt"])          # outside the run's input folder
        self.assertTrue((run.folder / "olcum" / "yan.json").is_file())
        self.assertTrue((run.folder / "olcum" / "yan_overlay.png").is_file())
        self.assertTrue((run.folder / "spec.json").is_file())

    def test_forbidden_read_stops_the_run(self):
        run = self.new_run("forbidden")
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run, reads=["tests/reference_parts/taban_plaka/spec.json"])]})
        run.start()
        self.wait(run, {"hata"})
        self.assertIn("may not read", run.message)
        self.assertFalse((run.folder / "spec.json").exists())

    def test_wrong_answer_shape_in_a_value_round(self):
        # 11-25 (Sonnet): no change list -> asked once more; twice wrong -> a clear error, not a KeyError
        run = self.new_run("shape")
        wrong = {"ozet": "x", "okunan_dosyalar": [], "notlar": []}
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run), wrong, wrong],
                                     "verifier": [verdict(run, "farklı", items=[{"no": 1, "sonuc": "farklı", "not": "x"}])]})
        run.start()
        self.wait(run, {"bekliyor"})
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        self.wait(run, {"hata"})
        self.assertIn("did not return a change list", run.message)
        self.assertEqual([c["agent"] for c in run.runner.calls], ["image-analyst", "verifier", "image-analyst", "image-analyst"])

    def test_no_change_round_stops(self):
        # 11-28: a verification error the agent cannot fix (it changes nothing) stops the run; the same spec is not
        # rebuilt round after round (tractor rim: 3 rounds on a false V_COUNTERSINK_EXTRA)
        run = self.new_run("no-change")
        run.build.answers = [(1, "verify_failed", {"verification": {"ok": False, "codes": ["V_COUNTERSINK_EXTRA"]}})]
        nothing = {"ozet": "spec doğru", "degisiklikler": {}, "okunan_dosyalar": [], "notlar": ["değişiklik yok"]}
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run), nothing]})
        run.start()
        self.wait(run, {"bekliyor"})
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        self.wait(run, {"durdu"})
        self.assertIn("nothing to change", run.message)
        self.assertIn("exported anyway", run.message)                   # 11-28: the model is handed over anyway
        self.assertEqual([c["export_failed"] for c in run.build.calls], [False, True])
        self.assertFalse((run.folder / "spec_v3.json").exists())     # no new version for no change

    def test_visual_difference_runs_a_value_round(self):
        run = self.new_run("round")
        run.build.answers = ["exported", "exported"]
        changes = {"ozet": "kenar", "degisiklikler": {"variables": [{"name": "Delik_Kenar", "value": 16, "note": "ön"}]},
                   "okunan_dosyalar": [f"{rel(run.girdi)}/On_gorunus.png"], "notlar": []}
        run.runner = llm.FakeRunner({
            "image-analyst": [analyst(run), changes],
            "verifier": [verdict(run, "farklı", items=[{"no": 3, "sonuc": "farklı", "not": "delikler kenara yakın"}],
                                 ek_bulgular=[{"onem": "küçük", "not": "gölge"}]),
                         verdict(run, okunan_dosyalar=[f"{rel(run.folder)}/report_fake2.md"])]})
        run.start()
        self.wait(run, {"bekliyor"})
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        t0 = time.time()
        while not (run.status == "bekliyor" and run.step == "onay" and run.round == 1 and run.gate.get("changes")):
            self.assertLess(time.time() - t0, 10, run.log[-5:])
            time.sleep(0.02)
        self.assertEqual(run.gate["changes"], ["Delik_Kenar: 15 -> 16"])
        prompt = run.runner.calls[2]["prompt"]
        self.assertIn("delikler kenara yakın", prompt)
        self.assertNotIn("gölge", prompt)                          # small findings do not drive a round
        self.assertEqual(run.runner.calls[2]["resume"], "fake-1")
        run.answer_gate("onayla")
        self.wait(run, {"bitti"})
        self.assertEqual((run.round, [c["spec"] for c in run.build.calls]), (2, ["spec_v2.json", "spec_v3.json"]))

    def test_round_limit(self):
        run = self.new_run("limit", max_rounds=1)
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)],
                                     "verifier": [verdict(run, "farklı", items=[{"no": 1, "sonuc": "farklı", "not": "x"}])]})
        run.start()
        self.wait(run, {"bekliyor"})
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        self.wait(run, {"durdu"})
        self.assertIn("rounds used", run.message)

    def test_build_errors(self):
        edge = ("x", "verify_failed", {"result": {"build": {"ok": False, "error": {
            "code": "E_EDGE_SELECT", "feature": "Kose_Yuvarlatma", "message": "3 kenar", "last_ok": "M8_Delik_Desen"}}}})
        run = self.new_run("spec_error")
        run.build.answers = [edge]
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run), analyst(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        t0 = time.time()
        while len(run.runner.calls) < 2 or run.status != "bekliyor":
            self.assertLess(time.time() - t0, 10, run.log[-5:])
            time.sleep(0.02)
        self.assertIn("E_EDGE_SELECT", run.runner.calls[1]["prompt"])     # full spec back to the analyst
        api = ("x", "verify_failed", {"result": {"build": {"ok": False, "error": {
            "code": "E_FUSION_API", "feature": "Taban_Plaka", "message": "RuntimeError", "last_ok": "x"}}}})
        run2 = self.new_run("api_error")
        run2.build.answers = [api]
        run2.runner = llm.FakeRunner({"image-analyst": [analyst(run2)]})
        run2.start()
        self.wait(run2, {"bekliyor"})
        run2.answer_gate("onayla", values={"Kose_Radius": 5})
        self.wait(run2, {"durdu"})                                      # 11-28: stops, the model is exported anyway
        self.assertIn("not caused by the spec", run2.message)
        self.assertIn("NOT verified", run2.message)
        self.assertEqual(run2.state()["build"]["files"], [str(run2.folder / "parca_dogrulanmadi_fake2.SLDPRT")])

    def test_inputs_and_gate_validation(self):
        run = self.new_run("inputs")
        self.assertEqual(run.add_input("../../x/Ön görünüş.PNG", PNG), "On_gorunus_2.png")
        for bad in ("script.py", "a.exe", "noext"):
            with self.assertRaises(pl.RunError, msg=bad):
                run.add_input(bad, b"x")
        empty = pl.Run("taban_plaka", runner=None, out_root=ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-empty")
        with self.assertRaises(pl.RunError):
            empty.start()                                          # no image and no description (11-30: text alone is enough)
        with self.assertRaises(pl.RunError):
            pl.Run("Taban Plaka", runner=None)
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        for values in ({"Kose_Radius": "abc"}, {"Delik_Aralik_X": 100}, {"Yok": 1}):   # bad number, derived, unknown
            with self.assertRaises(pl.RunError, msg=str(values)):
                run.answer_gate("onayla", values=values)
        self.assertEqual(run.status, "bekliyor")
        run.answer_gate("iptal")
        self.assertEqual(run.status, "iptal")

    def test_remove_and_restore_inputs(self):
        run = self.new_run("remove")
        run.add_input("Ön görünüş.png", PNG)                        # the duplicate the user wants to drop
        self.assertEqual(run.state()["inputs"], ["On_gorunus.png", "On_gorunus_2.png", "olculer.md"])
        self.assertEqual(run.remove_input("On_gorunus_2.png"), "On_gorunus_2.png")
        s = run.state()
        self.assertEqual((s["inputs"], s["removed"]), (["On_gorunus.png", "olculer.md"], ["On_gorunus_2.png"]))
        self.assertTrue((run.folder / "girdi_kaldirilan" / "On_gorunus_2.png").is_file())   # moved, not deleted
        run.add_input("Ön görünüş.png", PNG)                        # takes the free name On_gorunus_2.png again
        self.assertEqual(run.restore_input("On_gorunus_2.png"), "On_gorunus_2_2.png")      # restore never overwrites
        for bad in ("yok.png", "../girdi/olculer.md"):
            with self.assertRaises(pl.RunError, msg=bad):
                run.remove_input(bad)
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)]})
        run.start()
        with self.assertRaises(pl.RunError):
            run.remove_input("olculer.md")                         # only before the analysis

    def test_gate_table_edits_given_values(self):
        run = self.new_run("table")
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)], "verifier": [verdict(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        run.answer_gate("onayla", values={"Kose_Radius": 5, "Plaka_En": 130, "Plaka_Boy": 80})
        self.wait(run, {"bitti"})
        v = {x["name"]: x for x in json.loads((run.folder / "spec_v2.json").read_text(encoding="utf-8"))["variables"]}
        self.assertEqual((v["Plaka_En"]["value"], v["Plaka_En"]["source"]), (130, "verildi"))
        self.assertIn("onay kapısında kullanıcı değiştirdi (eski: 120)", v["Plaka_En"]["note"])
        self.assertNotIn("onay kapısında", v["Plaka_Boy"]["note"])  # unchanged given value: untouched
        self.assertEqual(v["Kose_Radius"]["source"], "verildi")      # confirmed assumption

    def test_gate_sketch_preview(self):
        """11-29: the preview draws the gate's spec with the table's values and saves nothing."""
        run = self.new_run("preview")
        with self.assertRaises(pl.RunError):
            run.preview({})                                          # only at the gate
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)], "verifier": [verdict(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        out = run.preview({"Plaka_En": "150"})
        self.assertIn("Plaka_En = 150", out["overview"]["svg"])
        self.assertEqual(out["links"]["Plaka_En"], ["Plaka_En"])
        self.assertEqual(out["values"]["Plaka_En"], 150.0)
        self.assertEqual(out["problems"], [])
        for bad in ({"Plaka_En": "abc"}, {"Plaka_En": "inf"}, {"Yok": 1}):
            with self.assertRaises(pl.RunError, msg=str(bad)):
                run.preview(bad)
        self.assertFalse((run.folder / "spec_v2.json").exists())     # nothing saved
        self.assertEqual((run.status, run.step), ("bekliyor", "onay"))

    def test_model_dir(self):
        run = self.new_run("model_dir")
        target = ROOT / "outputs" / "_test" / "ui" / f"{STAMP}-model_dir" / "modeller"
        target.mkdir(parents=True, exist_ok=True)
        for bad in ("göreli/klasör", str(target / "yok"), str(ROOT / "CLAUDE.md")):
            with self.assertRaises(pl.RunError, msg=bad):
                run.set_model_dir(bad)
        run.set_model_dir(str(target))
        self.assertEqual(run.state()["model_dir"], str(target.resolve()))
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)], "verifier": [verdict(run)]})
        seen = {}
        build = run.build
        run.build = lambda *a, **kw: (seen.update(kw), build(*a, **kw))[1]
        run.start()
        self.wait(run, {"bekliyor"})
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        self.wait(run, {"bitti"})
        self.assertEqual(seen["model_dir"], str(target.resolve()))
        self.assertIs(seen["keep_last"], True)   # 11-29 (user): the last model stays open in the CAD
        run.set_model_dir("")
        self.assertIsNone(run.model_dir)

    def test_solidworks_cad(self):
        """The chosen CAD goes to run_build; a SolidWorks E_NOT_IMPLEMENTED stops with a hint to choose Fusion."""
        run = self.new_run("sw_cad")
        run.cad = "solidworks"
        self.assertEqual(run.state()["cad"], "solidworks")
        seen = {}
        build = run.build
        run.build = lambda *a, **kw: (seen.update(kw), build(*a, **kw))[1]
        build.answers = [("x", "verify_failed", {"result": {"build": {"ok": False, "error": {
            "code": "E_NOT_IMPLEMENTED", "feature": "Kanat_Sketch", "message": "sketch öğeleri ['airfoil']",
            "last_ok": "parameters"}}}})]
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)]})
        run.start()
        self.wait(run, {"bekliyor"})
        run.answer_gate("onayla", values={"Kose_Radius": 5})
        self.wait(run, {"durdu"})                                       # 11-28: stops and exports anyway
        self.assertEqual(seen["cad"], "solidworks")
        self.assertIn("SolidWorks API", run.message)
        self.assertIn("choose Fusion", run.message)
        self.assertIn("NOT verified", run.message)


if __name__ == "__main__":
    unittest.main()
