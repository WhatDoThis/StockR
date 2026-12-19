"""StockR 공통 유틸: 경로, 날짜(KST), JSON 입출력, 콘솔 인코딩."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KST = timezone(timedelta(hours=9))

# 단계 폴더 (산출물). 이름 변경 시 docs/main/04_데이터규격.md 도 함께 수정
STAGES = {
    "collect": "01_수집정보",
    "verify": "02_검증결과",
    "analyze": "03_분석분류",
    "link": "04_종목연결",
    "report": "05_최종보고서",
    "track": "06_사후검증",
}
COMMS = ROOT / "comms"
LOG_DIR = ROOT / "docs" / "log"
STATE_DIR = ROOT / "state"
CONFIG_DIR = ROOT / "config"


def utf8_console() -> None:
    """Windows 콘솔(cp949)에서 한글 출력 깨짐 방지."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def root() -> Path:
    """테스트에서 STOCKR_ROOT 로 루트를 바꿀 수 있게 함."""
    env = os.environ.get("STOCKR_ROOT")
    return Path(env) if env else ROOT


def now_kst() -> datetime:
    return datetime.now(KST)


def today() -> str:
    return now_kst().strftime("%Y-%m-%d")


def stage_dir(stage: str, date: str | None = None) -> Path:
    return root() / STAGES[stage] / (date or today())


def comms_dir(date: str | None = None) -> Path:
    return root() / "comms" / (date or today())


def load_json(path: Path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(path)
    return path


def append_jsonl(path: Path, record: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    out = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out
