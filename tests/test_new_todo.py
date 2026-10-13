"""The TODO row id allocator: distinct ids across worktrees, and the backfill."""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_todo
import new_todo

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "new_todo.py"
FIXED = datetime(2026, 9, 20, 14, 30, 12)
UNIT = "d-ah-20261007-021526"


def row(body: str = "Do the work", p: int = 2, **fields: object) -> dict:
    return {"body": body, "p": p, "done": "test -f result.txt", **fields}


def ruled(row_fields: dict) -> dict:
    return {**row_fields, "decision": UNIT}


def enable_policy(directory: Path) -> None:
    """A policy with nothing grandfathered, and the unit rows name."""
    (directory / "TODO.policy.json").write_text('{"grandfathered": []}')
    units = directory / "decisions" / "units"
    units.mkdir(parents=True, exist_ok=True)
    (units / f"{UNIT}.md").write_text("# u\n")


class CleanEnv(unittest.TestCase):
    """Every test runs without GIT_* variables, so one started from inside a
    commit hook cannot aim git at the hook's repository."""

    def setUp(self) -> None:
        env = mock.patch.dict(
            os.environ,
            {k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
            clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()

    def git(self, *args: str, cwd: Path, env: dict | None = None) -> str:
        done = subprocess.run(
            ("git", "-c", "user.name=t", "-c", "user.email=t@t", *args),
            cwd=cwd, check=True, capture_output=True, text=True,
            env={**os.environ, **(env or {})})
        return done.stdout


class AddTests(CleanEnv):
    def setUp(self) -> None:
        super().setUp()
        self.queue = self.base / "TODO.jsonl"
        enable_policy(self.base)

    def test_without_a_policy_nothing_is_written(self) -> None:
        (self.base / "TODO.policy.json").unlink()
        with self.assertRaises(SystemExit) as caught:
            new_todo.add(self.queue, ruled(row()), FIXED)
        self.assertIn("no TODO.policy.json", str(caught.exception))
        self.assertFalse(self.queue.exists())

    def test_outside_git_the_id_is_the_write_time_and_goes_first(self) -> None:
        new_id = new_todo.add(self.queue, ruled(row()), FIXED)
        self.assertEqual(new_id, "t-ah-20260920-143012")
        line = self.queue.read_text(encoding="utf-8")
        self.assertTrue(line.startswith('{"id": "t-ah-20260920-143012", "body"'))
        self.assertEqual(check_todo.check_file(self.queue).returncode, 0)

    def test_an_id_already_in_the_queue_steps_to_the_next_second(self) -> None:
        new_todo.add(self.queue, ruled(row()), FIXED)
        self.assertEqual(new_todo.add(self.queue, ruled(row("Other")), FIXED),
                         "t-ah-20260920-143013")
        self.assertEqual(len(self.queue.read_text().splitlines()), 2)

    def test_legacy_add_restores_priority_and_id_order(self) -> None:
        first = new_todo.add(self.queue, ruled(row(p=3)), FIXED)
        second = new_todo.add(self.queue, ruled(row(p=1)), FIXED)
        lines = self.queue.read_text().splitlines()
        self.queue.write_text('\n'.join(reversed(lines)) + '\n')
        third = new_todo.add(self.queue, ruled(row(p=1)), datetime(2026, 9, 19))
        self.assertEqual(list(check_todo._rows_by_id(self.queue.read_text())),
                         [third, second, first])

    def test_a_row_carrying_an_id_is_refused(self) -> None:
        with self.assertRaises(SystemExit):
            new_todo.add(self.queue, row(id="t-ah-20260920-143012"), FIXED)
        self.assertFalse(self.queue.exists())

    def test_a_row_without_decision_writes_nothing(self) -> None:
        self.queue.write_text("")
        with self.assertRaises(SystemExit) as caught:
            new_todo.add(self.queue, row(), FIXED)
        self.assertIn("missing key 'decision'", str(caught.exception))
        self.assertEqual(self.queue.read_text(), "")

    def test_a_row_naming_a_missing_unit_writes_nothing(self) -> None:
        with self.assertRaises(SystemExit) as caught:
            new_todo.add(self.queue, row(decision="d-ah-20200101-000000"), FIXED)
        self.assertIn("which is not a unit", str(caught.exception))
        self.assertFalse(self.queue.exists())

    def test_a_queue_without_a_final_newline_gets_one(self) -> None:
        self.queue.write_text(json.dumps(
            ruled(row("First")) | {"id": "t-ah-20260101-000000"}))
        new_todo.add(self.queue, ruled(row()), FIXED)
        self.assertEqual(len(self.queue.read_text().splitlines()), 2)
        self.assertEqual(check_todo.check_file(self.queue).returncode, 0)

    def test_the_command_reads_the_row_on_stdin_and_prints_the_id(self) -> None:
        done = subprocess.run(
            (sys.executable, str(SCRIPT), "add", "--queue", str(self.queue)),
            input=json.dumps(ruled(row())), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(check_todo.is_row_id(done.stdout.strip()))


class WorktreeClaimTests(CleanEnv):
    """Two worktrees each have their own queue file; only the claim in the
    common git directory sees both."""

    def setUp(self) -> None:
        super().setUp()
        self.main = self.base / "main"
        self.main.mkdir()
        self.git("init", "-q", cwd=self.main)
        (self.main / "TODO.jsonl").write_text("")
        enable_policy(self.main)
        self.git("add", ".", cwd=self.main)
        self.git("commit", "-q", "--no-verify", "-m", "init", cwd=self.main)
        self.other = self.base / "other"
        self.git("worktree", "add", "-q", str(self.other), "-b", "other",
                 cwd=self.main)

    def test_the_same_second_in_two_worktrees_yields_two_ids(self) -> None:
        first = new_todo.add(self.main / "TODO.jsonl", ruled(row()), FIXED)
        second = new_todo.add(self.other / "TODO.jsonl", ruled(row()), FIXED)
        self.assertEqual(first, "t-ah-20260920-143012")
        self.assertEqual(second, "t-ah-20260920-143013")
        claims = self.main / ".git" / "todo-ids"
        self.assertEqual(sorted(p.name for p in claims.iterdir()),
                         [first, second])

    def test_the_claim_lands_in_the_scratch_repository_not_this_one(self) -> None:
        here = Path(__file__).resolve().parents[1]
        common = subprocess.run(
            ("git", "-C", str(here), "rev-parse", "--git-common-dir"),
            capture_output=True, text=True)
        new_todo.add(self.main / "TODO.jsonl", ruled(row()), FIXED)
        if common.returncode == 0:
            real = Path(here, common.stdout.strip()).resolve() / "todo-ids"
            self.assertFalse((real / "t-ah-20260920-143012").exists())
        self.assertTrue((self.main / ".git" / "todo-ids"
                         / "t-ah-20260920-143012").exists())


class BackfillTests(CleanEnv):
    def setUp(self) -> None:
        super().setUp()
        self.repo = self.base / "repo"
        (self.repo / "docs").mkdir(parents=True)
        self.queue = self.repo / "docs" / "TODO.jsonl"
        self.git("init", "-q", cwd=self.repo)

    def commit(self, when: str, *rows: dict) -> None:
        self.queue.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n"
                                      for r in rows), encoding="utf-8")
        self.git("add", ".", cwd=self.repo)
        self.git("commit", "-q", "--no-verify", "-m", when, cwd=self.repo,
                 env={"GIT_COMMITTER_DATE": when, "GIT_AUTHOR_DATE": when})

    def test_each_row_takes_the_commit_that_first_added_it(self) -> None:
        first, second = row("First — task"), row("Second task")
        third = row("Third task")
        self.commit("2026-09-01T09:00:00", first, second)
        self.commit("2026-09-02T10:00:00", first, second, third)
        # A later change of p must not move the row's birth.
        self.commit("2026-09-03T11:00:00", first | {"p": 1}, second, third)
        ids = new_todo.backfill(self.queue, FIXED)
        self.assertEqual(ids, ["t-ah-20260901-090000",
                               "t-ah-20260901-090001",  # shared second stepped
                               "t-ah-20260902-100000"])
        lines = self.queue.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], '{"id": "t-ah-20260901-090000", '
                         + json.dumps(first | {"p": 1}, ensure_ascii=False)[1:])
        policy = json.loads((self.repo / "docs" / "TODO.policy.json").read_text())
        self.assertEqual(policy, {"grandfathered": sorted(ids)})
        self.assertEqual(check_todo.check_file(self.queue).returncode, 0)

    def test_a_row_no_commit_holds_takes_the_current_time(self) -> None:
        self.commit("2026-09-01T09:00:00", row("First"))
        with self.queue.open("a") as stream:
            stream.write(json.dumps(row("Uncommitted")) + "\n")
        ids = new_todo.backfill(self.queue, FIXED)
        self.assertEqual(ids, ["t-ah-20260901-090000", "t-ah-20260920-143012"])

    def test_backfill_refuses_once_a_policy_exists(self) -> None:
        self.commit("2026-09-01T09:00:00", row())
        new_todo.backfill(self.queue, FIXED)
        before = self.queue.read_text()
        with self.assertRaises(SystemExit):
            new_todo.backfill(self.queue, FIXED)
        self.assertEqual(self.queue.read_text(), before)

    def test_backfill_sorts_without_changing_row_contents(self) -> None:
        self.commit("2026-09-01T09:00:00", row("Low", p=3), row("High", p=1))
        ids = new_todo.backfill(self.queue, FIXED)
        rows = list(check_todo._rows_by_id(self.queue.read_text()).values())
        self.assertEqual([item['id'] for item in rows], list(reversed(ids)))
        self.assertEqual([item['body'] for item in rows], ['High', 'Low'])

    def test_the_backfill_commit_passes_the_staged_check(self) -> None:
        self.commit("2026-09-01T09:00:00", row())
        new_todo.backfill(self.queue, FIXED)
        self.git("add", ".", cwd=self.repo)
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(check_todo.main([str(self.queue)]), 0, err.getvalue())


