"""Tests for the queue-needle runner: what it runs, and what it refuses to."""

from __future__ import annotations

import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_todo_done as runner


def row(done: str, body: str = "b" * 40, p: int = 2) -> str:
    return json.dumps({"body": body, "p": p, "done": done}, ensure_ascii=False)


class RunTodoDoneTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "TODO.jsonl"

    def write(self, *lines: str) -> None:
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def run_main(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = runner.main([str(self.path), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_a_satisfied_needle_is_named_with_its_row_number(self) -> None:
        self.write(row("test -d scripts"), row("test -d no_such_directory_here"))
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("SATISFIED row 1 p2: test -d scripts", out)
        self.assertIn("TODO-DONE 1 satisfied, 0 unevaluated, of 2 rows", out)

    def test_a_satisfied_needle_is_also_named_by_its_id(self) -> None:
        """The row number moves when a row above is removed; the id, which a
        queue with a policy file gives every row, does not."""
        (self.path.parent / "TODO.policy.json").write_text(
            '{"grandfathered": ["t-ah-20261006-120000"]}')
        self.write(json.dumps({"id": "t-ah-20261006-120000", "body": "b" * 40,
                               "p": 2, "done": "test -d scripts"}))
        with mock.patch.dict(
                "os.environ", {"GIT_DIR": str(self.path.parent / "no-git")}):
            code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("SATISFIED row 1 t-ah-20261006-120000 p2: test -d scripts",
                      out)

    def test_an_open_needle_prints_no_line_of_its_own(self) -> None:
        """A queue of open rows is the normal state. Printing every one would
        bury the one line that asks for an action."""
        self.write(row("test -d no_such_directory_here"))
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertNotIn("row 1", out)
        self.assertIn("TODO-DONE 0 satisfied", out)

    def test_exit_on_satisfied_turns_a_stale_row_into_a_failure(self) -> None:
        self.write(row("test -d scripts"))
        self.assertEqual(self.run_main("--exit-on-satisfied")[0], 1)
        self.write(row("test -d no_such_directory_here"))
        self.assertEqual(self.run_main("--exit-on-satisfied")[0], 0)

    def test_it_refuses_a_file_check_todo_would_reject(self) -> None:
        """The validator's promise is that `done` is data. This command is the
        one place it is executed, so it runs only what that validator passed --
        otherwise the shape rules would be advisory and this would be the hole
        they were written to close."""
        self.write(json.dumps({"body": "b" * 40, "p": 2,
                               "done": "rm -rf /tmp/whatever"}))
        with mock.patch.object(runner, "run_in_group") as ran:
            code, _, err = self.run_main()
        self.assertEqual(code, 2)
        ran.assert_not_called()
        self.assertIn("refusing to run", err)

    def test_a_needle_that_times_out_is_unevaluated_and_not_open(self) -> None:
        """A check that could not run has not said no, and filing it as open
        would be the same error as scoring a dead seat an empty finding."""
        self.write(row("test -d scripts"))
        with mock.patch.object(
                runner, "run_in_group",
                side_effect=subprocess.TimeoutExpired(cmd="x", timeout=60)):
            code, out, _ = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("UNEVALUATED row 1", out)
        self.assertIn("no answer in 60s", out)

    def test_an_oserror_is_unevaluated_too(self) -> None:
        self.write(row("test -d scripts"))
        with mock.patch.object(runner, "run_in_group",
                               side_effect=OSError("no shell")):
            code, out, _ = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("UNEVALUATED row 1", out)

    def test_evaluate_reports_a_nonzero_exit_as_open_not_as_an_error(self) -> None:
        state, detail = runner.evaluate("test -d no_such_directory_here")
        self.assertEqual(state, "open")
        self.assertEqual(detail, "exit 1")

    def test_needles_run_from_the_repository_root(self) -> None:
        """Every needle in the real queue is written repo-relative, so the cwd
        is part of the contract and not a convenience."""
        self.write(row("test -f scripts/check_todo.py"))
        self.assertIn("SATISFIED", self.run_main()[1])

    def test_external_legacy_queue_keeps_installation_root_for_audits(self) -> None:
        docs = self.path.parent / 'docs'
        docs.mkdir()
        self.path = docs / 'TODO.jsonl'
        self.write(row("test -f scripts/check_todo.py"))
        for arguments in ((), ('--exit-on-satisfied',)):
            with self.subTest(arguments=arguments):
                code, out, err = self.run_main(*arguments)
                self.assertEqual(code, 1 if arguments else 0, err)
                self.assertIn('SATISFIED', out)

    def test_the_real_queue_is_validated_and_every_row_is_evaluable(self) -> None:
        """Check the actual file's structure without running any of it
        (d-ah-20261009-144302 V6). Nothing is asserted about how many rows
        are satisfied -- that moves with the work, and executing the queue's
        commands stays with scripts/run_todo_done.py; the synthetic-queue
        tests above and below cover execution."""
        real = Path(__file__).resolve().parents[1] / "docs" / "TODO.jsonl"
        before = real.read_bytes()

        def no_run(*args, **kwargs):
            raise AssertionError(f"the real-queue test started a command: {args!r}")

        with mock.patch.object(subprocess, "Popen", side_effect=no_run), \
             mock.patch.object(subprocess, "run", side_effect=no_run), \
             mock.patch.object(runner, "run_in_group", side_effect=no_run), \
             mock.patch.object(runner, "evaluate", side_effect=no_run), \
             mock.patch.object(os, "system", side_effect=no_run):
            # The working file with the real policy beside it, as main() validates it.
            validation = runner.check_todo.check_file(real, staged=False)
            self.assertEqual(validation.returncode, 0,
                             (*validation.errors, *validation.violations))
            for index, item in enumerate(runner.rows_of(real), start=1):
                # The same selection report() makes before it runs a row.
                if "status" in item:
                    if item["status"] != "open" or item.get("acceptance") is None:
                        continue
                    command, cwd = item["acceptance"], runner.queue_root(real)
                else:
                    command, cwd = item["done"], runner.ROOT
                with self.subTest(row=index, id=item.get("id")):
                    self.assertIsInstance(command, str)
                    words = shlex.split(command)
                    self.assertTrue(words and words[0], command)
                    self.assertTrue(cwd.is_dir(), cwd)
        self.assertEqual(real.read_bytes(), before)


class V2CompletionTests(unittest.TestCase):
    write = RunTodoDoneTests.write
    run_main = RunTodoDoneTests.run_main
    RID = 't-ah-20261006-120000'

    def setUp(self):
        RunTodoDoneTests.setUp(self)
        (self.path.parent / "TODO.policy.json").write_text(json.dumps({"grandfathered": [self.RID]}))

    def v2(self, **fields):
        return json.dumps({"id": self.RID, "body": "Work", "p": 2,
                           "status": "open", **fields})

    def test_passing_audit_does_not_complete(self):
        self.write(self.v2(acceptance="test -d scripts"))
        before = self.path.read_text()
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(self.path.read_text(), before)

    def test_reviewer_ok_retains_row_with_optional_acceptance(self):
        for fields in ({}, {"acceptance": "test -d scripts"}):
            self.write(self.v2(**fields))
            code, out, err = self.run_main('--reviewer-ok', self.RID)
            self.assertEqual(code, 0, err)
            self.assertEqual(len(self.path.read_text().splitlines()), 1)
            self.assertEqual(json.loads(self.path.read_text())["status"], "done")
            self.assertIn('DONE', out)

    def test_failed_or_unevaluated_acceptance_leaves_row_open(self):
        self.write(self.v2(acceptance="test -f absent"))
        before = self.path.read_text()
        self.assertEqual(self.run_main('--reviewer-ok', self.RID)[0], 1)
        self.assertEqual(self.path.read_text(), before)
        with mock.patch.object(runner, 'evaluate', return_value=('unevaluated', 'timeout')):
            self.assertEqual(self.run_main('--reviewer-ok', self.RID)[0], 2)
        self.assertEqual(self.path.read_text(), before)

    def test_reviewer_completion_accepts_slower_than_audit_within_deadline(self):
        self.assertEqual(runner.TIMEOUT_S, 60)
        self.assertEqual(runner.ACCEPTANCE_TIMEOUT_S, 600)
        self.write(self.v2(acceptance="test -d scripts"))

        def slower_than_audit(command, **kwargs):
            if kwargs['timeout'] < 120:
                raise subprocess.TimeoutExpired(command, kwargs['timeout'])
            return subprocess.CompletedProcess(command, 0)

        with mock.patch.object(runner, 'run_in_group',
                               side_effect=slower_than_audit) as ran:
            code, out, err = self.run_main('--reviewer-ok', self.RID)
        self.assertEqual(code, 0, err)
        self.assertEqual(ran.call_args.kwargs['timeout'], 600)
        self.assertEqual(json.loads(self.path.read_text())['status'], 'done')
        self.assertIn('DONE', out)

    def test_reviewer_completion_past_deadline_leaves_row_open(self):
        self.write(self.v2(acceptance="test -d scripts"))
        before = self.path.read_text()
        with mock.patch.object(runner, 'ACCEPTANCE_TIMEOUT_S', 0.01), mock.patch.object(
                runner, 'run_in_group',
                side_effect=subprocess.TimeoutExpired(cmd='x', timeout=0.01)) as ran:
            code, out, err = self.run_main('--reviewer-ok', self.RID)
        self.assertEqual(code, 2)
        self.assertEqual(ran.call_args.kwargs['timeout'], 0.01)
        self.assertIn('no answer in 0.01s', err)
        self.assertNotIn('DONE', out)
        self.assertEqual(self.path.read_text(), before)

    def test_slow_v2_audit_is_named_and_does_not_fail_or_complete(self):
        self.write(self.v2(acceptance="test -d scripts"))
        before = self.path.read_text()
        for arguments in ((), ('--exit-on-satisfied',)):
            with self.subTest(arguments=arguments), mock.patch.object(
                    runner, 'run_in_group',
                    side_effect=subprocess.TimeoutExpired(cmd='x', timeout=60)) as ran:
                code, out, err = self.run_main(*arguments)
                self.assertEqual(code, 0, err)
                self.assertEqual(ran.call_args.kwargs['timeout'], 60)
                self.assertIn(f'SLOW row 1 {self.RID} p2 (no answer in 60s', out)
                self.assertIn('reviewer completion checks acceptance', out)
                self.assertNotIn('UNEVALUATED', out)
                self.assertNotIn('SATISFIED', out)
                self.assertEqual(self.path.read_text(), before)

    def test_v2_audit_launch_error_remains_unevaluated(self):
        self.write(self.v2(acceptance="test -d scripts"))
        with mock.patch.object(runner, 'run_in_group', side_effect=OSError('no shell')):
            code, out, _ = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn('UNEVALUATED row 1', out)
        self.assertNotIn('SLOW', out)

    def test_reviewer_completion_restores_priority_and_id_order(self):
        other = 't-ah-20261006-120001'
        (self.path.parent / "TODO.policy.json").write_text(json.dumps(
            {"grandfathered": [self.RID, other]}))
        self.write(self.v2(id=other, p=3), self.v2(p=1))
        code, _, err = self.run_main('--reviewer-ok', self.RID)
        self.assertEqual(code, 0, err)
        rows = runner.rows_of(self.path)
        self.assertEqual([item['id'] for item in rows], [self.RID, other])
        self.assertEqual(rows[0]['status'], 'done')

    def test_waiting_blocked_done_and_unfinished_dependency_cannot_complete(self):
        for fields in ({"status": "waiting_owner", "reason": "question"},
                       {"status": "blocked", "reason": "unknown dependency"},
                       {"status": "done"}, {"depends_on": ['t-ah-20261006-120001']}):
            self.write(self.v2(**fields))
            before = self.path.read_text()
            self.assertEqual(self.run_main('--reviewer-ok', self.RID)[0], 2)
            self.assertEqual(self.path.read_text(), before)

    def test_completed_rows_are_not_reported_as_stale(self):
        self.write(self.v2(status="done", acceptance="test -d scripts"))
        with mock.patch.object(runner, 'evaluate') as evaluate:
            self.assertEqual(self.run_main('--exit-on-satisfied')[0], 0)
        evaluate.assert_not_called()

    def test_external_repo_acceptance_runs_from_its_root(self):
        docs = self.path.parent / 'docs'
        docs.mkdir()
        queue = docs / 'TODO.jsonl'
        (docs / 'TODO.policy.json').write_text(json.dumps({"grandfathered": [self.RID]}))
        (self.path.parent / 'result').write_text('present')
        queue.write_text(self.v2(acceptance='test -f result') + '\n')
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = runner.main([str(queue), '--reviewer-ok', self.RID])
        self.assertEqual(code, 0, err.getvalue())

    def test_external_v2_audit_uses_queue_root_without_completing(self):
        docs = self.path.parent / 'docs'
        docs.mkdir()
        self.path = docs / 'TODO.jsonl'
        (docs / 'TODO.policy.json').write_text(json.dumps({"grandfathered": [self.RID]}))
        (docs.parent / 'result').write_text('present')
        self.write(self.v2(acceptance='test -f result'))
        before = self.path.read_text()
        for arguments in ((), ('--exit-on-satisfied',)):
            with self.subTest(arguments=arguments):
                code, out, err = self.run_main(*arguments)
                self.assertEqual(code, 1 if arguments else 0, err)
                self.assertIn('SATISFIED', out)
                self.assertEqual(self.path.read_text(), before)

    def test_acceptance_that_changes_queue_cannot_complete_stale_row(self):
        self.write(self.v2(acceptance='test -f result'))
        def changed(*args, **kwargs):
            self.write(self.v2(acceptance='test -f different'))
            return 'satisfied', 'exit 0'
        with mock.patch.object(runner, 'evaluate', side_effect=changed):
            code, out, err = self.run_main('--reviewer-ok', self.RID)
        self.assertEqual(code, 2)
        self.assertIn('queue changed during acceptance', err)
        self.assertEqual(json.loads(self.path.read_text())['status'], 'open')


class LaneDependencyTests(unittest.TestCase):
    """A `lane:<name>` entry is judged by check_todo.py's lane rule in a
    temporary repository holding the queue; never the real queue."""

    write = RunTodoDoneTests.write
    run_main = RunTodoDoneTests.run_main
    v2 = V2CompletionTests.v2
    RID = V2CompletionTests.RID

    def setUp(self):
        RunTodoDoneTests.setUp(self)
        # A hook running these tests may export GIT_DIR and friends, which
        # would point every git call at the outer repository.
        clean = {key: value for key, value in os.environ.items()
                 if not key.startswith("GIT_")}
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = self.path.parent
        (self.root / "TODO.policy.json").write_text(json.dumps({"grandfathered": [self.RID]}))
        self.git("init", "-q", "-b", "main")
        self.commit("base")

    def git(self, *args: str) -> str:
        return subprocess.run(
            ("git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args),
            check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message: str) -> None:
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def complete_with(self, *entries: str) -> tuple[int, str, str, str]:
        self.write(self.v2(depends_on=list(entries)))
        before = self.path.read_text()
        code, out, err = self.run_main("--reviewer-ok", self.RID)
        # On main a finished one-row vine is swept to TODO.done.jsonl.
        swept = self.path.with_name("TODO.done.jsonl")
        text = self.path.read_text() or swept.read_text()
        status = json.loads(text)["status"]
        if code:
            self.assertEqual(self.path.read_text(), before)
        return code, out, err, status

    def close_lane(self, name: str, closed: bool) -> None:
        farm = self.root / "harness" / "farm"
        farm.mkdir(parents=True, exist_ok=True)
        lane = {"lane": name, **({"closed_at": "2026-10-11T00:00:00Z"} if closed else {})}
        (farm / "lanes.jsonl").write_text(json.dumps(lane) + "\n")

    def test_a_lane_merged_into_head_lets_the_row_complete(self):
        self.git("branch", "lane/merged-1")
        self.commit("after the lane")
        code, out, err, status = self.complete_with("lane:merged-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(status, "done")
        self.assertIn("DONE", out)

    def test_a_closed_lane_whose_branch_is_gone_lets_the_row_complete(self):
        self.close_lane("gone-1", closed=True)
        code, _, err, status = self.complete_with("lane:gone-1")
        self.assertEqual(code, 0, err)
        self.assertEqual(status, "done")

    def test_an_unmerged_lane_refuses_and_says_why(self):
        self.git("checkout", "-q", "-b", "lane/open-1")
        self.commit("lane work")
        self.git("checkout", "-q", "main")
        self.close_lane("open-1", closed=True)  # closed_at counts only once the branch is gone
        code, _, err, status = self.complete_with("lane:open-1")
        self.assertEqual(code, 2)
        self.assertEqual(status, "open")
        self.assertIn("lane:open-1 (lane not merged and not closed: "
                      "branch lane/open-1 is not merged into HEAD)", err)

    def test_a_gone_lane_without_closed_at_refuses(self):
        self.close_lane("gone-2", closed=False)
        code, _, err, status = self.complete_with("lane:gone-2")
        self.assertEqual(code, 2)
        self.assertEqual(status, "open")
        self.assertIn("lane:gone-2 (lane not merged and not closed: "
                      "branch lane/gone-2 does not exist", err)

    def test_the_refusal_names_every_unmet_entry(self):
        other = "t-ah-20261006-120001"
        (self.root / "TODO.policy.json").write_text(json.dumps(
            {"grandfathered": [self.RID, other]}))
        self.git("branch", "lane/merged-2")
        self.write(self.v2(depends_on=[other, "lane:merged-2", "lane:absent-1"]),
                   self.v2(id=other))
        code, _, err = self.run_main("--reviewer-ok", self.RID)
        self.assertEqual(code, 2)
        self.assertIn(f"{other} (unfinished row: open)", err)
        self.assertIn("lane:absent-1 (lane not merged and not closed:", err)
        self.assertNotIn("lane:merged-2", err)

    def test_lane_entries_are_judged_in_the_queue_repository_under_a_hook(self):
        """t-ah-20261011-152647: a hook in a linked worktree exports GIT_DIR,
        which made check_todo's lane rule take docs/ for the top and miss
        harness/farm/lanes.jsonl. A queue under docs/ completes on a closed
        lane and still refuses on an unmerged one."""
        docs = self.root / "docs"
        docs.mkdir()
        (self.root / "TODO.policy.json").rename(docs / "TODO.policy.json")
        self.path = docs / "TODO.jsonl"
        self.close_lane("gone-3", closed=True)
        self.git("checkout", "-q", "-b", "lane/open-3")
        self.commit("lane work")
        self.git("checkout", "-q", "main")
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.root / ".git")}):
            code, _, err, status = self.complete_with("lane:gone-3", "lane:open-3")
            self.assertEqual(code, 2)
            self.assertEqual(status, "open")
            self.assertNotIn("lane:gone-3", err)
            self.assertIn("lane:open-3 (lane not merged and not closed: "
                          "branch lane/open-3 is not merged into HEAD)", err)
            code, _, err, status = self.complete_with("lane:gone-3")
            self.assertEqual(code, 0, err)
            self.assertEqual(status, "done")


class ProcessGroupTimeoutTests(unittest.TestCase):
    """The deadline holds for the whole tree the acceptance starts: a
    grandchild that keeps running must neither hold evaluate past its
    deadline nor survive it. Margins are generous and measured against the
    injected deadline, because a loaded machine stretches every step."""

    DEADLINE = 1.5  # long enough for the grandchild to start under load
    OUTLIVES = 60  # seconds the grandchild would run; far past any margin

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.dir = Path(self.temporary.name)

    def recorded_pids(self) -> list[int]:
        pid_file = self.dir / "pid"
        self.assertTrue(pid_file.exists(), "the descendants never started")
        return [int(pid) for pid in pid_file.read_text().split()]

    def assert_gone(self, pid: int) -> None:
        # Reparented and reaped by init, which may take a moment under load.
        give_up = time.monotonic() + 15
        while time.monotonic() < give_up:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        os.kill(pid, 9)
        self.fail(f"descendant {pid} outlived the deadline")

    def assert_all_gone(self) -> None:
        for pid in self.recorded_pids():
            self.assert_gone(pid)

    def evaluate_bounded(self, command: str, grace: float) -> tuple[str, str, float]:
        with mock.patch.object(runner, "KILL_GRACE_S", grace):
            started = time.monotonic()
            state, detail = runner.evaluate(
                command, cwd=self.dir, timeout=self.DEADLINE)
            return state, detail, time.monotonic() - started

    def test_a_grandchild_past_the_deadline_is_killed_and_does_not_hold_the_call(self):
        # The outer shell waits on an inner sh, which forks sleep: three
        # generations. Both pids are recorded, the sleeping one included, so
        # the check covers the deepest descendant and not only its shell.
        command = (f"sh -c 'echo out; sleep {self.OUTLIVES} & "
                   f"echo $$ $! > pid; wait'; true")
        state, detail, elapsed = self.evaluate_bounded(command, grace=5)
        self.assertEqual(state, "timed_out")
        self.assertEqual(detail, f"no answer in {self.DEADLINE}s")
        self.assertLess(elapsed, self.DEADLINE + 5 + 20)
        self.assertLess(elapsed, self.OUTLIVES / 2)
        self.assertEqual(len(self.recorded_pids()), 2)
        self.assert_all_gone()

    def test_a_group_that_ignores_sigterm_is_killed_after_the_grace(self):
        # An ignored signal stays ignored across fork and exec, so the
        # background sleep ignores it too and only SIGKILL ends it.
        command = (f"sh -c 'trap \"\" TERM; sleep {self.OUTLIVES} & "
                   f"echo $$ $! > pid; wait'; true")
        state, _, elapsed = self.evaluate_bounded(command, grace=0.5)
        self.assertEqual(state, "timed_out")
        self.assertLess(elapsed, self.DEADLINE + 0.5 + 20)
        self.assertLess(elapsed, self.OUTLIVES / 2)
        self.assertEqual(len(self.recorded_pids()), 2)
        self.assert_all_gone()

    def test_a_child_holding_the_output_past_the_deadline_is_timed_out(self):
        """The check is finished only when every holder of its output has
        exited: a parent that exits 0 at once while its child keeps the
        inherited output open has not answered, as under capture_output."""
        command = ("python3 -c \"import subprocess, sys; "
                   "child = subprocess.Popen([sys.executable, '-c', "
                   f"'import time; time.sleep({self.OUTLIVES})']); "
                   "open('pid', 'w').write(str(child.pid))\"")
        state, detail, elapsed = self.evaluate_bounded(command, grace=5)
        self.assertEqual(state, "timed_out")
        self.assertEqual(detail, f"no answer in {self.DEADLINE}s")
        self.assertLess(elapsed, self.OUTLIVES / 2)
        self.assert_all_gone()

    def test_a_child_holding_the_output_briefly_is_waited_for(self):
        """Within the deadline the call returns only after the output's last
        holder has exited, so the child's final write is already done."""
        command = ("python3 -c \"import subprocess, sys; "
                   "subprocess.Popen([sys.executable, '-c', "
                   "'import time; time.sleep(0.5); open(\\'marker\\', \\'w\\')'])\"")
        state, detail = runner.evaluate(command, cwd=self.dir, timeout=30)
        self.assertEqual((state, detail), ("satisfied", "exit 0"))
        self.assertTrue((self.dir / "marker").exists())

    def test_a_command_within_its_deadline_keeps_its_exit_status(self):
        self.assertEqual(runner.evaluate("exit 0", cwd=self.dir, timeout=30),
                         ("satisfied", "exit 0"))
        self.assertEqual(runner.evaluate("exit 3", cwd=self.dir, timeout=30),
                         ("open", "exit 3"))

    def test_the_audit_path_reports_a_real_runaway_as_slow(self):
        """End to end through report(): the audit returns within its deadline
        and labels the row SLOW, as it did when only the shell was killed."""
        rid = "t-ah-20261006-120000"
        docs = self.dir / "docs"  # so the acceptance runs from self.dir
        docs.mkdir()
        path = docs / "TODO.jsonl"
        (docs / "TODO.policy.json").write_text(
            json.dumps({"grandfathered": [rid]}))
        path.write_text(json.dumps({
            "id": rid, "body": "Work", "p": 2, "status": "open",
            "acceptance": (f"sh -c 'sleep {self.OUTLIVES} & echo $$ $! > pid; "
                           f"wait'; true"),
        }) + "\n")
        out = io.StringIO()
        with mock.patch.object(runner, "TIMEOUT_S", self.DEADLINE), \
                mock.patch.object(runner, "KILL_GRACE_S", 5):
            started = time.monotonic()
            runner.report(path, file=out)
            elapsed = time.monotonic() - started
        self.assertIn(f"SLOW row 1 {rid} p2 (no answer in {self.DEADLINE}s", out.getvalue())
        self.assertLess(elapsed, self.OUTLIVES / 2)
        self.assert_all_gone()


if __name__ == "__main__":
    unittest.main()


class VineSweepTests(unittest.TestCase):
    """d-ah-20261013-122756: finished rows leave the queue by whole vine, moved
    byte for byte to TODO.done.jsonl, in a scratch repository on main whose
    rows are written by new_todo.py, so receipts and the gate are real."""
    UNIT = "d-ah-20261013-122756"
    OTHER = "d-ah-20261007-021526"

    def setUp(self):
        import new_todo
        self.new_todo = new_todo
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        clean = {key: value for key, value in os.environ.items()
                 if not key.startswith("GIT_")}
        patcher = mock.patch.dict(os.environ, clean | {"CHECK_TODO_TODAY": "2026-10-13"},
                                  clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = Path(self.temporary.name).resolve()
        self.docs = self.root / "docs"
        units = self.docs / "decisions" / "units"
        units.mkdir(parents=True)
        for unit in (self.UNIT, self.OTHER):
            (units / f"{unit}.md").write_text("# unit\n")
        (self.docs / "TODO.policy.json").write_text('{"grandfathered": []}')
        self.path = self.docs / "TODO.jsonl"
        self.path.write_text("")
        self.swept = self.docs / "TODO.done.jsonl"
        self.git("init", "-q", "-b", "main")
        self.commit("init")
        self.second = 0

    git = LaneDependencyTests.git
    run_main = RunTodoDoneTests.run_main

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", message)

    def add(self, decision=None, **fields):
        from datetime import datetime
        self.second += 1
        payload = {"body": "Work", "p": 2, "decision": decision or self.UNIT,
                   "owned_paths": ["x"], "origin": "test", **fields}
        return self.new_todo.add(self.path, payload,
                                 datetime(2026, 10, 13, 9, 0, self.second))

    def ids(self, path):
        return list(runner.check_todo._rows_by_id(
            path.read_text() if path.exists() else ""))

    def gate(self):
        result = subprocess.run(
            [sys.executable, str(Path(runner.check_todo.__file__).resolve()),
             str(self.path)], cwd=self.root, capture_output=True, text=True)
        return result.returncode, result.stderr

    def test_rows_join_by_depends_on_origin_and_shared_decision(self):
        rows = [
            {"id": "t-ah-20261013-090001", "decision": self.UNIT},
            {"id": "t-ah-20261013-090002", "decision": self.OTHER},
            {"id": "t-ah-20261013-090003", "decision": "d-ah-20261013-000001",
             "depends_on": ["t-ah-20261013-090002", "lane:x-1"]},
            {"id": "t-ah-20261013-090004", "decision": "d-ah-20261013-000002",
             "origin": "t-ah-20261013-090003"},
            {"id": "t-ah-20261013-090005", "decision": self.UNIT},
            {"id": "t-ah-20261013-090006", "decision": "d-ah-20261013-000003",
             "origin": "seat:verifier", "depends_on": ["t-ah-20261001-000000"]},
        ]
        text = "".join(json.dumps(row) + "\n" for row in rows)
        self.assertEqual(runner.vines(text), [
            ["t-ah-20261013-090001", "t-ah-20261013-090005"],
            ["t-ah-20261013-090002", "t-ah-20261013-090003", "t-ah-20261013-090004"],
            ["t-ah-20261013-090006"]])

    def test_the_last_completion_moves_the_whole_vine_in_queue_order(self):
        first = self.add()
        second = self.add(depends_on=[first])
        other = self.add(decision=self.OTHER)
        self.commit("rows")
        code, _, err = self.run_main("--reviewer-ok", first)
        self.assertEqual(code, 0, err)
        self.assertFalse(self.swept.exists())  # second is still open
        before = self.path.read_text()
        code, out, err = self.run_main("--reviewer-ok", second)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.ids(self.path), [other])
        self.assertEqual(self.ids(self.swept), [first, second])
        held = {json.loads(line)["id"]: line for line in before.splitlines()}
        swept = self.swept.read_text().splitlines()
        self.assertEqual(swept[0], held[first])  # byte for byte
        self.assertEqual(json.loads(swept[1]),
                         json.loads(held[second]) | {"status": "done"})
        self.assertIn("VINES 2, 1 finished, 2 rows moved", out)
        self.git("add", "-A")  # the completion and the move, one commit
        code, err = self.gate()
        self.assertEqual(code, 0, err)

    def test_a_vine_with_a_dropped_row_is_finished(self):
        first = self.add()
        second = self.add()
        self.commit("rows")
        self.new_todo.drop(self.path, first, {"reason": f"won't do ({self.UNIT})"})
        self.commit("drop")
        code, _, err = self.run_main("--reviewer-ok", second)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.ids(self.path), [])
        self.assertEqual(self.ids(self.swept), [first, second])

    def test_a_lane_queue_is_never_swept(self):
        first = self.add()
        self.commit("row")
        self.git("checkout", "-q", "-b", "lane/unit-1")
        code, _, err = self.run_main("--reviewer-ok", first)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.ids(self.path), [first])
        self.assertFalse(self.swept.exists())
        self.commit("done on the lane")
        code, _, err = self.run_main("--sweep")
        self.assertEqual(code, 2)
        self.assertIn("not on branch main", err)
        self.assertFalse(self.swept.exists())

    def test_sweep_moves_finished_vines_without_completing_a_row(self):
        first = self.add()
        other = self.add(decision=self.OTHER)
        self.commit("rows")
        self.git("checkout", "-q", "-b", "lane/unit-1")
        self.assertEqual(self.run_main("--reviewer-ok", first)[0], 0)
        self.commit("done on the lane")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--ff-only", "lane/unit-1")
        before = self.path.read_text()
        code, out, err = self.run_main("--sweep", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.path.read_text(), before)
        self.assertFalse(self.swept.exists())
        self.assertIn(f"VINE 1 rows SWEEP: {first}", out)
        self.assertIn(f"VINE 1 rows HELD by 1 unfinished: {other}", out)
        self.assertIn("VINES 2, 1 finished, 1 rows to move", out)
        code, out, err = self.run_main("--sweep")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.ids(self.path), [other])
        self.assertEqual(self.swept.read_text().splitlines(),
                         [line for line in before.splitlines() if first in line])
        self.git("add", "-A")
        code, err = self.gate()
        self.assertEqual(code, 0, err)
        self.commit("sweep")
        code, out, _ = self.run_main("--sweep")
        self.assertEqual((code, self.swept.read_text().count("\n")), (0, 1))
        self.assertIn("0 rows moved", out)

    def test_a_later_sweep_appends_after_the_earlier_one(self):
        first = self.add()
        other = self.add(decision=self.OTHER)
        self.commit("rows")
        self.assertEqual(self.run_main("--reviewer-ok", first)[0], 0)
        self.commit("first swept")
        earlier = self.swept.read_text()
        self.assertEqual(self.run_main("--reviewer-ok", other)[0], 0)
        self.assertTrue(self.swept.read_text().startswith(earlier))
        self.assertEqual(self.ids(self.swept), [first, other])
        self.git("add", "-A")
        self.assertEqual(self.gate()[0], 0)

    def test_a_row_depending_on_a_swept_row_completes(self):
        first = self.add()
        self.commit("row")
        self.assertEqual(self.run_main("--reviewer-ok", first)[0], 0)
        self.commit("swept")
        later = self.add(decision=self.OTHER, depends_on=[first])
        self.commit("later")
        code, _, err = self.run_main("--reviewer-ok", later)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.ids(self.swept), [first, later])

    def test_dry_run_and_sweep_are_their_own_mode(self):
        with self.assertRaises(SystemExit):
            self.run_main("--dry-run")
        with self.assertRaises(SystemExit):
            self.run_main("--sweep", "--reviewer-ok", "t-ah-20261013-090001")

    def test_sweep_preserves_crlf_bytes(self):
        first = self.add()
        self.new_todo.update(self.path, first, {"status": "done"}, reviewer_ok=True)
        before = self.path.read_bytes().replace(b"\n", b"\r\n")
        self.path.write_bytes(before)
        self.commit("finished CRLF row")
        code, _, err = self.run_main("--sweep")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.swept.read_bytes(), before)
        self.git("add", "-A")
        self.assertEqual(self.gate()[0], 0)

    def test_sweep_preserves_an_unterminated_last_row(self):
        first = self.add()
        self.new_todo.update(self.path, first, {"status": "done"}, reviewer_ok=True)
        before = self.path.read_bytes().removesuffix(b"\n")
        self.path.write_bytes(before)
        self.commit("finished last row")
        code, _, err = self.run_main("--sweep")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.swept.read_bytes(), before)
        self.git("add", "-A")
        self.assertEqual(self.gate()[0], 0)

    def test_completion_preserves_the_bytes_of_already_finished_rows(self):
        first = self.add(body="Première étape")
        second = self.add(depends_on=[first])
        self.new_todo.update(self.path, first, {"status": "done"}, reviewer_ok=True)
        lines = self.path.read_text().splitlines()
        lines[0] = json.dumps(json.loads(lines[0]), ensure_ascii=True, separators=(",", ":"))
        self.path.write_text("\n".join(lines) + "\n")
        self.commit("formatted finished row")
        code, _, err = self.run_main("--reviewer-ok", second)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.swept.read_bytes().splitlines()[0], lines[0].encode())

    def test_completion_preserves_an_unterminated_finished_sibling(self):
        first = self.add(p=1)
        second = self.add()
        self.new_todo.update(self.path, second, {"status": "done"}, reviewer_ok=True)
        before = self.path.read_bytes().removesuffix(b"\n")
        self.path.write_bytes(before)
        self.commit("finished sibling without trailing newline")
        last = before.split(b"\n")[-1]
        code, _, err = self.run_main("--reviewer-ok", first)
        self.assertEqual(code, 0, err)
        self.assertTrue(self.swept.read_bytes().endswith(last))

    def test_swept_rows_still_connect_live_descendants_into_one_vine(self):
        first = self.add()
        self.commit("row")
        self.assertEqual(self.run_main("--reviewer-ok", first)[0], 0)
        self.commit("swept ancestor")
        second = self.add(decision=self.OTHER, origin=first)
        third_unit = "d-ah-20261013-000001"
        (self.docs / "decisions" / "units" / f"{third_unit}.md").write_text("# unit\n")
        third = self.add(decision=third_unit, origin=first)
        self.commit("descendants")
        self.new_todo.update(self.path, second, {"status": "done"}, reviewer_ok=True)
        code, out, err = self.run_main("--sweep")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.ids(self.path), [second, third], out)
        self.assertEqual(self.ids(self.swept), [first])
        before = self.path.read_text()
        with self.assertRaisesRegex(SystemExit, "finished whole vines"):
            self.new_todo.move(self.path, before, [before.splitlines()[0]])

    def test_a_repeated_reviewer_ok_refuses_before_any_acceptance(self):
        """t-ah-20261013-211010: argparse kept only the last --reviewer-ok, so
        the first named row was silently ignored. One row per run."""
        first = self.add(acceptance="test -d .")
        second = self.add(decision=self.OTHER, acceptance="test -d .")
        self.commit("rows")
        before = self.path.read_bytes()
        with mock.patch.object(runner, "evaluate") as ran:
            code, out, err = self.run_main("--reviewer-ok", first, "--reviewer-ok", second)
        self.assertEqual(code, 2, out)
        ran.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn(first, err)
        self.assertIn(second, err)
        self.assertIn("NEXT: run one row at a time", err)

    def test_a_second_done_run_on_an_uncommitted_sweep_carries_it(self):
        """t-ah-20261013-205333: the first run sweeps a vine holding a row HEAD
        has as dropped; before that sweep is committed, a second run completes
        another row and carries the earlier sweep into the same commit."""
        dropped = self.add()
        first = self.add()
        second = self.add(decision=self.OTHER)
        self.commit("rows")
        self.new_todo.drop(self.path, dropped, {"reason": f"won't do ({self.UNIT})"})
        self.commit("drop")
        code, _, err = self.run_main("--reviewer-ok", first)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.ids(self.swept), [dropped, first])
        earlier = self.swept.read_text()
        code, _, err = self.run_main("--reviewer-ok", second)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.ids(self.path), [])
        self.assertTrue(self.swept.read_text().startswith(earlier))
        self.assertEqual(self.ids(self.swept), [dropped, first, second])
        self.git("add", "-A")  # both completions and both moves, one commit
        code, err = self.gate()
        self.assertEqual(code, 0, err)
