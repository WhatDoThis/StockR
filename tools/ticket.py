"""팀 간 통신 창구: 보완 요청 티켓 (comms/<날짜>/tickets/TKT-NNN.json).

에이전트끼리는 직접 호출할 수 없음 → 티켓 작성 → 메인이 판정 후 대상 팀 재호출.

사용:
  python tools/ticket.py create --from VER --to COL-1 --type 보완_질 --items COL-1-003 --reason "단일 출처" --request "정부 보도자료 확인"
  python tools/ticket.py list [--status open] [--to COL-1]
  python tools/ticket.py close --id TKT-001 --status done --note "보완 2건"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import comms_dir, load_json, now_kst, save_json, utf8_console

TYPES = {
    "보완_질": "출처 신뢰도 보강 (1차·공식 출처 확보)",
    "보완_양": "독립 출처 수 보강",
    "최신화": "최신 업데이트·후속 보도 확인",
    "맥락": "배경·수치·당사자 입장 등 맥락 보강",
    "재분류": "분석본부 재분류 요청",
    "재검토": "연결본부 종목 재검토 요청",
    "시정": "총무부 체크리스트 미충족 시정",
    "규칙": "전략기획실 규칙·하네스 변경 제안",
}
STATUSES = {"open", "done", "rejected", "expired"}


def _dir(date):
    return comms_dir(date) / "tickets"


def create(from_team, to_team, type_, item_ids, reason, request, date=None, round_=1, priority="보통") -> dict:
    if type_ not in TYPES:
        raise ValueError(f"티켓 유형 오류: {type_} (허용: {list(TYPES)})")
    d = _dir(date)
    d.mkdir(parents=True, exist_ok=True)
    n = len(list(d.glob("TKT-*.json"))) + 1
    t = {"id": f"TKT-{n:03d}", "from_team": from_team, "to_team": to_team, "type": type_,
         "item_ids": list(item_ids), "reason": reason, "request": request, "round": round_,
         "priority": priority, "status": "open",
         "created_at": now_kst().isoformat(timespec="seconds"), "closed_at": None, "note": ""}
    save_json(d / f"{t['id']}.json", t)
    return t


def list_(date=None, status=None, to_team=None) -> list[dict]:
    out = []
    for p in sorted(_dir(date).glob("TKT-*.json")):
        t = load_json(p)
        if status and t["status"] != status:
            continue
        if to_team and t["to_team"] != to_team:
            continue
        out.append(t)
    return out


def close(tid, status="done", note="", date=None) -> dict:
    if status not in STATUSES:
        raise ValueError(f"상태 오류: {status}")
    p = _dir(date) / f"{tid}.json"
    t = load_json(p)
    if t is None:
        raise ValueError(f"티켓 없음: {tid}")
    t.update(status=status, note=note, closed_at=now_kst().isoformat(timespec="seconds"))
    save_json(p, t)
    return t


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("--from", dest="from_team", required=True)
    c.add_argument("--to", dest="to_team", required=True)
    c.add_argument("--type", required=True)
    c.add_argument("--items", nargs="*", default=[])
    c.add_argument("--reason", required=True)
    c.add_argument("--request", required=True)
    c.add_argument("--round", type=int, default=1)
    c.add_argument("--priority", default="보통")
    c.add_argument("--date")
    ls = sub.add_parser("list")
    ls.add_argument("--status")
    ls.add_argument("--to")
    ls.add_argument("--date")
    cl = sub.add_parser("close")
    cl.add_argument("--id", required=True)
    cl.add_argument("--status", default="done")
    cl.add_argument("--note", default="")
    cl.add_argument("--date")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "create":
            r = create(a.from_team, a.to_team, a.type, a.items, a.reason, a.request, a.date, a.round, a.priority)
        elif a.cmd == "list":
            r = list_(a.date, a.status, a.to)
        else:
            r = close(a.id, a.status, a.note, a.date)
    except ValueError as e:
        print(f"티켓 오류: {e}", file=sys.stderr)
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
