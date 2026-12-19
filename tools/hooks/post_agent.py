"""PostToolUse(Agent|Task) 훅: 메인의 서브에이전트 배차를 자동 기록 (로그 누락 방지).

에이전트 자신의 로그(tools/log.py)와 별개로, 배차 사실과 결과 길이를 메인 명의로 남김.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools import log  # noqa: E402


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    ti = data.get("tool_input") or {}
    agent = ti.get("subagent_type") or "general-purpose"
    resp = data.get("tool_response")
    size = len(json.dumps(resp, ensure_ascii=False)) if resp is not None else 0
    try:
        log.write("main", "dispatch", f"{agent}: {ti.get('description', '')}"[:200],
                  metrics={"subagent": agent, "response_chars": size})
    except Exception:  # noqa: BLE001  (훅 실패가 작업을 막지 않게)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
