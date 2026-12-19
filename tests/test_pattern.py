"""과거 패턴 기대 수익률 (pattern.py) 과 최종 요약표 (summary.py)."""
import unittest

from tests.helpers import DATE, TempRoot, meta
from tools import common


def series(closes, start=1):
    return {f"2026-01-{i + start:02d}": c for i, c in enumerate(closes)}


class TestPatternMath(unittest.TestCase):
    def test_bucket(self):
        from tools import pattern
        self.assertEqual(pattern.bucket_of(0.5), "-1~1")
        self.assertEqual(pattern.bucket_of(1.0), "1~3")
        self.assertEqual(pattern.bucket_of(4.2), "3~6")
        self.assertEqual(pattern.bucket_of(7.0), "≥6")
        self.assertEqual(pattern.bucket_of(-3.5), "-6~-3")
        self.assertEqual(pattern.bucket_of(-9.0), "≤-6")

    def test_basket_daily(self):
        from tools import pattern
        hist = {"A": series([100, 110, 99]), "B": series([50, 50, 55])}
        b = pattern.basket_daily(hist)
        d2, d3 = "2026-01-02", "2026-01-03"
        self.assertAlmostEqual(b[d2]["ret"], 5.0)        # (+10 + 0) / 2
        self.assertAlmostEqual(b[d2]["breadth"], 0.5)
        self.assertAlmostEqual(b[d3]["ret"], 0.0)        # (-10 + +10) / 2
        self.assertNotIn("2026-01-01", b)

    def test_forward(self):
        from tools import pattern
        hist = {"A": series([100, 110, 121, 133.1])}
        fwd = pattern.forward_returns(hist, 2)
        self.assertAlmostEqual(fwd["2026-01-01"], 21.0)
        self.assertAlmostEqual(fwd["2026-01-02"], 21.0)
        self.assertNotIn("2026-01-03", fwd)               # 2일 뒤 데이터 없음

    def test_conditional_stats(self):
        from tools import pattern
        basket = {f"d{i}": {"ret": r, "breadth": 1, "n": 1} for i, r in enumerate([2, 2, 2, -2, 2])}
        fwd = {"d0": 1.0, "d1": 3.0, "d2": -1.0, "d3": 10.0}   # d4 = 오늘 (미래 없음)
        s = pattern.conditional_stats(basket, fwd, "1~3")
        self.assertEqual(s["n"], 3)
        self.assertAlmostEqual(s["median"], 1.0)
        self.assertAlmostEqual(s["mean"], 1.0)
        self.assertAlmostEqual(s["up_ratio"], 0.67, places=2)
        self.assertTrue(s["low_sample"])                     # n < 20
        base = pattern.conditional_stats(basket, fwd, None)  # 조건 없음 = 평소
        self.assertEqual(base["n"], 4)

    def test_empty_stats(self):
        from tools import pattern
        self.assertEqual(pattern.conditional_stats({}, {}, "1~3")["n"], 0)


class TestPatternRun(TempRoot):
    def test_theme_and_stock_expectation(self):
        from tools import pattern
        # 테마 T1 = A, B. 매일 +2% 상승 → 오늘(마지막 날) 구간 1~3, 과거 같은 구간 다수
        a = [100 * 1.02 ** i for i in range(40)]
        b = [50 * 1.02 ** i for i in range(40)]
        hist = {"A.KS": {f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}": c for i, c in enumerate(a)},
                "B.KS": {f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}": c for i, c in enumerate(b)}}
        members = {"T1": ["A.KS", "B.KS"]}
        cands = [{"ticker": "000001", "symbol": "A.KS", "theme_ids": ["T1"]}]
        res = pattern.analyze(hist, members, cands, horizons=(1, 5))
        t1 = res["themes"]["T1"]
        self.assertEqual(t1["today_bucket"], "1~3")
        self.assertAlmostEqual(t1["today_ret"], 2.0, places=3)
        self.assertAlmostEqual(t1["cond"]["5"]["median"], 10.41, places=1)   # 1.02^5 - 1
        self.assertIn("base", t1)
        st = res["stocks"]["000001"]
        self.assertEqual(st["theme_id"], "T1")
        self.assertGreater(st["cond"]["5"]["n"], 20)
        self.assertIn("5", st["base"])                     # 종목 자체 평소 수익률


class TestSummary(TempRoot):
    def test_table(self):
        from tools import summary
        common.save_json(common.stage_dir("analyze", DATE) / "ANA-3.json", {"meta": meta("ana-impact", "ANA-2"), "themes": [
            {"theme_id": "T1", "name": "AI 보안", "industries": ["보안"], "keywords": ["해킹", "랜섬웨어", "AI"],
             "item_ids": ["A"], "direction": "+", "strength": 6, "horizon": "단기", "rationale": "r", "kind": "연상",
             "plausibility": 6, "chain": ["AI 확산", "보안 위협"]}]})
        common.save_json(common.stage_dir("link", DATE) / "종목순위.json", {
            "top": ["053800"], "watch": [], "excluded": [],
            "ranked": [{"ticker": "053800", "name": "안랩", "total": 78.2, "verdict": "채택", "theme_ids": ["T1"],
                        "basis": "연상", "rationales": ["[LNK-1] 보안 대표주, 해킹 이슈 대두로 수요 기대"],
                        "screen": {"verdict": "통과"}}]})
        common.save_json(common.stage_dir("link", DATE) / "pattern.json", {
            "themes": {"T1": {"today_ret": 2.1, "today_bucket": "1~3",
                              "cond": {"5": {"n": 43, "median": 1.2, "mean": 1.5, "up_ratio": 0.58, "low_sample": False}},
                              "base": {"5": {"n": 1200, "median": 0.3, "mean": 0.4, "up_ratio": 0.52, "low_sample": False}}}},
            "stocks": {}})
        md = summary.build(DATE)
        self.assertIn("| 구분 | 종목(코드) | 주요 뉴스 키워드 | 관련 예상 테마 | 예상 등락", md)
        self.assertIn("안랩(053800)", md)
        self.assertIn("해킹", md)
        self.assertIn("AI 보안(연상)", md)
        self.assertIn("+1.2%", md)
        self.assertIn("58%", md)
        self.assertIn("n=43", md)
        self.assertIn("보안 대표주", md)
        self.assertNotIn("[LNK-1]", md)

    def test_brief_strips_score_keys(self):
        from tools import summary
        r = {"rationales": ["[LNK-5] impact: LNG 3.2조 수주 공시, directness: 계약 당사자, timing: 7"]}
        self.assertEqual(summary._brief(r), "LNG 3.2조 수주 공시")


if __name__ == "__main__":
    unittest.main()
