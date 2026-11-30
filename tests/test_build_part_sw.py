"""build_part.solidworks_job: the SolidWorks subprocess path without SolidWorks (subprocess.run is replaced).
Job records go to outputs/_test/sw_jobs/<run>/ and are left in place (no deletes)."""
import json
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_part  # noqa: E402

SPEC = ROOT / "tests" / "reference_parts" / "taban_plaka" / "spec.json"
JOBS = ROOT / "outputs" / "_test" / "sw_jobs" / time.strftime("%Y%m%d-%H%M%S")


class SolidWorksJobTest(unittest.TestCase):
    def run_job(self, fake, **kw):
        with mock.patch.object(build_part.subprocess, "run", side_effect=fake), mock.patch.object(build_part, "SW_JOBS", JOBS):
            return build_part.solidworks_job(SPEC, kw.get("edit", ""), kw.get("expected", ""), kw.get("export", False),
                                             kw.get("until"), 5.0, kw.get("model_dir"))

    def test_timeout_is_e_sw_timeout(self):
        def fake(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        code, record, message, _, _ = self.run_job(fake)
        self.assertEqual((code, record), (3, None))
        self.assertTrue(message.startswith("E_SW_TIMEOUT"))

    def test_solidworks_not_running(self):
        code, record, message, _, _ = self.run_job(
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 2, "SolidWorks bağlantısı yok: çalışmıyor", ""))
        self.assertEqual((code, record), (2, None))
        self.assertIn("SolidWorks", message)

    def test_no_record_is_an_error_with_the_output(self):
        code, record, message, _, _ = self.run_job(
            lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "Traceback: boom"))
        self.assertEqual((code, record), (1, None))
        self.assertIn("boom", message)

    def test_record_is_read_and_arguments_passed(self):
        seen = {}

        def fake(cmd, **kw):
            seen["cmd"] = cmd
            out = Path(cmd[cmd.index("--out") + 1])
            out.write_text(json.dumps({"result": {"build": {"ok": True}}}), encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "build: OK", "")
        code, record, message, job_id, _ = self.run_job(fake, edit="Plaka_En=140", export=True,
                                                        expected="tests/reference_parts/taban_plaka/expected.json")
        self.assertEqual((code, message, record), (0, "", {"result": {"build": {"ok": True}}}))
        cmd = seen["cmd"]
        self.assertEqual(cmd[cmd.index("--edit") + 1], "Plaka_En=140")
        self.assertIn("--export", cmd)
        self.assertNotIn("--no-expected", cmd)
        self.assertTrue(cmd[cmd.index("--expected") + 1].endswith("expected.json"))
        self.assertIn("taban_plaka_spec", job_id)

    def test_unknown_cad_is_refused(self):
        with self.assertRaises(ValueError):
            build_part.run_build(SPEC, cad="catia")


if __name__ == "__main__":
    unittest.main()
