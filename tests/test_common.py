"""scripts/_common.py: project-relative paths and never-overwrite writes (no file is created by these tests)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import _common  # noqa: E402


class CommonTest(unittest.TestCase):
    def test_rel_inside_project(self):
        self.assertEqual(_common.rel(ROOT / "tests" / "test_common.py"), "tests/test_common.py")
        self.assertEqual(_common.rel(ROOT / "tests" / ".." / "tests" / "test_common.py"), "tests/test_common.py")

    def test_rel_refuses_outside(self):
        for path in (ROOT.parent / "x.json", ROOT, ROOT / ".." / "x.json"):
            with self.assertRaises(SystemExit, msg=str(path)):
                _common.rel(path)

    def test_write_new_never_overwrites(self):
        before = Path(__file__).read_bytes()
        with self.assertRaises(FileExistsError):
            _common.write_new(Path(__file__), "x")
        self.assertEqual(Path(__file__).read_bytes(), before)

    def test_write_new_refuses_outside(self):
        with self.assertRaises(SystemExit):
            _common.write_new(ROOT.parent / "cad_agent_should_not_exist.txt", "x")
        self.assertFalse((ROOT.parent / "cad_agent_should_not_exist.txt").exists())


if __name__ == "__main__":
    unittest.main()
