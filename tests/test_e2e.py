"""가상 하루 전체 흐름: 준비 → 수집 → 검증 종합(보완 티켓) → 2차 검증 → 순위 → 배포 → 지표."""
import json
import subprocess
import sys

from tests.helpers import DATE, REPO, TempRoot, collect_item, meta
from tools import common


class TestDailyFlow(TempRoot):
    def test_full_day(self):
        from tools import init_day, merge_verification, metrics, publish, rank, ticket, validate

        init_day.init(DATE)
        cdir = common.stage_dir("collect", DATE)
        common.save_json(cdir / "COL-4.json", {"meta": meta("col-industry", "COL-4"), "items": [
            collect_item(1, "COL-4", title="HBM 공급 계약", url="https://dart.fss.or.kr/1",
                         source={"name": "DART", "type": "공공"}),
            collect_item(2, "COL-4", title="HBM 증설 보도", url="https://news.com/2"),
        ]})
        vdir = common.stage_dir("verify", DATE)
        for team, agent, s2 in (("VER-1", "ver-source", 60), ("VER-2", "ver-crosscheck", 60), ("VER-3", "ver-counter", 60)):
            common.save_json(vdir / f"{team}.json", {"meta": meta(agent, team), "verdicts": [
                {"item_id": "COL-4-001", "score": 90, "reasons": ["공시 원문"], "flags": [], "request": "", "round": 1},
                {"item_id": "COL-4-002", "score": s2, "reasons": ["단일 언론"], "flags": [], "request": "공식 확인", "round": 1},
            ]})
        r1 = merge_verification.merge(DATE, 1)
        self.assertEqual(r1["summary"]["supplement"], 1)
        tk = ticket.list_(date=DATE, status="open")[0]
        self.assertEqual(tk["to_team"], "COL-4")

        # 보완 수집 → 2차 검증 (round 2 판정이 최신으로 반영)
        for team in ("VER-1", "VER-2", "VER-3"):
            d = common.load_json(vdir / f"{team}.json")
            d["verdicts"].append({"item_id": "COL-4-002", "score": 80, "reasons": ["회사 IR 확인"],
                                  "flags": [], "request": "", "round": 2})
            common.save_json(vdir / f"{team}.json", d)
        ticket.close(tk["id"], "done", "IR 자료 확보", date=DATE)
        r2 = merge_verification.merge(DATE, 2)
        self.assertEqual(r2["summary"]["pass"], 2)

        ldir = common.stage_dir("link", DATE)
        common.save_json(ldir / "LNK-1.json", {"meta": meta("lnk-semi-it", "LNK-1"), "candidates": [{
            "ticker": "000660", "name": "SK하이닉스", "market": "KOSPI", "theme_ids": ["T1"],
            "item_ids": ["COL-4-001", "COL-4-002"], "link_type": "직접", "rationale": "HBM 직접 수혜",
            "scores": {"impact": 9, "biz_link": 9, "recognition": 8, "timing": 8, "market": 8, "risk": 7},
            "risks": ["밸류 부담"], "invalidation": "계약 취소 공시"}]})
        common.save_json(ldir / "LNK-6.json", {"meta": meta("lnk-crossreview", "LNK-6"), "reviews": [
            {"ticker": "000660", "verdict": "유지", "adjusted_scores": {}, "comment": "근거 충분"}]})
        common.save_json(ldir / "LNK-7.json", {"meta": meta("lnk-screen", "LNK-7"), "screens": [
            {"ticker": "000660", "verdict": "통과", "risk_score": 8, "flags": [], "comment": "적신호 없음"}]})
        rk = rank.rank(DATE)
        self.assertEqual(rk["top"], ["000660"])

        picks = publish.publish(DATE)
        self.assertEqual(picks["top"][0]["ticker"], "000660")
        self.assertIn("투자 권유가 아닙니다", picks["disclaimer"])
        self.assertEqual(validate.validate_file(common.stage_dir("report", DATE) / "추천종목.json"), [])
        idx = (self.tmp / "05_최종보고서" / "README.md").read_text(encoding="utf-8")
        self.assertIn("SK하이닉스", idx)

        init_day.finish(DATE, ok=True)
        m = metrics.collect_metrics(DATE)
        self.assertEqual(m["teams"]["COL-4"]["pass_rate"], 1.0)
        self.assertEqual(m["teams"]["COL-4"]["tickets_received"], 1)
        self.assertTrue((self.tmp / "state" / "last_success.json").exists())


class TestHooks(TempRoot):
    def _run(self, script, payload):
        return subprocess.run([sys.executable, str(REPO / "tools" / "hooks" / script)],
                              input=json.dumps(payload), capture_output=True, text=True, encoding="utf-8")

    def test_post_write_blocks_bad_doc(self):
        bad = REPO / "docs" / "main" / "_tmp_hooktest.md"
        bad.write_text("# 제목\n\n본문만 있음\n", encoding="utf-8")
        try:
            r = self._run("post_write.py", {"tool_input": {"file_path": str(bad)}})
            self.assertEqual(r.returncode, 2)
            self.assertIn("한눈에 보기", r.stderr)
        finally:
            bad.unlink()

    def test_bash_guard_exit_codes(self):
        self.assertEqual(self._run("bash_guard.py", {"tool_input": {"command": "git push --force"}}).returncode, 2)
        self.assertEqual(self._run("bash_guard.py", {"tool_input": {"command": "python tools/rank.py"}}).returncode, 0)
