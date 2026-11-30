"""docs/spec-hizli.md (the image-analyst's one-page reference, 11-25) must not fall behind the schema: every feature
type, sketch entity type, plane ref and extrude extent type of specs/part_spec.schema.json appears in it."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class QuickReferenceTest(unittest.TestCase):
    def test_every_schema_kind_is_in_the_reference(self):
        schema = json.loads((ROOT / "specs" / "part_spec.schema.json").read_text(encoding="utf-8"))
        text = (ROOT / "docs" / "spec-hizli.md").read_text(encoding="utf-8")
        d = schema["$defs"]
        kinds = {
            "feature": d["feature"]["properties"]["type"]["enum"],
            "entity": d["entity"]["properties"]["type"]["enum"],
            "plane": d["plane"]["properties"]["ref"]["enum"],
            "extent": d["f_extrude"]["properties"]["extent"]["properties"]["type"]["enum"],
        }
        missing = {k: [n for n in names if f'"{n}"' not in text and f"`{n}`" not in text] for k, names in kinds.items()}
        self.assertEqual({k: v for k, v in missing.items() if v}, {})


if __name__ == "__main__":
    unittest.main()
