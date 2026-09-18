"""Fixtures for the parallel-writer probe.

Each test pins one of the five ways the judgement was missed when it was made
from prose. The one that matters most is `test_old_commits_alone_are_not_live`:
a long commit gap is not evidence of absence, and the probe must not turn a
quiet log into a quiet verdict.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "parallel_probe.py"
SPEC = importlib.util.spec_from_file_location("parallel_probe", MODULE)
parallel_probe = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = parallel_probe
SPEC.loader.exec_module(parallel_probe)

OLD = 7200  # two hours, comfortably outside any window these tests use


def _git(repo: Path, *args: str, when: int | None = None) -> None:
    env = dict(os.environ)
    if when is not None:
        stamp = f"{int(time.time()) - when} +0000"
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = stamp
    subprocess.run(["git", *args], cwd=repo, check=True, env=env,
                   capture_output=True, text=True)


def _age_everything(repo: Path, seconds: int = OLD) -> None:
    """Backdate every working-tree file so nothing reads as recently touched."""
    when = time.time() - seconds
    for dirpath, dirnames, filenames in os.walk(repo):
        for name in filenames:
            try:
                os.utime(Path(dirpath) / name, (when, when))
            except OSError:
                pass


class ProbeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        _git(self.repo, "init", "-q")
        _git(self.repo, "config", "user.email", "t@example.invalid")
        _git(self.repo, "config", "user.name", "T")
        (self.repo / "a.txt").write_text("a\n")
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-qm", "first", when=OLD)
        _age_everything(self.repo)

    def tearDown(self):
        self._tmp.cleanup()

    def probe(self, minutes=30):
        return parallel_probe.probe(self.repo, minutes)

    def test_quiet_repository_reports_nothing_seen(self):
        # The false-positive floor: an idle tree must not read as live, or the
        # probe gets ignored.
        r = self.probe()
        self.assertEqual(r["verdict"], "nothing seen")
        self.assertEqual(r["live_signals"], [])

    def test_old_commits_alone_are_not_live(self):
        # 2026-08-04: the last commit was 2h27m old and the other session was
        # mid-experiment. The gap is one-directional evidence and must not, by
        # itself, move the verdict in either direction.
        _git(self.repo, "commit", "-qm", "second", "--allow-empty", when=OLD + 60)
        _age_everything(self.repo)
        r = self.probe()
        self.assertEqual(r["verdict"], "nothing seen")

    def test_uncommitted_work_is_seen_through_mtime(self):
        # 2026-09-01: the other writer never committed, so the commit log could
        # not see it even in principle.
        (self.repo / "wip.txt").write_text("in progress\n")
        r = self.probe()
        self.assertEqual(r["verdict"], "live")
        self.assertTrue(any("wip.txt" == t["path"] for t in r["touched"]))

    def test_a_single_fresh_commit_reads_as_live(self):
        # A commit that landed seconds ago means a writer was just here, even
        # with nothing before it for hours.
        _git(self.repo, "commit", "-qm", "now", "--allow-empty")
        _age_everything(self.repo)
        r = self.probe()
        self.assertEqual(r["verdict"], "live")
        self.assertTrue(any("commit landed" in s for s in r["live_signals"]))

    def test_tight_commits_read_as_live(self):
        _git(self.repo, "commit", "-qm", "a", "--allow-empty", when=30)
        _git(self.repo, "commit", "-qm", "b", "--allow-empty")
        _age_everything(self.repo)
        r = self.probe()
        self.assertEqual(r["verdict"], "live")
        self.assertTrue(any("minutes apart" in s for s in r["live_signals"]))

    def test_git_internals_do_not_count_as_a_writer(self):
        # `git status` and friends touch `.git` constantly; counting it would
        # make every repository permanently live.
        _git(self.repo, "commit", "-qm", "touch git dir", "--allow-empty")
        touched = parallel_probe.touched(self.repo, 30)
        self.assertFalse([t for t in touched if t["path"].startswith(".git")])

    def test_a_failed_probe_is_unanswered_not_quiet(self):
        # The fail direction: a probe that could not run must never be reported
        # as "nothing seen".
        plain = Path(self._tmp.name) / "not-a-repo"
        plain.mkdir()
        _age_everything(plain)
        r = parallel_probe.probe(plain, 30)
        self.assertEqual(r["verdict"], "unanswered")
        self.assertIn("commits", r["failed_probes"])

    def test_caveat_is_always_present(self):
        self.assertIn("not proof", self.probe()["caveat"])


class ProcessMatchTest(unittest.TestCase):
    """Matching is on the full command line, never a program name.

    Three runs mistook an unrelated pane's process for the target's, and one
    reported a finished job as running, because the match was `pgrep -f <name>`
    and several panes produce the same name.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"
        self.target.mkdir()
        self.procs: list[subprocess.Popen] = []

    def tearDown(self):
        for p in self.procs:
            p.kill()
            p.wait()
        self._tmp.cleanup()

    def _spawn(self, marker: str) -> subprocess.Popen:
        p = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)", marker],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(p)
        for _ in range(50):                      # let it appear in the table
            if any(r["pid"] == p.pid
                   for r in parallel_probe.processes(Path(marker))
                   if Path(marker).is_absolute()):
                break
            time.sleep(0.05)
        return p

    def test_a_process_naming_the_target_path_is_found(self):
        p = self._spawn(str(self.target))
        found = parallel_probe.processes(self.target)
        self.assertIn(p.pid, [r["pid"] for r in found])
        self.assertIn(str(self.target), next(
            r["command"] for r in found if r["pid"] == p.pid))

    def test_a_process_sharing_only_the_basename_is_not_found(self):
        # `target` alone is a name several unrelated runs produce; the path is
        # what identifies this one.
        self._spawn("target")
        time.sleep(0.3)
        self.assertEqual(
            [r for r in parallel_probe.processes(self.target)
             if r["pid"] in {p.pid for p in self.procs}],
            [])

    def test_the_probe_does_not_report_itself(self):
        self.assertNotIn(os.getpid(),
                         [r["pid"] for r in parallel_probe.processes(self.target)])


if __name__ == "__main__":
    unittest.main()