class V2WriterTests(CleanEnv):
    def setUp(self):
        super().setUp()
        self.queue = self.base / "TODO.jsonl"
        enable_policy(self.base)
        self.git("init", "-q", cwd=self.base)
        self.queue.write_text("")
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "init", cwd=self.base)

    def payload(self, **fields):
        return {"body": "Work", "p": 2, "decision": UNIT,
                "owned_paths": ["scripts/**"], **fields}

    def test_add_defaults_open_and_enforces_one_row_admission(self):
        # One row per phase (d-ah-20261007-111159): a second initial row is
        # admitted only when it lists the first in depends_on.
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        self.assertEqual(json.loads(self.queue.read_text())["status"], "open")
        self.git("add", ".", cwd=self.base)
        self.assertEqual(check_todo.check_file(self.queue).returncode, 0)
        before = self.queue.read_text()
        with self.assertRaisesRegex(SystemExit, f"must list {rid}"):
            new_todo.add(self.queue, self.payload(), FIXED)
        self.assertEqual(self.queue.read_text(), before)
        new_todo.add(self.queue, self.payload(origin=rid), FIXED)
        self.git("add", ".", cwd=self.base)
        self.assertEqual(check_todo.check_file(self.queue).returncode, 0)

    def test_mutable_updates_and_done_refusal(self):
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        new_todo.update(self.queue, rid, {"status": "waiting_owner", "reason": "question"})
        self.git("add", ".", cwd=self.base)
        self.assertEqual(check_todo.check_file(self.queue).returncode, 0)
        for change in ({"p": 1}, {"status": "done"}, {"status": "invalid"}):
            before = self.queue.read_text()
            with self.assertRaises(SystemExit):
                new_todo.update(self.queue, rid, change)
            self.assertEqual(self.queue.read_text(), before)
        new_todo.update(self.queue, rid, {"status": "open", "reason": "owner: proceed"})

    def test_manual_changes_cannot_be_laundered_by_script(self):
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "admit", cwd=self.base)
        row = json.loads(self.queue.read_text())
        row["status"] = "blocked"
        row["reason"] = "manual edit"
        self.queue.write_text(json.dumps(row) + '\n')
        before = self.queue.read_text()
        with self.assertRaisesRegex(SystemExit, "unscripted changes"):
            new_todo.update(self.queue, rid, {"status": "open"})
        self.assertEqual(self.queue.read_text(), before)

    def test_done_status_is_final_before_and_after_commit(self):
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        new_todo.update(self.queue, rid, {"status": "done"}, reviewer_ok=True)
        for committed in (False, True):
            if committed:
                self.git("add", ".", cwd=self.base)
                self.git("commit", "--no-verify", "-qm", "complete", cwd=self.base)
            for status in ("open", "waiting_owner", "blocked"):
                for reviewer_ok in (False, True):
                    with self.subTest(committed=committed, status=status, reviewer_ok=reviewer_ok):
                        before = self.queue.read_text()
                        with self.assertRaisesRegex(SystemExit, "done row .* is final"):
                            new_todo.update(self.queue, rid,
                                            {"status": status, "reason": "returning defect"},
                                            reviewer_ok=reviewer_ok)
                        self.assertEqual(self.queue.read_text(), before)

    def test_next_write_sorts_reordered_rows_before_and_after_commit(self):
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        new_todo.add(self.queue, self.payload(origin=rid), FIXED)
        for committed in (False, True):
            if committed:
                self.git("add", ".", cwd=self.base)
                self.git("commit", "--no-verify", "-qm", "admit", cwd=self.base)
            before = self.queue.read_text()
            self.queue.write_text(''.join(line + '\n' for line in reversed(before.splitlines())))
            new_todo.update(self.queue, rid, {"reason": "answer"})
            rows = list(check_todo._rows_by_id(self.queue.read_text()).values())
            self.assertEqual(rows, sorted(rows, key=lambda row: (row['p'], row['id'])))
            self.git('add', '.', cwd=self.base)
            self.assertEqual(check_todo.check_file(self.queue).returncode, 0)

    def test_add_sorts_by_priority_then_oldest_id(self):
        rid = new_todo.add(self.queue, self.payload(p=3), FIXED)
        early = new_todo.add(self.queue, self.payload(p=1, origin=rid), FIXED)
        earlier = new_todo.add(self.queue, self.payload(p=1, origin=rid),
                               datetime(2026, 9, 19, 0, 0, 0))
        self.assertEqual(list(check_todo._rows_by_id(self.queue.read_text())),
                         [earlier, early, rid])

    def test_writer_cannot_reopen_an_uncommitted_completion(self):
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        new_todo.update(self.queue, rid, {"status": "done"}, reviewer_ok=True)
        before = self.queue.read_text()
        row = json.loads(before)
        row["status"] = "open"
        after = json.dumps(row) + '\n'
        with self.assertRaisesRegex(SystemExit, "done row .* is final"):
            new_todo.write_queue(self.queue, before, after)
        self.assertEqual(self.queue.read_text(), before)

    def test_cli_update_writes_and_missing_id_refuses(self):
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        result = subprocess.run([sys.executable, str(SCRIPT), "update", "--id", rid,
                                 "--queue", str(self.queue)], input='{"reason":"answer"}',
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        with self.assertRaises(SystemExit):
            new_todo.update(self.queue, "missing", {"status": "open"})

    def test_receipt_is_rejected_after_head_queue_changes(self):
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        self.git('add', '.', cwd=self.base)
        self.git('commit', '--no-verify', '-qm', 'admit', cwd=self.base)
        new_todo.update(self.queue, rid, {'reason': 'first answer'})
        first = self.queue.read_text()
        new_todo.update(self.queue, rid, {'reason': 'later answer'})
        self.git('add', '.', cwd=self.base)
        self.git('commit', '--no-verify', '-qm', 'update', cwd=self.base)
        self.queue.write_text(first)
        self.git('add', '.', cwd=self.base)
        result = check_todo.check_file(self.queue)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any('through the queue scripts' in line for line in result.violations))



