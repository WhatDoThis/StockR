import os
import shutil
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATE = "2026-12-21"


class TempRoot(unittest.TestCase):
    """STOCKR_ROOT 를 임시 폴더로 바꾸고 config 를 복사."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="stockr_"))
        shutil.copytree(REPO / "config", self.tmp / "config")
        self._old = os.environ.get("STOCKR_ROOT")
        os.environ["STOCKR_ROOT"] = str(self.tmp)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("STOCKR_ROOT", None)
        else:
            os.environ["STOCKR_ROOT"] = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)


def collect_item(i, team="COL-1", **kw):
    d = {
        "id": f"{team}-{i:03d}",
        "title": f"제목 {i}",
        "summary": "요약",
        "url": f"https://example.com/{team}/{i}",
        "source": {"name": "연합뉴스", "type": "언론"},
        "published_at": "2026-12-20T18:00:00+09:00",
        "category": "정책",
        "keywords": ["반도체"],
        "collector_opinion": "의견",
        "self_confidence": 7,
        "round": 1,
    }
    d.update(kw)
    return d


def meta(agent, team, round_=1):
    return {"agent": agent, "team": team, "date": DATE, "round": round_}
