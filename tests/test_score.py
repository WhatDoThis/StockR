import unittest

from tools import score


def base_spec():
    return {
        "decision_id": "T-01",
        "title": "테스트 결정",
        "criteria": [
            {"id": "q", "name": "품질", "weight": 50},
            {"id": "c", "name": "비용", "weight": 30},
            {"id": "s", "name": "속도", "weight": 20},
        ],
        "options": [
            {"id": "A", "name": "안 A", "scores": {"q": 10, "c": 5, "s": 5}},
            {"id": "B", "name": "안 B", "scores": {"q": 6, "c": 6, "s": 6}},
            {"id": "C", "name": "안 C", "scores": {"q": 2, "c": 10, "s": 10}},
        ],
    }


class TestScore(unittest.TestCase):
    def test_total_is_weighted_0_to_100(self):
        r = score.evaluate(base_spec())
        totals = {o["id"]: o["total"] for o in r["results"]}
        self.assertAlmostEqual(totals["A"], 75.0)  # (50*10+30*5+20*5)/10
        self.assertAlmostEqual(totals["B"], 60.0)
        self.assertAlmostEqual(totals["C"], 60.0)

    def test_ranking_and_selected(self):
        r = score.evaluate(base_spec())
        self.assertEqual(r["selected"], "A")
        self.assertEqual(r["results"][0]["id"], "A")

    def test_bands(self):
        r = score.evaluate(base_spec())
        v = {o["id"]: o["verdict"] for o in r["results"]}
        self.assertEqual(v["A"], "채택")
        self.assertEqual(v["B"], "조건부")

    def test_tie_break_by_highest_weight_criterion(self):
        r = score.evaluate(base_spec())
        ids = [o["id"] for o in r["results"]]
        self.assertLess(ids.index("B"), ids.index("C"))  # B 품질 6 > C 품질 2

    def test_knockout_rejects_regardless_of_total(self):
        spec = base_spec()
        spec["criteria"][1]["knockout_below"] = 6  # 비용 6 미만 탈락
        r = score.evaluate(spec)
        a = next(o for o in r["results"] if o["id"] == "A")
        self.assertTrue(a["knocked_out"])
        self.assertEqual(a["verdict"], "기각")
        self.assertEqual(r["selected"], "B")

    def test_weights_must_sum_100(self):
        spec = base_spec()
        spec["criteria"][0]["weight"] = 10
        with self.assertRaises(score.SpecError):
            score.evaluate(spec)

    def test_missing_score_is_error(self):
        spec = base_spec()
        del spec["options"][0]["scores"]["q"]
        with self.assertRaises(score.SpecError):
            score.evaluate(spec)

    def test_score_out_of_range_is_error(self):
        spec = base_spec()
        spec["options"][0]["scores"]["q"] = 11
        with self.assertRaises(score.SpecError):
            score.evaluate(spec)

    def test_single_option_is_error(self):
        spec = base_spec()
        spec["options"] = spec["options"][:1]
        with self.assertRaises(score.SpecError):
            score.evaluate(spec)

    def test_two_options_warns(self):
        spec = base_spec()
        spec["options"] = spec["options"][:2]
        r = score.evaluate(spec)
        self.assertTrue(any("3개" in w for w in r["warnings"]))

    def test_no_selection_when_all_rejected(self):
        spec = base_spec()
        for o in spec["options"]:
            o["scores"] = {"q": 1, "c": 1, "s": 1}
        r = score.evaluate(spec)
        self.assertIsNone(r["selected"])

    def test_markdown_table(self):
        md = score.to_markdown(score.evaluate(base_spec()))
        self.assertIn("| 순위 |", md)
        self.assertIn("안 A", md)


if __name__ == "__main__":
    unittest.main()
