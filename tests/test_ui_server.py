"""ui/server.py on a real local socket with a fake runner and fake build (no Fusion, no LLM).
Run folders go to outputs/_test/ui_server/<run>/ and are left in place (no deletes)."""
import copy
import http.client
import json
import time
import unittest
from pathlib import Path

from tests.test_ui_pipeline import PNG, SPEC, FakeBuild, analyst, verdict
from ui import llm
from ui import server as srv

ROOT = Path(__file__).resolve().parents[1]


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_root = ROOT / "outputs" / "_test" / "ui_server" / time.strftime("%Y%m%d-%H%M%S")
        cls.app = srv.App(out_root=cls.out_root, runner_factory=lambda: None)
        cls.server, _ = srv.make_server(0, cls.app)
        cls.port = cls.server.server_address[1]
        import threading
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def req(self, method, path, body=None, token=True, host=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if token:
            h["X-Cad-Token"] = self.app.token if token is True else token
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        h.update(headers or {})
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data

    def test_listens_on_loopback_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_token_and_host(self):
        self.assertEqual(self.req("GET", "/api/state", token=False)[0], 403)
        self.assertEqual(self.req("GET", "/api/state", token="yanlis")[0], 403)
        self.assertEqual(self.req("GET", "/api/state", host="evil.example:80")[0], 403)
        self.assertEqual(self.req("GET", "/", token=False, host="evil.example")[0], 403)
        status, page = self.req("GET", "/", token=False)
        self.assertEqual(status, 200)
        self.assertIn(self.app.token.encode(), page)                 # the page carries the token for app.js
        self.assertEqual(self.req("GET", "/api/state")[0], 200)
        self.assertEqual(self.req("GET", "/static/../server.py", token=False)[0], 404)

    def test_full_flow_and_file_rules(self):
        app = self.app
        self.assertEqual(self.req("POST", "/api/new", {"parca": "Kotu Ad"})[0], 400)
        self.assertEqual(self.req("POST", "/api/new", {"parca": "taban_plaka"})[0], 200)
        run = app.run
        run.build = FakeBuild(run.folder)
        run.runner = llm.FakeRunner({"image-analyst": [analyst(run)], "verifier": [verdict(run)]})
        self.assertEqual(self.req("PUT", "/api/upload?name=on.png", PNG)[0], 200)
        self.assertEqual(self.req("PUT", "/api/upload?name=olculer.md", "120x80".encode())[0], 200)
        status, data = self.req("PUT", "/api/upload?name=..%2F..%2Fkotu.py", b"x")
        self.assertEqual(status, 400)
        status, data = self.req("PUT", "/api/upload?name=..%2F..%2Fyol.png", PNG)
        self.assertEqual((status, json.loads(data)["saved"]), (200, "yol.png"))   # path parts dropped
        self.assertTrue((run.girdi / "yol.png").is_file())
        self.assertEqual(self.req("POST", "/api/start", {})[0], 200)
        t0 = time.time()
        while run.status != "bekliyor":
            self.assertLess(time.time() - t0, 10)
            time.sleep(0.02)
        state = json.loads(self.req("GET", "/api/state")[1])["run"]
        self.assertEqual(state["gate"]["questions"][0]["name"], "Kose_Radius")
        status, data = self.req("POST", "/api/gate/preview", {"values": {"Plaka_En": "150"}})   # 11-29 sketch preview
        self.assertEqual(status, 200)
        self.assertIn("Plaka_En = 150", json.loads(data)["overview"]["svg"])
        self.assertEqual(self.req("POST", "/api/gate/preview", {"values": {"Plaka_En": "x"}})[0], 400)
        self.assertEqual(self.req("POST", "/api/gate/preview", {"values": {"Plaka_En": "1"}}, token=False)[0], 403)
        self.assertEqual(self.req("POST", "/api/gate", {"action": "onayla", "values": {"Kose_Radius": "x"}})[0], 400)
        self.assertEqual(self.req("POST", "/api/gate", {"action": "onayla", "values": {"Kose_Radius": 5}})[0], 200)
        while run.status != "bitti":
            self.assertLess(time.time() - t0, 10, run.log[-5:])
            time.sleep(0.02)
        # files: only inside outputs/<parca>/ of the current run; token by header or ?t=
        self.assertEqual(self.req("GET", "/files/taban_plaka/girdi/on.png")[0], 200)
        self.assertEqual(self.req("GET", f"/files/taban_plaka/girdi/on.png?t={app.token}", token=False)[0], 200)
        self.assertEqual(self.req("GET", "/files/taban_plaka/girdi/on.png?t=yanlis", token=False)[0], 403)
        for bad in ("/files/taban_plaka/../../../CLAUDE.md", "/files/taban_plaka/%2e%2e/%2e%2e/CLAUDE.md",
                    "/files/baska_parca/spec.json", "/files/taban_plaka/yok.png"):
            self.assertEqual(self.req("GET", bad)[0], 404, bad)

    def test_start_takes_the_run_cad_and_model(self):
        # 11-25: CAD and model are chosen next to Start analysis; another model -> this run's own runner
        app, made = self.app, []
        self.assertEqual(self.req("POST", "/api/new", {"parca": "secim_parca"})[0], 200)
        run = app.run
        old = app.runner_factory
        spec = copy.deepcopy(SPEC)
        spec["part"]["name"] = "Secim_Parca"
        app.runner_factory = lambda model=None: (made.append(model),
                                                 llm.FakeRunner({"image-analyst": [analyst(run, spec=spec)]}))[1]
        try:
            self.assertEqual(self.req("PUT", "/api/upload?name=on.png", PNG)[0], 200)
            self.assertEqual(self.req("POST", "/api/start", {"cad": "nx", "model": "sonnet"})[0], 400)
            self.assertEqual(self.req("POST", "/api/start", {"cad": "solidworks", "model": "sonnet"})[0], 200)
            t0 = time.time()
            while run.status != "bekliyor":
                self.assertLess(time.time() - t0, 10, run.log[-5:])
                time.sleep(0.02)
            state = json.loads(self.req("GET", "/api/state")[1])["run"]
            self.assertEqual((state["cad"], state["model"], made), ("solidworks", "sonnet", ["sonnet"]))
        finally:
            app.runner_factory = old

    def test_inputs_and_output_folder_api(self):
        self.assertEqual(self.req("POST", "/api/new", {"parca": "kaldirma_deneme"})[0], 200)
        run = self.app.run
        self.req("PUT", "/api/upload?name=a.png", PNG)
        status, data = self.req("POST", "/api/input/remove", {"name": "a.png"})
        self.assertEqual((status, json.loads(data)["name"]), (200, "a.png"))
        state = json.loads(self.req("GET", "/api/state")[1])["run"]
        self.assertEqual((state["inputs"], state["removed"]), ([], ["a.png"]))
        self.assertEqual(self.req("POST", "/api/input/remove", {"name": "../../CLAUDE.md"})[0], 400)
        self.assertEqual(self.req("POST", "/api/input/restore", {"name": "a.png"})[0], 200)
        self.assertEqual(json.loads(self.req("GET", "/api/state")[1])["run"]["inputs"], ["a.png"])
        folder = self.out_root / "modeller"
        folder.mkdir(parents=True, exist_ok=True)
        self.assertEqual(self.req("POST", "/api/model-dir", {"path": "goreli"})[0], 400)
        self.assertEqual(self.req("POST", "/api/model-dir", {"path": str(folder)})[0], 200)
        self.assertEqual(run.model_dir, str(folder.resolve()))
        self.app.picker = lambda initial: ""                        # dialog cancelled: nothing changes
        self.assertEqual(json.loads(self.req("POST", "/api/pick-folder", {})[1]), {"path": ""})
        self.assertEqual(run.model_dir, str(folder.resolve()))
        self.app.picker = lambda initial: str(self.out_root)
        self.assertEqual(json.loads(self.req("POST", "/api/pick-folder", {"initial": str(folder)})[1])["path"],
                         str(self.out_root))
        self.assertEqual(run.model_dir, str(self.out_root.resolve()))

    def test_cad_setting_and_solidworks_status(self):
        self.app.sw_status = lambda: {"installed": True, "running": False}   # never touches the real SolidWorks
        check = json.loads(self.req("GET", "/api/check")[1])
        self.assertEqual((check["solidworks"], check["cad"]), ({"installed": True, "running": False}, "fusion"))
        self.assertEqual(self.req("POST", "/api/settings", {"cad": "catia"})[0], 400)
        self.assertEqual(self.req("POST", "/api/new", {"parca": "cad_secimi"})[0], 200)
        self.assertEqual(json.loads(self.req("POST", "/api/settings", {"cad": "solidworks"})[1])["settings"]["cad"],
                         "solidworks")
        self.assertEqual(self.app.run.cad, "solidworks")                    # the open run follows the setting
        self.assertEqual(self.req("POST", "/api/new", {"parca": "cad_secimi_2"})[0], 200)
        self.assertEqual(self.app.run.cad, "solidworks")                    # a new run starts with it
        self.assertEqual(self.req("POST", "/api/settings", {"cad": "fusion"})[0], 200)

    def test_settings_keep_the_key_in_memory(self):
        status, data = self.req("POST", "/api/settings", {"mode": "api_key", "api_key": "sk-test"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["settings"], {"mode": "api_key", "model": "opus", "cad": "fusion", "lang": "tr"})
        self.assertEqual(self.app.api_key, "sk-test")
        self.assertEqual(self.req("POST", "/api/settings", {"mode": "baska"})[0], 400)
        self.assertEqual(self.req("POST", "/api/settings", {"model": "gpt"})[0], 400)
        self.assertEqual(self.req("POST", "/api/settings", {"lang": "de"})[0], 400)   # 11-30: tr | en
        self.assertEqual(json.loads(self.req("POST", "/api/settings", {"lang": "en"})[1])["settings"]["lang"], "en")
        self.assertEqual(self.req("POST", "/api/settings", {"lang": "tr"})[0], 200)
        self.assertEqual(json.loads(self.req("POST", "/api/settings", {"model": "sonnet"})[1])["settings"]["model"], "sonnet")
        self.assertEqual(self.req("POST", "/api/settings", {"mode": "subscription", "api_key": ""})[0], 200)
        self.assertIsNone(self.app.api_key)
        self.assertFalse(any("sk-test" in p.read_text(encoding="utf-8", errors="ignore")
                             for p in self.out_root.rglob("*") if p.is_file() and p.suffix in (".json", ".md")))


if __name__ == "__main__":
    unittest.main()
