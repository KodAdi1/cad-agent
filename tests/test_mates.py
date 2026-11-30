"""Faz 10 A.3: assembly_spec 1.1 — mates, the solver, validation rules. Run from the project root:
.venv/Scripts/python.exe -m unittest discover -s tests -v

tests/assembly_cases/iki_plaka_mate_*.json: two sabit_plaka parts placed by a face mate and two hole mates.
podracer_govde_mate.json: the PodRacer frame by mates; its 1.0 placements (tests/verify_cases/montaj_podracer.result.json)
matched the truth STEP, so the solver must give them exactly. Part info comes from the stored 1.0 plans (no outputs/).
"""
import copy
import json
import unittest
from pathlib import Path

from specs import assembly as asm
from specs import mates as mt
from verify import assembly_compare as ac

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests" / "assembly_cases"
RECORDS = ROOT / "tests" / "verify_cases"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _infos(record):
    return {p["build_log"]: dict(p, cad="fusion", model=p["f3d"]) for p in load_json(RECORDS / record)["plan"]["parts"].values()}


INFOS = {**_infos("montaj_hizali_v2.result.json"), **_infos("montaj_podracer.result.json")}
# the SolidWorks builds of the same parts (same measurements; model SLDPRT)
for _fusion, _sw, _model in (
        ("outputs/sabit_plaka/build_log.json", "outputs/sabit_plaka/build_log_v2.json", "sabit_plaka_v2"),
        ("outputs/podracer_ust_plaka/build_log.json", "outputs/podracer_ust_plaka/build_log_v2.json", "podracer_ust_plaka_v2"),
        ("outputs/podracer_alt_plaka/build_log_v2.json", "outputs/podracer_alt_plaka/build_log_v3.json", "podracer_alt_plaka_v3"),
        ("outputs/podracer_kol_5inc/build_log.json", "outputs/podracer_kol_5inc/build_log_v2.json", "podracer_kol_5inc_v2")):
    INFOS[_sw] = {k: v for k, v in INFOS[_fusion].items() if k != "f3d"}
    INFOS[_sw].update(cad="solidworks", build_log=_sw, model=f"{_sw.rsplit('/', 1)[0]}/{_model}.SLDPRT")
PODRACER_10 = load_json(RECORDS / "montaj_podracer.result.json")["plan"]


def fake_load(rel, root):
    if rel not in INFOS:
        raise asm.AssemblyError("E_ASM_PART_FILE", f"build_log bulunamadı: {rel!r}")
    return copy.deepcopy(INFOS[rel])


def codes(issues):
    return {i.code for i in issues}


def case(name):
    return load_json(CASES / f"{name}.json")


ROT_Y180 = asm.rotation_matrix([{"axis": "Y", "deg": 180}])


class MateCaseTests(unittest.TestCase):
    def test_cases(self):
        for name, errors in (("iki_plaka_mate_hizali", set()), ("iki_plaka_mate_ic_ice", set()),
                             ("podracer_govde_mate", set()), ("iki_plaka_mate_catisma", {"E_ASM_MATE_CONFLICT"})):
            with self.subTest(case=name):
                report = asm.validate(case(name), load=fake_load)
                self.assertEqual((codes(report.errors), codes(report.warnings)), (errors, set()))

    def test_two_plates(self):
        plan = asm.resolve(case("iki_plaka_mate_hizali"), load=fake_load)
        alt, ust = plan["placements"]
        self.assertEqual((alt["id"], alt["fixed"], alt["rotation"], alt["translation"], alt["partner"]),
                         ("Alt_Plaka", True, asm.rotation_matrix([]), [0.0, 0.0, 0.0], None))
        # the hole pairs turn the upper plate 180° about Y; the face mate puts it on top
        self.assertEqual((ust["rotation"], ust["translation"], ust["mates"], ust["partner"]),
                         (ROT_Y180, [0.0, 2.0, 0.0], [0, 1, 2], "Alt_Plaka"))
        self.assertEqual(ust["model"], "outputs/sabit_plaka/sabit_plaka.f3d")
        # the half turn about Y keeps +Y: the hole axes point the same way in the world
        self.assertEqual([m["align"] for m in plan["mates"]], ["opposed", "aligned", "aligned"])
        self.assertEqual(plan["edit_test"]["expect_move"], {"Ust_Plaka": [0, 1, 0]})
        ic_ice = asm.resolve(case("iki_plaka_mate_ic_ice"), load=fake_load)["placements"][1]
        self.assertEqual((ic_ice["rotation"], ic_ice["translation"]), (ROT_Y180, [0.0, 1.0, 0.0]))

    def test_podracer_gives_the_step_verified_placements(self):
        plan = asm.resolve(case("podracer_govde_mate"), load=fake_load)
        self.assertEqual([p["id"] for p in plan["placements"]], ["Ust", "Kol_1", "Kol_2", "Kol_3", "Kol_4", "Alt"])
        old = {p["id"]: p for p in PODRACER_10["placements"]}
        for p in plan["placements"]:
            with self.subTest(component=p["id"]):
                want = old[p["id"]]
                for r in range(3):
                    for q in range(3):
                        self.assertAlmostEqual(p["rotation"][r][q], want["rotation"][r][q], places=9)
                    self.assertAlmostEqual(p["translation"][r], want["translation"][r], places=5)
        self.assertEqual(plan["placements"][5]["partner"], "Kol_1")


