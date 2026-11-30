"""Tests for specs/sketch_preview.py: the gate's offline preview (three-view wireframe + dimensions shown on hover).
The dimensions must be the ones the builders put in the sketches (counts checked against recorded builds), labels
follow overrides, a hovered value lights only what uses it, output is well-formed SVG, a drawing problem never raises.
Run from the project root: .venv/Scripts/python.exe -m unittest discover -s tests -v
"""
import glob
import json
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from specs import sketch_preview as sp

ROOT = Path(__file__).resolve().parent.parent
FIT_POINT_ENTITIES = {"section", "airfoil"}   # the builders dimension their fit points; the preview shows the size


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def one_sketch(entities, variables, plane=None):
    return {"variables": variables,
            "features": [{"id": "S", "type": "sketch", "plane": plane or {"ref": "XY"}, "entities": entities}]}


def var(name, value, note=None):
    out = {"name": name, "value": value, "unit": "mm", "source": "verildi"}
    if note:
        out["note"] = note
    return out


def counted(page):
    return [d for d in page.dims if d.counted]


class RecordedBuilds(unittest.TestCase):
    def test_dimension_counts_match_the_cad_sketches(self):
        """tests/verify_cases: every spec sketch (and hole sketch) gets as many dimensions as the CAD sketch had."""
        checked = 0
        for path in sorted(glob.glob(str(ROOT / "tests/verify_cases/*.result.json"))):
            case = json.loads(Path(path).read_text(encoding="utf-8"))
            if "spec" not in case:
                continue
            spec = load(case["spec"])
            types = {f["id"]: {e["type"] for e in f.get("entities", [])} for f in spec["features"] if f["type"] == "sketch"}
            geos = sp.build(spec).geos
            for step in case["result"]["build"]["steps"]:
                sid = step.get("sketch")
                if "dimensions" not in step or sid not in geos or types.get(sid, set()) & FIT_POINT_ENTITIES:
                    continue   # builder-internal sketches (inner loft offsets) are not in the spec
                with self.subTest(case=Path(path).name, sketch=sid):
                    self.assertEqual(len(counted(geos[sid])), step["dimensions"])
                checked += 1
        self.assertGreaterEqual(checked, 20)


class Entities(unittest.TestCase):
    def dims(self, entities, variables):
        pv = sp.build(one_sketch(entities, variables))
        self.assertEqual(pv.problems, [])
        return pv.geos["S"].dims

    def test_circle_zero_and_negative_coordinates(self):
        """u = -A: dimensioned by its magnitude 'A'; v = 0: no dimension (alignment); diameter."""
        dims = self.dims([{"type": "circle", "center": ["-A", "0"], "diameter": "D"}], [var("A", 30), var("D", 8)])
        self.assertEqual([(d.kind, d.expr, d.value) for d in dims], [("h", "A", 30.0), ("dia", "D", 8.0)])
        self.assertEqual(dims[0].label, "A = 30")
        self.assertEqual(dims[1].label, "Ø D = 8")

    def test_rounded_rectangle(self):
        dims = self.dims([{"type": "rectangle_center", "center": ["10", "5"], "width": "W", "height": "H",
                           "corner_radius": "CR"}], [var("W", 60), var("H", 40), var("CR", 5)])
        self.assertEqual(sorted((d.kind, d.expr) for d in dims),
                         [("h", "10"), ("h", "W"), ("rad", "CR"), ("v", "5"), ("v", "H")])
        self.assertTrue(all(d.counted for d in dims))

    def test_slot(self):
        dims = self.dims([{"type": "slot", "center": ["0", "7"], "length": "L", "width": "SW", "orientation": "u"}],
                         [var("L", 50), var("SW", 12)])
        self.assertEqual(sorted((d.kind, d.expr) for d in dims), [("dia", "SW"), ("h", "L"), ("v", "7")])

    def test_profile_vertices_and_arc_radius(self):
        """Vertices placed from the origin (the closing end is the start: not placed again), arc radius."""
        ent = {"type": "profile", "start": ["0", "0"],
               "segments": [["line", "W", "0"], ["arc", "W", "H", "H / 2", "ccw"], ["line", "0", "H"], ["line", "0", "0"]]}
        dims = self.dims([ent], [var("W", 60), var("H", 40)])
        self.assertEqual(sorted((d.kind, d.expr) for d in dims),
                         [("h", "W"), ("h", "W"), ("rad", "H / 2"), ("v", "H"), ("v", "H")])
        rad = [d for d in dims if d.kind == "rad"][0]
        self.assertAlmostEqual(rad.value, 20.0, places=9)

    def test_polyline_dimensions_each_line_once(self):
        pts = [["0", "0"], ["W", "0"], ["W", "H"], ["0", "H"]]
        dims = self.dims([{"type": "polyline_closed", "points": pts}], [var("W", 60), var("H", 40)])
        self.assertEqual(sorted((d.kind, d.expr) for d in dims), [("h", "W"), ("v", "H")])

    def test_native_ellipse_dimensions_are_counted(self):
        """11-29: elips_kol's section is a CAD ellipse: centre v + two half axes = 3 dimensions (SolidWorks build)."""
        geo = sp.build(load("tests/spec_cases/elips_kol_valid.json")).geos["Kol_Sketch"]
        self.assertEqual(len(counted(geo)), 3)

    def test_section_and_airfoil_sizes_are_not_counted(self):
        spec = load("tests/spec_cases/govde_valid.json")
        geos = sp.build(spec).geos.values()
        self.assertTrue([geo for geo in geos if any(not d.counted for d in geo.dims)])

    def test_every_reference_spec_draws_without_problems(self):
        paths = sorted(glob.glob(str(ROOT / "tests/reference_parts/*/spec.json")))
        paths += [str(ROOT / p) for p in ("tests/spec_cases/c14_valid.json", "tests/spec_cases/govde_valid.json",
                                          "tests/spec_cases/kanat_naca_valid.json", "tests/spec_cases/sabit_plaka_valid.json")]
        for path in paths:
            spec = json.loads(Path(path).read_text(encoding="utf-8"))
            with self.subTest(spec=Path(path).parent.name + "/" + Path(path).name):
                pv = sp.build(spec)
                self.assertEqual(pv.problems, [])
                sketches = sum(1 for f in spec["features"] if f["type"] in ("sketch", "hole"))
                self.assertEqual(len(pv.geos), sketches)
                self.assertIsNotNone(pv.overview)


