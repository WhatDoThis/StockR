"""산출물 구조 검사 (구조 테스트). 정본 규격: docs/main/04_데이터규격.md

파일 경로로 종류를 판별:
  01_수집정보/<날짜>/COL-n.json   → collect
  02_검증결과/<날짜>/VER-n.json   → verify
  03_분석분류/<날짜>/ANA-n.json   → analyze
  04_종목연결/<날짜>/LNK-1~5.json → link,  LNK-6.json → review
  05_최종보고서/<날짜>/추천종목.json → picks
  comms/<날짜>/tickets/TKT-n.json → ticket
  comms/<날짜>/checks/GA-*.json   → checklist
그 외 파일은 검사하지 않음 (빈 오류 목록).

사용: python tools/validate.py <파일|폴더> ...   (오류 있으면 exit 1)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import load_json, utf8_console

S, N, L, D, S0 = "str", "num", "list", "dict", "str0"  # S0 = 빈 문자열 허용

META = {"agent": S, "team": S, "date": S, "round": N}
SCHEMAS = {
    "collect": {"meta": META, "items": [{
        "id": S, "title": S, "summary": S, "url": S, "source": {"name": S, "type": S},
        "published_at": S, "category": S, "keywords": L, "collector_opinion": S,
        "self_confidence": (N, 0, 10), "round": N}]},
    "verify": {"meta": META, "verdicts": [{
        "item_id": S, "score": (N, 0, 100), "reasons": L, "flags": L, "request": S0, "round": N}]},
    "analyze": {"meta": META, "themes": [{
        "theme_id": S, "name": S, "industries": L, "keywords": L, "item_ids": L,
        "direction": ("enum", "+", "-", "±"), "strength": (N, 0, 10),
        "horizon": ("enum", "단기", "중기", "장기"), "rationale": S,
        "kind?": ("enum", "직접", "연상"), "plausibility?": (N, 0, 10), "chain?": L, "playbook_id?": S0}]},
    "link": {"meta": META, "candidates": [{
        "ticker": ("re", r"^\d{6}$"), "name": S, "market": ("enum", "KOSPI", "KOSDAQ", "KONEX"),
        "theme_ids": L, "item_ids": L, "link_type": ("enum", "직접", "공급망", "간접", "피해"),
        "rationale": S, "risks": L, "invalidation": S,
        "scores": {"impact": (N, 0, 10), "biz_link": (N, 0, 10), "recognition": (N, 0, 10),
                   "timing": (N, 0, 10), "market": (N, 0, 10), "risk": (N, 0, 10)}}]},
    "screen": {"meta": META, "screens": [{
        "ticker": ("re", r"^\d{6}$"), "verdict": ("enum", "통과", "주의", "제외"), "risk_score": (N, 0, 10),
        "flags": [{"id": S, "severity": ("enum", "high", "mid", "low"), "note": S, "url": S0}], "comment": S}]},
    "review": {"meta": META, "reviews": [{
        "ticker": ("re", r"^\d{6}$"), "verdict": ("enum", "유지", "수정", "기각", "재검토요청"),
        "adjusted_scores": D, "comment": S}]},
    "picks": {"date": S, "top": L, "watch": L, "disclaimer": S},
    "ticket": {"id": S, "from_team": S, "to_team": S, "type": S, "item_ids": L, "reason": S,
               "request": S, "status": ("enum", "open", "done", "rejected", "expired"), "round": N},
    "checklist": {"meta": META, "stage": S, "score": (N, 0, 100), "checks": [{
        "id": S, "item": S, "result": ("enum", "pass", "fail", "na"), "note": S}]},
}


def kind_of(path: Path) -> str | None:
    parts = path.as_posix().split("/")
    name = path.name
    if "raw" in parts:
        return None
    if "01_수집정보" in parts and re.match(r"^COL-\d+\.json$", name):
        return "collect"
    if "02_검증결과" in parts and re.match(r"^VER-\d+\.json$", name):
        return "verify"
    if "03_분석분류" in parts and re.match(r"^ANA-\d+\.json$", name):
        return "analyze"
    if "04_종목연결" in parts and name == "LNK-6.json":
        return "review"
    if "04_종목연결" in parts and name == "LNK-7.json":
        return "screen"
    if "04_종목연결" in parts and re.match(r"^LNK-[1-5]\.json$", name):
        return "link"
    if "05_최종보고서" in parts and name == "추천종목.json":
        return "picks"
    if "tickets" in parts and re.match(r"^TKT-\d+\.json$", name):
        return "ticket"
    if "checks" in parts and re.match(r"^GA-.*\.json$", name):
        return "checklist"
    return None


def _check(val, spec, where, errs):
    if isinstance(spec, dict):
        if not isinstance(val, dict):
            errs.append(f"{where}: 객체여야 함")
            return
        for k, sub in spec.items():
            opt = k.endswith("?")  # 선택 필드: 있으면 형식 검사
            k = k.rstrip("?")
            if k not in val:
                if not opt:
                    errs.append(f"{where}.{k}: 필드 없음")
            else:
                _check(val[k], sub, f"{where}.{k}", errs)
    elif isinstance(spec, list):
        if not isinstance(val, list):
            errs.append(f"{where}: 배열이어야 함")
            return
        for i, v in enumerate(val):
            _check(v, spec[0], f"{where}[{i}]", errs)
    elif isinstance(spec, tuple):
        if spec[0] == N:
            if not isinstance(val, (int, float)) or not spec[1] <= val <= spec[2]:
                errs.append(f"{where}: {spec[1]}~{spec[2]} 숫자여야 함 (값: {val!r})")
        elif spec[0] == "enum":
            if val not in spec[1:]:
                errs.append(f"{where}: {list(spec[1:])} 중 하나 (값: {val!r})")
        elif spec[0] == "re":
            if not isinstance(val, str) or not re.match(spec[1], val):
                errs.append(f"{where}: 형식 {spec[1]} 불일치 (값: {val!r})")
    else:
        types = {S: str, S0: str, N: (int, float), L: list, D: dict}[spec]
        if not isinstance(val, types) or (spec == S and not val.strip()):
            errs.append(f"{where}: {spec} 형식(비어 있으면 안 됨)")


def validate_file(path: Path) -> list[str]:
    path = Path(path)
    kind = kind_of(path)
    if kind is None:
        return []
    try:
        data = load_json(path)
    except Exception as e:  # noqa: BLE001
        return [f"{path.name}: JSON 파싱 실패 ({e})"]
    errs: list[str] = []
    _check(data, SCHEMAS[kind], kind, errs)
    if kind == "collect":
        ids = [i.get("id") for i in data.get("items", [])]
        dup = {x for x in ids if ids.count(x) > 1}
        if dup:
            errs.append(f"collect.items: id 중복 {sorted(dup)}")
    if kind == "analyze":  # 연상 테마는 개연성·추론 사슬(2단계 이상) 필수
        for i, th in enumerate(data.get("themes", [])):
            if th.get("kind") == "연상":
                if "plausibility" not in th:
                    errs.append(f"analyze.themes[{i}].plausibility: 연상 테마 필수")
                if len(th.get("chain") or []) < 2:
                    errs.append(f"analyze.themes[{i}].chain: 연상 테마는 2단계 이상")
    if kind == "screen":  # 판정 규칙: high 1개 이상 → 제외
        for i, s in enumerate(data.get("screens", [])):
            if any(f.get("severity") == "high" for f in s.get("flags", [])) and s.get("verdict") != "제외":
                errs.append(f"screen.screens[{i}].verdict: high 플래그가 있으면 '제외' (값: {s.get('verdict')!r})")
    return errs


def main(argv=None) -> int:
    utf8_console()
    targets = argv if argv is not None else sys.argv[1:]
    files = []
    for t in targets:
        p = Path(t)
        files += sorted(p.rglob("*.json")) if p.is_dir() else [p]
    bad = 0
    for f in files:
        errs = validate_file(f)
        if errs:
            bad += 1
            print(f"FAIL {f}")
            for e in errs[:20]:
                print(f"  - {e}")
    print(f"검사 {len(files)}건, 실패 {bad}건")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
