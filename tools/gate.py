"""게이트 판정 단축 도구 (메인 전용): 표준 항목으로 판정식 계산 → 결정 기록 → 상황판 → 로그.

표준 항목 (config/runtime.json gate_criteria): 완결성 35(탈락<5), 품질 35(탈락<5), 시간 여유 15, 위험 15
후보안: pass(통과), rework(재작업), partial(부분 진행), stop(중단) 중 3개 이상

사용:
  python tools/gate.py G2 --opt pass=8,7,8,7 --opt rework=9,9,4,8 --opt partial=6,7,9,6 --note "통과 41 / 보완 6"
  (점수 순서: 완결성, 품질, 시간 여유, 위험 / 각 0~10)
출력: 판정표 + 선택안. 선택안에 따라 상황판 상태 자동 갱신
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import board, log, score
from tools.common import load_json, root, today, utf8_console


def build_spec(gate: str, opts: dict[str, list[float]], date: str, note: str = "") -> dict:
    rt = load_json(root() / "config" / "runtime.json")
    crit = rt["gate_criteria"]
    names = rt["gate_options"]
    options = []
    for oid, vals in opts.items():
        if oid not in names:
            raise score.SpecError(f"후보안 ID 오류: {oid} (허용: {list(names)})")
        if len(vals) != len(crit):
            raise score.SpecError(f"{oid}: 점수 {len(crit)}개 필요 (완결성, 품질, 시간 여유, 위험)")
        options.append({"id": oid, "name": names[oid]["name"],
                        "scores": {c["id"]: v for c, v in zip(crit, vals)}})
    if len(options) < 3:
        raise score.SpecError("게이트 후보안은 3개 이상")
    return {"decision_id": f"{gate}-{date}", "title": f"{gate} 게이트 판정", "gate": gate,
            "decided_by": "main", "criteria": crit, "options": options, "note": note}


def decide(gate: str, opts: dict[str, list[float]], date: str | None = None, note: str = "") -> dict:
    date = date or today()
    spec = build_spec(gate, opts, date, note)
    res = score.evaluate(spec)
    res["note"] = note
    score.record(res, date)
    rt = load_json(root() / "config" / "runtime.json")
    sel = res["selected"]
    status = rt["gate_options"][sel]["board"] if sel else "보류"
    total = next((r["total"] for r in res["results"] if r["id"] == sel), None)
    label = f"{rt['gate_options'][sel]['name']} {total:.0f}점" if sel else "전원 기각"
    try:
        board.set_gate(gate, status, f"{label}. {note}".strip(), date=date)
    except (FileNotFoundError, ValueError):
        pass
    log.write("main", "gate", f"{gate} → {label}", date=date, metrics={"selected": sel, "total": total})
    return res


def _parse_opt(s: str) -> tuple[str, list[float]]:
    oid, _, vals = s.partition("=")
    return oid.strip(), [float(v) for v in vals.split(",")]


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("gate")
    ap.add_argument("--opt", action="append", required=True)
    ap.add_argument("--note", default="")
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    try:
        res = decide(a.gate, dict(_parse_opt(o) for o in a.opt), a.date, a.note)
    except (score.SpecError, ValueError) as e:
        print(f"게이트 판정 오류: {e}", file=sys.stderr)
        return 2
    print(score.to_markdown(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
