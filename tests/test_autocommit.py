import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import autocommit


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout.strip()


class TestForbidden(unittest.TestCase):
    def test_blocks_secret_and_cache(self):
        bad = autocommit.forbidden(["a/.env", "x/server.pem", "k/id.key",
                                    "state/history/005930.KS.json",
                                    ".claude/settings.local.json", "ok.md"])
        self.assertEqual(len(bad), 5)
        self.assertNotIn("ok.md", bad)

    def test_allows_normal(self):
        self.assertEqual(autocommit.forbidden(["05_최종보고서/2026-12-21/추천보고서.md",
                                               "tools/keyword.py", "docs/environment.md"]), [])


class TestRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.remote = base / "remote.git"
        self.repo = base / "repo"
        git(base, "init", "-q", "--bare", "-b", "main", str(self.remote))
        git(base, "init", "-q", "-b", "main", str(self.repo))
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        (self.repo / "a.txt").write_text("1", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "init")
        git(self.repo, "push", "-q", "-u", "origin", "main")

    def tearDown(self):
        self.tmp.cleanup()

    def test_commit_and_push(self):
        (self.repo / "b.txt").write_text("2", encoding="utf-8")
        r = autocommit.run(self.repo, "daily: t", commit=True, push=True)
        self.assertTrue(r["committed"])
        self.assertTrue(r["pushed"])
        self.assertEqual(git(self.remote, "log", "-1", "--format=%s", "main"), "daily: t")

    def test_commit_only(self):
        (self.repo / "b.txt").write_text("2", encoding="utf-8")
        r = autocommit.run(self.repo, "daily: t", commit=True, push=False)
        self.assertTrue(r["committed"])
        self.assertFalse(r["pushed"])
        self.assertEqual(git(self.remote, "log", "-1", "--format=%s", "main"), "init")

    def test_nothing_to_commit_still_pushes_pending(self):
        (self.repo / "b.txt").write_text("2", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "local only")
        r = autocommit.run(self.repo, "daily: t", commit=True, push=True)
        self.assertFalse(r["committed"])
        self.assertTrue(r["pushed"])
        self.assertEqual(git(self.remote, "log", "-1", "--format=%s", "main"), "local only")

    def test_forbidden_aborts(self):
        (self.repo / "state" / "history").mkdir(parents=True)
        (self.repo / "state" / "history" / "x.json").write_text("{}", encoding="utf-8")
        r = autocommit.run(self.repo, "daily: t", commit=True, push=True)
        self.assertFalse(r["committed"])
        self.assertIn("state/history/x.json", r["blocked"])
        self.assertEqual(git(self.repo, "diff", "--cached", "--name-only"), "")

    def test_push_failure_reported(self):
        git(self.repo, "remote", "set-url", "origin", str(Path(self.tmp.name) / "missing.git"))
        (self.repo / "b.txt").write_text("2", encoding="utf-8")
        r = autocommit.run(self.repo, "daily: t", commit=True, push=True)
        self.assertTrue(r["committed"])
        self.assertFalse(r["pushed"])
        self.assertTrue(r["error"])


if __name__ == "__main__":
    unittest.main()
