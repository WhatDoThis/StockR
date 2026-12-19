"""후보 종목 시세 일괄 조회 (연결 단계 후, 교차검토 전).

사용: python tools/quotes.py [--date D]
입력: 04_종목연결/<날짜>/LNK-1~5.json 의 candidates (ticker, market)
      + ANA-3 연상 테마의 playbook_id → config/theme_playbook.json 대표주 (시장 인식 비교용)
결과: 04_종목연결/<날짜>/quotes.json
  - quotes: 종가·1일·5일 등락률·거래량 배수·거래대금(억원)·야후 종목명(코드 확인용)
  - themes: 테마별 동반 상승 (종목 수, 평균 1일·5일 등락률, 1일 상승 종목 비율)
    → 시장이 실제로 그 테마를 사고 있는지의 근거 (LNK 채점 recognition·market, LNK-6·7 점검)
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import load_json, now_kst, root, save_json, stage_dir, utf8_console
from tools.poller import _get, quote_rows

SUFFIX = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}


def symbol_of(c):
    return c["ticker"] + SUFFIX.get(c.get("market", "KOSPI"), ".KS")


def summarize(rows, volumes):
    if not rows:
        return None
    closes = [c for _, c in rows]
    out = {"date": rows[-1][0], "close": closes[-1]}
    if volumes and volumes[-1]:
        out["turnover_eok"] = round(closes[-1] * volumes[-1] / 1e8, 2)
    out["chg_1d"] = round((closes[-1] / closes[-2] - 1) * 100, 2) if len(closes) >= 2 else None
    out["chg_5d"] = round((closes[-1] / closes[-5] - 1) * 100, 2) if len(closes) >= 5 else None
    vols = [v for v in volumes if v]
    if len(vols) >= 2:
        base = sum(vols[:-1]) / len(vols[:-1])
        out["vol_ratio"] = round(vols[-1] / base, 2) if base else None
    return out


def theme_stats(quotes, members):
    """테마별 동반 상승. members = {테마ID: [심볼…]}, 조회 실패 종목은 제외."""
    out = {}
    for tid, syms in members.items():
        ok = [quotes[s] for s in dict.fromkeys(syms) if s in quotes and quotes[s].get("chg_1d") is not None]
        if not ok:
            continue
        d1 = [q["chg_1d"] for q in ok]
        d5 = [q["chg_5d"] for q in ok if q.get("chg_5d") is not None]
        out[tid] = {"n": len(ok), "avg_1d": round(sum(d1) / len(d1), 2),
                    "avg_5d": round(sum(d5) / len(d5), 2) if d5 else None,
                    "breadth_1d": round(sum(1 for x in d1 if x > 0) / len(d1), 2)}
    return out


def fetch(sym, cfg):
    url = cfg["market"]["url"].format(symbol=urllib.request.quote(sym))
    res = json.loads(_get(url, cfg["user_agent"], cfg["timeout_s"]))["chart"]["result"][0]
    rows = quote_rows(res)
    vol = [v for v in (res["indicators"]["quote"][0].get("volume") or []) if v is not None]
    s = summarize(rows, vol[-len(rows):]) or {}
    meta = res.get("meta") or {}
    s["yahoo_name"] = meta.get("longName") or meta.get("shortName") or ""
    return s


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=now_kst().strftime("%Y-%m-%d"))
    a = ap.parse_args()
    cfg = load_json(root() / "config" / "sources.json")
    d = stage_dir("link", a.date)
    targets, members = {}, {}  # 심볼 → 이름, 테마 → 심볼들
    for team in range(1, 6):
        for c in load_json(d / f"LNK-{team}.json", {"candidates": []}).get("candidates", []):
            sym = symbol_of(c)
            targets.setdefault(sym, c["name"])
            for tid in c.get("theme_ids", []):
                members.setdefault(tid, []).append(sym)
    pb = {e["id"]: e for e in (load_json(root() / "config" / "theme_playbook.json", {"entries": []}) or {})["entries"]}
    for th in (load_json(stage_dir("analyze", a.date) / "ANA-3.json", {}) or {}).get("themes", []):
        for ld in pb.get(th.get("playbook_id") or "", {}).get("leaders", []):
            sym = symbol_of(ld)
            targets.setdefault(sym, ld["name"])
            members.setdefault(th["theme_id"], []).append(sym)
    out, fail = {}, []
    for sym, name in targets.items():
        try:
            out[sym] = {"name": name, **fetch(sym, cfg)}
        except Exception as e:  # noqa: BLE001
            fail.append(sym)
            out[sym] = {"name": name, "error": f"{type(e).__name__}"}
    themes = theme_stats(out, members)
    save_json(d / "quotes.json", {"date": a.date, "quotes": out, "themes": themes, "members": members, "failed": fail})
    for sym, q in out.items():
        print(f"{sym} | {q['name']} | {q.get('yahoo_name', '-')} | 종가 {q.get('close')} | 1일 {q.get('chg_1d')}% | "
              f"5일 {q.get('chg_5d')}% | 거래량 {q.get('vol_ratio')}배 | 거래대금 {q.get('turnover_eok')}억 {q.get('error', '')}")
    for tid, s in themes.items():
        print(f"[테마 {tid}] {s['n']}종목 | 평균 1일 {s['avg_1d']}% | 5일 {s['avg_5d']}% | 상승 비율 {s['breadth_1d']:.0%}")
    print(f"-- {len(out)}종목, 실패 {len(fail)}")


if __name__ == "__main__":
    main()