class Values(unittest.TestCase):
    def test_overrides_change_labels_and_values(self):
        spec = load("tests/reference_parts/taban_plaka/spec.json")
        name = next(v["name"] for v in spec["variables"] if "value" in v and v["name"] == "Plaka_En")
        pv = sp.build(spec, {name: 150})
        self.assertEqual(pv.values[name], 150.0)
        labels = [d.label for geo in pv.geos.values() for d in geo.dims]
        self.assertIn("Plaka_En = 150", labels)

    def test_derived_variables_expand_to_the_values_they_follow(self):
        spec = one_sketch([{"type": "circle", "center": ["0", "0"], "diameter": "B"}],
                          [var("A", 10), {"name": "B", "expr": "A * 2", "unit": "mm", "source": "turetildi"}])
        pv = sp.build(spec)
        dims = pv.geos["S"].dims
        self.assertEqual(dims[0].vars, ["B"])                     # only the name written in the dimension
        self.assertEqual(dims[0].label, "Ø B = 20")
        self.assertEqual(pv.links, {"A": ["B"], "B": ["B"]})      # hovering A shows the dimension that uses it


class Hover(unittest.TestCase):
    def test_a_value_lights_only_what_uses_it(self):
        """11-29 (user): hovering Plaka_En must not light whole features: only its dimension. A count lights the
        pattern's wires, a fillet radius its edge rings and its line in the feature list."""
        svg = sp.to_json(sp.build(load("tests/reference_parts/taban_plaka/spec.json")))["overview"]["svg"]
        lit = {}
        for gr in ET.fromstring(svg):
            for name in (gr.get("data-vars") or "").split():
                lit.setdefault(name, set()).add(gr.get("class"))
        self.assertEqual(lit["Plaka_En"], {"skp-odim"})
        self.assertEqual(lit["Delik_Aralik_X"], {"skp-odim", "skp-feat"})    # spacing: a dimension + the pattern line
        self.assertEqual(lit["Delik_Sayisi_X"], {"skp-wire", "skp-feat"})    # count: the copies
        self.assertEqual(lit["Kose_Radius"], {"skp-odim", "skp-feat"})       # rings on the edges + the fillet line

    @staticmethod
    def block(extra_features=(), plane=None, variables=()):
        """A 60 x 40 rectangle (centre v = H / 2) extruded 10 mm, + extra features."""
        spec = one_sketch([{"type": "rectangle_center", "center": ["0", "H / 2"], "width": "W", "height": "H"}],
                          [var("W", 60), var("H", 40), var("T", 10), *variables], plane)
        spec["features"] += [{"id": "Blok", "type": "extrude", "sketch": "S", "operation": "new_body",
                              "extent": {"type": "distance", "distance": "T"}}, *extra_features]
        return spec

    @staticmethod
    def odims(svg):
        return [gr for gr in ET.fromstring(svg) if gr.get("class") == "skp-odim"]

    def test_labels_lit_together_do_not_overlap(self):
        """11-29 (user, koltuk "12550"): 'H / 2 = 20' (centre) and 'H = 40' (height) light together for H: their
        labels never share a spot."""
        svg = sp.to_json(sp.build(self.block()))["overview"]["svg"]
        texts = [(float(t.get("x")), float(t.get("y")), t.text) for gr in self.odims(svg)
                 if "H" in gr.get("data-vars").split() for t in gr.iter("{http://www.w3.org/2000/svg}text")]
        self.assertGreaterEqual(len(texts), 4)
        for i, (x1, y1, s1) in enumerate(texts):
            for x2, y2, s2 in texts[i + 1:]:
                if abs(y1 - y2) < sp.FONT:
                    with self.subTest(a=s1, b=s2):
                        self.assertGreaterEqual(abs(x1 - x2), (len(s1) + len(s2)) * sp.CHAR_W * 0.55)

    def test_fillet_radius_marks_its_edges(self):
        """11-29 (user: "Sirt_Radius does not show"): a ring on every edge point, in each of the three views."""
        fillet = {"id": "Kenar", "type": "fillet", "radius": "Kenar_R",
                  "edges": {"by": "points", "expect_count": 2, "points": [["10", "0", "5"], ["-10", "5", "0"]]}}
        svg = sp.to_json(sp.build(self.block([fillet], variables=[var("Kenar_R", 3)])))["overview"]["svg"]
        groups = [gr for gr in self.odims(svg) if gr.get("data-vars") == "Kenar_R"]   # one per view
        self.assertEqual(len(groups), 3)
        for gr in groups:
            rings = [p for p in gr.iter("{http://www.w3.org/2000/svg}polygon") if p.get("stroke")]
            self.assertEqual(len(rings), 2)
        self.assertIn("R Kenar_R = 3 (2 edges)", svg)

    def test_negated_angle_is_labelled_by_its_magnitude(self):
        """11-29 (user): plane angle '-Egim' at Egim = 5 reads 'Egim = 5°', not '-Egim = -5°'."""
        plane = {"ref": "angled", "base": "XY", "axis": "X", "angle": "-Egim"}
        spec = self.block(plane=plane, variables=[{"name": "Egim", "value": 5, "unit": "deg", "source": "verildi"}])
        svg = sp.to_json(sp.build(spec))["overview"]["svg"]
        self.assertIn("Egim = 5°", svg)
        self.assertNotIn("-Egim", svg)


