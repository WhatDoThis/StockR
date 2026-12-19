"""과거 패턴 기대 수익률 (D-12): 테마 바스켓의 당일 등락 구간이 같았던 과거 날 → 이후 수익률 분포.

방법
  1) 테마 바스켓 = 그 테마에 연결된 후보 + 선례 사전 대표주 (quotes.json 의 members), 동일 가중
  2) 바스켓 일간 등락률(종목 평균)과 상승 비율을 과거 5년 일봉으로 계산
  3) 오늘(마지막 거래일) 바스켓 등락률이 속한 구간(BUCKETS)을 정함
  4) 과거에 같은 구간이었던 날들의 이후 1·5·20거래일 수익률(종가 기준) 분포
     = 조건부 기대 수익률 (중앙값·평균·상승 확률·25/75 백분위, 표본 수)
  5) 비교 기준: 조건 없이 모든 날의 이후 수익률 (평소)
  6) 종목별: 같은 조건(소속 테마 바스켓 구간)에서 그 종목 자체의 이후 수익률

한계 (보고서에 명시)
  - 가격 이벤트 기준이라 뉴스 원인을 구분하지 못함, 표본 20 미만은 low_sample
  - 종가 → 종가 기준 (다음 날 시가 진입과 다름), 겹치는 기간 표본이라 독립 표본 아님
  - 과거 통계이며 미래 수익을 보장하지 않음

사용: python tools/pattern.py [--date D] [--years 5]
입력: 04_종목연결/<날짜>/quotes.json (members), LNK-1~5.json (후보)
결과: 04_종목연결/<날짜>/pattern.json, 시세 캐시 state/history/<심볼>.json (하루 1회 갱신)
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import urllib.request
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import load_json, now_kst, root, save_json, stage_dir, utf8_console
from tools.poller import _get, quote_rows

HORIZONS = (1, 5, 20)
MIN_SAMPLE = 20


def bucket_of(r: float) -> str:
    if r >= 6:
        return "≥6"
    if r >= 3:
        return "3~6"
    if r >= 1:
        return "1~3"
    if r > -1:
        return "-1~1"
    if r > -3:
        return "-3~-1"
    if r > -6:
        return "-6~-3"
    return "≤-6"


def _daily(closes: dict) -> dict:
    ds = sorted(closes)
    return {d: (closes[d] / closes[p] - 1) * 100 for p, d in zip(ds, ds[1:]) if closes[p]}


def basket_daily(hist: dict) -> dict:
    """{날짜: {ret: 평균 등락률 %, breadth: 상승 비율, n: 종목 수}} (종목 절반 이상 데이터 있는 날만)."""
    per: dict[str, list[float]] = {}
    for closes in hist.values():
        for d, r in _daily(closes).items():
            per.setdefault(d, []).append(r)
    need = max(1, (len(hist) + 1) // 2)
    return {d: {"ret": sum(rs) / len(rs), "breadth": sum(1 for r in rs if r > 0) / len(rs), "n": len(rs)}
            for d, rs in sorted(per.items()) if len(rs) >= need}


def forward_returns(hist: dict, h: int) -> dict:
    """{날짜: h 거래일 뒤 종가 수익률 % (종목 평균)}."""
    per: dict[str, list[float]] = {}
    for closes in hist.values():
        ds = sorted(closes)
        for i in range(len(ds) - h):
            if closes[ds[i]]:
                per.setdefault(ds[i], []).append((closes[ds[i + h]] / closes[ds[i]] - 1) * 100)
    return {d: sum(v) / len(v) for d, v in per.items()}


def _pct(vals: list[float], q: float) -> float:
    k = (len(vals) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def conditional_stats(basket: dict, fwd: dict, bucket: str | None) -> dict:
    vals = sorted(fwd[d] for d in fwd if d in basket and (bucket is None or bucket_of(basket[d]["ret"]) == bucket))
    if not vals:
        return {"n": 0, "low_sample": True}
    return {"n": len(vals), "mean": round(statistics.fmean(vals), 2), "median": round(statistics.median(vals), 2),
            "p25": round(_pct(vals, 0.25), 2), "p75": round(_pct(vals, 0.75), 2),
            "up_ratio": round(sum(1 for v in vals if v > 0) / len(vals), 2), "low_sample": len(vals) < MIN_SAMPLE}


def analyze(hist: dict, members: dict, cands: list[dict], horizons=HORIZONS) -> dict:
    themes = {}
    for tid, syms in members.items():
        sub = {s: hist[s] for s in dict.fromkeys(syms) if hist.get(s)}
        basket = basket_daily(sub)
        if not basket:
            continue
        last = max(basket)
        b = bucket_of(basket[last]["ret"])
        cond, base = {}, {}
        for h in horizons:
            fwd = forward_returns(sub, h)
            cond[str(h)] = conditional_stats(basket, fwd, b)
            base[str(h)] = conditional_stats(basket, fwd, None)
        themes[tid] = {"members": list(sub), "last_date": last, "today_ret": round(basket[last]["ret"], 2),
                       "today_breadth": round(basket[last]["breadth"], 2), "today_bucket": b,
                       "history_days": len(basket), "cond": cond, "base": base, "_basket": basket}
    stocks = {}
    for c in cands:
        own = [t for t in c.get("theme_ids", []) if t in themes]
        sym = c["symbol"]
        if not own or not hist.get(sym):
            continue
        tid = max(own, key=lambda t: len(themes[t]["members"]))
        th = themes[tid]
        fwds = {h: forward_returns({sym: hist[sym]}, h) for h in horizons}
        stocks[c["ticker"]] = {"symbol": sym, "theme_id": tid, "bucket": th["today_bucket"],
                               "cond": {str(h): conditional_stats(th["_basket"], fwds[h], th["today_bucket"]) for h in horizons},
                               "base": {str(h): conditional_stats(th["_basket"], fwds[h], None) for h in horizons}}
    for th in themes.values():
        th.pop("_basket")
    return {"method": "D-12 가격 이벤트 조건부 (테마 바스켓 당일 등락 구간 → 이후 종가 수익률)",
            "horizons": list(horizons), "min_sample": MIN_SAMPLE, "themes": themes, "stocks": stocks}


def fetch_history(sym: str, cfg: dict, years: int, today: str) -> dict:
    cache = root() / "state" / "history" / f"{sym}.json"
    c = load_json(cache, {}) or {}
    if c.get("fetched") == today and c.get("years") == years:
        return c["closes"]
    url = cfg["market"]["url"].replace("range=10d", f"range={years}y").format(symbol=urllib.request.quote(sym))
    res = json.loads(_get(url, cfg["user_agent"], 30))["chart"]["result"][0]
    closes = dict(quote_rows(res))
    save_json(cache, {"fetched": today, "years": years, "closes": closes})
    return closes


def main(argv=None) -> int:
    from tools.quotes import symbol_of
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=now_kst().strftime("%Y-%m-%d"))
    ap.add_argument("--years", type=int, default=5)
    a = ap.parse_args(argv)
    cfg = load_json(root() / "config" / "sources.json")
    d = stage_dir("link", a.date)
    members = (load_json(d / "quotes.json", {}) or {}).get("members", {})
    cands = []
    for team in range(1, 6):
        for c in load_json(d / f"LNK-{team}.json", {"candidates": []}).get("candidates", []):
            cands.append({"ticker": c["ticker"], "symbol": symbol_of(c), "theme_ids": c.get("theme_ids", [])})
    syms = {s for v in members.values() for s in v} | {c["symbol"] for c in cands}
    hist, fail = {}, []
    today = now_kst().strftime("%Y-%m-%d")
    for s in sorted(syms):
        try:
            hist[s] = fetch_history(s, cfg, a.years, today)
        except Exception as e:  # noqa: BLE001
            fail.append(f"{s}:{type(e).__name__}")
    res = analyze(hist, members, cands)
    res.update({"date": a.date, "failed": fail})
    save_json(d / "pattern.json", res)
    for tid, t in res["themes"].items():
        c5, b5 = t["cond"]["5"], t["base"]["5"]
        warn = " (표본 부족)" if c5.get("low_sample") else ""
        print(f"[{tid}] {len(t['members'])}종목 | 당일 {t['today_ret']:+.2f}% (구간 {t['today_bucket']}) | "
              f"과거 같은 구간 → 5일 중앙 {c5.get('median', 0):+.2f}% 상승 {c5.get('up_ratio', 0):.0%} n={c5['n']}{warn} | "
              f"평소 5일 중앙 {b5.get('median', 0):+.2f}%")
    print(f"-- 테마 {len(res['themes'])}, 종목 {len(res['stocks'])}, 조회 실패 {len(fail)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
