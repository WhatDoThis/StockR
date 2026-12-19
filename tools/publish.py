"""배포(G6): 종목순위 → 추천종목.json 확정 + 05_최종보고서/README.md 일자별 색인 갱신.

메인이 G5 결재 후 실행. --exclude 로 메인 결정에 따른 제외 종목 지정 가능.
사용: python tools/publish.py [--date D] [--exclude 005930 ...]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import STAGES, load_json, now_kst, root, save_json, stage_dir, today, utf8_console

DISCLAIMER = ("본 자료는 공개 정보를 자동 분석한 투자 참고용 정보이며 투자 권유가 아닙니다. "
              "매매 판단과 책임은 이용자 본인에게 있으며, 본 시스템은 매매를 실행하지 않습니다.")


def _slim(r):
    return {"ticker": r["ticker"], "name": r["name"], "market": r["market"], "total": r["total"],
            "verdict": r["verdict"], "scores": r["scores"], "teams": r["teams"],
            "theme_ids": r["theme_ids"], "item_ids": r["valid_item_ids"], "risks": r["risks"],
            "invalidation": [x for x in r["invalidation"] if x]}


def publish(date=None, exclude=()) -> dict:
    date = date or today()
    rk = load_json(stage_dir("link", date) / "종목순위.json")
    if rk is None:
        raise FileNotFoundError("종목순위.json 없음 → tools/rank.py 먼저 실행")
    by = {r["ticker"]: r for r in rk["ranked"]}
    top = [_slim(by[t]) for t in rk["top"] if t not in exclude]
    watch = [_slim(by[t]) for t in rk["watch"] if t not in exclude]
    picks = {"date": date, "published_at": now_kst().isoformat(timespec="seconds"),
             "top": top, "watch": watch, "excluded_by_main": list(exclude), "disclaimer": DISCLAIMER}
    save_json(stage_dir("report", date) / "추천종목.json", picks)
    build_index()
    return picks


def build_index() -> Path:
    base = root() / STAGES["report"]
    rows = []
    for p in sorted(base.glob("*/추천종목.json"), reverse=True):
        d = p.parent.name
        pk = load_json(p)
        names = ", ".join(f"{x['name']}({x['total']:.0f})" for x in pk["top"]) or "추천 없음"
        perf = root() / STAGES["track"] / d / "성과.md"
        rep_link = f"[보고서]({d}/추천보고서.md)" if (p.parent / "추천보고서.md").exists() else "-"
        perf_link = f"[성과](../{STAGES['track']}/{d}/성과.md)" if perf.exists() else "-"
        rows.append(f"| {d} | {names} | {len(pk['watch'])} | {rep_link} | {perf_link} |")
    text = "\n".join([
        "<!-- doclint:off -->",
        "# 일자별 추천 보고서 색인",
        "",
        "> 자동 생성 (`tools/publish.py`). 최신 일자가 위. 투자 참고용 정보이며 투자 권유 아님",
        "",
        "| 일자 | 추천 종목(점수) | 관심 수 | 보고서 | 사후검증 |",
        "|---|---|---:|:---:|:---:|",
        *(rows or ["| - | 아직 발행된 보고서 없음 | - | - | - |"]),
        "",
    ])
    out = base / "README.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return out


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--index-only", action="store_true")
    a = ap.parse_args(argv)
    if a.index_only:
        print(f"색인 갱신: {build_index()}")
        return 0
    try:
        pk = publish(a.date, a.exclude)
    except FileNotFoundError as e:
        print(f"배포 오류: {e}", file=sys.stderr)
        return 2
    print(f"배포 완료 {pk['date']}: 추천 {len(pk['top'])} / 관심 {len(pk['watch'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
