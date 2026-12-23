import json

from tests.helpers import DATE, TempRoot
from tools import publish

REPORT = "# 보고서\n\n| 항목 | 내용 |\n|---|---|\n| 발행 | 07:5X, 결재 G5 통과 (총무부 점검 NN점) |\n| 시장 | 개장 |\n\n본문\n"


class TestStamp(TempRoot):
    def _setup(self, started="2026-12-21T06:50:38+09:00", ga=100, g5=True, published="2026-12-21T07:09:00+09:00"):
        rep = self.tmp / "05_최종보고서" / DATE
        rep.mkdir(parents=True)
        (rep / "추천보고서.md").write_text(REPORT, encoding="utf-8")
        (rep / "추천종목.json").write_text(json.dumps({"published_at": published}), encoding="utf-8")
        st = self.tmp / "state"
        st.mkdir()
        (st / "run.json").write_text(json.dumps({"date": DATE, "started_at": started}), encoding="utf-8")
        cm = self.tmp / "comms" / DATE
        (cm / "checks").mkdir(parents=True)
        if ga is not None:
            (cm / "checks" / "GA-report.json").write_text(json.dumps({"stage": "report", "score": ga}), encoding="utf-8")
        if g5:
            rec = {"gate": "G5", "selected": "pass",
                   "results": [{"id": "pass", "name": "통과", "total": 79.5}, {"id": "rework", "name": "재작업", "total": 70}]}
            (cm / "decisions.jsonl").write_text(json.dumps({"gate": "G4", "selected": "pass", "results": []}) + "\n"
                                                + json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
        return rep / "추천보고서.md"

    def test_on_time(self):
        p = self._setup()
        row = publish.stamp_report(DATE)
        self.assertEqual(row, "| 발행 | 07:09 발행 (06:50 시작). 총무부 점검 100점, G5 결재 통과 79.5점 |")
        text = p.read_text(encoding="utf-8")
        self.assertIn(row, text)
        self.assertNotIn("NN점", text)
        self.assertIn("| 시장 | 개장 |", text)

    def test_late_start(self):
        self._setup(started="2026-12-21T18:25:12+09:00", published="2026-12-21T18:54:07+09:00")
        row = publish.stamp_report(DATE)
        self.assertIn("18:54 발행 (지연 시작 18:25, 예약 06:50, 08:00 마감 초과)", row)

    def test_missing_records(self):
        self._setup(ga=None, g5=False)
        row = publish.stamp_report(DATE)
        self.assertIn("총무부 점검 기록 없음", row)
        self.assertIn("G5 결재 기록 없음", row)

    def test_no_report_returns_none(self):
        self.assertIsNone(publish.stamp_report(DATE))
