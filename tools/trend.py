"""이슈 대두 지표: 테마 선례 사전(config/theme_playbook.json)의 트리거 키워드 보도량을 며칠 치 비교.

"막 떠오르는 이슈"를 숫자로 표시해 분석본부(ana-impact)의 연상 테마 근거로 쓴다.
  - 오늘 보도 수 = 오늘 원자료(01_수집정보/<날짜>/raw/COL-*.json) 중 트리거가 제목·요약에 든 기사 수 (URL 중복 제거)
  - 직전 평균 = 이전 N일 중 원자료가 있는 날의 평균
  - 대두(rising) = 오늘 ≥ MIN_TODAY 이고 (직전 평균 0 또는 오늘 ÷ 직전 평균 ≥ RATIO)
  - 직전 원자료가 하루도 없으면 rising = None (기준 없음, 판정 보류)

사용: python tools/trend.py [--date D] [--days 5]
결과: 01_수집정보/<날짜>/raw/trend.json, 화면에 대두 이슈 목록
"""
from __future__ import annotations

import argparse
import sys
from datetime import date as _date, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import load_json, now_kst, root, save_json, stage_dir, utf8_console

MIN_TODAY = 3
RATIO = 2.0


def _raw_items(date: str) -> list[dict] | None:
    d = stage_dir("collect", date) / "raw"
    files = sorted(d.glob("COL-*.json")) if d.exists() else []
    if not files:
        return None
    seen, out = set(), []
    for p in files:
        for it in (load_json(p, {}) or {}).get("items", []):
            key = it.get("url") or it.get("title")
            if key not in seen:
                seen.add(key)
                out.append(it)
    return out


def _count(items: list[dict], triggers: list[str]) -> tuple[int, list[str]]:
    hits = []
    for it in items:
        text = f"{it.get('title', '')} {it.get('summary', '')}"
        if any(tr in text for tr in triggers):
            hits.append(it.get("raw_id") or it.get("title", "")[:40])
    return len(hits), hits


def trend(date: str, playbook: dict | None = None, days: int = 5) -> dict:
    pb = playbook or load_json(root() / "config" / "theme_playbook.json")
    today_items = _raw_items(date) or []
    prior = []
    base = _date.fromisoformat(date)
    for k in range(1, days + 1):
        items = _raw_items((base - timedelta(days=k)).isoformat())
        if items is not None:
            prior.append(items)
    out = {}
    for e in pb["entries"]:
        n, hits = _count(today_items, e["triggers"])
        if prior:
            avg = sum(_count(items, e["triggers"])[0] for items in prior) / len(prior)
            rising = n >= MIN_TODAY and (avg == 0 or n / avg >= RATIO)
        else:
            avg, rising = None, None
        out[e["id"]] = {"issue": e["issue"], "today": n, "prior_avg": avg, "rising": rising, "samples": hits[:5]}
    return {"date": date, "history_days": len(prior), "rule": f"오늘 ≥ {MIN_TODAY}건, 직전 평균 대비 ≥ {RATIO}배",
            "entries": out}


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=now_kst().strftime("%Y-%m-%d"))
    ap.add_argument("--days", type=int, default=5)
    a = ap.parse_args(argv)
    res = trend(a.date, days=a.days)
    save_json(stage_dir("collect", a.date) / "raw" / "trend.json", res)
    rows = sorted(res["entries"].items(), key=lambda kv: -kv[1]["today"])
    for pid, e in rows:
        if e["today"] == 0:
            continue
        mark = {True: "대두", False: "-", None: "기준없음"}[e["rising"]]
        avg = "-" if e["prior_avg"] is None else f"{e['prior_avg']:.1f}"
        print(f"{pid} | {e['issue']} | 오늘 {e['today']} | 직전평균 {avg} | {mark}")
    print(f"-- 비교 기간 {res['history_days']}일, 규칙: {res['rule']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