class MateRuleTests(unittest.TestCase):
    def check(self, mutate, errors, warnings=frozenset(), name="iki_plaka_mate_hizali", load=fake_load, cad=None):
        spec = case(name)
        mutate(spec)
        report = asm.validate(spec, load=load, cad=cad)
        self.assertEqual((codes(report.errors), codes(report.warnings)), (set(errors), set(warnings)))
        return report

    def test_solver_rules(self):
        mates = lambda s: s["mates"]   # noqa: E731
        self.check(lambda s: mates(s).pop(2), {"E_ASM_UNDERDEFINED"})            # one hole: free to turn
        self.check(lambda s: mates(s).pop(0), {"E_ASM_UNDERDEFINED"})            # no face: free to slide along Y
        self.check(lambda s: s.update(mates=[]), {"E_ASM_UNDERDEFINED"})
        extra = {"type": "concentric",
                 "a": {"component": "Alt_Plaka", "cylinder": {"point": [22, 0, -12], "axis": "Y", "diameter": 3.2}},
                 "b": {"component": "Ust_Plaka", "cylinder": {"point": [-22, 0, 12], "axis": "Y", "diameter": 3.2}}}
        report = self.check(lambda s: mates(s).append(extra), set(), {"W_ASM_REDUNDANT_MATE"})
        self.assertEqual([w.path for w in report.warnings], ["mates/1", "mates/2", "mates/3"])
        self.check(lambda s: mates(s)[1].update(align="opposed"), {"E_ASM_MATE_CONFLICT"})   # the face mate keeps +Y
        # flush faces are a valid answer: the upper plate turned upside down, lying in the lower one (CAD: interference)
        spec = case("iki_plaka_mate_hizali")
        spec["mates"][0]["align"] = "aligned"
        ust = asm.resolve(spec, load=fake_load)["placements"][1]
        self.assertEqual(mt.matvec(ust["rotation"], [0, -1, 0]), [0.0, 1.0, 0.0])
        self.assertEqual(ust["translation"], [0.0, 2.0, 24.0])

    def test_reference_rules(self):
        cyl = lambda s, i: s["mates"][i]["b"]["cylinder"]   # noqa: E731
        self.check(lambda s: cyl(s, 1).update(diameter=3.0), {"E_ASM_MATE_REF"})
        self.check(lambda s: cyl(s, 1).update(point=[-21, 0, -12]), {"E_ASM_MATE_REF"})
        self.check(lambda s: s["mates"][0]["a"]["face"].update(point=[0, 2, 25]), {"E_ASM_MATE_REF"})   # off the part
        self.check(lambda s: cyl(s, 1).update(axis=[0, 0, 0]), {"E_ASM_MATE_REF"})
        self.check(lambda s: cyl(s, 1).update(axis="W"), {"E_SCHEMA"})
        self.check(lambda s: s["mates"][0]["b"].update(component="Orta_Plaka"), {"E_ASM_REF"})
        self.check(lambda s: s["mates"][0]["b"].update(component="Alt_Plaka"), {"E_ASM_REF"})

    def test_component_and_part_rules(self):
        comp = lambda s, i: s["components"][i]   # noqa: E731
        self.check(lambda s: comp(s, 0).pop("fixed"), {"E_ASM_FIXED"})
        self.check(lambda s: comp(s, 1).update(fixed=True), {"E_ASM_FIXED"})
        self.check(lambda s: comp(s, 1).update(translate=[0, 2, 0]), {"E_ASM_FIXED"})
        self.check(lambda s: comp(s, 1).update(part="Kol"), {"E_ASM_REF"})
        self.check(lambda s: comp(s, 1).update(id="Alt_Plaka"), {"E_NAME_DUPLICATE", "E_ASM_REF"})   # + Ust_Plaka refs
        self.check(lambda s: None, set(), cad="solidworks")
        self.check(lambda s: s["parts"][0]["build_log"].pop("solidworks"), {"E_ASM_PART_FILE"}, cad="solidworks")
        self.check(lambda s: s["parts"][0]["build_log"].update(solidworks="outputs/sabit_plaka/build_log.json"),
                   {"E_ASM_PART_FILE"})                                                # a Fusion build under solidworks
        sw_plan = asm.resolve(case("iki_plaka_mate_hizali"), load=fake_load, cad="solidworks")
        self.assertEqual((sw_plan["cad"], sw_plan["placements"][1]["model"]),
                         ("solidworks", "outputs/sabit_plaka/sabit_plaka_v2.SLDPRT"))
        self.check(lambda s: None, {"E_ASM_PART_NOT_VERIFIED"},
                   load=lambda rel, root: dict(fake_load(rel, root), verified=False))
        self.check(lambda s: s["parts"].append({"id": "Kol", "build_log": {"fusion": "outputs/sabit_plaka/build_log.json"}}),
                   set(), {"W_UNUSED_PART"})
        self.check(lambda s: s["edit_test"].update(variable="Kalinlik"), {"E_ASM_EDIT"})
        self.check(lambda s: s["edit_test"]["expect_move"].update(Orta_Plaka=[0, 0, 0]), {"E_ASM_REF"})
        self.check(lambda s: s.update(assembly_version="1.0"), {"E_SCHEMA"})

    def test_old_version_is_fusion_only(self):
        spec = load_json(CASES / "iki_plaka_hizali.json")
        report = asm.validate(spec, load=lambda rel, root: copy.deepcopy(INFOS["outputs/sabit_plaka/build_log.json"]),
                              cad="solidworks")
        self.assertEqual(codes(report.errors), {"E_ASM_CAD"})

    def test_loops_in_the_podracer(self):
        closing = {"type": "coincident",   # arm 2 on the bottom plate: true, but arm 1 already gives that plane
                   "a": {"component": "Kol_2", "face": {"point": [27.842765, 0, -27.842765], "normal": "-Y"}},
                   "b": {"component": "Alt", "face": {"point": [14.242641, 1.5, 14.242641], "normal": "+Y"}}}
        report = self.check(lambda s: s["mates"].append(closing), set(), {"W_ASM_REDUNDANT_MATE"}, name="podracer_govde_mate")
        self.assertEqual([w.path for w in report.warnings], ["mates/12", "mates/15"])   # either one can go
        between_arms = {"type": "concentric",   # arm 1 and arm 2 never touch: a loop through the top plate
                        "a": {"component": "Kol_1", "cylinder": {"point": [23.600124, 0, -23.600124], "axis": "Y", "diameter": 2}},
                        "b": {"component": "Kol_2", "cylinder": {"point": [23.600124, 0, -23.600124], "axis": "Y", "diameter": 2}}}
        self.check(lambda s: s["mates"].append(between_arms), {"E_ASM_MATE_CONFLICT"}, name="podracer_govde_mate")
        self.check(lambda s: s["mates"].append(dict(closing, offset=0.5)), {"E_ASM_MATE_CONFLICT"}, name="podracer_govde_mate")


