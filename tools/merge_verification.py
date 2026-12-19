"""검증 종합: 3개 관점 점수 → 신뢰도 → 조치(pass/supplement/drop) + 보완 티켓 자동 발행.

신뢰도 = Σ(관점 가중치 × 점수) / 100        (config/scoring.json → verification.weights)
조치:
  - 반증 플래그(contradicted/fabricated) → drop
  - 신뢰도 ≥ pass(70)                  → pass
  - 신뢰도 ≥ supplement(50), round < max → supplement (수집팀에 티켓)
  - 그 외                               → drop
메인 결정: comms/<날짜>/overrides.json {"항목ID": {"action": "drop|pass", "reason": "..."}} 이 최우선
결과: 02_검증결과/<날짜>/검증종합.json

사용: python tools/merge_verification.py [--date D] [--round N]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import ticket
from tools.common import comms_dir, load_json, now_kst, root, save_json, stage_dir, utf8_console


def _collected(date):
    items = {}
    for p in sorted(stage_dir("collect", date).glob("COL-*.json")):
        d = load_json(p) or {}
        team = d.get("meta", {}).get("team", p.stem)
        for it in d.get("items", []):
            items[it["id"]] = {**it, "_team": team}
    return items


def _verdicts(date, team):
    d = load_json(stage_dir("verify", date) / f"{team}.json") or {}
    latest = {}
    for v in d.get("verdicts", []):
        cur = latest.get(v["item_id"])
        if cur is None or v.get("round", 1) >= cur.get("round", 1):
            latest[v["item_id"]] = v
    return latest


def merge(date=None, round_=1) -> dict:
    cfg = load_json(root() / "config" / "scoring.json")["verification"]
    weights = cfg["weights"]
    items = _collected(date)
    overrides = load_json(comms_dir(date) / "overrides.json", {}) or {}  # 메인 결정 (사유 필수)
    vmap = {t: _verdicts(date, t) for t in weights}
    out, missing = [], {t: [] for t in weights}
    tickets_by_team: dict[str, list] = {}
    for iid, it in items.items():
        scores, flags, reasons, requests = {}, set(), [], []
        for t in weights:
            v = vmap[t].get(iid)
            if v is None:
                missing[t].append(iid)
                continue
            scores[t] = v["score"]
            flags.update(v.get("flags", []))
            reasons += [f"[{t}] {r}" for r in v.get("reasons", [])]
            if (v.get("request") or "").strip() not in ("", "없음", "-"):
                requests.append(f"[{t}] {v['request']}")
        if len(scores) < len(weights):
            action, trust = "pending", None
        else:
            trust = round(sum(weights[t] * scores[t] for t in weights) / 100, 2)
            if flags & set(cfg["knockout_flags"]):
                action = "drop"
            elif trust >= cfg["pass"]:
                action = "pass"
            elif trust >= cfg["supplement"] and round_ < cfg["max_rounds"]:
                action = "supplement"
                tickets_by_team.setdefault(it["_team"], []).append((iid, requests))
            else:
                action = "drop"
        ov = overrides.get(iid)
        if ov:
            action = ov["action"]
            flags.add("main_override")
            reasons.append(f"[메인] {ov.get('reason', '')}")
        out.append({"item_id": iid, "team": it["_team"], "title": it.get("title", ""),
                    "url": it.get("url", ""), "category": it.get("category", ""),
                    "scores": scores, "trust": trust, "action": action,
                    "flags": sorted(flags), "reasons": reasons, "round": round_})
    issued = []
    for team, lst in tickets_by_team.items():
        req = "; ".join(sorted({r for _, rs in lst for r in rs})) or "독립·공식 출처로 보강"
        t = ticket.create("VER", team, "보완_질", [i for i, _ in lst],
                          f"신뢰도 {cfg['supplement']}~{cfg['pass']} 구간 {len(lst)}건", req,
                          date=date, round_=round_ + 1)
        issued.append(t["id"])
    summary = {a: sum(1 for o in out if o["action"] == a) for a in ("pass", "supplement", "drop", "pending")}
    summary["missing"] = {t: v for t, v in missing.items() if v}
    summary["tickets"] = issued
    res = {"date": date, "round": round_, "generated_at": now_kst().isoformat(timespec="seconds"),
           "weights": weights, "summary": summary, "items": out}
    save_json(stage_dir("verify", date) / "검증종합.json", res)
    return res


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--round", type=int, default=1)
    a = ap.parse_args(argv)
    res = merge(a.date, a.round)
    s = res["summary"]
    print(f"검증 종합 round {a.round}: 통과 {s['pass']} / 보완 {s['supplement']} / 탈락 {s['drop']} / 미완 {s['pending']}")
    if s["missing"]:
        print(f"누락 판정: {s['missing']}")
    if s["tickets"]:
        print(f"발행 티켓: {', '.join(s['tickets'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
