"""배포(G6): 종목순위 → 추천종목.json 확정 + 05_최종보고서/README.md 일자별 색인 갱신.

메인이 G5 결재 후 실행. --exclude 로 메인 결정에 따른 제외 종목 지정 가능.
보고서 메타 표 '발행' 칸을 실제 시각·점검·결재 결과로 자동 확정 (--stamp-only: 휴장일용).
사용: python tools/publish.py [--date D] [--exclude 005930 ...]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import STAGES, comms_dir, load_json, now_kst, root, save_json, stage_dir, today, utf8_console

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


def _hm(iso: str | None) -> str | None:
    return iso[11:16] if iso and len(iso) >= 16 else None


def stamp_report(date=None) -> str | None:
    """보고서 메타 표 '발행' 칸을 실제 시작·발행 시각, 총무부 점수, G5 판정으로 덮어씀 (G6, 결재 후).

    편집실은 결재 전에 보고서를 쓰므로 이 칸은 메인이 결재 후 확정해야 한다 (2026-12-23 결정).
    """
    date = date or today()
    rep = stage_dir("report", date) / "추천보고서.md"
    if not rep.exists():
        return None
    rt = load_json(root() / "config" / "runtime.json", {}) or {}
    sched, deadline = rt.get("schedule", "06:50"), rt.get("deadline", "08:00")
    run = load_json(root() / "state" / "run.json", {}) or {}
    start = _hm(run.get("started_at")) if run.get("date") == date else None
    picks = load_json(stage_dir("report", date) / "추천종목.json", {}) or {}
    pub = _hm(picks.get("published_at")) or now_kst().strftime("%H:%M")

    def _min(hm):
        h, m = hm.split(":")
        return int(h) * 60 + int(m)

    if start is None:
        when = f"{pub} 발행 (시작 기록 없음)"
    elif _min(start) > _min(sched) + 15:
        late = f", {deadline} 마감 초과" if _min(pub) > _min(deadline) else ""
        when = f"{pub} 발행 (지연 시작 {start}, 예약 {sched}{late})"
    else:
        when = f"{pub} 발행 ({start} 시작)"

    ga = load_json(comms_dir(date) / "checks" / "GA-report.json")
    ga_txt = f"총무부 점검 {ga['score']:g}점" if ga and ga.get("score") is not None else "총무부 점검 기록 없음"

    g5 = None
    dec = comms_dir(date) / "decisions.jsonl"
    if dec.exists():
        for line in dec.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                if d.get("gate") == "G5":
                    g5 = d
    g5_txt = "G5 결재 기록 없음"
    if g5:
        sel = next((r for r in g5.get("results", []) if r.get("id") == g5.get("selected")), None)
        if sel:
            g5_txt = f"G5 결재 {sel.get('name', sel['id'])} {sel['total']:g}점"

    row = f"| 발행 | {when}. {ga_txt}, {g5_txt} |"
    lines = rep.read_text(encoding="utf-8").split("\n")
    for i, ln in enumerate(lines):
        if ln.startswith("| 발행 |"):
            lines[i] = row
            break
    else:
        return None
    rep.write_text("\n".join(lines), encoding="utf-8")
    return row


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
    ap.add_argument("--stamp-only", action="store_true", help="종목순위 없는 날(휴장일): 발행 칸만 갱신")
    a = ap.parse_args(argv)
    if a.stamp_only:
        print(f"발행 칸: {stamp_report(a.date) or '보고서·발행 칸 없음'}")
        return 0
    if a.index_only:
        print(f"색인 갱신: {build_index()}")
        return 0
    try:
        pk = publish(a.date, a.exclude)
    except FileNotFoundError as e:
        print(f"배포 오류: {e}", file=sys.stderr)
        return 2
    print(f"배포 완료 {pk['date']}: 추천 {len(pk['top'])} / 관심 {len(pk['watch'])}")
    print(f"발행 칸: {stamp_report(pk['date']) or '보고서·발행 칸 없음 (편집 결과 확인 필요)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