class Output(unittest.TestCase):
    def test_svg_is_well_formed_and_escaped(self):
        spec = one_sketch([{"type": "circle", "center": ["A", "0"], "diameter": "D"}],
                          [var("A", 30, note="<kesit & 'A-A'>"), var("D", 8)])
        svg = sp.to_json(sp.build(spec))["overview"]["svg"]
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("&lt;kesit &amp; 'A-A'&gt;", svg)
        dims = [g for g in root if g.get("class") == "skp-odim"]
        self.assertEqual({g.get("data-vars") for g in dims}, {"A", "D"})
        self.assertTrue(all(g.get("display") == "none" for g in dims))   # shown by the UI while hovered

    def test_png_files(self):
        """Written under outputs/_test/ (kept, like the UI tests: nothing is deleted)."""
        pv = sp.build(load("tests/reference_parts/taban_plaka/spec.json"))
        folder = ROOT / "outputs" / "_test" / "sketch_preview" / time.strftime("%Y%m%d-%H%M%S")
        paths = sp.write_png(pv, folder, show=["Plaka_En"])
        self.assertEqual([p.name for p in paths], ["overview.png", "overview_Plaka_En.png"])
        self.assertTrue(all(p.stat().st_size > 1000 for p in paths))

    def test_a_drawing_problem_is_reported_not_raised(self):
        spec = one_sketch([{"type": "fixed_loop", "loop": "missing"}, {"type": "circle", "center": ["0", "0"], "diameter": "8"}],
                          [])
        pv = sp.build(spec)
        self.assertEqual(len(pv.problems), 1)
        self.assertIn("fixed_loop", pv.problems[0])
        self.assertEqual(len(pv.geos["S"].dims), 1)


if __name__ == "__main__":
    unittest.main()