class RenewTests(CleanEnv):
    """d-ah-20261011-124733: `checked` is set on add and by renew, which
    records why the row is kept; update writes neither."""
    TODAY = date(2026, 10, 20)
    payload = V2WriterTests.payload

    def setUp(self):
        super().setUp()
        self.queue = self.base / "TODO.jsonl"
        enable_policy(self.base)
        self.git("init", "-q", cwd=self.base)
        self.queue.write_text("")
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "init", cwd=self.base)
        self.rid = new_todo.add(self.queue, self.payload(), FIXED)

    def row(self):
        return check_todo._rows_by_id(self.queue.read_text())[self.rid]

    def assert_refused(self, call, pattern):
        before = self.queue.read_text()
        with self.assertRaisesRegex(SystemExit, pattern):
            call()
        self.assertEqual(self.queue.read_text(), before)

    def test_add_sets_checked_to_the_write_day(self):
        self.assertEqual(self.row()["checked"], "2026-09-20")

    def test_add_refuses_a_supplied_checked_or_kept(self):
        for fields in ({"checked": "2030-01-01"}, {"kept": "why"}):
            with self.subTest(fields=fields):
                self.assert_refused(lambda: new_todo.add(
                    self.queue, self.payload(origin=self.rid, **fields), FIXED),
                    "checked is set here")

    def test_renew_sets_checked_and_kept_with_a_receipt(self):
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "admit", cwd=self.base)
        new_todo.renew(self.queue, self.rid, {"kept": "owner still wants it"}, self.TODAY)
        row = self.row()
        self.assertEqual((row["checked"], row["kept"]), ("2026-10-20", "owner still wants it"))
        self.git("add", ".", cwd=self.base)
        result = check_todo.check_file(self.queue)
        self.assertEqual(result.returncode, 0, result.violations)
        # The receipt binds the renewal, so a later hand edit of it is refused.
        self.queue.write_text(self.queue.read_text().replace("2026-10-20", "2026-10-21"))
        self.git("add", ".", cwd=self.base)
        self.assertTrue(any("through the queue scripts" in v
                            for v in check_todo.check_file(self.queue).violations))

    def test_renew_refuses_a_missing_or_blank_kept(self):
        for changes in ({}, {"kept": ""}, {"kept": "   "}, {"kept": None},
                        {"kept": ["why"]}, {"kept": "why", "status": "open"},
                        {"checked": "2026-10-20"}, ["why"]):
            with self.subTest(changes=changes):
                self.assert_refused(lambda: new_todo.renew(
                    self.queue, self.rid, changes, self.TODAY), "renew")

    def test_renew_refuses_a_done_row(self):
        new_todo.update(self.queue, self.rid, {"status": "done"}, reviewer_ok=True)
        self.assert_refused(lambda: new_todo.renew(
            self.queue, self.rid, {"kept": "why"}, self.TODAY), "cannot be renewed")

    def test_renew_refuses_an_unknown_row(self):
        self.assert_refused(lambda: new_todo.renew(
            self.queue, "t-ah-20200101-000000", {"kept": "why"}, self.TODAY),
            "exactly one row")

    def test_update_refuses_checked_and_kept(self):
        for changes in ({"checked": "2026-10-20"}, {"kept": "why"},
                        {"status": "open", "checked": "2026-10-20"}):
            with self.subTest(changes=changes):
                self.assert_refused(lambda: new_todo.update(
                    self.queue, self.rid, changes), "written by renew")

    def test_cli_renew_reads_kept_on_stdin_and_sets_today(self):
        command = [sys.executable, str(SCRIPT), "renew", "--id", self.rid,
                   "--queue", str(self.queue)]
        result = subprocess.run(command, input='{"kept": "still blocking the run"}',
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, f"{self.rid}\n")
        self.assertEqual(self.row()["checked"], date.today().isoformat())
        self.assertEqual(self.row()["kept"], "still blocking the run")
        before = self.queue.read_text()
        for stdin in ('{"kept": ""}', '{}'):
            result = subprocess.run(command, input=stdin, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
        result = subprocess.run(command[:3] + command[5:], input='{"kept": "x"}',
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("renew requires --id", result.stderr)
        self.assertEqual(self.queue.read_text(), before)

    def test_an_expired_row_stays_renewable_and_closable(self):
        # Expiry is the check command's verdict, never the writer's.
        new_todo.renew(self.queue, self.rid, {"kept": "why"}, date(2000, 1, 1))
        new_todo.renew(self.queue, self.rid, {"kept": "why"}, self.TODAY)
        new_todo.update(self.queue, self.rid, {"status": "done"}, reviewer_ok=True)
        self.assertEqual(self.row()["status"], "done")



class LaneDependencyTests(V2WriterTests):
    """d-ah-20261011-135836: depends_on takes row ids and lane:<name>."""

    def test_add_and_update_accept_a_lane_entry(self):
        first = new_todo.add(self.queue, self.payload(depends_on=["lane:todo-expiry-1"]), FIXED)
        self.assertEqual(json.loads(self.queue.read_text())["depends_on"],
                         ["lane:todo-expiry-1"])
        new_todo.update(self.queue, first, {"depends_on": ["lane:farm-close-1"]})
        self.assertEqual(json.loads(self.queue.read_text())["depends_on"],
                         ["lane:farm-close-1"])

    def test_a_malformed_entry_is_refused_and_nothing_is_written(self):
        first = new_todo.add(self.queue, self.payload(), FIXED)
        before = self.queue.read_bytes()
        for entry in ("lane:", "lane:Bad", "lane:a/b", "lane:a b", "todo-expiry-1",
                      "t-ah-2026-0911"):
            with self.subTest(entry=entry):
                with self.assertRaises(SystemExit) as raised:
                    new_todo.update(self.queue, first, {"depends_on": [entry]})
                self.assertIn("'depends_on' entry", str(raised.exception))
                self.assertEqual(self.queue.read_bytes(), before)
                with self.assertRaises(SystemExit) as raised:
                    new_todo.add(self.queue, self.payload(origin="o", depends_on=[entry]),
                                 FIXED)
                self.assertIn("'depends_on' entry", str(raised.exception))
                self.assertEqual(self.queue.read_bytes(), before)


class DropTests(CleanEnv):
    """d-ah-20261011-142414: drop is the one way to `dropped`; its reason
    names a decision unit that exists, and a dropped row stays as it is."""
    REASON = f"won't do: its views are frozen ({UNIT})"
    TODAY = RenewTests.TODAY
    payload = V2WriterTests.payload
    row = RenewTests.row
    assert_refused = RenewTests.assert_refused

    def setUp(self):
        super().setUp()
        self.queue = self.base / "TODO.jsonl"
        enable_policy(self.base)
        self.git("init", "-q", cwd=self.base)
        self.queue.write_text("")
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "init", cwd=self.base)
        self.rid = new_todo.add(self.queue, self.payload(), FIXED)

    def test_drop_sets_status_and_reason_with_a_receipt(self):
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "admit", cwd=self.base)
        new_todo.drop(self.queue, self.rid, {"reason": self.REASON})
        row = self.row()
        self.assertEqual((row["status"], row["reason"]), ("dropped", self.REASON))
        self.git("add", ".", cwd=self.base)
        result = check_todo.check_file(self.queue)
        self.assertEqual(result.returncode, 0, result.violations)

    def test_drop_refuses_an_empty_or_malformed_reason(self):
        for changes in ({}, {"reason": ""}, {"reason": "   "}, {"reason": None},
                        {"reason": [UNIT]}, {"reason": self.REASON, "status": "dropped"},
                        [self.REASON]):
            with self.subTest(changes=changes):
                self.assert_refused(lambda: new_todo.drop(
                    self.queue, self.rid, changes), "drop|reason")

    def test_drop_refuses_a_reason_naming_no_existing_unit(self):
        for reason in ("won't do, the owner said so", "won't do (d-ah-20200101-000001)",
                       f"won't do ({UNIT}x)"):
            with self.subTest(reason=reason):
                self.assert_refused(lambda: new_todo.drop(
                    self.queue, self.rid, {"reason": reason}), "decision unit|not a unit")

    def test_drop_refuses_done_and_dropped_rows(self):
        other = new_todo.add(self.queue, self.payload(origin=self.rid), FIXED)
        new_todo.update(self.queue, other, {"status": "done"}, reviewer_ok=True)
        self.assert_refused(lambda: new_todo.drop(
            self.queue, other, {"reason": self.REASON}), "cannot be dropped")
        new_todo.drop(self.queue, self.rid, {"reason": self.REASON})
        self.assert_refused(lambda: new_todo.drop(
            self.queue, self.rid, {"reason": self.REASON}), "is final")

    def test_a_dropped_row_is_never_reopened_by_the_writer(self):
        new_todo.drop(self.queue, self.rid, {"reason": self.REASON})
        for call in (
                lambda: new_todo.update(self.queue, self.rid, {"status": "open"}),
                lambda: new_todo.update(self.queue, self.rid, {"depends_on": []}),
                lambda: new_todo.update(self.queue, self.rid, {"status": "done"},
                                        reviewer_ok=True),
                lambda: new_todo.renew(self.queue, self.rid, {"kept": "why"}, self.TODAY)):
            with self.subTest(call=call):
                self.assert_refused(call, "is final")

    def test_update_cannot_write_dropped(self):
        self.assert_refused(lambda: new_todo.update(
            self.queue, self.rid, {"status": "dropped", "reason": self.REASON}),
            "written by drop")

    def test_add_cannot_admit_a_dropped_row(self):
        receipts = self.base / ".git" / "todo-writes"
        before = sorted(receipts.iterdir())
        self.assert_refused(lambda: new_todo.add(self.queue, self.payload(
            origin=self.rid, status="dropped", reason=self.REASON), FIXED),
            "written by drop")
        self.assertEqual(sorted(receipts.iterdir()), before)

    def test_a_row_head_holds_dropped_is_never_changed_by_the_writer(self):
        """A hand reopen of a committed dropped row is refused even where a
        receipt for the reopened text exists."""
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "admit", cwd=self.base)
        new_todo.drop(self.queue, self.rid, {"reason": self.REASON})
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "drop", cwd=self.base)
        head = self.queue.read_text()
        reopened = {**self.row(), "status": "open"}
        del reopened["reason"]
        self.queue.write_text(json.dumps(reopened) + "\n")
        check_todo.record_write(self.queue, head, self.queue.read_text())
        for name, call in (
                ("update", lambda: new_todo.update(self.queue, self.rid, {"depends_on": []})),
                ("renew", lambda: new_todo.renew(self.queue, self.rid, {"kept": "why"},
                                                 self.TODAY)),
                ("drop", lambda: new_todo.drop(self.queue, self.rid, {"reason": self.REASON})),
                ("add", lambda: new_todo.add(self.queue, self.payload(origin=self.rid),
                                             FIXED))):
            with self.subTest(call=name):
                self.assert_refused(call, "is final")

    def test_cli_drop_reads_the_reason_on_stdin(self):
        command = [sys.executable, str(SCRIPT), "drop", "--id", self.rid,
                   "--queue", str(self.queue)]
        result = subprocess.run(command, input=json.dumps({"reason": self.REASON}),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, f"{self.rid}\n")
        self.assertEqual(self.row()["status"], "dropped")
        before = self.queue.read_text()
        result = subprocess.run(command[:3] + command[5:], input="{}",
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("drop requires --id", result.stderr)
        self.assertEqual(self.queue.read_text(), before)



class QuoteAddTests(CleanEnv):
    """add's quotation and per-phase admission (d-ah-20261007-111159)."""

    QUOTE_FROM = "t-ah-20260901-000000"
    UNIT_FILE = f"decisions/units/{UNIT}.md"

    def setUp(self):
        super().setUp()
        self.queue = self.base / "TODO.jsonl"
        enable_policy(self.base)
        (self.base / "decisions/units" / f"{UNIT}.md").write_text(
            "# u\n\nA row does not describe its work in its own words:\n"
            "it quotes, verbatim, the passage. Design: plan/d.md\n")
        (self.base / "plan").mkdir()
        (self.base / "plan/d.md").write_text("Phase 1. The queue.\nPhase 2. round.py.\n")
        (self.base / "TODO.policy.json").write_text(json.dumps(
            {"grandfathered": [], "quote_from": self.QUOTE_FROM}))
        self.queue.write_text("")
        self.quote = {"file": self.UNIT_FILE, "text": "it quotes, verbatim, the passage."}

    def payload(self, **fields):
        return {"body": "Work", "p": 2, "decision": UNIT, "status": "open",
                "owned_paths": ["scripts/**"], **fields}

    def rows(self):
        return [json.loads(line) for line in self.queue.read_text().splitlines()]

    def refused(self, call, expected):
        before = self.queue.read_text()
        with self.assertRaisesRegex(SystemExit, expected):
            call()
        self.assertEqual(self.queue.read_text(), before)

    def test_a_row_the_rule_applies_to_needs_a_quote(self):
        self.refused(lambda: new_todo.add(self.queue, self.payload(), FIXED),
                     "--quote-file PATH --quote TEXT")
        rid = new_todo.add(self.queue, self.payload(), FIXED, self.quote)
        self.assertEqual(self.rows()[0]["quote"], self.quote)
        self.assertEqual(self.rows()[0]["id"], rid)
        self.assertEqual(check_todo.check_file(self.queue, staged=False).returncode, 0)

    def test_the_quote_is_checked_by_check_todo_itself(self):
        for quote in ({"file": self.UNIT_FILE, "text": "it quotes the passage"},
                      {"file": "plan/missing.md", "text": "x"},
                      {"file": "TODO.policy.json", "text": "grandfathered"},
                      {"file": "/abs.md", "text": "x"}):
            with self.subTest(quote=quote):
                expected = check_todo.quote_problem(
                    self.queue, {"decision": UNIT, "quote": quote})
                self.assertIsNotNone(expected)
                self.refused(lambda: new_todo.add(self.queue, self.payload(), FIXED, quote),
                             re.escape(expected))
        with mock.patch.object(check_todo, "quote_problem", return_value="sentinel refusal"):
            self.refused(lambda: new_todo.add(self.queue, self.payload(), FIXED, self.quote),
                         "sentinel refusal")
        wrapped = {"file": "plan/d.md", "text": "The queue. Phase 2."}
        new_todo.add(self.queue, self.payload(), FIXED, wrapped)

    def test_one_way_in_and_the_cli_flags(self):
        self.refused(lambda: new_todo.add(self.queue, self.payload(quote=self.quote),
                                          FIXED, self.quote), "give it once")
        new_todo.add(self.queue, self.payload(quote=self.quote), FIXED)
        for flags in (["--quote-file", self.UNIT_FILE], ["--quote", "x"]):
            with self.subTest(flags=flags), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    new_todo.main(["add", "--queue", str(self.queue), *flags])
                self.assertEqual(caught.exception.code, 2)
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(self.payload(
                origin="seat:test")))), redirect_stdout(out):
            new_todo.main(["add", "--queue", str(self.queue), "--quote-file", "plan/d.md",
                           "--quote", "Phase 2. round.py."])
        row = check_todo._rows_by_id(self.queue.read_text())[out.getvalue().strip()]
        self.assertEqual(row["quote"], {"file": "plan/d.md", "text": "Phase 2. round.py."})

    def test_an_origin_row_inherits_its_origin_rows_quote_unless_given(self):
        first = new_todo.add(self.queue, self.payload(), FIXED, self.quote)
        derived = new_todo.add(self.queue, self.payload(origin=first), FIXED)
        given = {"file": "plan/d.md", "text": "Phase 1."}
        own = new_todo.add(self.queue, self.payload(origin=first), FIXED, given)
        rows = check_todo._rows_by_id(self.queue.read_text())
        self.assertEqual(rows[derived]["quote"], self.quote)
        self.assertEqual(rows[own]["quote"], given)
        # A seat origin names no row, so there is nothing to inherit.
        self.refused(lambda: new_todo.add(self.queue, self.payload(origin="seat:s"), FIXED),
                     "--quote-file")

    def test_rows_before_quote_from_and_queues_without_it_are_exempt(self):
        (self.base / "TODO.policy.json").write_text(json.dumps({"grandfathered": []}))
        new_todo.add(self.queue, self.payload(), FIXED)
        (self.base / "TODO.policy.json").write_text(json.dumps(
            {"grandfathered": [], "quote_from": "t-ah-20991231-000000"}))
        new_todo.add(self.queue, self.payload(origin="seat:s"), FIXED)
        self.assertNotIn("quote", self.rows()[0])

    def test_an_exempt_rows_quotation_is_written_unchecked(self):
        stale = {"file": "gone.md", "text": "anything"}
        (self.base / "TODO.policy.json").write_text(json.dumps(
            {"grandfathered": [], "quote_from": "t-ah-20991231-000000"}))
        new_todo.add(self.queue, self.payload(), FIXED, stale)
        (self.base / "TODO.policy.json").write_text(json.dumps({"grandfathered": []}))
        new_todo.add(self.queue, self.payload(origin="seat:s"), FIXED, stale)
        self.assertEqual([r["quote"] for r in self.rows()], [stale, stale])
        self.assertEqual(check_todo.check_file(self.queue, staged=False).returncode, 0)

    def test_a_unit_is_admitted_with_one_row_per_phase_in_one_order(self):
        first = new_todo.add(self.queue, self.payload(), FIXED, self.quote)
        phase = {"file": "plan/d.md", "text": "Phase 2. round.py."}
        self.refused(lambda: new_todo.add(self.queue, self.payload(), FIXED, phase),
                     f"must list {first}")
        second = new_todo.add(self.queue, self.payload(depends_on=[first]), FIXED, phase)
        self.refused(lambda: new_todo.add(self.queue, self.payload(depends_on=[first]),
                                          FIXED, phase), f"must list {second}")
        third = new_todo.add(self.queue, self.payload(depends_on=[second]), FIXED, phase)
        self.assertEqual(len({first, second, third}), 3)
        self.assertEqual(check_todo.check_file(self.queue, staged=False).returncode, 0)

    def test_a_legacy_row_cannot_carry_a_quote(self):
        self.refused(lambda: new_todo.add(self.queue, ruled(row()), FIXED, self.quote),
                     "adopted v2 queue")