class BuiltMateAssemblyTests(unittest.TestCase):
    """Real Fusion builds (build_assembly.py <case> --save-result tests/verify_cases/montaj_mate_*_fusion.result.json):
    rigid joints between hole edges, the edit test moved the upper plate +1 mm."""

    def setUp(self):
        self.record = load_json(RECORDS / "montaj_mate_hizali_fusion.result.json")

    def test_real_builds(self):
        v = ac.verify(self.record["plan"], self.record["result"])
        self.assertEqual((v["ok"], v["codes"], v["errors"], v["warnings"]), (True, [], 0, 0))
        [joint] = self.record["result"]["relations"]
        # the solver's placement was reached on the third try: flip, then half a turn about the hole axis
        self.assertEqual([(t["flip"], t["angle_deg"]) for t in joint["tries"]], [(False, 0.0), (True, 0.0), (True, 180.0)])
        self.assertEqual(self.record["result"]["edit"]["components"]["Ust_Plaka"]["t_mm"], [0.0, 3.0, 0.0])
        placements = asm.resolve(case("iki_plaka_mate_hizali"), load=fake_load)["placements"]
        self.assertEqual([(p["rotation"], p["translation"]) for p in placements],
                         [(p["rotation"], p["translation"]) for p in self.record["plan"]["placements"]])
        ic_ice = load_json(RECORDS / "montaj_mate_ic_ice_fusion.result.json")
        v = ac.verify(ic_ice["plan"], ic_ice["result"])
        self.assertEqual(v["codes"], ["V_INTERFERENCE"])
        [pair] = ic_ice["result"]["interference"]
        half = ic_ice["plan"]["parts"]["Plaka"]["snapshot"]["volume_mm3"] / 2
        self.assertLessEqual(abs(pair["volume_mm3"] - half), 1e-4 * half)

    def test_broken_builds_report_exactly_the_expected_codes(self):
        def moved(r):
            r["components"]["Ust_Plaka"]["matrix"]["t_mm"][1] += 0.5

        def turned(r):
            r["components"]["Ust_Plaka"]["matrix"]["rot"] = asm.rotation_matrix([])

        def joint_error(r):
            r["relations"][0]["ok"] = False

        def floating(r):
            r["components"]["Ust_Plaka"]["defined"] = False

        def unhealthy(r):
            r["tree_ok"] = False

        def edit_moved_wrong(r):
            r["edit"]["components"]["Ust_Plaka"]["t_mm"][1] = 3.5

        def edit_broke_joint(r):
            r["edit"]["relations"][0]["ok"] = False

        def edit_missing(r):
            r["edit"] = None

        def not_restored(r):
            r["edit"]["restored"] = False

        def failed(r):
            r["build"] = {"ok": False, "steps": [], "error": {"code": "E_ASM_JOINT", "placement": "Ust_Plaka",
                                                             "message": "x", "last_ok": None}}

        cases = [("moved", moved, {"V_PLACEMENT"}), ("turned", turned, {"V_PLACEMENT"}),
                 ("joint error", joint_error, {"V_MATE_ERROR"}), ("floating", floating, {"V_ASM_UNDERDEFINED"}),
                 ("unhealthy", unhealthy, {"V_TIMELINE"}), ("edit moved wrong", edit_moved_wrong, {"V_EDIT_MOVE"}),
                 ("edit broke the joint", edit_broke_joint, {"V_EDIT_MATES"}), ("no edit", edit_missing, {"V_EDIT_MATES"}),
                 ("not restored", not_restored, {"V_EDIT_MOVE"}), ("failed build", failed, {"V_ASM_BUILD"})]
        for name, change, want in cases:
            with self.subTest(case=name):
                result = copy.deepcopy(self.record["result"])
                change(result)
                v = ac.verify(self.record["plan"], result)
                self.assertEqual(set(v["codes"]), want)

    def test_solidworks_builds(self):
        """The same cases in SolidWorks (probe_25): real mates, the same placements, interference and edit move."""
        record = load_json(RECORDS / "montaj_mate_hizali_solidworks.result.json")
        v = ac.verify(record["plan"], record["result"])
        self.assertEqual((v["ok"], v["codes"]), (True, []))
        self.assertEqual([(r["mate_type"], r["align"], r["ok"]) for r in record["result"]["relations"]],
                         [("coincident", "anti_aligned", True), ("concentric", "closest", True),
                          ("concentric", "closest", True)])
        self.assertEqual([c["status"] for c in record["result"]["components"].values()], [3, 3])   # fully defined
        self.assertEqual(record["result"]["edit"]["components"]["Ust_Plaka"]["t_mm"], [0.0, 3.0, 0.0])
        self.assertEqual([p["translation"] for p in record["plan"]["placements"]],
                         [p["translation"] for p in self.record["plan"]["placements"]])   # same plan as Fusion
        ic_ice = load_json(RECORDS / "montaj_mate_ic_ice_solidworks.result.json")
        self.assertEqual(ac.verify(ic_ice["plan"], ic_ice["result"])["codes"], ["V_INTERFERENCE"])
        distance = ic_ice["result"]["relations"][0]
        self.assertEqual((distance["mate_type"], distance["flipped"]), ("distance", True))   # -1 mm: the other side
        fusion = load_json(RECORDS / "montaj_mate_ic_ice_fusion.result.json")
        self.assertAlmostEqual(ic_ice["result"]["interference"][0]["volume_mm3"],
                               fusion["result"]["interference"][0]["volume_mm3"], places=3)

    def test_report(self):
        v = ac.verify(self.record["plan"], self.record["result"])
        text = ac.render(dict(self.record, verification=v, job_id="x", created_iso="2026-11-28T00:00:00"))
        self.assertIn("# Iki_Plaka_Mate — montaj raporu (mate'ler, Fusion)", text)
        self.assertIn("| Ust_Plaka | Plaka | mate 0, 1, 2 | 0, 2, 0 | -1, 0, 0; 0, 1, 0; 0, 0, -1 |", text)
        self.assertIn("| Ust_Plaka_Alt_Plaka | joint | Ust_Plaka | Alt_Plaka | hatasız | flip True, angle_deg 180.0, offset_mm 0.0 |",
                      text)
        self.assertIn("Düzenleme testi: `Plaka_Kalinlik` 2 mm → 3 mm, sonra geri alındı.", text)


