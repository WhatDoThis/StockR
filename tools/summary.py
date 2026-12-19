"""보고서 말미 최종 요약표: 추천·관심 종목 | 주요 뉴스 키워드 | 관련 예상 테마 | 예상 등락 | 정보 요약.

숫자(점수·예상 등락)는 도구가 JSON 에서 그대로 만든다. 편집실은 표를 붙여 넣고 `정보 요약` 문장만 다듬을 수 있다.
  - 키워드: 연결 테마(ANA-3)의 keywords 합집합 앞 4개
  - 예상 테마: 테마명(직접/연상)
  - 예상 등락: pattern.json — 과거 같은 등락 구간 이후 5거래일 중앙값 (테마 바스켓 / 종목 자체),
    상승 확률·표본 수·평소는 종목 값 (종목 자료 없으면 테마 값)
  - 정보 요약: 연결팀 rationale 첫 문장 (팀 표시 제거, 60자)

사용: python tools/summary.py [--date D]
결과: 화면 출력 + 04_종목연결/<날짜>/요약표.md
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import load_json, now_kst, stage_dir, utf8_console

H = "5"
NOTE = ("> 예상 등락 = 과거 5년 중 테마 바스켓 당일 등락이 오늘과 같은 구간이었던 날 이후 5거래일 종가 수익률의 "
        "중앙값과 상승 확률 (표본 n, 평소 = 조건 없는 5거래일 중앙값). 과거 통계이며 미래 수익을 보장하지 않음")


def _expect(pat: dict, ticker: str, theme_ids: list[str]) -> str:
    st = pat.get("stocks", {}).get(ticker)
    th = pat.get("themes", {}).get(st["theme_id"] if st else next((t for t in theme_ids if t in pat.get("themes", {})), ""))
    if not th:
        return "자료 없음"
    c = (st or th)["cond"].get(H, {})
    if not c.get("n"):
        return "자료 없음"
    base = (st or th)["base"].get(H, {}).get("median")
    tc = th["cond"].get(H, {})
    s = f"테마 당일 {th['today_ret']:+.1f}% → 5일 중앙 테마 {tc.get('median', 0):+.1f}%"
    if st:
        s += f" / 종목 {c['median']:+.1f}%"
    s += f" (상승 {c['up_ratio']:.0%}, n={c['n']}"
    s += f", 평소 {base:+.1f}%)" if base is not None else ")"
    return s + (" 표본 부족" if c.get("low_sample") else "")


def _brief(r: dict) -> str:
    txt = re.sub(r"^\[[^\]]+\]\s*", "", (r.get("rationales") or [""])[0])
    txt = re.sub(r"^[a-z_]+:\s*", "", txt)               # 채점 항목명 제거 (impact: …)
    txt = re.split(r",\s*[a-z_]+:|(?<=[.!?。])\s|\n", txt)[0].strip()
    return (txt[:60] + "…") if len(txt) > 60 else txt


def build(date: str) -> str:
    rk = load_json(stage_dir("link", date) / "종목순위.json", {"ranked": [], "top": [], "watch": []})
    themes = {t["theme_id"]: t for t in
              (load_json(stage_dir("analyze", date) / "ANA-3.json", {}) or {}).get("themes", [])}
    pat = load_json(stage_dir("link", date) / "pattern.json", {}) or {}
    rows = {r["ticker"]: r for r in rk["ranked"]}
    lines = ["| 구분 | 종목(코드) | 주요 뉴스 키워드 | 관련 예상 테마 | 예상 등락 (과거 패턴) | 정보 요약 |",
             "|:---:|---|---|---|---|---|"]
    for label, tickers in (("추천", rk.get("top", [])), ("관심", rk.get("watch", []))):
        for t in tickers:
            r = rows.get(t)
            if not r:
                continue
            ths = [themes[x] for x in r.get("theme_ids", []) if x in themes]
            kws = list(dict.fromkeys(k for th in ths for k in th.get("keywords", [])))[:4]
            names = ", ".join(f"{th['name']}({th.get('kind', '직접')})" for th in ths) or "-"
            lines.append(f"| {label} | {r['name']}({t}) | {', '.join(kws) or '-'} | {names} | "
                         f"{_expect(pat, t, r.get('theme_ids', []))} | {_brief(r)} |")
    if len(lines) == 2:
        lines.append("| - | 오늘은 기준을 넘는 종목 없음 | - | - | - | - |")
    return "\n".join(lines) + "\n\n" + NOTE + "\n"


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=now_kst().strftime("%Y-%m-%d"))
    a = ap.parse_args(argv)
    md = build(a.date)
    (stage_dir("link", a.date) / "요약표.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
