"""CadAgentBridge 0.3 checks without Fusion: job file validation and standard-library shadowing.
A stub 'adsk' package stands in for Fusion's API (only class names are needed at import time).
Test files go to outputs/_test/bridge/<run>/ and are left in place (no deletes)."""
import importlib.util
import json
import sys
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_addin():
    adsk = types.ModuleType("adsk")
    adsk.core = types.ModuleType("adsk.core")
    adsk.core.CustomEventHandler = object
    saved = {k: sys.modules.get(k) for k in ("adsk", "adsk.core")}
    sys.modules.update({"adsk": adsk, "adsk.core": adsk.core})
    try:
        spec = importlib.util.spec_from_file_location(
            "cadagent_bridge_under_test", ROOT / "fusion_addin" / "CadAgentBridge" / "CadAgentBridge.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


BRIDGE = _load_addin()
RUN_DIR = ROOT / "outputs" / "_test" / "bridge" / time.strftime("%Y%m%d-%H%M%S")


def job_file(name, data):
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    path = RUN_DIR / f"{name}.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


class ReadJobTest(unittest.TestCase):
    def test_valid_job(self):
        path = job_file("ok", {"id": "x", "job": "smoke_01_connect", "args": {"k": "v"}})
        self.assertEqual(BRIDGE.read_job(path), ("smoke_01_connect", {"k": "v"}))
        self.assertEqual(BRIDGE.read_job(job_file("no_args", {"job": "smoke_01_connect"})), ("smoke_01_connect", {}))

    def test_rejected_jobs(self):
        bad = {
            "not_object": "[1, 2]",
            "not_json": "{job: x",
            "no_job": {"args": {}},
            "path_name": {"job": "../scripts/fusion/build_spec"},
            "dotted_name": {"job": "build_spec.py"},
            "upper_name": {"job": "Build_Spec"},
            "args_list": {"job": "smoke_01_connect", "args": ["a"]},
            "missing_job": {"job": "yok_boyle_bir_is"},
            "archived_probe": {"job": "probe_01_api"},   # moved to scripts/fusion/_arsiv/, not runnable
        }
        for label, data in bad.items():
            with self.assertRaises(ValueError, msg=label):
                BRIDGE.read_job(job_file(label, data))

    def test_size_limit(self):
        path = job_file("big", {"job": "smoke_01_connect", "args": {"pad": "x" * 200}})
        saved = BRIDGE.JOB_FILE_MAX_BYTES
        BRIDGE.JOB_FILE_MAX_BYTES = 100
        self.addCleanup(setattr, BRIDGE, "JOB_FILE_MAX_BYTES", saved)
        with self.assertRaises(ValueError):
            BRIDGE.read_job(path)


class ShadowTest(unittest.TestCase):
    def test_project_root_is_clean(self):
        self.assertEqual(BRIDGE.shadowed_stdlib(ROOT), [])

    def test_shadowing_names_are_found(self):
        root = RUN_DIR / "fake_root"
        for d in ("email", "fusion", ".hidden"):
            (root / d).mkdir(parents=True, exist_ok=True)
        (root / "json.py").write_text("", encoding="utf-8")
        (root / "notes.txt").write_text("", encoding="utf-8")
        self.assertEqual(BRIDGE.shadowed_stdlib(root), ["email", "json"])


if __name__ == "__main__":
    unittest.main()