class SolverTests(unittest.TestCase):
    def setUp(self):
        self.identity = asm.rotation_matrix([])

    def mates(self, align_x=None, align_z=None):
        def cyl(comp, axis):
            return {"component": comp, "cylinder": {"point": [0, 0, 0], "axis": axis, "diameter": 5}}
        out = [{"type": "concentric", "a": cyl("A", "X"), "b": cyl("B", "X")},
               {"type": "concentric", "a": cyl("A", "Z"), "b": cyl("B", "Z")}]
        for m, align in zip(out, (align_x, align_z)):
            if align:
                m["align"] = align
        return mt.normalized(out)

    def solve(self, mates):
        return mt.solve([{"id": "A"}, {"id": "B"}], mates, self.identity, [0, 0, 0])

    def test_axis_signs(self):
        # two crossing axes without align: four turns satisfy them -> the solver asks instead of picking one
        *_, issues = self.solve(self.mates())
        self.assertEqual([(i[0], i[1]) for i in issues], [("error", "E_ASM_MATE_AMBIGUOUS")])
        placed, _, _, aligns, issues = self.solve(self.mates("aligned", "opposed"))
        self.assertEqual((issues, aligns), ([], {}))
        rot, t = placed["B"]   # X kept, Z reversed: a half turn about X
        self.assertEqual(mt.matvec(rot, [1, 0, 0]), [1.0, 0.0, 0.0])
        self.assertEqual(mt.matvec(rot, [0, 0, 1]), [0.0, 0.0, -1.0])
        self.assertEqual(t, [0.0, 0.0, 0.0])

    def test_directions(self):
        self.assertEqual(mt.direction("-Y"), [0.0, -1.0, 0.0])
        self.assertEqual(mt.direction("Z"), [0.0, 0.0, 1.0])
        self.assertEqual(mt.direction([0, 3, 4]), [0.0, 0.6, 0.8])
        with self.assertRaises(ValueError):
            mt.direction([0, 0, 0])


if __name__ == "__main__":
    unittest.main()
