"""상황판(comms/<날짜>/board.md): 메인(대표이사)의 결재 게이트 현황. 상태 주입 훅이 읽음.

사용: python tools/board.py --gate G2 --status 통과 --note "통과 41 / 보완 6 / 탈락 9"
상태: 대기, 진행, 통과, 재작업, 보류, 실패
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import comms_dir, now_kst, utf8_console

GATES = [
    ("G0", "준비·폴링", "폴러 수집 완료, 수집 기간 확정"),
    ("G1", "수집 판정", "6개 팀 결과 접수, 커버리지 확인"),
    ("G2", "검증 판정", "신뢰도 종합, 보완 티켓 처리"),
    ("G3", "분류 판정", "테마 확정, 분류 충돌 해소"),
    ("G4", "후보 판정", "종목 순위, 교차검토 반영"),
    ("G5", "보고 결재", "보고서 + 총무부 점검 통과"),
    ("G6", "배포·정리", "색인 갱신, 로그·지표 마감"),
]
STATUSES = {"대기", "진행", "통과", "재작업", "보류", "실패"}


def _path(date):
    return comms_dir(date) / "board.md"


def create(date, state: dict) -> Path:
    rows = "\n".join(f"| {g} | {n} | 대기 | {c} | - |" for g, n, c in GATES)
    text = f"""# 상황판 {date}

| 항목 | 내용 |
|---|---|
| 실행 ID | `{state['run_id']}` |
| 수집 기간 | {state['window_start']} ~ {state['window_end']} |
| 시작 | {state['started_at']} |

## 게이트

| 게이트 | 단계 | 상태 | 기준 | 메모 |
|---|---|:---:|---|---|
{rows}

## 결정 기록

- 상세: `comms/{date}/decisions.jsonl`
"""
    p = _path(date)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def set_gate(gate: str, status: str, note: str = "", date=None) -> None:
    if status not in STATUSES:
        raise ValueError(f"상태 오류: {status} (허용: {sorted(STATUSES)})")
    p = _path(date)
    text = p.read_text(encoding="utf-8")
    stamp = now_kst().strftime("%H:%M")
    note = note.replace("|", "/")
    pat = re.compile(rf"^\| {gate} \| ([^|]+)\| [^|]+ \| ([^|]+)\| [^\n]*$", re.M)
    if not pat.search(text):
        raise ValueError(f"게이트 없음: {gate}")
    text = pat.sub(lambda m: f"| {gate} | {m.group(1)}| {status} | {m.group(2)}| {stamp} {note} |", text)
    p.write_text(text, encoding="utf-8")


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", required=True)
    ap.add_argument("--status", required=True)
    ap.add_argument("--note", default="")
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    try:
        set_gate(a.gate, a.status, a.note, a.date)
    except (ValueError, FileNotFoundError) as e:
        print(f"상황판 오류: {e}", file=sys.stderr)
        return 2
    print(f"{a.gate} → {a.status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
