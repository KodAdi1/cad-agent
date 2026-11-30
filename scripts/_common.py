"""Helpers shared by the command-line tools in scripts/ (scripts/ is on sys.path when one of them runs)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rel(path):
    """Project-relative POSIX path; refuses a path outside the project folder."""
    path = Path(path).resolve()
    if ROOT not in path.parents:
        raise SystemExit(f"Proje klasörü dışında: {path}")
    return path.relative_to(ROOT).as_posix()


def write_new(path, text):
    """Write text to a new file inside the project; an existing file is never overwritten ("x")."""
    with open(ROOT / rel(path), "x", encoding="utf-8") as fh:
        fh.write(text)
