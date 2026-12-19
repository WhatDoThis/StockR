"""운영 지표 집계 (전략기획실 평가 자료) → docs/log/metrics/<날짜>.json

팀 지표: 수집 건수, 검증 통과율, 보완 티켓 수, 출처 다양성, 자기확신-신뢰도 괴리(보정 오차)
에이전트 지표: 로그 이벤트 수, 오류·경고 수
실행 지표: 소요 시간, 게이트 상태, 결정 건수

사용: python tools/metrics.py [--date D]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import comms_dir, load_json, read_jsonl, root, save_json, stage_dir, today, utf8_console


def collect_metrics(date=None) -> dict:
    date = date or today()
    teams: dict[str, dict] = defaultdict(dict)
    conf = {}
    for p in stage_dir("collect", date).glob("COL-*.json"):
        d = load_json(p) or {}
        t = d.get("meta", {}).get("team", p.stem)
        items = d.get("items", [])
        teams[t]["collected"] = len(items)
        teams[t]["source_diversity"] = len({i["source"]["name"] for i in items})
        teams[t]["primary_source_ratio"] = round(
            sum(i["source"]["type"] in ("공공", "기업", "거래소") for i in items) / max(1, len(items)), 2)
        for i in items:
            conf[i["id"]] = i.get("self_confidence")
    ver = load_json(stage_dir("verify", date) / "검증종합.json", {"items": []})
    calib = defaultdict(list)
    for it in ver["items"]:
        t = it["team"]
        teams[t].setdefault("actions", Counter())[it["action"]] += 1
        if it["trust"] is not None and conf.get(it["item_id"]) is not None:
            calib[t].append(abs(conf[it["item_id"]] * 10 - it["trust"]))
    for t, v in teams.items():
        acts = v.pop("actions", Counter())
        total = sum(acts.values())
        v["pass_rate"] = round(acts["pass"] / total, 2) if total else None
        v["actions"] = dict(acts)
        v["calibration_error"] = round(sum(calib[t]) / len(calib[t]), 1) if calib[t] else None
    for p in (comms_dir(date) / "tickets").glob("TKT-*.json"):
        tk = load_json(p)
        teams[tk["to_team"]]["tickets_received"] = teams[tk["to_team"]].get("tickets_received", 0) + 1
        teams[tk["from_team"]]["tickets_sent"] = teams[tk["from_team"]].get("tickets_sent", 0) + 1
    agents = defaultdict(Counter)
    for rec in read_jsonl(root() / "docs" / "log" / "all" / f"{date}.jsonl"):
        agents[rec["agent"]][rec["event"]] += 1
        if rec["level"] in ("warn", "error"):
            agents[rec["agent"]][rec["level"]] += 1
    checks = {p.stem: (load_json(p) or {}).get("score") for p in (comms_dir(date) / "checks").glob("GA-*.json")}
    run = load_json(root() / "state" / "run.json", {}) or {}
    dur = None
    if run.get("date") == date and run.get("finished_at"):
        dur = round((datetime.fromisoformat(run["finished_at"]) -
                     datetime.fromisoformat(run["started_at"])).total_seconds() / 60, 1)
    decisions = read_jsonl(comms_dir(date) / "decisions.jsonl")
    res = {"date": date, "run": {"duration_min": dur, "status": run.get("status")},
           "teams": dict(teams), "agents": {a: dict(c) for a, c in agents.items()},
           "ga_checks": checks, "decisions": len(decisions)}
    save_json(root() / "docs" / "log" / "metrics" / f"{date}.json", res)
    return res


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    res = collect_metrics(a.date)
    print(json.dumps({k: res[k] for k in ("date", "run", "ga_checks", "decisions")}, ensure_ascii=False))
    for t, v in sorted(res["teams"].items()):
        print(f"{t}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
