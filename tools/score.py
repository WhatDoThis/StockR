"""의사결정 판정식 계산기 (docs/main/03_의사결정판정식.md 의 정본 구현).

총점 = Σ(가중치 × 점수) / 10   → 0~100
  - 가중치 합 = 100, 점수 = 0~10
  - knockout_below: 해당 항목 점수가 기준 미만이면 총점과 무관하게 기각
판정: 총점 ≥ 75 채택 / 60~74.9 조건부 / < 60 기각
동점: 가중치가 가장 큰 항목 점수 → 다음 항목 순으로 비교

사용:
  python tools/score.py spec.json                 # 표 출력
  python tools/score.py spec.json --record        # comms/<날짜>/decisions.jsonl 에 기록
  python tools/score.py spec.json --json          # JSON 출력
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import append_jsonl, comms_dir, load_json, now_kst, utf8_console

DEFAULT_BANDS = {"adopt": 75.0, "conditional": 60.0}


class SpecError(ValueError):
    pass


def _validate(spec: dict) -> list[str]:
    warnings: list[str] = []
    crit = spec.get("criteria") or []
    opts = spec.get("options") or []
    if not 3 <= len(crit) <= 7:
        if len(crit) < 2:
            raise SpecError("판별 항목은 최소 2개(권장 3~7개)")
        warnings.append(f"판별 항목 {len(crit)}개: 권장 3~7개")
    total_w = sum(float(c.get("weight", 0)) for c in crit)
    if abs(total_w - 100) > 1e-6:
        raise SpecError(f"가중치 합 = {total_w}, 100 이어야 함")
    if len(opts) < 2:
        raise SpecError("후보안은 최소 2개(권장 3개 이상)")
    if len(opts) < 3:
        warnings.append("후보안 2개: 3개 이상 권장, 2개인 사유를 기록할 것")
    ids = [c["id"] for c in crit]
    for o in opts:
        sc = o.get("scores", {})
        for cid in ids:
            if cid not in sc:
                raise SpecError(f"후보 {o.get('id')}: 항목 '{cid}' 점수 없음")
            v = sc[cid]
            if not isinstance(v, (int, float)) or not 0 <= v <= 10:
                raise SpecError(f"후보 {o.get('id')}: 항목 '{cid}' 점수 {v} (0~10 범위)")
    return warnings


def score_one(criteria: list[dict], scores: dict, bands: dict | None = None) -> dict:
    """후보 1건 채점 (후보 수 제한 없음: 종목 순위 등 대량 채점용)."""
    bands = {**DEFAULT_BANDS, **(bands or {})}
    breakdown = {c["id"]: round(float(c["weight"]) * float(scores[c["id"]]) / 10, 2) for c in criteria}
    total = round(sum(breakdown.values()), 2)
    knocked = [c["id"] for c in criteria
               if c.get("knockout_below") is not None and scores[c["id"]] < c["knockout_below"]]
    if knocked:
        verdict = "기각"
    elif total >= bands["adopt"]:
        verdict = "채택"
    elif total >= bands["conditional"]:
        verdict = "조건부"
    else:
        verdict = "기각"
    return {"total": total, "verdict": verdict, "knocked_out": bool(knocked),
            "knockout_items": knocked, "breakdown": breakdown}


def evaluate(spec: dict) -> dict:
    warnings = _validate(spec)
    bands = {**DEFAULT_BANDS, **(spec.get("bands") or {})}
    crit = spec["criteria"]
    order = sorted(crit, key=lambda c: -float(c["weight"]))
    results = []
    for o in spec["options"]:
        one = score_one(crit, o["scores"], bands)
        results.append({"id": o["id"], "name": o.get("name", o["id"]), **one,
                        "notes": o.get("notes", "")})
    results.sort(key=lambda r: (
        r["knocked_out"], -r["total"],
        *[-next(o for o in spec["options"] if o["id"] == r["id"])["scores"][c["id"]] for c in order],
    ))
    eligible = [r for r in results if r["verdict"] != "기각"]
    return {
        "decision_id": spec.get("decision_id", ""),
        "title": spec.get("title", ""),
        "gate": spec.get("gate", ""),
        "decided_by": spec.get("decided_by", "main"),
        "criteria": crit,
        "bands": bands,
        "results": results,
        "selected": eligible[0]["id"] if eligible else None,
        "warnings": warnings,
    }


def to_markdown(result: dict) -> str:
    crit = result["criteria"]
    head = "| 순위 | 후보 | " + " | ".join(f"{c['name']}({c['weight']})" for c in crit) + " | 총점 | 판정 |"
    sep = "|:---:|---|" + "---:|" * len(crit) + "---:|:---:|"
    lines = [head, sep]
    for i, r in enumerate(result["results"], 1):
        cells = " | ".join(f"{r['breakdown'][c['id']]:.1f}" for c in crit)
        mark = " ★" if r["id"] == result["selected"] else ""
        lines.append(f"| {i} | {r['name']}{mark} | {cells} | {r['total']:.1f} | {r['verdict']} |")
    sel = result["selected"] or "없음(전원 기각 → 후보 재수립)"
    lines.append("")
    lines.append(f"- 선택: {sel}")
    for w in result["warnings"]:
        lines.append(f"- 경고: {w}")
    return "\n".join(lines)


def record(result: dict, date: str | None = None) -> Path:
    path = comms_dir(date) / "decisions.jsonl"
    append_jsonl(path, {"ts": now_kst().isoformat(timespec="seconds"), **result})
    return path


def main(argv=None) -> int:
    utf8_console()
    ap = argparse.ArgumentParser(description="의사결정 판정식 계산")
    ap.add_argument("spec")
    ap.add_argument("--record", action="store_true", help="comms/<날짜>/decisions.jsonl 에 기록")
    ap.add_argument("--date")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    spec = load_json(Path(a.spec))
    if spec is None:
        print(f"파일 없음: {a.spec}", file=sys.stderr)
        return 2
    try:
        res = evaluate(spec)
    except SpecError as e:
        print(f"판정식 입력 오류: {e}", file=sys.stderr)
        return 2
    if a.record:
        record(res, a.date)
    if a.json:
        import json
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(to_markdown(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
