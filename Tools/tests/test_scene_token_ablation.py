import unittest
from test_compound_judgment import fixture
from compare_scene_token_ablation import human_decisions, report
from scene_token_ablation import ELEMENTS, META, receive, variant_answer, visible
from unity_observation_pipeline import produce


def ablation_fixture():
    observations, design = fixture()
    cases = []
    operations = [observations[i] for i in (1, 2, 3, 4, 8, 10)]
    counts = [2, ["unit/2", "unit/4"]]
    basic = [[True, "unit/12"], [], counts, operations, observations[12], counts]
    for i, value in enumerate(basic, 1):
        label = {"value": value}
        cases.append({"id": f"Q{i}", "at": 4, "request": {"q": f"Q{i}", "task": "phase"},
                      "expected": {"all": label, **({c: {} for c in ("W", "RA", "RE")} if i in (4, 6) else {})}})
    for case in design["cases"]:
        cases.append({**case, "request": {**case["request"], "catalog": design["catalog"]},
                      "expected": {**case["expected"], "RA": case["expected"]["R"], "RE": case["expected"]["R"]}})
    ext = cases[4]
    cases.append({**ext, "id": "Q5-external", "request": {**ext["request"], "root_mode": "external"}})
    return observations, {"provenance": "authored synthetic ablation cases", "cases": cases}


class SceneTokenAblationTests(unittest.TestCase):
    def test_projection_can_only_use_explicit_version_bound_root_fetch(self):
        observations, design = ablation_fixture()
        receiver = receive(produce(observations, {}), 4, "W")
        request = design["cases"][-1]["request"]
        payload = visible(receiver, ELEMENTS, "Q5", request, META, None)
        self.assertEqual(variant_answer("Q5", request, ELEMENTS, payload, lambda _: None)[1],
                         "external-root-unavailable")
        self.assertEqual(variant_answer("Q5", request, ELEMENTS, payload, receiver.evidence.get)[0],
                         observations[12])
        del payload["semantic_metadata"]["version"]
        self.assertEqual(variant_answer("Q5", request, ELEMENTS, payload, receiver.evidence.get)[1],
                         "invalid-reference-binding")

    def test_human_judgments_distinguish_useful_and_unnecessary_holds(self):
        _, design = ablation_fixture()
        common = dict(participant="P01", case="Q6", mode="fixed", decision="hold", elapsed_ms=1000)
        results = human_decisions(design, [{**common, "condition": "F"}, {**common, "condition": "W"}])
        self.assertEqual([r["status"] for r in results], ["missed","hold"])

    def test_full_matrix_and_conditional_alternatives(self):
        observations, design = ablation_fixture()
        result = report(produce(observations, {}), design)
        self.assertEqual(len(result["rows"]), 15 * 4 * 37)
        wrong = [r for r in result["rows"] if r["status"] == "wrong"]
        self.assertEqual(wrong, [])
        groups = {(g["case"],g["condition"]):g for g in result["summary"]}
        self.assertEqual(groups["Q7","F"]["minima"]["by_count"],
                         [["events","metadata"], ["state","metadata"]])
        self.assertEqual(groups["Q7","W"]["minima"]["by_count"], [["state","metadata"]])
        self.assertFalse(groups["Q9","RA"]["minima"]["by_count"])
        self.assertEqual(groups["Q5-external","W"]["minima"]["by_count"],
                         [["state","metadata","references"]])
        self.assertEqual(groups["Q11","W"]["minima"]["by_count"],
                         [["state","relations","metadata"]])
        rows = {(r["q"],r["metadata_removed"]):r for r in result["rows"]
                if r["metadata_removed"] and r["condition"] == "F" and r["case"] == r["q"]}
        self.assertNotEqual(rows["Q4","time"]["status"], "correct")
        self.assertEqual(rows["Q3","time"]["status"], "correct")


if __name__ == "__main__":
    unittest.main()
