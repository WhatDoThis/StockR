"""일일 실행 준비: 단계 폴더·통신 창구·상황판 생성, 수집 기간(window) 계산.

수집 기간 = 직전 성공 실행 시각(state/last_success.json) ~ 지금
  - 기록 없음 → 24시간 전부터
  - 최대 96시간 (연휴 대비)
결과: state/run.json

사용: python tools/init_day.py [--date D]
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import board
from tools.common import STAGES, comms_dir, load_json, now_kst, root, save_json, today, utf8_console

MAX_WINDOW_H = 96


def compute_window(now: datetime) -> tuple[datetime, datetime]:
    last = load_json(root() / "state" / "last_success.json", {}) or {}
    start = None
    if last.get("finished_at"):
        start = datetime.fromisoformat(last["finished_at"])
    if start is None or start >= now:
        start = now - timedelta(hours=24)
    start = max(start, now - timedelta(hours=MAX_WINDOW_H))
    return start, now


def init(date: str | None = None) -> dict:
    date = date or today()
    for s in STAGES.values():
        (root() / s / date).mkdir(parents=True, exist_ok=True)
    (root() / STAGES["collect"] / date / "raw").mkdir(exist_ok=True)
    c = comms_dir(date)
    for sub in ("tickets", "checks"):
        (c / sub).mkdir(parents=True, exist_ok=True)
    now = now_kst()
    ws, we = compute_window(now)
    st = {"date": date, "run_id": f"{date}-{now.strftime('%H%M')}", "started_at": now.isoformat(timespec="seconds"),
          "window_start": ws.isoformat(timespec="seconds"), "window_end": we.isoformat(timespec="seconds"),
          "status": "running"}
    save_json(root() / "state" / "run.json", st)
    if not (c / "board.md").exists():
        board.create(date, st)
    return st


def finish(date: str | None = None, ok: bool = True) -> dict:
    st = load_json(root() / "state" / "run.json", {}) or {}
    st["finished_at"] = now_kst().isoformat(timespec="seconds")
    st["status"] = "success" if ok else "failed"
    save_json(root() / "state" / "run.json", st)
    if ok:
        save_json(root() / "state" / "last_success.json",
                  {"date": st.get("date", date), "finished_at": st.get("window_end", st["finished_at"])})
    return st


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--finish", choices=["ok", "fail"], help="실행 종료 기록")
    a = ap.parse_args(argv)
    if a.finish:
        st = finish(a.date, a.finish == "ok")
        print(f"실행 종료 기록: {st['status']}")
        return 0
    st = init(a.date)
    print(f"준비 완료 {st['date']} / 수집 기간 {st['window_start']} ~ {st['window_end']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