if __name__ == "__main__":
    unittest.main()


class SweptRowsTests(CleanEnv):
    """d-ah-20261013-122756: swept rows live in TODO.done.jsonl beside the
    queue; ids stay unique across both files, and a new row may depend on, or
    derive from, a swept row."""
    payload = V2WriterTests.payload

    def setUp(self):
        super().setUp()
        self.queue = self.base / "TODO.jsonl"
        enable_policy(self.base)
        self.git("init", "-q", "-b", "main", cwd=self.base)
        self.git("config", "core.hooksPath", str(self.base / "fixture-hooks"), cwd=self.base)
        self.queue.write_text("")
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "init", cwd=self.base)

    def swept(self) -> Path:
        return self.base / check_todo.DONE_NAME

    def finish_and_move(self, rid: str) -> str:
        new_todo.update(self.queue, rid, {"status": "done"}, reviewer_ok=True)
        before = self.queue.read_text()
        line = next(line for line in before.splitlines()
                    if json.loads(line)["id"] == rid)
        new_todo.move(self.queue, before, [line])
        return line

    def test_the_id_claim_steps_past_an_id_in_the_done_file(self):
        self.swept().write_text(json.dumps(
            {"id": "t-ah-20260920-143012", "body": "Old", "p": 2, "status": "done",
             "decision": UNIT, "owned_paths": ["x"], "origin": "seat:old"}) + "\n")
        self.git("add", ".", cwd=self.base)
        self.git("commit", "-qm", "history", cwd=self.base)
        self.assertEqual(new_todo.add(self.queue, self.payload(), FIXED),
                         "t-ah-20260920-143013")

    def test_move_appends_the_line_byte_for_byte_and_removes_it(self):
        first = new_todo.add(self.queue, self.payload(body="Première étape"), FIXED)
        other = "d-ah-20261013-122756"
        (self.base / "decisions" / "units" / f"{other}.md").write_text("# unit\n")
        second = new_todo.add(self.queue, self.payload(decision=other), FIXED)
        line = self.finish_and_move(first)
        self.assertEqual(self.swept().read_text(encoding="utf-8"), line + "\n")
        self.assertEqual(list(check_todo._rows_by_id(self.queue.read_text())), [second])
        self.assertEqual(check_todo.check_file(self.queue, staged=False).returncode, 0)

    def test_move_refuses_a_line_the_queue_does_not_hold(self):
        new_todo.add(self.queue, self.payload(), FIXED)
        before = self.queue.read_text()
        with self.assertRaisesRegex(SystemExit, "lines the queue holds"):
            new_todo.move(self.queue, before, [before.splitlines()[0] + " "])
        self.assertEqual(self.queue.read_text(), before)
        self.assertFalse(self.swept().exists())

    def test_move_refuses_unscripted_changes(self):
        rid = new_todo.add(self.queue, self.payload(), FIXED)
        self.git("add", ".", cwd=self.base)
        self.git("commit", "--no-verify", "-qm", "row", cwd=self.base)
        text = self.queue.read_text().replace('"open"', '"done"')
        self.queue.write_text(text)
        with self.assertRaisesRegex(SystemExit, "unscripted changes"):
            new_todo.move(self.queue, text, [text.splitlines()[0]])
        self.assertIn(rid, self.queue.read_text())
        self.assertFalse(self.swept().exists())

    def test_a_new_row_may_depend_on_and_derive_from_a_swept_row(self):
        quote = {"file": "plan.md", "text": "the passage"}
        first = new_todo.add(self.queue, self.payload(quote=quote), FIXED)
        self.finish_and_move(first)
        second = new_todo.add(self.queue, self.payload(origin=first, depends_on=[first]),
                              FIXED)
        added = check_todo._rows_by_id(self.queue.read_text())[second]
        self.assertEqual(added["depends_on"], [first])
        self.assertEqual(added["quote"], quote)  # inherited from the swept origin
        self.assertEqual(check_todo.check_file(self.queue, staged=False).returncode, 0)

    def test_a_write_after_an_uncommitted_sweep_retains_head_history(self):
        first = new_todo.add(self.queue, self.payload(), FIXED)
        other = "d-ah-20261013-122756"
        (self.base / "decisions" / "units" / f"{other}.md").write_text("# unit\n")
        second = new_todo.add(self.queue, self.payload(decision=other), FIXED)
        self.git("add", ".", cwd=self.base)
        self.git("commit", "-qm", "rows", cwd=self.base)
        self.finish_and_move(first)
        new_todo.update(self.queue, second, {"status": "blocked", "reason": "wait"})
        self.git("add", ".", cwd=self.base)
        self.assertEqual(check_todo.check_file(self.queue).returncode, 0)

    def test_a_write_after_a_sweep_with_an_unterminated_retained_row(self):
        first = new_todo.add(self.queue, self.payload(), FIXED)
        other = "d-ah-20261013-122756"
        (self.base / "decisions" / "units" / f"{other}.md").write_text("# unit\n")
        second = new_todo.add(self.queue, self.payload(decision=other), FIXED)
        new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        before = self.queue.read_bytes().removesuffix(b"\n")
        self.queue.write_bytes(before)
        self.git("add", ".", cwd=self.base)
        self.git("commit", "-qm", "rows without trailing newline", cwd=self.base)
        new_todo.move(self.queue, before.decode(), [before.decode().splitlines()[0]])
        new_todo.update(self.queue, second, {"status": "blocked", "reason": "wait"})
        self.git("add", ".", cwd=self.base)
        self.assertEqual(check_todo.check_file(self.queue).returncode, 0)

    def test_an_initial_row_still_follows_a_swept_initial_row(self):
        first = new_todo.add(self.queue, self.payload(), FIXED)
        self.finish_and_move(first)
        self.git("add", ".", cwd=self.base)
        self.git("commit", "-qm", "swept", cwd=self.base)
        with self.assertRaisesRegex(SystemExit, "depends_on"):
            new_todo.add(self.queue, self.payload(), FIXED)
        new_todo.add(self.queue, self.payload(depends_on=[first]), FIXED)

    def test_an_empty_adopted_queue_cannot_accept_a_legacy_row(self):
        first = new_todo.add(self.queue, self.payload(), FIXED)
        self.finish_and_move(first)
        self.git("add", ".", cwd=self.base)
        self.git("commit", "-qm", "swept", cwd=self.base)
        with self.assertRaises(SystemExit):
            new_todo.add(self.queue, ruled(row()), FIXED)
        self.assertEqual(self.queue.read_text(), "")

    def test_a_failed_queue_replace_rolls_back_the_archive(self):
        first = new_todo.add(self.queue, self.payload(), FIXED)
        new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        before = self.queue.read_text()
        replace = new_todo._replace
        def fail_queue(path, text):
            if path == self.queue:
                raise OSError("queue replace failed")
            replace(path, text)
        with mock.patch.object(new_todo, "_replace", side_effect=fail_queue):
            with self.assertRaisesRegex(OSError, "queue replace failed"):
                new_todo.move(self.queue, before, before.splitlines())
        self.assertEqual(self.queue.read_text(), before)
        self.assertFalse(self.swept().exists())

    def test_a_failed_move_preserves_the_existing_archive_bytes(self):
        first = new_todo.add(self.queue, self.payload(), FIXED)
        self.finish_and_move(first)
        self.git("add", ".", cwd=self.base)
        self.git("commit", "-qm", "swept", cwd=self.base)
        second = new_todo.add(self.queue, self.payload(origin=first), FIXED)
        new_todo.update(self.queue, second, {"status": "done"}, reviewer_ok=True)
        before, archive = self.queue.read_bytes(), self.swept().read_bytes()
        replace = new_todo._replace
        def fail_queue(path, text):
            if path == self.queue:
                raise OSError("queue replace failed")
            replace(path, text)
        with mock.patch.object(new_todo, "_replace", side_effect=fail_queue):
            with self.assertRaisesRegex(OSError, "queue replace failed"):
                new_todo.move(self.queue, before.decode(), before.decode().splitlines())
        self.assertEqual(self.queue.read_bytes(), before)
        self.assertEqual(self.swept().read_bytes(), archive)
