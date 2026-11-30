"""Tests for scripts/fusion_run.py submit_job against a fake bridge (no Fusion needed).

Background: while Fusion runs a long API call, its main thread holds the interpreter and the add-in's
poll thread cannot write heartbeats (probe_02 first run: 27 s job, client reported "bridge stopped").
A claimed job must still be waited for; a stopped or unclaimed bridge must still be reported.
Fake bridge folders go to outputs/_test/fusion_run/<run>/ and are left in place (no deletes).
"""
import json
import threading
import time
import unittest
from pathlib import Path

from scripts import fusion_run

ROOT = Path(__file__).resolve().parents[1]
JOB = "smoke_01_connect"  # any existing job name; nothing is executed


def _write(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


class FakeBridge:
    def __init__(self, name):
        self.dir = ROOT / "outputs" / "_test" / "fusion_run" / f"{time.strftime('%Y%m%d-%H%M%S')}-{name}"
        for sub in ("inbox", "running", "results", "done"):
            (self.dir / sub).mkdir(parents=True, exist_ok=True)
        self.heartbeat = self.dir / "heartbeat.json"

    def beat(self, status="running", age_s=0.0, busy_job=None):
        _write(self.heartbeat, {"status": status, "time": time.time() - age_s, "busy_job": busy_job})

    def wait_inbox(self, timeout=5.0):
        t0 = time.time()
        while time.time() - t0 < timeout:
            jobs = sorted((self.dir / "inbox").glob("*.json"))
            if jobs:
                return jobs[0]
            time.sleep(0.05)
        raise AssertionError("job never reached the inbox")

    def claim(self, job_file):
        target = self.dir / "running" / job_file.name
        job_file.replace(target)
        return job_file.stem

    def finish(self, job_id, ok=True):
        _write(self.dir / "results" / f"{job_id}.json", {"id": job_id, "ok": ok, "elapsed_s": 0.0})
        (self.dir / "running" / f"{job_id}.json").replace(self.dir / "done" / f"{job_id}.json")


class SubmitJobTests(unittest.TestCase):
    def _patch(self, bridge):
        saved = (fusion_run.BRIDGE, fusion_run.HEARTBEAT)
        fusion_run.BRIDGE, fusion_run.HEARTBEAT = bridge.dir, bridge.heartbeat
        self.addCleanup(lambda: setattr(fusion_run, "BRIDGE", saved[0]) or setattr(fusion_run, "HEARTBEAT", saved[1]))

    def _run_with(self, bridge, behaviour, timeout=10.0):
        self._patch(bridge)
        bridge.beat()
        worker = threading.Thread(target=behaviour, daemon=True)
        worker.start()
        code, result, message, job_id, roundtrip = fusion_run.submit_job(JOB, {}, timeout)
        worker.join(timeout=5)
        return code, result, message, roundtrip

    def test_claimed_job_survives_stale_heartbeat(self):
        bridge = FakeBridge("stale_claimed")

        def behaviour():
            job_id = bridge.claim(bridge.wait_inbox())
            bridge.beat(age_s=60, busy_job=job_id)  # main thread busy: last beat is old
            time.sleep(1.5)                          # client polls several times in this state
            bridge.finish(job_id)
        code, result, message, roundtrip = self._run_with(bridge, behaviour)
        self.assertEqual((code, message), (0, ""))
        self.assertTrue(result["ok"])
        self.assertGreater(roundtrip, 1.4)

    def test_unclaimed_job_with_stale_heartbeat_reports_bridge_down(self):
        bridge = FakeBridge("stale_unclaimed")

        def behaviour():
            bridge.wait_inbox()
            bridge.beat(age_s=60)  # bridge died before claiming
        code, result, message, _ = self._run_with(bridge, behaviour)
        self.assertEqual(code, 2)
        self.assertIsNone(result)
        self.assertIn("heartbeat kesildi", message)

    def test_stopped_bridge_reports_bridge_down_even_if_claimed(self):
        bridge = FakeBridge("stopped_claimed")

        def behaviour():
            job_id = bridge.claim(bridge.wait_inbox())
            bridge.beat(status="stopped", age_s=60, busy_job=job_id)
        code, result, message, _ = self._run_with(bridge, behaviour)
        self.assertEqual(code, 2)
        self.assertIsNone(result)

    def test_result_written_between_checks_is_not_lost(self):
        bridge = FakeBridge("finish_race")

        def behaviour():
            job_id = bridge.claim(bridge.wait_inbox())
            bridge.finish(job_id)
            bridge.beat(age_s=60)  # stale and no longer claimed, but the result exists
        code, result, message, _ = self._run_with(bridge, behaviour)
        self.assertEqual(code, 0)
        self.assertTrue(result["ok"])


class DiagnoseTests(unittest.TestCase):
    def test_diagnosis_lists_queue_log_and_failures(self):
        bridge = FakeBridge("diagnose")
        bridge.beat(busy_job="20990101-000003-cccccc")
        _write(bridge.dir / "inbox" / "20990101-000004-dddddd.json", {"job": JOB})
        _write(bridge.dir / "running" / "20990101-000003-cccccc.json", {"job": JOB})
        results = {
            "20990101-000000-aaaaaa": {"ok": False, "job": "measure_step", "error": "ValueError: yok", "elapsed_s": 0.1},
            "20990101-000001-bbbbbb": {"ok": True, "job": "build_spec", "elapsed_s": 2.0, "result": {"build": {
                "ok": False, "error": {"code": "E_EDGE_SELECT", "feature": "Kenar_Pah", "message": "2 kenar"}}}},
            "20990101-000002-eeeeee": {"ok": True, "job": "build_spec", "elapsed_s": 1.0, "result": {"build": {"ok": True}}},
        }
        for job_id, r in results.items():
            _write(bridge.dir / "results" / f"{job_id}.json", r)
        (bridge.dir / "addin_errors.log").write_text("[t] handler\nTraceback: x\n", encoding="utf-8")

        d = fusion_run.diagnose(bridge.dir)
        self.assertTrue(d["alive"])
        self.assertEqual((d["inbox"], d["running"], d["results_count"]),
                         (["20990101-000004-dddddd"], ["20990101-000003-cccccc"], 3))
        self.assertEqual(d["error_log_tail"], ["[t] handler", "Traceback: x"])
        self.assertEqual([(f["id"], f["job"]) for f in d["recent_failures"]],
                         [("20990101-000001-bbbbbb", "build_spec"), ("20990101-000000-aaaaaa", "measure_step")])
        self.assertEqual(d["recent_failures"][0]["error"], "build E_EDGE_SELECT @ Kenar_Pah: 2 kenar")

    def test_diagnosis_of_a_stopped_bridge(self):
        bridge = FakeBridge("diagnose_stopped")
        bridge.beat(status="stopped", age_s=120)
        d = fusion_run.diagnose(bridge.dir)
        self.assertFalse(d["alive"])
        self.assertEqual((d["inbox"], d["running"], d["recent_failures"], d["error_log_tail"]), ([], [], [], []))


if __name__ == "__main__":
    unittest.main()
