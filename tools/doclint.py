"""문서 포맷 검사기. 정본 규칙: docs/main/06_문서작성표준.md

오류(error, 수정 필수):
  E1 H1(# 제목) 정확히 1개
  E2 메타 표(| 문서 ID |) 존재
  E3 "## 한눈에 보기" 존재
  E4 "## 변경 이력" 존재
  E5 글머리 기호는 "-" 만 허용 ("*", "+" 금지)
  E6 번호 목록은 "1)" 형식 ("1." 금지, 제목 번호 제외)
  E7 제목 단계 건너뛰기 금지 (## 다음 ####)
경고(warn):
  W1 4줄 이상 연속 서술 문단
  W2 금지어(등등, 적절히, 필요시, ~할 수도 있음)
  W3 한 줄 서술 120자 초과

사용: python tools/doclint.py <파일|폴더> ...   (오류 있으면 exit 1)
검사 제외: templates/ 폴더, docs/log/, 파일 첫 줄에 <!-- doclint:off -->
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import utf8_console

BANNED = ["등등", "적절히", "필요시", "할 수도 있음"]


def _strip_code(lines):
    out, in_code = [], False
    for ln in lines:
        if ln.lstrip().startswith("```"):
            in_code = not in_code
            out.append("")
            continue
        out.append("" if in_code else ln)
    return out


def lint_text(text: str) -> tuple[list[str], list[str]]:
    errs, warns = [], []
    lines = _strip_code(text.splitlines())
    h1 = [i for i, l in enumerate(lines) if re.match(r"^# \S", l)]
    if len(h1) != 1:
        errs.append(f"E1 H1 제목은 1개여야 함 (현재 {len(h1)}개)")
    if not any(re.match(r"^\|\s*문서 ID\s*\|", l) for l in lines):
        errs.append("E2 메타 표(| 문서 ID | ...) 없음")
    if not any(l.strip() == "## 한눈에 보기" for l in lines):
        errs.append("E3 '## 한눈에 보기' 절 없음")
    if not any(l.strip() == "## 변경 이력" for l in lines):
        errs.append("E4 '## 변경 이력' 절 없음")
    prev_level, prose_run = 1, 0
    for n, l in enumerate(lines, 1):
        if re.match(r"^\s*[*+]\s+\S", l):
            errs.append(f"E5 {n}행: 글머리 기호는 '-' 만 사용")
        if re.match(r"^\s*\d+\.\s+\S", l):
            errs.append(f"E6 {n}행: 번호 목록은 '1)' 형식 사용")
        m = re.match(r"^(#{1,6})\s", l)
        if m:
            lvl = len(m.group(1))
            if lvl > prev_level + 1:
                errs.append(f"E7 {n}행: 제목 단계 건너뜀 (H{prev_level} → H{lvl})")
            prev_level = lvl
        plain = re.sub(r"`[^`]*`", "", l)  # 인라인 코드 안 단어는 예시로 간주
        for w in BANNED:
            if w in plain:
                warns.append(f"W2 {n}행: 금지어 '{w}'")
        is_prose = bool(l.strip()) and not re.match(r"^\s*([-|>#]|\d+\)|!\[|<)", l)
        if is_prose:
            prose_run += 1
            if len(l) > 120:
                warns.append(f"W3 {n}행: 서술 한 줄 {len(l)}자 (120자 이내)")
            if prose_run == 4:
                warns.append(f"W1 {n}행: 4줄 이상 연속 서술 → 목록으로 분해")
        else:
            prose_run = 0
    return errs, warns


def should_skip(path: Path) -> bool:
    p = path.as_posix()
    if "/templates/" in p or "/docs/log/" in p or p.startswith("docs/log/"):
        return True
    try:
        first = path.read_text(encoding="utf-8").splitlines()[:1]
    except (OSError, UnicodeDecodeError):
        return True
    return bool(first) and "doclint:off" in first[0]


def lint_file(path: Path) -> tuple[list[str], list[str]]:
    if should_skip(path):
        return [], []
    return lint_text(path.read_text(encoding="utf-8"))


def main(argv=None) -> int:
    utf8_console()
    targets = argv if argv is not None else sys.argv[1:]
    files = []
    for t in targets:
        p = Path(t)
        files += sorted(p.rglob("*.md")) if p.is_dir() else [p]
    bad = 0
    for f in files:
        errs, warns = lint_file(f)
        if errs or warns:
            print(f"{'FAIL' if errs else 'WARN'} {f}")
            for e in errs + warns:
                print(f"  - {e}")
        bad += bool(errs)
    print(f"문서 {len(files)}건, 오류 {bad}건")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
