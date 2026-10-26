"""close_lane ── a lane stops reading as open, and its worktree goes away.

Every test here builds a real repository with a real linked worktree, because
the three refusals this script exists for are all facts about git state that a
fixture dictionary cannot hold: a commit the target does not have, a dirty file,
and a receipt tree that must not count as either.
"""
from __future__ import annotations

import importlib.util
import io
import json
import shlex
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "harness" / "farm" / "close_lane.py"


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class LaneFixture(unittest.TestCase):
    """A real repository with a lane worktree; no tests of its own."""

    def setUp(self) -> None:
        self.mod = load_module(SCRIPT, "farm_close_lane")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.git(self.repo, "init", "-q", "-b", "main")
        self.git(self.repo, "config", "user.name", "Lane Fixture")
        self.git(self.repo, "config", "user.email", "fixture@example.invalid")
        self.git(self.repo, "config", "commit.gpgsign", "false")
        (self.base / "hooks").mkdir()
        self.git(self.repo, "config", "core.hooksPath", str(self.base / "hooks"))
        (self.repo / "README.md").write_text("base\n", encoding="utf-8")
        self.git(self.repo, "add", "README.md")
        self.git(self.repo, "commit", "-qm", "base")
        self.worktree = self.base / "lane-demo"
        self.git(self.repo, "worktree", "add", "-q", "-b", "lane/demo",
                 str(self.worktree))
        self.registry = self.repo / "contracts/lanes.jsonl"
        self.registry.parent.mkdir(parents=True)
        self.registry.write_text(json.dumps({
            "lane": "demo", "worktree": str(self.worktree),
            "contract": "contracts/demo.toml", "contract_sha256": "a" * 64,
            "base_commit": "b" * 40, "opened_at": "2026-09-30T00:00:00Z",
        }, sort_keys=True) + "\n", encoding="utf-8")
        self.contract = self.repo / "contracts/demo.toml"
        self.contract.write_text('lane = "demo"\n', encoding="utf-8")
        # close_lane.py removes the closed lane's Claude Code project; keep
        # every test away from this machine's real ~/.claude.
        self.claude = self.base / "claude-config"
        patcher = patch.dict("os.environ", {"CLAUDE_CONFIG_DIR": str(self.claude)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, repo: Path, *args: str) -> str:
        result = subprocess.run(("git", "-C", str(repo)) + args,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0,
                         f"git {' '.join(args)}: {result.stderr}")
        return result.stdout

    def run_close(self, *extra: str) -> int:
        # Ordinary close tests exercise legacy record-only behavior; abandon
        # must use a real close commit to preserve its recovery hashes.
        commit_option = [] if "--abandon" in extra else ["--no-commit"]
        return self.mod.main([
            "demo", "--repo", str(self.repo), "--registry", str(self.registry),
            "--now", "2026-10-01T12:00:00Z", *commit_option, *extra])

    def rows(self) -> list[dict]:
        return [json.loads(line) for line in
                self.registry.read_text(encoding="utf-8").splitlines() if line.strip()]

    def unlanded_commits(self) -> list[dict[str, str]]:
        commits = []
        for subject in ('first abandoned work', 'second work: "quoted" 日本語'):
            self.git(self.worktree, "commit", "--allow-empty", "-qm", subject)
            commits.insert(0, {
                "hash": self.git(self.worktree, "rev-parse", "HEAD").strip(),
                "subject": subject,
            })
        return commits


class CloseLaneClaudeProjectTest(LaneFixture):
    """Closing a lane removes that worktree's Claude Code project and nothing else.

    d-ah-20261015-144840; expected names come from Claude Code 2.1.301's own
    Z0 run under node, not from close_lane.py.
    """

    def project(self, name: str, cwd: Path | None = None) -> Path:
        directory = self.claude / "projects" / name
        directory.mkdir(parents=True)
        (self.claude / "sessions").mkdir(exist_ok=True)
        if cwd is not None:
            (directory / "s-1.jsonl").write_text(
                json.dumps({"type": "summary"}) + "\n"
                + json.dumps({"type": "user", "cwd": str(cwd), "sessionId": "s-1"}) + "\n",
                encoding="utf-8")
        return directory

    def mine(self) -> Path:
        return self.project(self.mod.claude_project_name(self.worktree), self.worktree)

    def test_names_match_claude_code_encoding(self) -> None:
        self.assertEqual(self.mod.claude_project_name(Path("/Users/x/harness/lane.a_b é😀")),
                         "-Users-x-harness-lane-a-b----")
        self.assertEqual(
            self.mod.claude_project_name(Path("/Users/x/" + "long-segment/" * 20 + "lane-demo")),
            "-Users-x" + "-long-segment" * 14 + "-long-segm-sih9qv")

    def test_landed_close_removes_only_the_lane_project(self) -> None:
        mine = self.mine()
        name = mine.name
        others = [self.project(name + "-2", Path(str(self.worktree) + "-2")),
                  self.project(name + "x", Path(str(self.worktree) + "x")),
                  self.project(name[:-1], self.worktree.parent / self.worktree.name[:-1]),
                  self.project("-srv-owner-harness", Path("/srv/owner/harness"))]
        self.assertEqual(self.run_close(), 0)
        self.assertFalse(mine.exists())
        for other in others:
            self.assertTrue((other / "s-1.jsonl").is_file(), other)

    def test_abandoned_close_removes_the_lane_project(self) -> None:
        self.unlanded_commits()
        mine = self.mine()
        other = self.project(mine.name + "-other", Path(str(self.worktree) + "-other"))
        self.assertEqual(self.run_close("--abandon"), 0)
        self.assertFalse(mine.exists())
        self.assertTrue(other.is_dir())

    def session(self, pid: int, data: dict | None = None) -> Path:
        sessions = self.claude / "sessions"
        sessions.mkdir(parents=True, exist_ok=True)
        record = sessions / f"{pid}.json"
        if data is None:
            data = {"pid": pid, "sessionId": "live", "cwd": str(self.worktree)}
        record.write_text(json.dumps(data), encoding="utf-8")
        return record

    def claude_process(self, seconds: float = 60) -> subprocess.Popen:
        """A live process whose argv names claude, as Claude Code's does."""
        process = subprocess.Popen([sys.executable, "-c", "import sys, time; "
                                    "time.sleep(float(sys.argv[1]))", str(seconds), "claude"])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def test_a_live_session_keeps_the_project_and_the_close_says_so(self) -> None:
        mine = self.mine()
        worker = self.claude_process()
        record = self.session(worker.pid)
        errors = io.StringIO()
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0), redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        self.assertTrue((mine / "s-1.jsonl").is_file())
        self.assertIn(f"Claude project kept: {mine} (live session pid={worker.pid}",
                      errors.getvalue())
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")
        self.assertFalse(self.worktree.exists())

    def test_a_kept_project_names_the_command_that_removes_it_later(self) -> None:
        # Rerunning the close refuses a closed lane, so the report must name
        # a command that removes the kept project once its session ends.
        mine = self.mine()
        record = self.session(self.claude_process().pid)
        errors = io.StringIO()
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0), redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        retry = errors.getvalue().split("once the cause is gone, run: ")[1].splitlines()[0]
        argv = shlex.split(retry)
        self.assertEqual(argv[-1], "--claude-project-only")
        record.unlink()
        self.assertEqual(self.mod.main(argv[2:]), 0)
        self.assertFalse(mine.exists())

    def test_a_worker_still_exiting_is_waited_for(self) -> None:
        # Closing the lane has just closed this worker's tab; its process ends
        # a moment later, and the close must not report a spurious keep.
        mine = self.mine()
        worker = self.claude_process(1)
        record = self.session(worker.pid)
        reaper = threading.Thread(target=lambda: (worker.wait(), record.unlink()))
        reaper.start()
        self.addCleanup(reaper.join)
        self.assertEqual(self.run_close(), 0)
        self.assertFalse(mine.exists())

    def test_an_impossible_session_pid_is_not_a_live_session(self) -> None:
        # No Claude Code process runs as pid 0 or 1 or beyond the pid range,
        # so a stray record with such a name must not keep every lane's
        # project on every close and retry.
        for pid in (0, 1, 2 ** 80):
            mine = self.mine()
            self.session(pid)
            self.assertEqual(self.mod.close_claude_project(self.worktree), "", pid)
            self.assertFalse(mine.exists())

    def test_a_worktree_reached_through_a_symlink_uses_its_physical_path(self) -> None:
        # Claude Code names a project from its physical cwd (getcwd), so a
        # registry path through a symlink must resolve before encoding.
        mine = self.mine()
        link = self.base / "link"
        link.symlink_to(self.base)
        self.assertEqual(self.mod.close_claude_project(link / self.worktree.name), "")
        self.assertFalse(mine.exists())

    def test_a_kept_project_lets_a_landing_finish(self) -> None:
        # integrate.py treats a nonzero close as unfinished and tells the user
        # to rerun close_lane.py, which refuses a closed lane; the kept project
        # is reported with its own retry instead.
        mine = self.mine()
        self.session(self.claude_process().pid)
        errors = io.StringIO()
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0), redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        self.assertTrue(mine.is_dir())
        self.assertIn("--claude-project-only", errors.getvalue())

    def test_a_run_kept_for_a_working_worker_keeps_the_project(self) -> None:
        # The kept run's worker may still be writing its transcript, whatever
        # its sessions record says; the close keeps the project and names
        # the retry.
        mine = self.mine()
        errors = io.StringIO()
        with patch.object(self.mod, "close_herdr_runs",
                          return_value="herdr runs tied to the lane were kept: working"), \
                redirect_stderr(errors):
            self.assertEqual(self.run_close(), 1)
        self.assertTrue((mine / "s-1.jsonl").is_file())
        self.assertIn(f"Claude project kept: {mine} (herdr runs tied to the lane were kept)",
                      errors.getvalue())
        self.assertIn("--claude-project-only", errors.getvalue())

    def test_a_keep_worktree_close_removes_the_lane_project(self) -> None:
        # The decision removes the project when a lane closes; --keep-worktree
        # still closes it, and a session live in that worktree keeps it.
        mine = self.mine()
        self.assertEqual(self.run_close("--keep-worktree"), 0)
        self.assertTrue(self.worktree.is_dir())
        self.assertFalse(mine.exists())

    def test_an_unrelated_session_record_in_another_shape_does_not_keep_it(self) -> None:
        mine = self.mine()
        self.session(self.claude_process().pid, {"version": 9, "where": "/srv/other"})
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_session_record_in_another_shape_naming_the_lane_keeps_it(self) -> None:
        mine = self.mine()
        self.session(self.claude_process().pid, {"workingDirectory": str(self.worktree)})
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0):
            self.assertIn("live session", self.mod.close_claude_project(self.worktree))
        self.assertTrue(mine.is_dir())

    def test_a_missing_sessions_directory_keeps_the_project(self) -> None:
        # Without sessions/ no live session can be ruled out, so a build that
        # does not write it must not have its live worker's project removed.
        mine = self.mine()
        (self.claude / "sessions").rmdir()
        problem = self.mod.close_claude_project(self.worktree)
        self.assertIn("cannot establish session liveness", problem)
        self.assertTrue((mine / "s-1.jsonl").is_file())

    def test_a_reused_pid_that_is_not_claude_does_not_keep_the_project(self) -> None:
        mine = self.mine()
        other = subprocess.Popen(["sleep", "60"])
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        self.session(other.pid)
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_transcript_without_a_cwd_does_not_keep_the_project(self) -> None:
        mine = self.mine()
        (mine / "s-2.jsonl").write_text(json.dumps({"type": "summary"}) + "\n",
                                        encoding="utf-8")
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_project_whose_transcripts_name_no_cwd_is_kept(self) -> None:
        # lane.demo and lane-demo share one directory; a summary-only
        # transcript there may be the other cwd's, and nothing ties it here.
        mine = self.project(self.mod.claude_project_name(self.worktree))
        (mine / "s-2.jsonl").write_text(json.dumps({"type": "summary"}) + "\n",
                                        encoding="utf-8")
        self.assertIn("cannot establish project ownership",
                      self.mod.close_claude_project(self.worktree))
        self.assertTrue((mine / "s-2.jsonl").is_file())

    def test_an_empty_project_directory_is_removed(self) -> None:
        # A directory holding no file holds no one's record, so removing it
        # touches nothing another cwd keeps; a worker that died before
        # writing anything leaves exactly this.
        mine = self.project(self.mod.claude_project_name(self.worktree))
        (mine / "s-1").mkdir()
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_project_with_no_session_record_is_kept(self) -> None:
        # Nothing here ties the directory to this worktree; the lossy slug
        # may share it with another cwd, as with a summary-only transcript.
        mine = self.project(self.mod.claude_project_name(self.worktree))
        (mine / "memory").mkdir()
        (mine / "memory" / "notes.md").write_text("kept\n", encoding="utf-8")
        self.assertIn("cannot establish project ownership",
                      self.mod.close_claude_project(self.worktree))
        self.assertTrue((mine / "memory" / "notes.md").is_file())

    def nested(self, project: Path, session: str, cwd: Path) -> Path:
        record = project / session / "subagents" / "agent-1.jsonl"
        record.parent.mkdir(parents=True)
        record.write_text(json.dumps({"type": "user", "cwd": str(cwd),
                                      "sessionId": session}) + "\n", encoding="utf-8")
        return record

    def test_a_nested_record_for_another_cwd_keeps_the_project(self) -> None:
        mine = self.mine()
        record = self.nested(mine, "s-2", self.base / "lane.demo")
        self.assertIn("another cwd owns", self.mod.close_claude_project(self.worktree))
        self.assertTrue(record.is_file())

    def test_a_nested_record_from_inside_the_worktree_is_owned(self) -> None:
        # A worker that cd's into its own worktree's subdirectory and starts a
        # subagent writes a record whose cwd is that subdirectory.
        mine = self.mine()
        self.nested(mine, "s-2", self.worktree / "sub")
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_malformed_record_keeps_the_project_without_a_retry(self) -> None:
        # The record on disk never changes, so a retry could never remove it.
        mine = self.mine()
        (mine / "s-3.jsonl").write_text(
            "{not json\n" + json.dumps({"cwd": str(self.worktree)}) + "\n",
            encoding="utf-8")
        problem = self.mod.close_claude_project(self.worktree, "retry-command")
        self.assertIn("cannot establish project ownership", problem)
        self.assertNotIn("retry-command", problem)
        self.assertTrue((mine / "s-3.jsonl").is_file())

    def test_a_nested_record_of_a_live_session_keeps_the_project(self) -> None:
        mine = self.mine()
        record = self.nested(mine, "s-2", self.worktree)
        self.session(self.claude_process().pid, {"sessionId": "s-2", "cwd": "/srv/other"})
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0):
            self.assertIn("live session", self.mod.close_claude_project(self.worktree))
        self.assertTrue(record.is_file())

    def test_a_subdirectory_holding_no_record_is_not_a_session_id(self) -> None:
        # memory/ holds no session record, so a live session of another cwd
        # whose record carries that word is not this lane's.
        mine = self.mine()
        (mine / "memory").mkdir()
        (mine / "memory" / "notes.md").write_text("kept\n", encoding="utf-8")
        self.session(self.claude_process().pid, {"sessionId": "memory", "cwd": "/srv/other"})
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0):
            self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_the_retry_keeps_the_project_while_herdr_runs_are_kept(self) -> None:
        # The close kept the project with a run whose worker was working; the
        # retry rechecks those runs instead of trusting the sessions record.
        mine = self.mine()
        kept = "herdr runs tied to the lane were kept: working"
        retry = ["demo", "--repo", str(self.repo), "--registry", str(self.registry),
                 "--claude-project-only"]
        errors = io.StringIO()
        with patch.object(self.mod, "close_herdr_runs", return_value=kept), \
                redirect_stderr(errors):
            self.assertEqual(self.run_close(), 1)
            self.assertEqual(self.mod.main(retry), 1)
        self.assertTrue((mine / "s-1.jsonl").is_file())
        self.assertEqual(errors.getvalue().count(
            f"Claude project kept: {mine} (herdr runs tied to the lane were kept)"), 2)
        self.assertEqual(self.mod.main(retry), 0)
        self.assertFalse(mine.exists())

    def long_worktree(self) -> Path:
        long = self.base / ("long-segment-" * 16) / "lane-demo"
        long.mkdir(parents=True)
        return long

    def test_a_long_path_project_under_another_hash_is_removed(self) -> None:
        # The native Bun build hashes a long path with Bun.hash, not the JS
        # string hash, so its directory has the same slug and another suffix.
        long = self.long_worktree()
        name = self.mod.claude_project_name(long)
        bun = self.project(name[:201] + "zz9bun", long)
        self.assertEqual(self.mod.close_claude_project(long), "")
        self.assertFalse(bun.exists())

    def test_a_long_path_project_another_cwd_owns_is_untouched(self) -> None:
        long = self.long_worktree()
        name = self.mod.claude_project_name(long)
        other = self.project(name[:201] + "zz9bun", long.parent / "lane.demo")
        empty = self.project(name[:201] + "abc")
        self.assertEqual(self.mod.close_claude_project(long), "")
        self.assertTrue((other / "s-1.jsonl").is_file())
        self.assertTrue(empty.is_dir())

    def test_a_project_another_cwd_owns_is_kept(self) -> None:
        # lane.demo and lane-demo encode to one name; the transcript tells them apart.
        shared = self.project(self.mod.claude_project_name(self.worktree),
                              self.base / "lane.demo")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        self.assertTrue((shared / "s-1.jsonl").is_file())
        self.assertIn("another cwd owns", errors.getvalue())

    def test_an_ownership_keep_names_no_retry(self) -> None:
        # Ownership never changes on its own, so the --claude-project-only
        # retry could never remove these; the report must not point to it.
        shared = self.project(self.mod.claude_project_name(self.worktree),
                              self.base / "lane.demo")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        self.assertIn("another cwd owns", errors.getvalue())
        self.assertNotIn("once the cause is gone", errors.getvalue())
        self.assertIn("a retry will not remove it", errors.getvalue())
        (shared / "s-1.jsonl").write_text(json.dumps({"type": "summary"}) + "\n",
                                          encoding="utf-8")
        problem = self.mod.close_claude_project(self.worktree, "retry-command")
        self.assertIn("cannot establish project ownership", problem)
        self.assertNotIn("retry-command", problem)


if __name__ == "__main__":
    unittest.main()


class AbandonLiveTabsTest(LaneFixture):
    """f-ah-20261020-153702: an abandon on the session's word killed a worker
    tab that was still working and six lane commits went with it."""

    def test_abandon_refuses_while_a_worker_tab_is_working(self) -> None:
        self.unlanded_commits()
        envelope = {"result": {"kept": [{"run": "r2", "reason": "worker tab wBH:tR is working"}]}}
        done = subprocess.CompletedProcess([], 0, stdout=json.dumps(envelope), stderr="")
        with patch.object(self.mod.subprocess, "run", return_value=done):
            self.assertEqual(self.mod.live_worker_tabs(self.repo, "demo", SCRIPT), ["wBH:tR"])
        stderr = io.StringIO()
        with patch.object(self.mod, "live_worker_tabs", return_value=["wBH:tR"]), redirect_stderr(stderr):
            self.assertEqual(self.run_close("--abandon"), 1)
        self.assertIn("worker tabs are working: wBH:tR", stderr.getvalue())
        self.assertTrue(self.worktree.is_dir())
        self.assertNotIn("closed_at", self.rows()[0])
