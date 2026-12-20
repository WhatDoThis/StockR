"""G6 자동 커밋·푸시 (사용자 결정 2026-12-20, 확인 없이 실행).

config/runtime.json 의 auto_commit / auto_push 를 따른다.
비밀정보·시세 캐시가 포함되면 커밋하지 않는다. 강제 푸시는 하지 않는다.

사용:
  python tools/autocommit.py --msg "daily: 2026-12-21 추천 2"
결과 JSON 출력. 커밋·푸시 실패 시 exit 1.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.common import CONFIG_DIR, root, utf8_console  # noqa: E402

FORBIDDEN = [
    r"(^|/)\.env(\..*)?$",
    r"\.(pem|key|p12|pfx)$",
    r"(^|/)id_rsa",
    r"(^|/)credentials",
    r"^state/history/",
    r"(^|/)settings\.local\.json$",
]


def forbidden(paths: list[str]) -> list[str]:
    return [p for p in paths if any(re.search(pat, p.replace("\\", "/")) for pat in FORBIDDEN)]


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=repo,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def _ahead(repo: Path) -> int:
    r = _git(repo, "rev-list", "--count", "@{u}..HEAD")
    return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else -1


def run(repo: Path, message: str, commit: bool = True, push: bool = True) -> dict:
    repo = Path(repo)
    res = {"committed": False, "pushed": False, "hash": None, "blocked": [], "error": ""}
    if commit:
        _git(repo, "add", "-A")
        staged = [p for p in _git(repo, "diff", "--cached", "--name-only").stdout.splitlines() if p]
        bad = forbidden(staged)
        if bad:
            _git(repo, "reset", "-q")
            res["blocked"] = bad
            res["error"] = "금지 파일 포함, 커밋 중단"
            return res
        if staged:
            c = _git(repo, "commit", "-q", "-m", message)
            if c.returncode != 0:
                res["error"] = (c.stderr or c.stdout).strip()
                return res
            res["committed"] = True
            res["hash"] = _git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
    if push:
        ahead = _ahead(repo)
        if ahead == 0:
            return res
        args = ["push", "-q"] if ahead > 0 else ["push", "-q", "-u", "origin", "HEAD"]
        for _ in range(2):  # 일시 오류 대비 1회 재시도
            p = _git(repo, *args)
            if p.returncode == 0:
                res["pushed"] = True
                res["error"] = ""
                break
            res["error"] = (p.stderr or p.stdout).strip()
    return res


def main() -> int:
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--msg", required=True)
    a = ap.parse_args()
    cfg = json.loads((CONFIG_DIR / "runtime.json").read_text(encoding="utf-8"))
    commit, push = bool(cfg.get("auto_commit")), bool(cfg.get("auto_push"))
    if not commit and not push:
        print(json.dumps({"skipped": "auto_commit·auto_push 꺼짐"}, ensure_ascii=False))
        return 0
    res = run(root(), a.msg, commit=commit, push=push)
    print(json.dumps(res, ensure_ascii=False))
    failed = bool(res["blocked"]) or (res["error"] and not res["pushed"] and push) or (
        res["error"] and not res["committed"] and not push)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
