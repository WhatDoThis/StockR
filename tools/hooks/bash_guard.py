"""PreToolUse 훅: 위험 명령 차단 (보안 통제, 최소 권한).

차단 시 exit 2 + 사유(stderr) → Claude 에게 전달되어 명령 실행 안 됨.
"""
from __future__ import annotations

import json
import re
import sys

RULES = [
    (r"\brm\s+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r)\b\s+(/|~|\*|\.\s*$|C:)", "재귀 강제 삭제(루트·홈·전체)"),
    (r"Remove-Item\b.*-Recurse\b.*(C:\\\s*$|C:\\(?:\s|$)|\$HOME|~)", "PowerShell 재귀 삭제(루트·홈)"),
    (r"\bgit\s+push\b.*(--force|-f\b)", "강제 푸시"),
    (r"\bgit\s+reset\s+--hard\b", "하드 리셋 (체크포인트 손실)"),
    (r"\bgit\s+clean\s+-[a-zA-Z]*f", "추적 안 된 파일 강제 삭제"),
    (r"(curl|wget|iwr|Invoke-WebRequest)\b[^|]*\|\s*(sh|bash|iex|Invoke-Expression|python)", "원격 스크립트 즉시 실행"),
    (r"(^|[;&|]\s*)(format\s+[a-z]:|diskpart|mkfs)", "디스크 포맷"),
    (r"\b(shutdown|Stop-Computer|Restart-Computer)\b", "시스템 종료"),
    (r"(\.env\b|credentials|id_rsa|\.ssh/)", "비밀정보 파일 접근"),
    (r"\b(order|buy|sell)_(stock|order)\b|증권사\s*API|매수\s*주문|매도\s*주문", "매매 실행 금지 (추천 시스템 원칙)"),
]


def check(cmd: str) -> str | None:
    for pat, why in RULES:
        if re.search(pat, cmd, re.I):
            return why
    return None


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    cmd = (data.get("tool_input") or {}).get("command", "")
    why = check(cmd)
    if why:
        sys.stderr.write(f"[bash_guard] 차단: {why}\n명령: {cmd[:200]}\n"
                         "필요하면 사용자에게 직접 실행을 요청하세요.\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
