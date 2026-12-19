"""PostToolUse(Write|Edit) 훅: 자동 불량 감지기.

- 산출물 JSON → tools/validate.py 구조 검사
- docs/main, docs/corp 의 .md → tools/doclint.py 포맷 검사
오류가 있으면 exit 2 + stderr → Claude 가 즉시 수정
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools import doclint, validate  # noqa: E402
from tools.common import utf8_console  # noqa: E402


def main() -> int:
    utf8_console()
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    fp = (data.get("tool_input") or {}).get("file_path") or ""
    if not fp:
        return 0
    path = Path(fp)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        return 0
    try:
        rel = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return 0
    errs: list[str] = []
    if path.suffix == ".json":
        errs = validate.validate_file(path)
        label = "구조 검사(validate)"
    elif path.suffix == ".md" and (rel.startswith("docs/main/") or rel.startswith("docs/corp/")):
        errs, _ = doclint.lint_file(path)
        label = "문서 포맷 검사(doclint)"
    if errs:
        sys.stderr.write(f"[post_write] {rel} {label} 실패 {len(errs)}건 → 수정 필요\n")
        sys.stderr.write("\n".join(f"- {e}" for e in errs[:15]) + "\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
