"""Faz E (11-27): skills attached to a run in the UI (ui/skills.py, pipeline prompt and read check, server routes).
Test folders go to outputs/_test/ui_skills/<stamp>/ and are left in place (no deletes)."""
import json
import time
import unittest
from pathlib import Path

from ui.pipeline import rel
from tests.test_ui_pipeline import PNG, FakeBuild, analyst
from ui import llm
from ui import pipeline as pl
from ui import skills as sk

ROOT = Path(__file__).resolve().parents[1]
STAMP = time.strftime("%Y%m%d-%H%M%S")
OURS = "---\nname: Fusion modelling\ncad: fusion\ndescription: Fusion recipes\n---\n# Fusion\n"
THEIRS = ("---\nskill_id: fusion360-cam\nsoftware: Autodesk Fusion 360\nmodules:\n  - Manufacture\ntrigger: >\n"
          "  uzun metin\n---\n# CAM\n")


def make_root(name):
    root = ROOT / "outputs" / "_test" / "ui_skills" / f"{STAMP}-{name}"
    (root / "skills" / "fusion").mkdir(parents=True, exist_ok=True)
    (root / "skills" / "fusion" / "fusion_modelleme.md").write_text(OURS, encoding="utf-8")
    return root


class CatalogTests(unittest.TestCase):
    def test_catalog_upload_remove(self):
        root = make_root("katalog")
        self.assertEqual([(s["id"], s["name"], s["cad"], s["source"]) for s in sk.catalog(root)],
                         [("skills/fusion/fusion_modelleme.md", "Fusion modelling", "fusion", "proje")])
        sid = sk.upload("CAM Freze ğ.md", THEIRS.encode(), root)
        self.assertEqual(sid, "skills_local/CAM_Freze_g.md")
        self.assertEqual(sk.upload("CAM Freze ğ.md", b"# ikinci", root), "skills_local/CAM_Freze_g_2.md")   # no overwrite
        entry = sk.get(sid, root)
        self.assertEqual((entry["name"], entry["cad"], entry["source"]), ("fusion360-cam", "fusion", "yerel"))
        for bad in (("x.txt", b"a"), ("x.md", b"\xff\xfe"), ("x.md", b"a" * (sk.MAX_BYTES + 1))):
            with self.assertRaises(sk.SkillError):
                sk.upload(*bad, root)
        with self.assertRaises(sk.SkillError):
            sk.remove("skills/fusion/fusion_modelleme.md", root)        # project skills stay
        moved = sk.remove(sid, root)
        self.assertEqual(moved, "skills_local/_kaldirilan/CAM_Freze_g.md")
        self.assertTrue((root / moved).is_file())
        self.assertNotIn(sid, {s["id"] for s in sk.catalog(root)})
        self.assertEqual(sk.validate_selection(["skills/fusion/fusion_modelleme.md"] * 2, root),
                         ["skills/fusion/fusion_modelleme.md"])
        with self.assertRaises(sk.SkillError):
            sk.validate_selection(["skills/yok.md"], root)

    def test_project_skills_are_valid(self):
        # the shipped skills parse and name their CAD
        project = [s for s in sk.catalog(ROOT) if s["source"] == "proje"]
        self.assertEqual({s["cad"] for s in project}, {"fusion", "solidworks"})
        for s in project:   # 11-28: the UI is English; name and description are shown there (the body stays Turkish)
            self.assertTrue((s["name"] + s["description"]).isascii(), s["id"])


class PipelineSkillTests(unittest.TestCase):
    def new_run(self, name):
        run = pl.Run("taban_plaka", runner=None, out_root=ROOT / "outputs" / "_test" / "ui_skills" / f"{STAMP}-{name}")
        run.build = FakeBuild(run.folder)
        run.add_input("on.png", PNG)
        return run

    def wait(self, run, statuses, timeout=10):
        t0 = time.time()
        while run.status not in statuses:
            if time.time() - t0 > timeout:
                self.fail(f"durum {run.status} ({run.message}); beklenen {statuses}")
            time.sleep(0.02)

    def test_skill_in_prompt_and_reads(self):
        run = self.new_run("skill")
        sid = "skills/fusion/fusion_modelleme.md"
        run.skills, run.effort = [sid], "medium"
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run, reads=[f"{rel(run.girdi)}/on.png", sid])]})
        run.start()
        self.wait(run, {"bekliyor"})
        self.assertIn(f"- {sid}", run.runner.calls[0]["prompt"])
        self.assertEqual(run.runner.calls[0]["effort"], "medium")                 # 11-28: per-run thinking depth
        usage = json.loads((run.folder / pl.KULLANIM).read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual((usage["skills"], usage["effort"]), ([sid], "medium"))
        self.assertIn("skills: skills/fusion/fusion_modelleme.md", (run.folder / pl.KOSU_GUNLUGU).read_text(encoding="utf-8"))

    def test_unattached_skill_may_not_be_read(self):
        run = self.new_run("skill-yasak")
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run, reads=["skills/fusion/fusion_modelleme.md"])]})
        run.start()
        self.wait(run, {"hata"})
        self.assertIn("may not read", run.message)
        self.assertNotIn("skill'ler", run.runner.calls[0]["prompt"])


class ServerSkillTests(unittest.TestCase):
    def test_routes(self):
        import http.client
        import threading
        from ui import server as srv
        root = make_root("server")
        app = srv.App(out_root=root / "outputs", runner_factory=lambda model=None: None, skills_root=root)
        server, _ = srv.make_server(0, app)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]

        def req(method, path, body=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            if isinstance(body, dict):
                body = json.dumps(body).encode()
            c.request(method, path, body=body, headers={"Host": f"127.0.0.1:{port}", "X-Cad-Token": app.token})
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, data
        try:
            status, data = req("GET", "/api/skills")
            self.assertEqual((status, [s["id"] for s in json.loads(data)["skills"]]),
                             (200, ["skills/fusion/fusion_modelleme.md"]))
            status, data = req("GET", "/api/skills/view?id=skills/fusion/fusion_modelleme.md")
            self.assertEqual((status, data.decode("utf-8")), (200, OURS))
            self.assertEqual(req("GET", "/api/skills/view?id=../server.py")[0], 404)
            status, data = req("PUT", "/api/skills/upload?name=benim.md", b"# tarif")
            self.assertEqual((status, json.loads(data)["saved"]), (200, "skills_local/benim.md"))
            self.assertEqual(req("PUT", "/api/skills/upload?name=benim.exe", b"x")[0], 400)
            self.assertEqual(req("POST", "/api/skills/remove", {"id": "skills/fusion/fusion_modelleme.md"})[0], 400)
            self.assertEqual(req("POST", "/api/new", {"parca": "skill_parca"})[0], 200)
            app.run.add_input("on.png", PNG)
            self.assertEqual(req("POST", "/api/start", {"skills": ["skills/yok.md"]})[0], 400)
            self.assertEqual(req("POST", "/api/start", {"effort": "cok"})[0], 400)    # 11-28: thinking depth
            self.assertEqual(app.run.status, "girdi")                          # nothing started
            status, data = req("POST", "/api/skills/remove", {"id": "skills_local/benim.md"})
            self.assertEqual((status, json.loads(data)["moved_to"]), (200, "skills_local/_kaldirilan/benim.md"))
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
