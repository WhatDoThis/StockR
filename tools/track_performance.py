"""사후검증: 지난 추천 종목의 실제 등락 추적 → 06_사후검증/<날짜>/성과.json, 성과.md

기준가 = 추천일 직전 거래일 종가 (개장 전 발행). 장 마감(15:30) 후 발행이면 추천일 종가 (2026-12-23 정정),
장중 발행은 직전 종가를 쓰되 basis 로 표시
수익률 = 최근 종가 / 기준가 - 1,   초과수익 = 수익률 - KOSPI 수익률
대상: 최근 lookback(기본 10)일 이내 보고서의 추천(top)·관심(watch) 종목

사용: python tools/track_performance.py [--date D] [--lookback 10]
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import STAGES, load_json, now_kst, root, save_json, stage_dir, today, utf8_console


MARKET_OPEN, MARKET_CLOSE = "09:00", "15:30"  # KRX 정규장 (KST)


def calc_return(closes: list[tuple[str, float]], rec_date: str, published_at: str | None = None) -> dict | None:
    """기준가: 개장 전 발행 → 직전 거래일 종가 / 장 마감 후 발행 → 추천일 종가 / 장중 발행 → 직전 종가(표시)."""
    hm = published_at[11:16] if published_at and published_at[:10] == rec_date else None
    after_close = hm is not None and hm >= MARKET_CLOSE
    if after_close:
        before = [c for c in closes if c[0] <= rec_date]
        after = [c for c in closes if c[0] > rec_date]
        basis = "추천일 종가 (장 마감 후 발행)"
    else:
        before = [c for c in closes if c[0] < rec_date]
        after = [c for c in closes if c[0] >= rec_date]
        basis = ("직전 거래일 종가 (장중 발행, 당일 시가 이후 등락 일부 포함)"
                 if hm is not None and hm >= MARKET_OPEN else "직전 거래일 종가")
    if not before or not after:
        return None
    base, last = before[-1][1], after[-1][1]
    return {"base": base, "last": last, "last_date": after[-1][0],
            "ret_pct": round((last / base - 1) * 100, 2), "days": len(after), "basis": basis}


def _yahoo_symbol(p: dict) -> str:
    return f"{p['ticker']}.{'KQ' if p.get('market') == 'KOSDAQ' else 'KS'}"


def run(date=None, lookback=10) -> dict:
    from tools.poller import fetch_quote
    date = date or today()
    cfg = load_json(root() / "config" / "sources.json")
    cfg = {**cfg, "market": {**cfg["market"], "url": cfg["market"]["url"].replace("range=10d", "range=1mo")}}
    d0 = datetime.strptime(date, "%Y-%m-%d")
    reports = []
    for p in sorted((root() / STAGES["report"]).glob("*/추천종목.json")):
        rd = p.parent.name
        try:
            dd = datetime.strptime(rd, "%Y-%m-%d")
        except ValueError:
            continue
        if d0 - timedelta(days=lookback) <= dd < d0:
            reports.append((rd, load_json(p)))
    bench = fetch_quote({"symbol": "^KS11", "name": "KOSPI"}, cfg)
    rows = []
    for rd, picks in reports:
        pub = picks.get("published_at")
        b = calc_return(bench["closes"], rd, pub)
        for grade in ("top", "watch"):
            for pk in picks.get(grade, []):
                q = fetch_quote({"symbol": _yahoo_symbol(pk), "name": pk.get("name", "")}, cfg)
                r = calc_return(q["closes"], rd, pub)
                rows.append({"rec_date": rd, "grade": "추천" if grade == "top" else "관심",
                             "ticker": pk["ticker"], "name": pk.get("name", ""), "score": pk.get("total"),
                             **(r or {"ret_pct": None}),
                             "excess_pct": round(r["ret_pct"] - b["ret_pct"], 2) if r and b else None,
                             "error": q["error"]})
    done = [r for r in rows if r.get("ret_pct") is not None and r["grade"] == "추천"]
    summary = {
        "evaluated": len(done),
        "hit_rate_pct": round(100 * sum(r["ret_pct"] > 0 for r in done) / len(done), 1) if done else None,
        "avg_ret_pct": round(sum(r["ret_pct"] for r in done) / len(done), 2) if done else None,
        "avg_excess_pct": round(sum(r["excess_pct"] for r in done if r["excess_pct"] is not None)
                                / max(1, sum(r["excess_pct"] is not None for r in done)), 2) if done else None,
    }
    res = {"date": date, "generated_at": now_kst().isoformat(timespec="seconds"), "lookback_days": lookback,
           "summary": summary, "rows": rows}
    out = stage_dir("track", date)
    save_json(out / "성과.json", res)
    (out / "성과.md").write_text(to_markdown(res), encoding="utf-8")
    return res


def _fmt(v, suffix="%"):
    return "-" if v is None else f"{v:+.2f}{suffix}"


def to_markdown(res: dict) -> str:
    s = res["summary"]
    lines = [f"# 사후검증 {res['date']}", "",
             f"- 평가 대상(추천): {s['evaluated']}건 / 적중률: {s['hit_rate_pct'] if s['hit_rate_pct'] is not None else '-'}%",
             f"- 평균 수익률: {_fmt(s['avg_ret_pct'])} / 평균 초과수익(KOSPI 대비): {_fmt(s['avg_excess_pct'])}", "",
             "| 추천일 | 등급 | 종목 | 점수 | 수익률 | 초과수익 | 경과일 | 기준가 |",
             "|---|:---:|---|---:|---:|---:|---:|---|"]
    for r in res["rows"]:
        lines.append(f"| {r['rec_date']} | {r['grade']} | {r['name']}({r['ticker']}) | {r.get('score') or '-'} | "
                     f"{_fmt(r.get('ret_pct'))} | {_fmt(r.get('excess_pct'))} | {r.get('days', '-')} | "
                     f"{r.get('basis', '-')} |")
    if not res["rows"]:
        lines.append("| - | - | 추적 대상 없음 | - | - | - | - | - |")
    lines += ["", "> 과거 성과는 미래 수익을 보장하지 않음. 투자 판단 참고용 기록"]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--lookback", type=int, default=10)
    a = ap.parse_args(argv)
    res = run(a.date, a.lookback)
    s = res["summary"]
    print(f"사후검증: 대상 {s['evaluated']}건, 적중률 {s['hit_rate_pct']}, 평균 {s['avg_ret_pct']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
