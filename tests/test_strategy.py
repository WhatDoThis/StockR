"""개연성 전략: 테마 선례 사전, 이슈 대두 지표, 테마 동반 상승."""
import json
import re
import unittest

from tests.helpers import DATE, REPO, TempRoot
from tools import common


class TestPlaybook(unittest.TestCase):
    def test_entries_well_formed(self):
        pb = json.loads((REPO / "config" / "theme_playbook.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(pb["entries"]), 10)
        ids = set()
        for e in pb["entries"]:
            for k in ("id", "issue", "triggers", "chain", "industries", "leaders", "caution"):
                self.assertIn(k, e, e.get("id"))
            self.assertNotIn(e["id"], ids)
            ids.add(e["id"])
            self.assertGreaterEqual(len(e["chain"]), 2)
            self.assertTrue(e["triggers"])
            for ld in e["leaders"]:
                self.assertRegex(ld["ticker"], r"^\d{6}$")
                self.assertIn(ld["market"], ("KOSPI", "KOSDAQ"))


class TestTrend(TempRoot):
    def _raw(self, date, titles):
        items = [{"title": t, "summary": "", "url": f"https://x/{date}/{i}", "published_at": f"{date}T07:00:00+09:00",
                  "feed_name": "f"} for i, t in enumerate(titles)]
        common.save_json(common.stage_dir("collect", date) / "raw" / "COL-3.json", {"team": "COL-3", "items": items})

    def test_rising_detected(self):
        from tools import trend
        pb = {"entries": [{"id": "PB-SEC", "issue": "보안", "triggers": ["해킹", "랜섬웨어"]},
                          {"id": "PB-OIL", "issue": "유가", "triggers": ["유가"]}]}
        self._raw("2026-12-18", ["해킹 사고 1건", "유가 상승", "유가 하락"])
        self._raw("2026-12-19", ["유가 보합", "유가 반등"])
        self._raw(DATE, ["대형 해킹", "랜섬웨어 확산", "해킹 피해 확대", "정부 해킹 대책", "유가 보합"])
        res = trend.trend(DATE, playbook=pb, days=3)
        sec = res["entries"]["PB-SEC"]
        self.assertEqual(sec["today"], 4)
        self.assertAlmostEqual(sec["prior_avg"], 0.5)
        self.assertTrue(sec["rising"])
        self.assertFalse(res["entries"]["PB-OIL"]["rising"])
        self.assertEqual(res["history_days"], 2)

    def test_no_history(self):
        from tools import trend
        pb = {"entries": [{"id": "PB-SEC", "issue": "보안", "triggers": ["해킹"]}]}
        self._raw(DATE, ["해킹", "해킹 2", "해킹 3"])
        res = trend.trend(DATE, playbook=pb, days=3)
        self.assertEqual(res["history_days"], 0)
        self.assertIsNone(res["entries"]["PB-SEC"]["rising"])   # 기준 없음 → 판정 보류


class TestThemeStats(unittest.TestCase):
    def test_comovement(self):
        from tools import quotes
        q = {"A.KS": {"chg_1d": 3.0, "chg_5d": 10.0}, "B.KS": {"chg_1d": 1.0, "chg_5d": 2.0},
             "C.KQ": {"chg_1d": -1.0, "chg_5d": 0.0}, "D.KS": {"error": "x"}}
        members = {"T1": ["A.KS", "B.KS", "C.KQ", "D.KS"]}
        s = quotes.theme_stats(q, members)["T1"]
        self.assertEqual(s["n"], 3)
        self.assertAlmostEqual(s["avg_1d"], 1.0)
        self.assertAlmostEqual(s["avg_5d"], 4.0)
        self.assertAlmostEqual(s["breadth_1d"], 0.67, places=2)

    def test_turnover(self):
        from tools import quotes
        s = quotes.summarize([("d1", 100.0), ("d2", 200.0)], volumes=[10, 1_000_000])
        self.assertAlmostEqual(s["turnover_eok"], 2.0)   # 200원 × 100만주 = 2억원


if __name__ == "__main__":
    unittest.main()
