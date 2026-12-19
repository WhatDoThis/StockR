"""3단 로그 기록: 전체(all) / 팀별(team) / 에이전트별(agent). 전략기획실 평가 자료.

사용:
  python tools/log.py --agent col-politics --event done --msg "수집 14건" --metrics '{"items":14,"sources":11}'
이벤트: start, done, ticket, decision, gate, warn, error, metric
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import append_jsonl, load_json, now_kst, root, today, utf8_console

EVENTS = {"start", "done", "ticket", "decision", "gate", "warn", "error", "metric", "dispatch"}
SPECIAL = {"main": "CEO", "poller": "SYSTEM", "hook": "SYSTEM", "user": "USER"}


def agent_team_map() -> dict[str, str]:
    org = load_json(root() / "config" / "org.json", {})
    m = dict(SPECIAL)
    for div in org.get("divisions", []):
        for t in div["teams"]:
            for a in t["agents"]:
                m[a] = t["id"]
    return m


def write(agent: str, event: str, msg: str, date: str | None = None, metrics: dict | None = None,
          level: str = "info", refs: list | None = None, run_id: str | None = None) -> dict:
    teams = agent_team_map()
    if agent not in teams:
        raise ValueError(f"등록되지 않은 에이전트: {agent} (config/org.json 확인)")
    if event not in EVENTS:
        raise ValueError(f"이벤트 종류 오류: {event} (허용: {sorted(EVENTS)})")
    date = date or today()
    team = teams[agent]
    rec = {"ts": now_kst().isoformat(timespec="seconds"), "date": date, "run_id": run_id or date,
           "level": level, "team": team, "agent": agent, "event": event, "msg": msg,
           "metrics": metrics or {}, "refs": refs or []}
    base = root() / "docs" / "log"
    append_jsonl(base / "all" / f"{date}.jsonl", rec)
    append_jsonl(base / "team" / team / f"{date}.jsonl", rec)
    append_jsonl(base / "agent" / agent / f"{date}.jsonl", rec)
    return rec


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", required=True)
    ap.add_argument("--event", required=True)
    ap.add_argument("--msg", required=True)
    ap.add_argument("--metrics", default="{}")
    ap.add_argument("--level", default="info")
    ap.add_argument("--refs", nargs="*")
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    try:
        rec = write(a.agent, a.event, a.msg, a.date, json.loads(a.metrics), a.level, a.refs)
    except (ValueError, json.JSONDecodeError) as e:
        print(f"로그 오류: {e}", file=sys.stderr)
        return 2
    print(f"logged {rec['team']}/{rec['agent']} {rec['event']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
