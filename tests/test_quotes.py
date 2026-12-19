import unittest

from tools import quotes


class TestQuotes(unittest.TestCase):
    def test_symbol(self):
        self.assertEqual(quotes.symbol_of({"ticker": "005930", "market": "KOSPI"}), "005930.KS")
        self.assertEqual(quotes.symbol_of({"ticker": "005290", "market": "KOSDAQ"}), "005290.KQ")

    def test_summary(self):
        rows = [("2026-12-12", 100.0), ("2026-12-15", 101.0), ("2026-12-16", 102.0),
                ("2026-12-17", 104.0), ("2026-12-18", 110.0), ("2026-12-19", 99.0)]
        s = quotes.summarize(rows[:5], volumes=[1, 1, 1, 1, 3])
        self.assertEqual(s["close"], 110.0)
        self.assertAlmostEqual(s["chg_1d"], 5.77, places=2)
        self.assertAlmostEqual(s["chg_5d"], 10.0, places=2)
        self.assertAlmostEqual(s["vol_ratio"], 3.0, places=2)

    def test_summary_empty(self):
        self.assertIsNone(quotes.summarize([], volumes=[]))


if __name__ == "__main__":
    unittest.main()
