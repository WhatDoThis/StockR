"""SessionStart 훅: 상태 주입 (현재 상황판 + PROGRESS 요약)을 컨텍스트에 출력."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.common import load_json, today, utf8_console  # noqa: E402


def main() -> int:
    utf8_console()
    out = ["[StockR 상태 주입]"]
    prog = ROOT / "PROGRESS.md"
    if prog.exists():
        txt = prog.read_text(encoding="utf-8")
        m = re.search(r"## 현재 상태\n(.*?)(\n## |\Z)", txt, re.S)
        if m:
            out.append("PROGRESS 현재 상태:\n" + m.group(1).strip()[:1200])
    run = load_json(ROOT / "state" / "run.json", {}) or {}
    if run:
        out.append(f"최근 실행: {run.get('run_id')} / {run.get('status')} / 기간 {run.get('window_start')} ~ {run.get('window_end')}")
    last = load_json(ROOT / "state" / "last_success.json", {}) or {}
    if last:
        out.append(f"직전 성공: {last.get('date')} ({last.get('finished_at')})")
    board = ROOT / "comms" / today() / "board.md"
    if board.exists():
        rows = [l for l in board.read_text(encoding="utf-8").splitlines() if re.match(r"^\| G\d", l)]
        out.append("오늘 상황판:\n" + "\n".join(rows))
    else:
        out.append(f"오늘({today()}) 실행 기록 없음. 일일 실행은 /daily-run")
    tk = sorted((ROOT / "comms" / today() / "tickets").glob("TKT-*.json")) if board.exists() else []
    opened = [p.stem for p in tk if '"status": "open"' in p.read_text(encoding="utf-8")]
    if opened:
        out.append(f"미처리 티켓: {', '.join(opened)}")
    props = sorted((ROOT / "comms" / "proposals").glob("*.md"))
    pending = [p.name for p in props if "상태 | 승인 대기" in p.read_text(encoding="utf-8")]
    if pending:
        out.append(f"사용자 승인 대기 제안: {', '.join(pending)}")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
