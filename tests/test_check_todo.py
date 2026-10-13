"""Tests for the JSONL TODO validator, with and without a policy file."""

from __future__ import annotations

import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_todo as checker


class CheckTodoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)

    def write_rows(self, *rows: object) -> Path:
        path = self.base / "TODO.jsonl"
        path.write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )
        return path

    def run_main(self, path: Path) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            returncode = checker.main([str(path)])
        if returncode != 2:
            self.assertIn(f"{path}: TODO-SHAPE legacy\n", stdout.getvalue())
        return returncode, stdout.getvalue().replace(f"{path}: TODO-SHAPE legacy\n", ""), stderr.getvalue()

    def assert_invalid_row(self, row: object, expected: str) -> None:
        returncode, stdout, stderr = self.run_main(self.write_rows(row))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertIn(":1:", stderr)
        self.assertIn(expected, stderr)

    @staticmethod
    def valid_row() -> dict[str, object]:
        return {"body": "Do the work", "p": 2, "done": "test -f result.txt"}

    def test_valid_one_row_file_passes_and_prints_token_and_count(self) -> None:
        returncode, stdout, stderr = self.run_main(self.write_rows(self.valid_row()))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "TODO-OK 1\n")
        self.assertEqual(stderr, "")

    def test_missing_body_fails_and_names_key(self) -> None:
        row = self.valid_row()
        del row["body"]
        self.assert_invalid_row(row, "body")

    def test_missing_p_fails_and_names_key(self) -> None:
        row = self.valid_row()
        del row["p"]
        self.assert_invalid_row(row, "p")

    def test_missing_done_fails_and_names_key(self) -> None:
        row = self.valid_row()
        del row["done"]
        self.assert_invalid_row(row, "done")

    def test_fourth_key_fails_and_names_extra_key(self) -> None:
        row = self.valid_row()
        row["owner"] = "nobody"
        self.assert_invalid_row(row, "owner")

    def test_p_zero_fails(self) -> None:
        row = self.valid_row()
        row["p"] = 0
        self.assert_invalid_row(row, "'p'")

    def test_p_four_fails(self) -> None:
        row = self.valid_row()
        row["p"] = 4
        self.assert_invalid_row(row, "'p'")

    def test_p_string_fails(self) -> None:
        row = self.valid_row()
        row["p"] = "2"
        self.assert_invalid_row(row, "'p'")

    def test_p_float_fails(self) -> None:
        row = self.valid_row()
        row["p"] = 2.0
        self.assert_invalid_row(row, "'p'")

    def test_done_free_prose_fails(self) -> None:
        row = self.valid_row()
        row["done"] = "the owner decides"
        self.assert_invalid_row(row, "'done'")

    def test_done_with_semicolon_fails(self) -> None:
        row = self.valid_row()
        row["done"] = "test -f result; touch canary"
        self.assert_invalid_row(row, ";")

    def test_done_with_double_ampersand_fails(self) -> None:
        row = self.valid_row()
        row["done"] = "test -f result && touch canary"
        self.assert_invalid_row(row, "&&")

    def test_done_with_backtick_fails(self) -> None:
        row = self.valid_row()
        row["done"] = "grep -q `command` path"
        self.assert_invalid_row(row, "`")

    def test_done_with_command_substitution_fails(self) -> None:
        row = self.valid_row()
        row["done"] = "python3 $(which tool)"
        self.assert_invalid_row(row, "$(")

    def test_done_with_pipeline_fails_and_names_the_status_it_hides(self) -> None:
        """The form that was accepted and read as satisfied while failing.

        Measured 2026-10-01: ``test -f definitely-absent-file | cat`` passed
        this validator and ``scripts/run_todo_done.py`` returned "satisfied",
        because a pipeline returns only its last command's status.
        """
        row = self.valid_row()
        row["done"] = "test -f definitely-absent-file | cat"
        self.assert_invalid_row(row, "last command's status")

    def test_done_with_output_redirect_fails(self) -> None:
        row = self.valid_row()
        row["done"] = "grep -q X README.md > /tmp/canary"
        self.assert_invalid_row(row, "writes outside itself")

    def test_done_with_input_redirect_fails(self) -> None:
        row = self.valid_row()
        row["done"] = "test -f result < README.md"
        self.assert_invalid_row(row, "reads what it was not handed")

    def test_done_with_background_fails(self) -> None:
        row = self.valid_row()
        row["done"] = "test -f result &"
        self.assert_invalid_row(row, "backgrounds the command")

    def test_compound_is_named_as_a_chain_not_as_its_single_character(self) -> None:
        """``&&`` contains ``&`` and ``||`` contains ``|``; order decides which
        token the message names, and the chain is the more useful answer."""
        for done, token in (
            ("test -f result && touch canary", "'&&'"),
            ("test -f result || touch canary", "'||'"),
        ):
            with self.subTest(done=done):
                row = self.valid_row()
                row["done"] = done
                self.assert_invalid_row(row, token)

    def test_every_forbidden_token_carries_a_reason(self) -> None:
        self.assertEqual(
            checker.DONE_FORBIDDEN,
            tuple(token for token, _reason in checker.DONE_FORBIDDEN_REASONS),
        )
        for token, reason in checker.DONE_FORBIDDEN_REASONS:
            with self.subTest(token=token):
                self.assertTrue(token)
                self.assertGreater(len(reason), 20)

    def test_glob_stays_allowed_because_live_rows_depend_on_it(self) -> None:
        """Seven of the 25 live rows on 2026-10-01 used a glob."""
        row = self.valid_row()
        row["done"] = "grep -q 'a sentinel phrase' docs/decisions/units/*.md"
        returncode, stdout, stderr = self.run_main(self.write_rows(row))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "TODO-OK 1\n")
        self.assertEqual(stderr, "")

    def test_negated_grep_shape_passes(self) -> None:
        row = self.valid_row()
        row["done"] = "! grep -q X path"
        returncode, stdout, stderr = self.run_main(self.write_rows(row))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "TODO-OK 1\n")
        self.assertEqual(stderr, "")

    def test_non_json_line_fails_and_names_line(self) -> None:
        path = self.base / "TODO.jsonl"
        path.write_text("not JSON\n", encoding="utf-8")
        returncode, stdout, stderr = self.run_main(path)
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertIn(":1:", stderr)
        self.assertIn("invalid JSON", stderr)

    def test_absent_file_exits_two(self) -> None:
        returncode, stdout, stderr = self.run_main(self.base / "absent.jsonl")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertIn("could not read", stderr)

    def test_checker_never_executes_done(self) -> None:
        canary = self.base / "todo-exec-canary"
        row = self.valid_row()
        row["done"] = f'python3 -c "open(\'{canary}\',\'w\')"'
        returncode, stdout, stderr = self.run_main(self.write_rows(row))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "TODO-OK 1\n")
        self.assertEqual(stderr, "")
        self.assertFalse(canary.exists())


UNIT = "d-ah-20261007-021526"
ROW_ID = "t-ah-20261006-120000"
OLD_ID = "t-ah-20260901-090000"
PINNED = "2026-09-02"


def clean_git_env() -> dict[str, str]:
    """The environment without GIT_* variables, so a test run from inside a
    commit hook does not aim git at the hook's repository or index."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


class NoPolicyTests(unittest.TestCase):
    """Every other repository on this machine has no policy file, and for it
    the validator must be exactly what it was before the policy existed."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)

    def run_rows(self, *rows: object) -> tuple[int, str, str]:
        path = self.base / "TODO.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows),
                        encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = checker.main([str(path)])
        if code != 2:
            self.assertIn(f"{path}: TODO-SHAPE legacy\n", out.getvalue())
        return code, out.getvalue().replace(f"{path}: TODO-SHAPE legacy\n", ""), err.getvalue()

    def test_the_three_keys_are_still_the_whole_shape(self) -> None:
        self.assertEqual(checker.KEYS, ("body", "p", "done"))
        self.assertEqual(checker.KEY_SET, frozenset(checker.KEYS))

    def test_every_policy_key_is_still_unexpected(self) -> None:
        row = {"body": "b", "p": 2, "done": "test -f x", "id": ROW_ID,
               "decision": UNIT, "depends_on": [], "owned_paths": ["a"],
               "kind": "codex", "parent": ROW_ID}
        code, out, err = self.run_rows(row)
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        path = self.base / "TODO.jsonl"
        self.assertEqual(err, "".join(
            f"{path}:1: unexpected key {key!r}\n"
            for key in sorted(("id", "decision", "depends_on", "owned_paths",
                               "kind", "parent"))))

    def test_rows_without_id_or_decision_pass_with_the_same_output(self) -> None:
        row = {"body": "b", "p": 2, "done": "test -f x"}
        self.assertEqual(self.run_rows(row, row), (0, "TODO-OK 2\n", ""))

    def test_inside_git_without_any_policy_the_output_is_unchanged(self) -> None:
        """Git is consulted for a staged or committed policy; finding none,
        the answer is the base answer, staged rows included."""
        with mock.patch.dict(os.environ, clean_git_env(), clear=True):
            subprocess.run(("git", "init", "-q"), cwd=self.base, check=True)
            row = {"body": "b", "p": 1, "done": "test -f x"}
            self.run_rows(row)
            subprocess.run(("git", "add", "."), cwd=self.base, check=True)
            self.assertEqual(self.run_rows(row), (0, "TODO-OK 1\n", ""))
            code, out, err = self.run_rows(row | {"id": ROW_ID})
            # The index is not read for its own sake where no policy exists:
            # an undecodable staged queue changes nothing, as at base.
            path = self.base / "TODO.jsonl"
            path.write_bytes(b"\xff\n")
            subprocess.run(("git", "add", "."), cwd=self.base, check=True)
            self.assertEqual(self.run_rows(row), (0, "TODO-OK 1\n", ""))
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(err, f"{self.base / 'TODO.jsonl'}:1: unexpected key 'id'\n")


class PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        units = self.base / "decisions" / "units"
        units.mkdir(parents=True)
        (units / f"{UNIT}.md").write_text("# unit\n", encoding="utf-8")
        self.policy([OLD_ID])

    def policy(self, grandfathered: object) -> None:
        (self.base / "TODO.policy.json").write_text(
            json.dumps({"grandfathered": grandfathered}), encoding="utf-8")

    @staticmethod
    def row(**fields: object) -> dict[str, object]:
        base: dict[str, object] = {"id": ROW_ID, "body": "Do the work", "p": 2,
                                   "done": "test -f result.txt",
                                   "decision": UNIT}
        base.update(fields)
        return {k: v for k, v in base.items() if v is not None}

    def run_rows(self, *rows: object) -> tuple[int, str, str]:
        path = self.base / "TODO.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows),
                        encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = checker.main([str(path)])
        return code, out.getvalue().replace(f"{path}: TODO-SHAPE legacy\n", ""), err.getvalue()

    def assert_refused(self, expected: str, *rows: object) -> None:
        code, out, err = self.run_rows(*rows)
        self.assertEqual(code, 1, err)
        self.assertEqual(out, "")
        self.assertIn(expected, err)

    def test_a_row_with_id_and_decision_passes(self) -> None:
        self.assertEqual(self.run_rows(self.row()), (0, "TODO-OK 1\n", ""))

    def test_missing_id_fails(self) -> None:
        self.assert_refused("missing key 'id'", self.row(id=None))

    def test_malformed_id_fails(self) -> None:
        for value in ("t-ah-20261006-12000", "t-xx-20261006-120000",
                      "t-ah-20261399-120000", "t-ah-20261006-250000", 7, ""):
            with self.subTest(value=value):
                self.assert_refused("key 'id' must be t-ah-YYYYMMDD-HHMMSS",
                                    self.row(id=value))

    def test_repeated_id_fails_and_names_the_first_line(self) -> None:
        self.assert_refused(f"key 'id' {ROW_ID!r} repeats line 1",
                            self.row(), self.row())

    def test_decision_required_for_a_row_not_grandfathered(self) -> None:
        self.assert_refused("missing key 'decision'", self.row(decision=None))

    def test_decision_required_even_for_an_id_older_than_every_grandfathered(self) -> None:
        """A timestamp earlier than the cutoff exempts nothing: only the list does."""
        self.assert_refused("missing key 'decision'",
                            self.row(id="t-ah-20200101-000000", decision=None))

    def test_decision_required_waived_only_for_a_grandfathered_id(self) -> None:
        self.assertEqual(self.run_rows(self.row(id=OLD_ID, decision=None))[0], 0)

    def test_decision_must_name_an_existing_unit(self) -> None:
        self.assert_refused("which is not a unit in",
                            self.row(decision="d-ah-20260101-000000"))

    def test_decision_must_be_a_unit_id_not_a_path(self) -> None:
        for value in ("../decisions/units/" + UNIT, "", 3, UNIT + ".md"):
            with self.subTest(value=value):
                self.assert_refused("key 'decision' must be a decision unit id",
                                    self.row(decision=value))

    def test_optional_keys_pass_with_the_right_type(self) -> None:
        row = self.row(depends_on=[OLD_ID], owned_paths=["scripts/x.py"],
                       kind="codex-writer", parent=OLD_ID)
        self.assertEqual(self.run_rows(row)[0], 0)

    def test_optional_keys_with_the_wrong_type_fail(self) -> None:
        for key, value, expected in (
            ("depends_on", OLD_ID, "list of non-empty strings"),
            ("owned_paths", [""], "list of non-empty strings"),
            ("kind", ["codex"], "non-empty string"),
            ("parent", "", "non-empty string"),
        ):
            with self.subTest(key=key):
                self.assert_refused(f"key {key!r} must be a {expected}",
                                    self.row(**{key: value}))

    def test_an_id_that_is_a_list_or_object_is_reported_not_raised(self) -> None:
        for value in ([ROW_ID], {"id": ROW_ID}):
            with self.subTest(value=value):
                self.assert_refused("key 'id' must be t-ah-YYYYMMDD-HHMMSS",
                                    self.row(id=value))

    def test_a_key_outside_the_admitted_set_still_fails(self) -> None:
        self.assert_refused("unexpected key 'owner'", self.row(owner="me"))

    def test_an_unreadable_policy_cannot_be_evaluated(self) -> None:
        for content in ("not json", json.dumps({"grandfathered": ["x"]}),
                        json.dumps({"grandfathered": [], "extra": 1}),
                        json.dumps({"grandfathered": [OLD_ID, OLD_ID]})):
            with self.subTest(content=content):
                (self.base / "TODO.policy.json").write_text(content,
                                                            encoding="utf-8")
                code, out, err = self.run_rows(self.row())
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("TODO.policy.json", err)


class ImmutabilityTests(unittest.TestCase):
    """A staged queue against HEAD, in a scratch repository."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        # Pinned to a day on which no fixture row has expired, so these tests
        # judge the staged guard alone, whatever the wall clock says.
        env = mock.patch.dict(os.environ, clean_git_env() | {checker.TODAY_ENV: PINNED},
                              clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.repo = Path(self.temporary.name)
        self.docs = self.repo / "docs"
        units = self.docs / "decisions" / "units"
        units.mkdir(parents=True)
        (units / f"{UNIT}.md").write_text("# unit\n", encoding="utf-8")
        self.git("init", "-q")
        self.queue = self.docs / "TODO.jsonl"
        self.write_policy([OLD_ID])
        self.write(self.old_row(), self.new_row())
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", "init")

    def git(self, *args: str) -> None:
        subprocess.run(("git", *args), cwd=self.repo, check=True,
                       capture_output=True)

    def write_policy(self, grandfathered: list[str]) -> None:
        (self.docs / "TODO.policy.json").write_text(
            json.dumps({"grandfathered": grandfathered}), encoding="utf-8")

    def write(self, *rows: dict) -> None:
        self.queue.write_text("".join(json.dumps(r) + "\n" for r in rows),
                              encoding="utf-8")

    @staticmethod
    def old_row(**fields: object) -> dict[str, object]:
        row: dict[str, object] = {"id": OLD_ID, "body": "Old work", "p": 2,
                                  "done": "test -f old.txt"}
        row.update(fields)
        return row

    @staticmethod
    def new_row(**fields: object) -> dict[str, object]:
        row: dict[str, object] = {"id": ROW_ID, "body": "New work", "p": 2,
                                  "done": "test -f new.txt", "decision": UNIT}
        row.update(fields)
        return row

    def staged(self, *rows: dict) -> tuple[int, str]:
        self.write(*rows)
        self.git("add", "docs")
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = checker.main([str(self.queue)])
        return code, err.getvalue()

    def test_an_unchanged_queue_passes(self) -> None:
        self.assertEqual(self.staged(self.old_row(), self.new_row()), (0, ""))

    def test_changing_body_done_or_decision_is_refused(self) -> None:
        other = "d-ah-20261006-000001"
        (self.docs / "decisions" / "units" / f"{other}.md").write_text("# u\n")
        for field, value in (("body", "Rewritten work"),
                             ("done", "test -f other.txt"),
                             ("decision", other)):
            with self.subTest(field=field):
                code, err = self.staged(self.old_row(),
                                        self.new_row(**{field: value}))
                self.assertEqual(code, 1)
                self.assertIn(f"alters {field!r} of {ROW_ID}", err)

    def test_adding_a_decision_to_a_grandfathered_row_is_a_change(self) -> None:
        code, err = self.staged(self.old_row(decision=UNIT), self.new_row())
        self.assertEqual(code, 1)
        self.assertIn(f"alters 'decision' of {OLD_ID}", err)

    def test_changing_p_and_removing_a_row_stay_allowed(self) -> None:
        self.assertEqual(self.staged(self.new_row(p=1))[0], 0)

    def test_a_new_row_with_a_new_id_passes(self) -> None:
        added = self.new_row(id="t-ah-20261006-120001", body="Changed task")
        self.assertEqual(self.staged(self.old_row(), self.new_row(), added)[0], 0)

    def test_only_the_staged_queue_is_compared(self) -> None:
        self.write(self.old_row(), self.new_row(body="Unstaged rewrite"))
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(checker.main([str(self.queue)]), 0)

    def test_the_grandfathered_list_cannot_grow(self) -> None:
        self.write_policy([OLD_ID, ROW_ID])
        code, err = self.staged(self.old_row(), self.new_row())
        self.assertEqual(code, 1)
        self.assertIn(f"grandfathers {ROW_ID}", err)

    def test_a_removed_grandfathered_id_cannot_return_on_a_new_row(self) -> None:
        self.staged(self.new_row())
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", "remove")
        code, err = self.staged(self.new_row(),
                                self.old_row(body="A different task"))
        self.assertEqual(code, 1)
        self.assertIn(f"staged row {OLD_ID} is grandfathered", err)

    def test_an_unstaged_policy_removal_does_not_switch_the_rules_off(self) -> None:
        """What is staged decides: the commit records the policy, so a working
        tree without it and with an id-less queue proves nothing."""
        self.staged(self.old_row(), self.new_row(body="Rewritten work"))
        (self.docs / "TODO.policy.json").unlink()
        self.queue.write_text(json.dumps({"body": "x", "p": 2,
                                          "done": "test -f x"}) + "\n")
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = checker.main([str(self.queue)])
        self.assertEqual(code, 1)
        self.assertIn(f"alters 'body' of {ROW_ID}", err.getvalue())

    def test_the_staged_queue_is_held_to_the_staged_policy(self) -> None:
        added = {"id": "t-ah-20261006-120001", "body": "Added", "p": 2,
                 "done": "test -f added.txt"}
        self.staged(self.old_row(), self.new_row(), added)
        self.write(self.old_row(), self.new_row(), added | {"decision": UNIT})
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = checker.main([str(self.queue)])
        self.assertEqual(code, 1)
        self.assertIn("(staged):3: missing key 'decision'", err.getvalue())

    def test_a_staged_policy_that_cannot_be_read_cannot_be_evaluated(self) -> None:
        (self.docs / "TODO.policy.json").write_text("not json")
        self.git("add", "docs")
        self.write_policy([OLD_ID])
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(checker.main([str(self.queue)]), 2)

    def test_deleting_the_policy_does_not_release_rows_head_holds(self) -> None:
        """Whether a policy may be removed is not settled here; a row HEAD
        holds stays immutable in the commit that removes it either way."""
        self.git("rm", "-q", "docs/TODO.policy.json")
        code, err = self.staged(self.old_row(), self.new_row(body="Rewritten"))
        self.assertEqual(code, 1)
        self.assertIn(f"alters 'body' of {ROW_ID}", err)

    def main_result(self) -> tuple[int, str]:
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            code = checker.main([str(self.queue)])
        return code, err.getvalue()

    def test_an_undecodable_staged_queue_is_refused_by_name(self) -> None:
        """One invalid byte used to make the staged blob unreadable, which
        read as absent and skipped both the rules and immutability."""
        rewritten = json.dumps(self.new_row(body="Rewritten work"))
        self.queue.write_bytes(
            (json.dumps(self.old_row()) + "\n" + rewritten + "\n").encode()
            + b"\xff\n")
        self.git("add", "docs")
        self.write(self.old_row(), self.new_row())
        code, err = self.main_result()
        self.assertEqual(code, 2)
        self.assertIn("TODO.jsonl (staged)", err)
        self.assertIn("not UTF-8", err)

    def test_an_undecodable_staged_policy_is_refused_by_name(self) -> None:
        (self.docs / "TODO.policy.json").write_bytes(b'{"grandfathered": []}\xff')
        self.git("add", "docs")
        self.write_policy([OLD_ID])
        code, err = self.main_result()
        self.assertEqual(code, 2)
        self.assertIn("TODO.policy.json (staged)", err)

    def test_an_undecodable_head_queue_is_refused_by_name(self) -> None:
        self.queue.write_bytes(b"\xff\n")
        self.git("add", "docs")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", "bad byte")
        code, err = self.staged(self.old_row(), self.new_row())
        self.assertEqual(code, 2)
        self.assertIn("TODO.jsonl (HEAD)", err)

    def test_an_undecodable_staged_queue_is_refused_with_only_a_working_policy(self) -> None:
        """The first commit of a policy: neither index nor HEAD holds one."""
        self.git("rm", "-q", "--cached", "docs/TODO.policy.json")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", "no policy")
        self.queue.write_bytes(b"\xff\n")
        self.git("add", "docs/TODO.jsonl")
        self.write(self.old_row(), self.new_row())
        code, err = self.main_result()
        self.assertEqual(code, 2)
        self.assertIn("TODO.jsonl (staged)", err)

    def test_the_first_commit_of_a_policy_compares_rows_only(self) -> None:
        """The backfill commit: HEAD has neither policy nor ids."""
        self.git("rm", "-q", "--cached", "docs/TODO.policy.json")
        self.queue.write_text(json.dumps({"body": "Old work", "p": 2,
                                          "done": "test -f old.txt"}) + "\n")
        self.git("add", "docs/TODO.jsonl")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", "before policy")
        self.assertEqual(self.staged(self.old_row())[0], 0)


class RealQueueTests(unittest.TestCase):
    def test_the_real_queue_validates(self) -> None:
        real = Path(__file__).resolve().parents[1] / "docs" / "TODO.jsonl"
        self.assertEqual(checker.check_file(real).returncode, 0)


class V2ShapeTests(unittest.TestCase):
    setUp = PolicyTests.setUp
    policy = PolicyTests.policy
    row = staticmethod(PolicyTests.row)
    def v2(self, **fields):
        return {"id": ROW_ID, "body": "Work", "p": 2, "decision": UNIT,
                "status": "open", "owned_paths": ["scripts/**"], **fields}

    def validate(self, *rows):
        path = self.base / "TODO.jsonl"
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        return checker.check_file(path, staged=False)

    def test_optional_acceptance_and_each_status(self):
        for status in checker.STATUSES:
            fields = {"status": status}
            if status in ("blocked", "waiting_owner"):
                fields["reason"] = "explanation"
            if status == "dropped":
                fields["reason"] = f"won't do under {UNIT}"
            result = self.validate(self.v2(**fields))
            self.assertEqual(result.returncode, 0, result.violations)
            self.assertEqual(result.shape, "v2")

    def test_bad_states_reasons_origins_and_commands(self):
        for fields in ({"status": "working"}, {"status": []},
                       {"status": "waiting_owner"}, {"status": "blocked", "reason": ""},
                       {"origin": []}, {"acceptance": "test -f x | cat"},
                       {"acceptance": None}, {"done": "test -f x"}, {"kind": "codex"}):
            with self.subTest(fields=fields):
                self.assertEqual(self.validate(self.v2(**fields)).returncode, 1)

    def test_mixed_queue_is_v2_and_refused(self):
        result = self.validate(self.v2(), self.row(id=OLD_ID))
        self.assertEqual(result.shape, "v2")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("missing key 'status'" in issue for issue in result.violations))

    def test_shape_is_printed_by_cli(self):
        self.validate(self.v2())
        result = subprocess.run([sys.executable, str(Path(checker.__file__)),
                                 str(self.base / "TODO.jsonl"), "--today", PINNED],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("TODO-SHAPE v2", result.stdout)



class ExpiryTests(unittest.TestCase):
    """d-ah-20261011-124733: a row not done expires more than seven whole days
    after its last check; a row checked on day D is expired from D+8."""
    setUp = PolicyTests.setUp
    policy = PolicyTests.policy
    v2 = V2ShapeTests.v2
    validate = V2ShapeTests.validate

    def run_cli(self, *rows, today=None, env_today=None, audit=True):
        path = self.base / "TODO.jsonl"
        path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        env = {k: v for k, v in os.environ.items() if k != checker.TODAY_ENV}
        if env_today is not None:
            env[checker.TODAY_ENV] = env_today
        argv = [sys.executable, str(Path(checker.__file__)), str(path)]
        if today is not None:
            argv += ["--today", today]
        if audit:
            argv.append("--expired")
        result = subprocess.run(argv, capture_output=True, text=True, env=env)
        return result.returncode, result.stdout, result.stderr

    def test_the_period_is_one_named_constant(self):
        self.assertEqual(checker.EXPIRY_DAYS, 7)

    def test_each_status_but_done_expires_on_d_plus_8_and_not_on_d_plus_7(self):
        for status in ("open", "waiting_owner", "blocked"):
            fields = {"status": status, "checked": "2026-10-01"}
            if status != "open":
                fields["reason"] = "explanation"
            with self.subTest(status=status):
                code, out, err = self.run_cli(self.v2(**fields), today="2026-10-08")
                self.assertEqual((code, err), (0, ""))
                self.assertIn("TODO-OK 1", out)
                code, out, err = self.run_cli(self.v2(**fields), today="2026-10-09")
                self.assertEqual(code, 1)
                self.assertNotIn("TODO-OK", out)
                self.assertIn("TODO-SHAPE v2", out)
                self.assertIn(f"expired row {ROW_ID} ({status}): 8 days since "
                              "checked 2026-10-01", err)

    def test_done_rows_never_expire(self):
        code, out, err = self.run_cli(self.v2(status="done", checked="2020-01-01"),
                                      today="2026-10-09")
        self.assertEqual((code, err), (0, ""))

    def test_a_row_without_checked_counts_from_its_id_date(self):
        row = self.v2()  # ROW_ID is t-ah-20261006-120000
        self.assertEqual(self.run_cli(row, today="2026-10-13")[0], 0)
        code, _, err = self.run_cli(row, today="2026-10-14")
        self.assertEqual(code, 1)
        self.assertIn(f"expired row {ROW_ID} (open): 8 days since checked 2026-10-06", err)

    def test_checked_overrides_the_id_date(self):
        self.assertEqual(self.run_cli(self.v2(checked="2026-10-20"),
                                      today="2026-10-27")[0], 0)

    def test_every_expired_row_is_named_and_today_comes_from_the_environment(self):
        other = "t-ah-20261006-120001"
        rows = (self.v2(), self.v2(id=other, origin=ROW_ID, checked="2026-10-02"),
                self.v2(id="t-ah-20261006-120002", origin=ROW_ID, checked="2026-10-20"))
        code, out, err = self.run_cli(*rows, env_today="2026-10-21")
        self.assertEqual(code, 1)
        self.assertEqual(err.count("expired row"), 2)
        self.assertIn(f"expired row {ROW_ID} (open): 15 days", err)
        self.assertIn(f"expired row {other} (open): 19 days", err)
        # The flag wins over the environment.
        self.assertEqual(self.run_cli(*rows, today="2026-10-09",
                                      env_today="2026-10-21")[0], 0)

    def test_outside_git_the_default_names_expired_rows_and_passes(self):
        # No HEAD queue to compare, so nothing changed beyond renewals.
        code, out, err = self.run_cli(self.v2(), today="2026-10-14", audit=False)
        self.assertEqual(code, 0)
        self.assertIn("TODO-OK 1", out)
        self.assertIn(f"expired row {ROW_ID} (open): 8 days", err)

    def test_the_check_never_rewrites_the_queue(self):
        self.run_cli(self.v2(), today="2027-01-01")
        before = (self.base / "TODO.jsonl").read_bytes()
        self.assertEqual(self.run_cli(self.v2(), today="2027-01-01")[0], 1)
        self.assertEqual((self.base / "TODO.jsonl").read_bytes(), before)

    def test_a_malformed_today_cannot_be_evaluated(self):
        code, _, err = self.run_cli(self.v2(), today="2026-13-01")
        self.assertEqual(code, 2)
        self.assertIn("not a YYYY-MM-DD date", err)

    def test_legacy_queues_never_expire(self):
        path = self.base / "TODO.jsonl"
        path.write_text(json.dumps(PolicyTests.row(id=OLD_ID)) + "\n")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(checker.main([str(path), "--today", "2030-01-01",
                                           "--expired"]), 0)
        self.assertEqual(err.getvalue(), "")

    def test_expiry_is_not_part_of_file_validation(self):
        # The writer and run_todo_done.py validate with check_file; an expired
        # row must stay renewable and closable through them.
        self.assertEqual(self.validate(self.v2(checked="2000-01-01")).returncode, 0)

    def test_checked_and_kept_shapes_in_v2(self):
        good = self.validate(self.v2(checked="2026-10-11", kept="still needed"))
        self.assertEqual(good.returncode, 0, good.violations)
        for fields, message in (({"checked": "2026-10-1"}, "'checked' must be"),
                                ({"checked": "2026-02-30"}, "'checked' must be"),
                                ({"checked": 20261011}, "'checked' must be"),
                                ({"kept": ""}, "'kept' must be"),
                                ({"kept": "  "}, "'kept' must be"),
                                ({"kept": ["x"]}, "'kept' must be")):
            with self.subTest(fields=fields):
                result = self.validate(self.v2(**fields))
                self.assertEqual(result.returncode, 1)
                self.assertTrue(any(message in v for v in result.violations), result.violations)

    def test_checked_and_kept_stay_unexpected_in_legacy_queues(self):
        result = self.validate(PolicyTests.row(checked="2026-10-11", kept="why"))
        self.assertEqual(result.shape, "legacy")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("unexpected key 'checked'" in v for v in result.violations))
        self.assertTrue(any("unexpected key 'kept'" in v for v in result.violations))

class InventoryTests(unittest.TestCase):
    setUp = PolicyTests.setUp
    policy = PolicyTests.policy
    v2 = V2ShapeTests.v2
    legacy = staticmethod(PolicyTests.row)
    inventory_id = "d-ah-20261007-195058"

    def policy_text(self, **fields):
        return json.dumps({"grandfathered": [OLD_ID], **fields})

    def check(self, before, after, *, head_inventoried=False, staged_fields=None):
        head_policy = self.policy_text(**(
            {"inventoried": self.inventory_id} if head_inventoried else {}))
        if staged_fields is None:
            staged_fields = {"inventoried": self.inventory_id}
        view = checker.GitView(
            ''.join(json.dumps(row) + '\n' for row in before),
            ''.join(json.dumps(row) + '\n' for row in after),
            head_policy, self.policy_text(**staged_fields))
        return checker.check_staged(self.base / "TODO.jsonl", view)

    def assert_refused(self, result, message):
        self.assertEqual(result.returncode, 1, result)
        self.assertTrue(any(message in issue for issue in result.violations), result)

    def test_policy_accepts_optional_inventory_decision_id(self):
        for fields, expected in (({}, None), ({"inventoried": self.inventory_id}, self.inventory_id)):
            policy, error = checker.parse_policy(self.base / "TODO.policy.json",
                                                self.policy_text(**fields))
            self.assertIsNone(error)
            self.assertEqual(policy.inventoried, expected)

    def test_policy_accepts_existing_sequence_and_clock_decision_ids(self):
        for value in ("d-ah-20260807-003", self.inventory_id, "d-other-20260807-003"):
            with self.subTest(value=value):
                policy, error = checker.parse_policy(
                    self.base / "TODO.policy.json", self.policy_text(inventoried=value))
                self.assertIsNone(error)
                self.assertEqual(policy.inventoried, value)

    def test_policy_refuses_other_new_keys(self):
        for fields in ({"other": self.inventory_id},
                       {"inventoried": self.inventory_id, "other": True}):
            policy, error = checker.parse_policy(self.base / "TODO.policy.json",
                                                self.policy_text(**fields))
            self.assertIsNone(policy)
            self.assertIn("no other keys", error)

    def test_policy_refuses_malformed_inventory_id(self):
        for value in (None, 1, [], "", UNIT + ".md", ROW_ID,
                      "d-ah-20261007-01", "d-ah-2026107-001",
                      "d-ah-20261007-abc", "r-ah-20261007-001"):
            with self.subTest(value=value):
                policy, error = checker.parse_policy(self.base / "TODO.policy.json",
                                                    self.policy_text(inventoried=value))
                self.assertIsNone(policy)
                self.assertIn("'inventoried'", error)

    def test_first_inventory_allows_only_the_four_task_fields(self):
        before = self.v2()
        del before["owned_paths"]
        for fields in ({"body": "Clarified work"}, {"p": 1},
                       {"acceptance": "test -f revised"}, {}):
            with self.subTest(fields=fields):
                result = self.check([before], [before | {"owned_paths": ["scripts/x.py"]} | fields])
                self.assertEqual(result.returncode, 0, result)

    def test_inventory_retains_every_row(self):
        self.assert_refused(self.check([self.v2(), self.v2(id=OLD_ID)], [self.v2()]),
                            f"inventory row {OLD_ID} must be retained")

    def test_inventory_cannot_add_a_row_even_with_a_receipt(self):
        with mock.patch.object(checker, "has_write_receipt", return_value=True):
            result = self.check([self.v2()], [self.v2(), self.v2(id=OLD_ID, origin=ROW_ID)])
        self.assert_refused(result, "inventory cannot add row")

    def test_legacy_inventory_cannot_delete_rows_including_the_last_row(self):
        row = self.legacy(owned_paths=["scripts/**"])
        for after in ([row], []):
            with self.subTest(after=after):
                result = self.check([row, row | {"id": OLD_ID}], after)
                self.assert_refused(result, f"inventory row {OLD_ID} must be retained")

    def test_legacy_inventory_cannot_delete_the_queue_file(self):
        result = checker.check_staged(self.base / "TODO.jsonl", checker.GitView(
            json.dumps(self.legacy()) + '\n', None,
            self.policy_text(), self.policy_text(inventoried=self.inventory_id)))
        self.assert_refused(result, "inventory queue must be retained")

    def test_inventory_cannot_drop_unidentified_or_duplicate_head_rows(self):
        row = self.legacy(owned_paths=["scripts/**"])
        unidentified = {key: value for key, value in row.items() if key != "id"}
        for before in ([row, unidentified], [row, row]):
            with self.subTest(before=before):
                self.assert_refused(self.check(before, [row]),
                                    "inventory requires every HEAD row to have a unique id")

    def test_legacy_inventory_cannot_add_rows_with_or_without_receipt(self):
        row = self.legacy(owned_paths=["scripts/**"])
        for before in ([], [row]):
            for receipt in (False, True):
                with self.subTest(before=before, receipt=receipt):
                    with mock.patch.object(checker, "has_write_receipt", return_value=receipt):
                        result = self.check(before, [*before, row | {
                            "id": "t-ah-20261007-120001"}])
                    self.assert_refused(result, "inventory cannot add row")

    def test_legacy_inventory_changes_only_inventory_fields(self):
        before = self.legacy()
        after = before | {"body": "Clarified work", "p": 1, "owned_paths": ["scripts/**"]}
        result = self.check([before], [after])
        self.assertEqual(result.returncode, 0, result)
        for fields in ({"decision": None}, {"depends_on": [OLD_ID]},
                       {"done": "test -f changed"}):
            with self.subTest(fields=fields):
                self.assert_refused(self.check([before], [after | fields]), "inventory cannot alter")

    def test_inventory_cannot_change_state_by_adopting_v2(self):
        before = self.legacy(owned_paths=["scripts/**"])
        self.assert_refused(self.check([before], [checker.migrated(before)]),
                            "inventory cannot alter 'status'")

    def test_inventory_cannot_change_identity_decision_or_origin(self):
        for fields, message in (({"id": OLD_ID}, "must be retained"),
                                ({"decision": "d-ah-20261007-195058"}, "inventory cannot alter 'decision'"),
                                ({"origin": "seat:contract"}, "inventory cannot alter 'origin'")):
            with self.subTest(fields=fields):
                self.assert_refused(self.check([self.v2()], [self.v2(**fields)]), message)

    def test_inventory_cannot_change_status_reason_or_dependencies_even_with_receipt(self):
        for field, value in (("status", "done"), ("reason", "answer"),
                             ("depends_on", [OLD_ID])):
            with self.subTest(field=field):
                with mock.patch.object(checker, "has_write_receipt", return_value=True):
                    result = self.check([self.v2()], [self.v2(**{field: value})])
                self.assert_refused(result, f"inventory cannot alter {field!r}")

    def test_second_inventory_cannot_change_immutable_fields(self):
        for field, value in (("body", "Changed"), ("p", 1),
                             ("owned_paths", ["different/**"]),
                             ("acceptance", "test -f different")):
            with self.subTest(field=field):
                result = self.check([self.v2()], [self.v2(**{field: value})], head_inventoried=True)
                self.assert_refused(result, f"alters {field!r}")

    def test_first_inventory_cannot_change_a_dropped_row(self):
        # d-ah-20261011-142414: HEAD's dropped rows are final on every path,
        # so the inventory's four task fields are frozen on them too.
        dropped = self.v2(status="dropped", reason=f"won't do ({UNIT})")
        for field, value in (("body", "Clarified work"), ("p", 1),
                             ("owned_paths", ["different/**"]),
                             ("acceptance", "test -f revised")):
            with self.subTest(field=field):
                result = self.check([dropped], [dropped | {field: value}])
                self.assert_refused(result, f"dropped row {ROW_ID} is final")
        self.assertEqual(self.check([dropped], [dropped]).returncode, 0)
        # A done row keeps the inventory exception.
        done = self.v2(status="done")
        self.assertEqual(self.check([done], [done | {"body": "Clarified"}]).returncode, 0)

    def test_committed_inventory_marker_cannot_change(self):
        result = self.check([self.v2()], [self.v2()], head_inventoried=True,
                            staged_fields={"inventoried": "d-ah-20261007-021526"})
        self.assert_refused(result, "inventoried cannot be removed or changed")

    def test_committed_inventory_marker_cannot_be_removed(self):
        result = self.check([self.v2()], [self.v2()], head_inventoried=True, staged_fields={})
        self.assert_refused(result, "inventoried cannot be removed or changed")

    def test_removing_the_policy_cannot_remove_inventory_marker(self):
        rows = json.dumps(self.v2()) + '\n'
        result = checker.check_staged(self.base / "TODO.jsonl", checker.GitView(
            rows, rows, self.policy_text(inventoried=self.inventory_id), None))
        self.assert_refused(result, "inventoried cannot be removed or changed")

    def test_inventoried_rows_require_nonempty_owned_paths_in_file_and_index(self):
        policy, error = checker.parse_policy(self.base / "TODO.policy.json",
                                            self.policy_text(inventoried=self.inventory_id))
        self.assertIsNone(error)
        for owned_paths in (None, [], [""]):
            with self.subTest(owned_paths=owned_paths):
                row = self.v2(owned_paths=owned_paths)
                if owned_paths is None:
                    del row["owned_paths"]
                result = checker.check_text(self.base / "TODO.jsonl", json.dumps(row), policy)
                self.assert_refused(result, "owned_paths")
                self.assert_refused(self.check([row], [row], head_inventoried=True), "owned_paths")
                self.assert_refused(self.check([row], [row]), "owned_paths")

    def test_uninventoried_existing_row_may_still_lack_owned_paths(self):
        row = self.v2()
        del row["owned_paths"]
        result = self.check([row], [row], staged_fields={})
        self.assertEqual(result.returncode, 0, result)

    def test_unchanged_inventoried_queue_passes(self):
        result = self.check([self.v2()], [self.v2()], head_inventoried=True)
        self.assertEqual(result.returncode, 0, result)


class V2StagedTests(unittest.TestCase):
    setUp = ImmutabilityTests.setUp
    git = ImmutabilityTests.git
    write_policy = ImmutabilityTests.write_policy
    write = ImmutabilityTests.write
    old_row = staticmethod(ImmutabilityTests.old_row)
    new_row = staticmethod(ImmutabilityTests.new_row)
    staged = ImmutabilityTests.staged
    main_result = ImmutabilityTests.main_result
    def adopt(self):
        self.assertEqual(self.staged(checker.migrated(self.old_row()),
                                     checker.migrated(self.new_row()))[0], 0)
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", "adopt")

    def test_migration_cannot_change_check_priority_or_add_dependency(self):
        for fields in ({"p": 1}, {"acceptance": "test -f different"},
                       {"depends_on": [OLD_ID]}, {"status": "done"}):
            code, err = self.staged(checker.migrated(self.old_row()),
                                    checker.migrated(self.new_row()) | fields)
            self.assertEqual(code, 1)
            self.assertIn("must only rename", err)

    def test_direct_state_and_dependency_edits_are_refused(self):
        self.adopt()
        for fields in ({"status": "done"}, {"reason": "answer"},
                       {"depends_on": [OLD_ID]}):
            code, err = self.staged(checker.migrated(self.old_row()),
                                    checker.migrated(self.new_row()) | fields)
            self.assertEqual(code, 1)
            self.assertIn("through the queue scripts", err)

    def test_reordering_is_valid_during_and_after_adoption_without_receipt(self):
        rows = [checker.migrated(self.old_row()), checker.migrated(self.new_row())]
        code, err = self.staged(*reversed(rows))
        self.assertEqual(code, 0, err)
        self.adopt()
        code, err = self.staged(*reversed(rows))
        self.assertEqual(code, 0, err)

    def test_reordering_preserves_receipt_but_cannot_authorise_state_edit(self):
        import new_todo
        self.adopt()
        new_todo.update(self.queue, ROW_ID, {"reason": "answer"})
        rows = list(checker._rows_by_id(self.queue.read_text()).values())
        code, err = self.staged(*reversed(rows))
        self.assertEqual(code, 0, err)
        rows[0]["reason"] = "manual edit"
        code, err = self.staged(*reversed(rows))
        self.assertEqual(code, 1)
        self.assertIn("through the queue scripts", err)

    def test_v2_index_without_any_committed_or_staged_policy_is_validated(self):
        # Keep a valid working file and policy: only the index is invalid.
        working = [checker.migrated(self.old_row()), checker.migrated(self.new_row())]
        for head in (None, ''.join(json.dumps(row) + '\n' for row in working)):
            with self.subTest(head=head):
                staged = json.dumps(working[0] | {"status": "working"}) + '\n'
                result = checker.check_staged(
                    self.queue, checker.GitView(head, staged, None, None))
                self.assertEqual(result.returncode, 1)
                self.assertTrue(any("(staged):1: v2 requires TODO.policy.json" in issue
                                    for issue in result.violations))
                self.assertTrue(any("key 'status' must be" in issue
                                    for issue in result.violations))

    def test_done_cannot_be_reopened_even_with_a_receipt(self):
        import new_todo
        self.adopt()
        new_todo.update(self.queue, ROW_ID, {"status": "done"}, reviewer_ok=True)
        self.git("add", "docs")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", "complete")
        before = self.queue.read_text()
        rows = list(checker._rows_by_id(before).values())
        rows[1]["status"] = "open"
        after = ''.join(json.dumps(row) + '\n' for row in rows)
        checker.record_write(self.queue, before, after)
        code, err = self.staged(*rows)
        self.assertEqual(code, 1)
        self.assertIn("done row", err)
        self.assertIn("is final", err)

    def test_missing_index_policy_cannot_hide_behind_valid_working_policy(self):
        self.git("rm", "-q", "--cached", "docs/TODO.policy.json")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", "legacy without policy")
        rows = [checker.migrated(self.old_row()), checker.migrated(self.new_row())]
        self.write(*rows)
        self.git("add", "docs/TODO.jsonl")
        self.assertEqual(checker.check_file(self.queue, staged=False).returncode, 0)
        code, err = self.main_result()
        self.assertEqual(code, 1)
        self.assertIn("(staged):1: v2 requires TODO.policy.json", err)

    def test_reordered_migration_can_be_updated_and_sorted(self):
        import new_todo
        rows = [checker.migrated(self.old_row()), checker.migrated(self.new_row())]
        self.write(*reversed(rows))
        new_todo.update(self.queue, ROW_ID, {"reason": "answer"})
        written = list(checker._rows_by_id(self.queue.read_text()).values())
        self.assertEqual(written, sorted(written, key=lambda row: (row["p"], row["id"])))
        self.assertEqual(next(row for row in written if row['id'] == ROW_ID)['reason'], 'answer')

    def test_task_fields_deletion_id_change_and_downgrade_are_refused(self):
        self.adopt()
        for fields in ({"p": 1}, {"owned_paths": ["different"]},
                       {"acceptance": "test -f different"},
                       {"id": "t-ah-20261006-120001"}):
            self.assertEqual(self.staged(checker.migrated(self.old_row()),
                                         checker.migrated(self.new_row()) | fields)[0], 1)
        self.assertEqual(self.staged(checker.migrated(self.new_row()))[0], 1)
        code, err = self.staged(self.old_row(), self.new_row())
        self.assertEqual(code, 1)
        self.assertIn("cannot revert", err)

    def test_deleted_queue_and_policy_cannot_disarm_guard(self):
        self.adopt()
        self.git("rm", "-q", "docs/TODO.jsonl")
        self.write(checker.migrated(self.old_row()), checker.migrated(self.new_row()))
        code, err = self.main_result()
        self.assertEqual(code, 1)
        self.assertIn("must be retained", err)

    def test_script_receipt_binds_head_and_exact_bytes(self):
        import new_todo
        self.adopt()
        new_todo.update(self.queue, ROW_ID, {"status": "waiting_owner", "reason": "question"})
        self.git("add", "docs")
        self.assertEqual(self.main_result()[0], 0)
        rows = checker._rows_by_id(self.queue.read_text())
        rows[ROW_ID]["reason"] = "tampered"
        self.assertEqual(self.staged(*rows.values())[0], 1)

    def test_new_rows_need_script_origin_and_owned_paths(self):
        self.adopt()
        added = checker.migrated(self.new_row(id="t-ah-20261006-120001"))
        code, err = self.staged(checker.migrated(self.old_row()),
                                checker.migrated(self.new_row()), added)
        self.assertEqual(code, 1)
        self.assertIn("requires origin", err)
        self.assertIn("requires owned_paths", err)



class ExpiryStagedTests(unittest.TestCase):
    """The commit gate runs the default command; it judges the index against
    HEAD and fails on expiry only when the staged queue changes by more than
    renewals and closings, so a commit that leaves the queue alone passes,
    working-tree changes neither trigger nor satisfy it, and renewing or
    closing is the way out.
    `--expired` is the audit and fails while any row is expired."""
    setUp = ImmutabilityTests.setUp
    git = ImmutabilityTests.git
    write_policy = ImmutabilityTests.write_policy
    write = ImmutabilityTests.write
    old_row = staticmethod(ImmutabilityTests.old_row)
    new_row = staticmethod(ImmutabilityTests.new_row)
    staged = ImmutabilityTests.staged
    adopt = V2StagedTests.adopt
    TODAY = "2026-10-20"  # both fixture rows are expired on this day

    def gate(self, today=TODAY, *extra):
        """The hook's exact argv (scripts/git-hooks/pre-commit:106), with
        today pinned through the environment."""
        script = Path(checker.__file__).resolve()
        argv = ["python3", str(script), str(self.repo / "docs" / "TODO.jsonl"), *extra]
        result = subprocess.run(argv, cwd=self.repo, capture_output=True, text=True,
                                env={**os.environ, checker.TODAY_ENV: today})
        return result.returncode, result.stdout, result.stderr

    def git_out(self, *args):
        return subprocess.run(("git", *args), cwd=self.repo, check=True,
                              capture_output=True, text=True).stdout

    def audit(self, today=TODAY):
        return self.gate(today, "--expired")

    def commit(self, message):
        self.git("add", "docs")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--no-verify", "-m", message)

    def test_an_unchanged_queue_with_expired_rows_passes_the_gate_and_fails_the_audit(self):
        self.adopt()
        # An unrelated commit: something else is staged, the queue is not.
        (self.repo / "other.txt").write_text("unrelated\n")
        self.git("add", "other.txt")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn("TODO-OK 2", out)
        self.assertIn(f"expired row {OLD_ID} (open): 49 days", err)
        self.assertIn(f"expired row {ROW_ID} (open): 14 days", err)
        code, out, err = self.audit()
        self.assertEqual(code, 1)
        self.assertNotIn("TODO-OK", out)
        self.assertIn(f"expired row {OLD_ID}", err)
        self.assertIn(f"expired row {ROW_ID}", err)

    def test_adding_a_row_while_rows_are_expired_fails_the_gate(self):
        import new_todo
        from datetime import datetime
        self.adopt()
        new_todo.add(self.queue, {"body": "More", "p": 2, "decision": UNIT,
                                  "origin": ROW_ID, "owned_paths": ["x"]},
                     datetime(2026, 10, 20, 9, 0, 0))
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn(f"expired row {OLD_ID}", err)
        self.assertIn("changes more than renewals and closings", err)

    def test_an_unrelated_commit_passes_beside_an_unstaged_added_row(self):
        # Review 1:1: a script-added row left unstaged is not in the commit,
        # so the commit is judged on the index, which equals HEAD.
        import new_todo
        from datetime import datetime
        self.adopt()
        new_todo.add(self.queue, {"body": "More", "p": 2, "decision": UNIT,
                                  "origin": ROW_ID, "owned_paths": ["x"]},
                     datetime(2026, 10, 20, 9, 0, 0))
        (self.repo / "other.txt").write_text("unrelated\n")
        self.git("add", "other.txt")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn("TODO-OK 3", out)
        self.assertIn(f"expired row {OLD_ID}", err)
        self.assertIn(f"expired row {ROW_ID}", err)
        self.assertEqual(self.audit()[0], 1)

    def test_unstaged_renewals_do_not_excuse_a_staged_added_row(self):
        # Review 1:2: the commit records the staged addition beside expired
        # rows; renewing them only in the working tree does not change that.
        import new_todo
        from datetime import date, datetime
        self.adopt()
        new_todo.add(self.queue, {"body": "More", "p": 2, "decision": UNIT,
                                  "origin": ROW_ID, "owned_paths": ["x"]},
                     datetime(2026, 10, 20, 9, 0, 0))
        self.git("add", "docs")
        for row_id in (OLD_ID, ROW_ID):
            new_todo.renew(self.queue, row_id, {"kept": "still needed"},
                           date(2026, 10, 20))
        self.assertTrue(self.git_out("diff", "--name-only").strip())
        code, out, err = self.gate()
        self.assertEqual(code, 1)
        self.assertNotIn("TODO-OK", out)
        self.assertIn(f"expired row {OLD_ID}", err)
        self.assertIn(f"expired row {ROW_ID}", err)
        self.assertIn("changes more than renewals and closings", err)
        # Staging the renewals is the way out.
        self.git("add", "docs")
        self.assertEqual(self.gate()[0], 0)

    def test_an_unstaged_renewal_leaves_the_row_expired_at_the_gate(self):
        # The working file renews a row, the index does not: the gate judges
        # the index, which equals HEAD, so it passes and names both rows.
        import new_todo
        from datetime import date
        self.adopt()
        new_todo.renew(self.queue, ROW_ID, {"kept": "still needed"}, date(2026, 10, 20))
        code, _, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn(f"expired row {ROW_ID}", err)

    def test_before_the_first_commit_the_gate_names_expired_rows_and_passes(self):
        fresh = self.repo / "fresh"
        (fresh / "docs").mkdir(parents=True)
        subprocess.run(("git", "init", "-q"), cwd=fresh, check=True)
        units = fresh / "docs" / "decisions" / "units"
        units.mkdir(parents=True)
        (units / f"{UNIT}.md").write_text("# unit\n", encoding="utf-8")
        (fresh / "docs" / "TODO.policy.json").write_text(
            json.dumps({"grandfathered": [OLD_ID, ROW_ID]}), encoding="utf-8")
        queue = fresh / "docs" / "TODO.jsonl"
        text = "".join(json.dumps(checker.migrated(row)) + "\n"
                       for row in (self.old_row(owned_paths=["x"]),
                                   self.new_row(owned_paths=["x"])))
        queue.write_text(text, encoding="utf-8")
        checker.record_write(queue, None, text)
        subprocess.run(("git", "add", "docs"), cwd=fresh, check=True)
        argv = ["python3", str(Path(checker.__file__).resolve()), str(queue)]
        result = subprocess.run(argv, cwd=fresh, capture_output=True, text=True,
                                env={**os.environ, checker.TODAY_ENV: self.TODAY})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"expired row {OLD_ID}", result.stderr)
        self.assertIn(f"expired row {ROW_ID}", result.stderr)

    def test_a_renew_only_queue_passes_the_gate_while_other_rows_stay_expired(self):
        import new_todo
        from datetime import date
        self.adopt()
        new_todo.renew(self.queue, ROW_ID, {"kept": "still needed"}, date(2026, 10, 20))
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn("TODO-OK 2", out)
        self.assertIn(f"expired row {OLD_ID}", err)
        self.assertNotIn(f"expired row {ROW_ID}", err)
        self.assertEqual(self.audit()[0], 1)

    def test_a_close_only_queue_passes_the_gate_while_other_rows_stay_expired(self):
        import new_todo
        self.adopt()
        new_todo.update(self.queue, ROW_ID, {"status": "done"}, reviewer_ok=True)
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn(f"expired row {OLD_ID}", err)

    def test_renewing_every_expired_row_passes_the_audit(self):
        import new_todo
        from datetime import date
        self.adopt()
        for row_id in (OLD_ID, ROW_ID):
            new_todo.renew(self.queue, row_id, {"kept": "still needed"}, date(2026, 10, 20))
        self.commit("renew")
        self.assertEqual(self.audit(), (0, f"{self.queue}: TODO-SHAPE v2\nTODO-OK 2\n", ""))

    def test_renewing_and_changing_other_state_while_expired_fails_the_gate(self):
        import new_todo
        from datetime import date
        self.adopt()
        new_todo.renew(self.queue, ROW_ID, {"kept": "still needed"}, date(2026, 10, 20))
        new_todo.update(self.queue, ROW_ID, {"reason": "something else"})
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn(f"expired row {OLD_ID}", err)

    def test_a_reordered_queue_is_not_a_change(self):
        self.adopt()
        rows = [checker.migrated(self.old_row()), checker.migrated(self.new_row())]
        self.write(*reversed(rows))
        self.git("add", "docs")
        self.assertEqual(self.gate()[0], 0)

    def test_a_hand_edit_of_checked_or_kept_is_refused_without_a_receipt(self):
        self.adopt()
        for fields in ({"checked": "2026-10-20"}, {"kept": "why"},
                       {"checked": "2026-10-20", "kept": "why"}):
            with self.subTest(fields=fields):
                self.write(checker.migrated(self.old_row()),
                           checker.migrated(self.new_row()) | fields)
                self.git("add", "docs")
                code, _, err = self.gate(today="2026-10-07")
                self.assertEqual(code, 1)
                self.assertIn("through the queue scripts", err)



class WaitsTests(unittest.TestCase):
    """d-ah-20261011-135836: a wait on a row or a lane lives in depends_on.
    Rows are written through new_todo.py in a scratch repository, so the
    receipts are real and only the wait rule decides the gate."""
    TODAY = "2026-10-11"

    def setUp(self):
        import new_todo
        self.new_todo = new_todo
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        env = mock.patch.dict(os.environ, clean_git_env() | {checker.TODAY_ENV: self.TODAY},
                              clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.repo = Path(self.temporary.name).resolve()
        self.docs = self.repo / "docs"
        units = self.docs / "decisions" / "units"
        units.mkdir(parents=True)
        (units / f"{UNIT}.md").write_text("# unit\n", encoding="utf-8")
        (self.docs / "TODO.policy.json").write_text('{"grandfathered": []}')
        self.queue = self.docs / "TODO.jsonl"
        self.queue.write_text("")
        self.git("init", "-q")
        self.commit("init")
        self.second = 0

    def git(self, *args):
        return subprocess.run(("git", "-c", "user.name=t", "-c", "user.email=t@t", *args),
                              cwd=self.repo, check=True, capture_output=True,
                              text=True).stdout

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", message)

    def add(self, body="Work", **fields):
        from datetime import datetime
        self.second += 1
        payload = {"body": body, "p": 2, "decision": UNIT, "owned_paths": ["x"],
                   **fields}
        if checker._rows_by_id(self.queue.read_text()):
            payload.setdefault("origin", "test")
        return self.new_todo.add(self.queue, payload,
                                 datetime(2026, 10, 11, 9, 0, self.second))

    def gate(self, *extra):
        """The hook's argv: python3 scripts/check_todo.py docs/TODO.jsonl."""
        result = subprocess.run(
            ["python3", str(Path(checker.__file__).resolve()), str(self.queue), *extra],
            cwd=self.repo, capture_output=True, text=True)
        return result.returncode, result.stdout, result.stderr

    def test_a_staged_row_citing_an_unfinished_row_is_refused(self):
        first = self.add()
        self.commit("first")
        second = self.add(f"Continue after {first} lands")
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 1, err)
        self.assertNotIn("TODO-OK", out)
        self.assertIn(f"row {second} cites unfinished row {first} (open)", err)

    def test_a_cited_reason_counts_like_the_body(self):
        first = self.add()
        second = self.add()
        self.commit("rows")
        self.new_todo.update(self.queue, second, {"status": "blocked",
                                                  "reason": f"needs {first}"})
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn(f"row {second} cites unfinished row {first}", err)

    def test_the_same_row_passes_once_listed_in_depends_on(self):
        first = self.add()
        self.commit("first")
        second = self.add(f"Continue after {first} lands", depends_on=[first])
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn("TODO-OK 2", out)
        self.assertIn(f"row {second} (open) waits on {first} (open)", out)
        self.assertNotIn("cites unfinished row", err)
        self.assertEqual(self.gate("--waits")[0], 0)

    def test_a_listed_update_clears_a_refused_row(self):
        first = self.add()
        second = self.add(f"Continue after {first} lands")
        self.git("add", "docs")
        self.assertEqual(self.gate()[0], 1)
        self.new_todo.update(self.queue, second, {"depends_on": [first]})
        self.git("add", "docs")
        self.assertEqual(self.gate()[0], 0)

    def test_a_cited_done_row_is_ignored(self):
        first = self.add()
        self.new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        self.commit("first done")
        second = self.add(f"Builds on {first}, already landed")
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertNotIn("cites", err)
        self.assertNotIn(f"row {second}", out)
        self.assertEqual(self.gate("--waits")[0], 0)

    def test_a_self_citation_and_an_absent_id_are_ignored(self):
        own = "t-ah-20261011-090001"  # the id add allocates first here
        added = self.add(f"This row is {own}; see t-ah-20200101-000000 for history")
        self.assertEqual(added, own)
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertEqual(checker.hidden_waits(self.queue.read_text()), [])

    def test_a_longer_token_is_not_an_id(self):
        first = self.add()
        self.add(f"Not a citation: {first}7 or x{first}")
        self.assertEqual(checker.hidden_waits(self.queue.read_text()), [])

    def test_an_id_beside_japanese_prose_is_a_citation(self):
        first = self.add()
        self.commit("first")
        second = self.add(f"{first}の完了を待つ")
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 1, err)
        self.assertNotIn("TODO-OK", out)
        self.assertIn(f"row {second} cites unfinished row {first}", err)
        code, _, err = self.gate("--waits")
        self.assertEqual(code, 1)
        self.assertIn(f"row {second} cites unfinished row {first}", err)
        # Committed past the gate, the audit still finds it.
        self.commit("hidden wait committed past the gate")
        self.assertEqual(self.gate("--waits")[0], 1)
        self.assertEqual(self.gate()[0], 0)

    def test_an_untouched_hidden_wait_is_named_by_the_gate_and_fails_the_audit(self):
        first = self.add()
        second = self.add(f"Continue after {first} lands")
        self.commit("hidden wait committed past the gate")
        (self.repo / "other.txt").write_text("unrelated\n")
        self.git("add", "other.txt")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn("TODO-OK 2", out)
        self.assertIn(f"row {second} cites unfinished row {first}", err)
        code, out, err = self.gate("--waits")
        self.assertEqual(code, 1)
        self.assertNotIn("TODO-OK", out)
        self.assertIn(f"row {second} cites unfinished row {first}", err)

    def test_touching_another_row_leaves_an_untouched_hidden_wait_passing(self):
        first = self.add()
        second = self.add(f"Continue after {first} lands")
        self.commit("hidden wait committed past the gate")
        self.new_todo.renew(self.queue, first, {"kept": "still needed"},
                            checker.parse_day(self.TODAY))
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn(f"row {second} cites unfinished row {first}", err)
        # Touching the hiding row itself is refused until the wait is listed.
        self.new_todo.renew(self.queue, second, {"kept": "still needed"},
                            checker.parse_day(self.TODAY))
        self.git("add", "docs")
        self.assertEqual(self.gate()[0], 1)

    def test_outside_git_hidden_waits_are_named_and_pass(self):
        first = self.add()
        second = self.add(f"Continue after {first} lands")
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(("rm", "-rf", str(outside))))
        units = outside / "decisions" / "units"
        units.mkdir(parents=True)
        (units / f"{UNIT}.md").write_text("# unit\n")
        (outside / "TODO.policy.json").write_text('{"grandfathered": []}')
        queue = outside / "TODO.jsonl"
        queue.write_text(self.queue.read_text())
        argv = ["python3", str(Path(checker.__file__).resolve()), str(queue)]
        result = subprocess.run(argv, cwd=outside, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"row {second} cites unfinished row {first}", result.stderr)
        result = subprocess.run(argv + ["--waits"], cwd=outside, capture_output=True,
                                text=True)
        self.assertEqual(result.returncode, 1)

    # Lanes.

    def lane_branch(self, name):
        """A branch lane/<name> holding a commit HEAD does not hold."""
        self.git("checkout", "-q", "-b", f"lane/{name}")
        (self.repo / f"{name}.txt").write_text("lane work\n")
        self.git("add", f"{name}.txt")
        self.git("commit", "-q", "--no-verify", "-m", f"lane {name}")
        self.git("checkout", "-q", "-")

    def lanes_file(self, *rows):
        path = self.repo / checker.LANES_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))

    def test_a_lane_is_unmet_until_its_branch_is_an_ancestor_of_head(self):
        self.lane_branch("feat-1")
        self.assertIn("is not merged into HEAD",
                      checker.Lanes(self.docs).unmet("feat-1"))
        self.git("merge", "-q", "--no-ff", "--no-edit", "lane/feat-1")
        self.assertIsNone(checker.Lanes(self.docs).unmet("feat-1"))

    def test_a_gone_branch_is_met_only_by_closed_at(self):
        self.lanes_file({"lane": "old-1", "opened_at": "x", "closed_at": "2026-10-01T00:00:00Z"},
                        {"lane": "open-1", "opened_at": "x"})
        lanes = checker.Lanes(self.docs)
        self.assertIsNone(lanes.unmet("old-1"))
        self.assertIn("records no closed_at", lanes.unmet("open-1"))
        self.assertIn("records no closed_at", lanes.unmet("never-1"))
        # A live branch is judged by ancestry, whatever lanes.jsonl says.
        self.lane_branch("old-1")
        self.assertIn("is not merged", checker.Lanes(self.docs).unmet("old-1"))

    def test_a_lane_is_judged_in_the_queue_repository_inside_a_commit_hook(self):
        """t-ah-20261011-152647: in a linked worktree, as every lane is, git
        exports GIT_DIR to a hook, so `git -C docs` would answer docs/ as the
        top and read docs/harness/farm/lanes.jsonl. The lane rule must judge
        the repository holding the queue all the same."""
        self.lane_branch("feat-1")
        self.git("merge", "-q", "--no-ff", "--no-edit", "lane/feat-1")
        self.lane_branch("open-1")
        outside = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(lambda: subprocess.run(("rm", "-rf", str(outside))))
        tree = outside / "lane-wt"
        self.git("worktree", "add", "-q", "-b", "lane/wt-1", str(tree))
        path = tree / checker.LANES_FILE
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"lane": "old-1", "opened_at": "x",
                                    "closed_at": "2026-10-01T00:00:00Z"}) + "\n")
        answers = outside / "answers.json"
        hooks = outside / "hooks"
        hooks.mkdir()
        hook = hooks / "pre-commit"
        hook.write_text(
            "#!/bin/sh\n"
            f"{shlex.quote(sys.executable)} -c 'import json, os, sys; "
            "sys.path.insert(0, sys.argv[1]); import check_todo; "
            "print(json.dumps({\"GIT_DIR\": os.environ.get(\"GIT_DIR\"), **{n: "
            "check_todo.lane_unmet(sys.argv[2], n) "
            "for n in (\"old-1\", \"feat-1\", \"open-1\")}}))' "
            f"{shlex.quote(str(Path(checker.__file__).resolve().parent))} docs "
            f"> {shlex.quote(str(answers))}\n")
        hook.chmod(0o755)
        subprocess.run(("git", "-c", f"core.hooksPath={hooks}", "-c", "user.name=t",
                        "-c", "user.email=t@users.noreply.github.com",
                        "commit", "-q", "--allow-empty", "-m", "through the hook"),
                       cwd=tree, check=True, capture_output=True)
        seen = json.loads(answers.read_text())
        self.assertTrue(seen["GIT_DIR"], "the hook was not given GIT_DIR")
        self.assertIsNone(seen["old-1"])
        self.assertIsNone(seen["feat-1"])
        self.assertIn("is not merged into HEAD", seen["open-1"])

    def test_exported_git_dir_and_work_tree_do_not_move_the_lane_rule(self):
        self.lanes_file({"lane": "old-1", "opened_at": "x", "closed_at": "2026-10-01T00:00:00Z"})
        for exported in ({"GIT_DIR": ".git"},
                         {"GIT_DIR": str(self.repo / ".git")},
                         {"GIT_DIR": str(self.repo / ".git"), "GIT_WORK_TREE": str(self.repo)}):
            with self.subTest(exported=exported), mock.patch.dict(os.environ, exported):
                previous = os.getcwd()
                os.chdir(self.repo)
                try:
                    self.assertIsNone(checker.lane_unmet(Path("docs"), "old-1"))
                    self.assertIn("records no closed_at",
                                  checker.Lanes(self.docs).unmet("never-1"))
                finally:
                    os.chdir(previous)

    def test_a_tag_shaped_like_the_branch_does_not_meet_a_lane(self):
        self.git("tag", "refs/heads/lane/ghost-1")
        self.git("tag", "lane/ghost-2")
        self.git("branch", "heads/lane/ghost-3")
        lanes = checker.Lanes(self.docs)
        for name in ("ghost-1", "ghost-2", "ghost-3"):
            with self.subTest(name=name):
                self.assertIn("does not exist", lanes.unmet(name))
                self.assertIn("records no closed_at", lanes.unmet(name))

    def test_outside_git_a_lane_is_unmet_and_says_so(self):
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(("rm", "-rf", str(outside))))
        self.assertIn("outside git", checker.Lanes(outside).unmet("feat-1"))

    def test_the_waiting_printout_is_derived_from_depends_on(self):
        first = self.add()
        self.lane_branch("feat-1")
        second = self.add("Waits on a row and a lane",
                          depends_on=[first, "lane:feat-1"])
        self.add("Waits on nothing")
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        waits = [line for line in out.splitlines() if " waits on " in line]
        self.assertEqual(len(waits), 1, out)
        self.assertIn(f"row {second} (open) waits on {first} (open), lane:feat-1 "
                      "(branch lane/feat-1 is not merged into HEAD)", waits[0])
        # Meeting the lane drops it from the line; closing the row ends the wait.
        self.commit("rows")
        self.git("merge", "-q", "--no-ff", "--no-edit", "lane/feat-1")
        code, out, _ = self.gate()
        self.assertIn(f"row {second} (open) waits on {first} (open)\n", out)
        self.new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertNotIn(" waits on ", out)
        # Nothing is stored: the row's status and fields are as written.
        row = checker._rows_by_id(self.queue.read_text())[second]
        self.assertEqual(row["status"], "open")
        self.assertEqual(row["depends_on"], [first, "lane:feat-1"])
        self.assertNotIn("waiting", checker.STATUSES)

    def test_malformed_depends_on_entries_fail_validation(self):
        first = self.add()
        text = self.queue.read_text()
        row = json.loads(text.splitlines()[0])
        for entry in ("lane:", "lane:Feat", "lane:a/b", "lane:a b", "feat-1",
                      "t-ah-2026101-090000", "lane:-x"):
            with self.subTest(entry=entry):
                bad = json.dumps(row | {"depends_on": [entry]}) + "\n"
                result = checker.check_text(self.queue, bad, checker.load_policy(self.docs)[0])
                self.assertEqual(result.returncode, 1)
                self.assertTrue(any("'depends_on' entry" in v for v in result.violations),
                                result.violations)
        good = json.dumps(row | {"depends_on": ["lane:todo-expiry-1", first]}) + "\n"
        self.assertEqual(checker.check_text(self.queue, good,
                                            checker.load_policy(self.docs)[0]).returncode, 0)


class DroppedTests(unittest.TestCase):
    """d-ah-20261011-142414: `dropped` is terminal; a row reaches it only
    through new_todo.py drop with a reason naming an existing unit."""
    TODAY = WaitsTests.TODAY
    setUp = WaitsTests.setUp
    git = WaitsTests.git
    commit = WaitsTests.commit
    add = WaitsTests.add
    gate = WaitsTests.gate
    REASON = f"won't do (frozen views, {UNIT})"

    def rows(self):
        return checker._rows_by_id(self.queue.read_text())

    def test_a_dropped_row_validates_with_a_unit_reason_only(self):
        validate = lambda row: checker.check_text(
            self.queue, json.dumps(row) + "\n", None).violations
        row = {"id": ROW_ID, "body": "Work", "p": 2, "status": "dropped",
               "decision": UNIT, "owned_paths": ["x"]}
        self.assertFalse([v for v in validate(row | {"reason": self.REASON})
                          if "dropped" in v])
        for reason in (None, "", "   ", "no unit named", "d-ah-20200101-000001 is gone"):
            with self.subTest(reason=reason):
                fields = {} if reason is None else {"reason": reason}
                self.assertTrue(any("dropped row" in v for v in validate(row | fields)))

    def test_a_dropped_row_never_expires(self):
        first = self.add()
        second = self.add()
        self.commit("rows")
        self.new_todo.drop(self.queue, first, {"reason": self.REASON})
        self.commit("drop")
        code, _, err = self.gate("--expired", "--today", "2026-12-01")
        self.assertEqual(code, 1)
        self.assertIn(f"expired row {second}", err)
        self.assertNotIn(f"expired row {first}", err)
        self.assertEqual(checker.expired_rows(self.queue.read_text(),
                                              checker.date(2026, 12, 1))[0].row_id, second)

    def test_dropping_an_expired_row_is_a_closing_the_gate_accepts(self):
        first = self.add()
        second = self.add()
        self.commit("rows")
        self.new_todo.drop(self.queue, first, {"reason": self.REASON})
        self.git("add", "docs")
        code, out, err = self.gate("--today", "2026-12-01")
        self.assertEqual(code, 0, err)
        self.assertIn(f"expired row {second}", err)
        self.assertNotIn(f"expired row {first}", err)

    def test_reopening_a_dropped_row_is_refused_even_with_a_receipt(self):
        first = self.add()
        self.commit("row")
        self.new_todo.drop(self.queue, first, {"reason": self.REASON})
        self.commit("drop")
        head = self.queue.read_text()
        for fields in ({"status": "open"}, {"reason": f"still {UNIT}, reworded"},
                       {"checked": "2026-10-12", "kept": "back"}):
            with self.subTest(fields=fields):
                row = self.rows()[first] | fields
                after = json.dumps(row) + "\n"
                self.queue.write_text(after)
                checker.record_write(self.queue, head, after)
                self.git("add", "docs")
                code, _, err = self.gate()
                self.assertEqual(code, 1)
                self.assertIn(f"dropped row {first} is final", err)
                self.queue.write_text(head)
                self.git("add", "docs")

    def test_the_first_inventory_cannot_edit_a_dropped_row(self):
        first = self.add()
        self.commit("row")
        self.new_todo.drop(self.queue, first, {"reason": self.REASON})
        self.commit("drop")
        (self.docs / "TODO.policy.json").write_text(
            json.dumps({"grandfathered": [], "inventoried": UNIT}))
        self.queue.write_text(json.dumps(self.rows()[first] | {"body": "Reworded"}) + "\n")
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 1, out)
        self.assertIn(f"dropped row {first} is final", err)
        self.assertNotIn("TODO-OK", out)

    def test_a_row_depending_on_a_dropped_row_fails(self):
        first = self.add()
        second = self.add(depends_on=[first])
        self.commit("rows")
        # The writer refuses to strand the dependent.
        before = self.queue.read_text()
        with self.assertRaisesRegex(SystemExit, f"row {second} depends on dropped row {first}"):
            self.new_todo.drop(self.queue, first, {"reason": self.REASON})
        self.assertEqual(self.queue.read_text(), before)
        # A queue that holds it anyway fails the check, in every mode.
        rows = self.rows()
        rows[first] |= {"status": "dropped", "reason": self.REASON}
        text = "".join(json.dumps(row) + "\n" for row in rows.values())
        checker.record_write(self.queue, before, text)
        self.queue.write_text(text)
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn(f"row {second} depends on dropped row {first}", err)
        # A dependent that is itself done or dropped is not waiting any more.
        for status in ("done", "dropped"):
            with self.subTest(status=status):
                rows[second] |= {"status": status, "reason": self.REASON}
                text = "".join(json.dumps(row) + "\n" for row in rows.values())
                self.assertEqual(checker.dropped_dependencies(text), [])

    def test_the_move_to_dropped_needs_a_script_receipt(self):
        first = self.add()
        self.commit("row")
        rows = self.rows()
        rows[first] |= {"status": "dropped", "reason": self.REASON}
        self.queue.write_text(json.dumps(rows[first]) + "\n")
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("through the queue scripts", err)
        self.git("checkout", "HEAD", "--", "docs")
        self.new_todo.drop(self.queue, first, {"reason": self.REASON})
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 0, err)

    def test_a_new_row_cannot_be_admitted_dropped(self):
        self.add()
        self.commit("row")
        row = {"id": "t-ah-20261011-100000", "body": "Work", "p": 2, "decision": UNIT,
               "owned_paths": ["x"], "origin": "o", "status": "dropped",
               "reason": self.REASON}
        before = self.queue.read_text()
        after = before + json.dumps(row) + "\n"
        checker.record_write(self.queue, before, after)
        self.queue.write_text(after)
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("cannot be admitted dropped", err)

    def test_a_dropped_row_is_finished_for_hidden_waits(self):
        first = self.add()
        self.commit("first")
        second = self.add(f"Was going to follow {first}")
        self.new_todo.update(self.queue, second, {"depends_on": [first]})
        self.git("add", "docs")
        self.assertEqual(self.gate()[0], 0)
        self.new_todo.update(self.queue, second, {"depends_on": []})
        self.new_todo.drop(self.queue, first, {"reason": self.REASON})
        self.git("add", "docs")
        code, _, err = self.gate("--waits")
        self.assertEqual(code, 0, err)
        self.assertEqual(checker.hidden_waits(self.queue.read_text()), [])
        # A dropped row's own citations are not waits either.
        third = self.add()
        fourth = self.add(f"Superseded by {third}")
        self.new_todo.drop(self.queue, fourth, {"reason": self.REASON})
        self.assertEqual(checker.hidden_waits(self.queue.read_text()), [])
        self.assertEqual(self.gate("--waits")[0], 0)


class WaitExemptionTests(unittest.TestCase):
    """d-ah-20261011-151827: a citation of the row's own origin, or of a row
    that already depends on the citing row, is not a hidden wait; a
    depends_on cycle among rows is refused."""
    TODAY = WaitsTests.TODAY
    setUp = WaitsTests.setUp
    git = WaitsTests.git
    commit = WaitsTests.commit
    add = WaitsTests.add
    gate = WaitsTests.gate

    def test_a_citation_of_the_rows_own_origin_is_not_a_wait(self):
        first = self.add()
        self.commit("first")
        second = self.add(f"Follow-up found while doing {first}", origin=first)
        self.git("add", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertNotIn("cites unfinished row", err)
        self.assertNotIn(f"row {second}", out)
        self.assertEqual(self.gate("--waits")[0], 0)

    def test_a_back_reference_is_not_a_wait(self):
        first = self.add()
        second = self.add(f"Builds on {first}", depends_on=[first])
        self.commit("rows")
        # first now names second, which already waits on first.
        self.new_todo.update(self.queue, first, {"status": "blocked",
                                                 "reason": f"{second} waits on this"})
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertNotIn("cites unfinished row", err)
        self.assertEqual(self.gate("--waits")[0], 0)
        self.assertEqual(checker.hidden_waits(self.queue.read_text()), [])

    def test_a_citation_that_is_neither_still_fails(self):
        first = self.add()
        other = self.add()
        third = self.add(depends_on=[other])
        self.commit("rows")
        # origin names another row and the cited row waits on another row.
        fourth = self.add(f"Continue after {first} and {third}", origin=other)
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn(f"row {fourth} cites unfinished row {first} (open)", err)
        self.assertIn(f"row {fourth} cites unfinished row {third} (open)", err)
        self.assertEqual(self.gate("--waits")[0], 1)

    def assert_cycle_refused(self, members, closing, entry):
        before = self.queue.read_bytes()
        expected = f"rows {', '.join(sorted(members))} form a depends_on cycle"
        with self.assertRaisesRegex(SystemExit, expected):
            self.new_todo.update(self.queue, closing, {"depends_on": [entry]})
        self.assertEqual(self.queue.read_bytes(), before)
        # Written by hand, with a forged receipt, the check refuses it too.
        rows = checker._rows_by_id(before.decode())
        rows[closing]["depends_on"] = [entry]
        text = "".join(json.dumps(row) + "\n" for row in rows.values())
        checker.record_write(self.queue, before.decode(), text)
        self.queue.write_text(text)
        self.git("add", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn(expected, err)
        self.assertEqual(checker.depends_on_cycles(text), [sorted(members)])

    def test_a_two_row_cycle_is_refused(self):
        first = self.add()
        second = self.add(depends_on=[first])
        self.commit("rows")
        self.assert_cycle_refused([first, second], first, second)

    def test_a_three_row_cycle_is_refused(self):
        first = self.add()
        second = self.add(depends_on=[first])
        third = self.add(depends_on=[second, "lane:todo-drop-1"])
        self.commit("rows")
        self.assertEqual(checker.depends_on_cycles(self.queue.read_text()), [])
        self.assert_cycle_refused([first, second, third], first, third)

    def test_a_cycle_is_refused_when_a_row_is_added(self):
        first = self.add()
        self.commit("first")
        later = "t-ah-20261011-090002"  # the next id add allocates here
        before = self.queue.read_bytes()
        self.new_todo.update(self.queue, first, {"depends_on": [later]})
        with self.assertRaisesRegex(SystemExit, "form a depends_on cycle"):
            self.add(depends_on=[first])
        self.assertEqual(checker._rows_by_id(self.queue.read_text())[first]["depends_on"],
                         [later])
        self.assertNotEqual(self.queue.read_bytes(), before)
        self.assertNotIn(later, checker._rows_by_id(self.queue.read_text()))



QUOTE_FROM = "t-ah-20261010-000000"
DESIGN = "_dev/plan/x-design.md"
UNIT_TEXT = ("# unit\n\n- choice: A unit is admitted with one TODO row per phase of\n"
             f"  its design, ordered by `depends_on`. It lands with `{DESIGN}`.\n")
DESIGN_TEXT = "## 9. Phases\n\n1. **The queue.** `check_todo.py` and\n   `new_todo.py`: status.\n"


class QuoteTests(unittest.TestCase):
    """The row quotation of d-ah-20261007-111159, on a repository-shaped tree."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.repo = Path(self.temporary.name)
        self.docs = self.repo / "docs"
        units = self.docs / "decisions" / "units"
        units.mkdir(parents=True)
        (units / f"{UNIT}.md").write_text(UNIT_TEXT, encoding="utf-8")
        (units / "d-ah-20261001-000001.md").write_text("# other\n", encoding="utf-8")
        (self.repo / DESIGN).parent.mkdir(parents=True)
        (self.repo / DESIGN).write_text(DESIGN_TEXT, encoding="utf-8")
        (self.repo / "README.md").write_text("A unit is admitted\n", encoding="utf-8")
        self.queue = self.docs / "TODO.jsonl"
        self.set_policy(QUOTE_FROM)

    def set_policy(self, quote_from: object = None) -> None:
        data: dict[str, object] = {"grandfathered": []}
        if quote_from is not None:
            data["quote_from"] = quote_from
        (self.docs / "TODO.policy.json").write_text(json.dumps(data), encoding="utf-8")

    @staticmethod
    def v2(row_id: str = "t-ah-20261011-000000", **fields: object) -> dict[str, object]:
        row: dict[str, object] = {
            "id": row_id, "body": "Work", "p": 2, "decision": UNIT, "status": "open",
            "owned_paths": ["scripts/**"],
            "quote": {"file": f"docs/decisions/units/{UNIT}.md",
                      "text": "A unit is admitted with one TODO row per phase of its design"}}
        row.update(fields)
        return {k: v for k, v in row.items() if v is not None}

    def validate(self, *rows: dict) -> checker.Result:
        self.queue.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return checker.check_file(self.queue, staged=False)

    def assert_refused(self, expected: str, *rows: dict) -> None:
        result = self.validate(*rows)
        self.assertEqual(result.returncode, 1, result.violations)
        self.assertTrue(any(expected in issue for issue in result.violations),
                        result.violations)

    def test_quote_from_must_be_a_row_id(self) -> None:
        for value in ("d-ah-20261010-000000", "t-ah-20261310-000000", 7, ""):
            with self.subTest(value=value):
                self.set_policy(value)
                policy, problem = checker.load_policy(self.docs)
                self.assertIsNone(policy)
                self.assertIn("'quote_from' must be", problem)
        self.set_policy(QUOTE_FROM)
        self.assertEqual(checker.load_policy(self.docs)[0].quote_from, QUOTE_FROM)

    def test_a_row_at_or_after_quote_from_without_a_quote_is_refused(self) -> None:
        for row_id in (QUOTE_FROM, "t-ah-20261011-000000"):
            with self.subTest(row_id=row_id):
                self.assert_refused("missing key 'quote'", self.v2(row_id, quote=None))

    def test_earlier_rows_done_rows_and_a_queue_without_the_key_are_exempt(self) -> None:
        early = self.v2("t-ah-20261009-235959", quote=None)
        self.assertEqual(self.validate(early).returncode, 0)
        # A done row is never checked, even where its quoted file moved on.
        moved = {"file": "gone.md", "text": "anything"}
        done = self.v2(status="done", quote=moved)
        self.assertEqual(self.validate(done, self.v2("t-ah-20261012-000000", status="done",
                                                     quote=None)).returncode, 0)
        dropped = self.v2(status="dropped", reason=f"won't do under {UNIT}", quote=None)
        self.assertEqual(self.validate(dropped).returncode, 0)
        self.set_policy()
        self.assertEqual(self.validate(self.v2(quote=None)).returncode, 0)

    def test_an_exempt_rows_quotation_is_not_checked(self) -> None:
        stale = {"file": "gone.md", "text": "anything"}
        self.assertEqual(self.validate(self.v2("t-ah-20261009-235959", quote=stale)).returncode,
                         0)
        self.set_policy()
        self.assertEqual(self.validate(self.v2(quote=stale)).returncode, 0)
        self.set_policy(QUOTE_FROM)
        self.assert_refused("neither the row's unit", self.v2(quote=stale))

    def test_a_legacy_queue_behaves_as_before(self) -> None:
        legacy = {"id": "t-ah-20261011-000000", "body": "Work", "p": 2,
                  "done": "test -f x", "decision": UNIT}
        self.assertEqual(self.validate(legacy).returncode, 0)
        self.assert_refused("unexpected key 'quote'",
                            legacy | {"quote": self.v2()["quote"]})

    def test_a_malformed_quote_is_refused(self) -> None:
        good = self.v2()["quote"]
        for quote in ("text", [], {"file": good["file"]}, {"text": good["text"]},
                      good | {"line": 3}, good | {"text": "   "}, good | {"file": ""},
                      good | {"text": 3}):
            with self.subTest(quote=quote):
                self.assert_refused("must be an object holding exactly", self.v2(quote=quote))
        for name in ("/etc/passwd", f"./docs/decisions/units/{UNIT}.md",
                     f"docs/../docs/decisions/units/{UNIT}.md", "docs//x.md",
                     "docs\\decisions\\x.md"):
            with self.subTest(name=name):
                self.assert_refused("normalised repo-relative path",
                                    self.v2(quote=good | {"file": name}))

    def test_the_file_is_the_unit_or_a_path_its_text_names(self) -> None:
        design = {"file": DESIGN, "text": "1. **The queue.** `check_todo.py` and"}
        self.assertEqual(self.validate(self.v2(quote=design)).returncode, 0)
        for name in ("README.md", "docs/decisions/units/d-ah-20261001-000001.md",
                     "x-design.md", "plan/x-design.md"):
            with self.subTest(name=name):
                (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
                if not (self.repo / name).exists():
                    (self.repo / name).write_text("A unit is admitted\n")
                self.assert_refused("neither the row's unit",
                                    self.v2(quote={"file": name, "text": "A unit is admitted"}))

    def test_a_longer_name_does_not_name_its_prefix(self) -> None:
        units = self.docs / "decisions" / "units"
        (self.repo / "plan").mkdir(exist_ok=True)
        (self.repo / "plan/d.md").write_text("A unit is admitted\n", encoding="utf-8")
        quote = {"file": "plan/d.md", "text": "A unit is admitted"}
        for mention in ("plan/d.md.backup", "plan/d.md.d/x", "plan/d.md-old", "plan/d.mdx",
                        "xplan/d.md", "plan/d.md/", "plan/d.md~", "plan/d.md#x",
                        "plan/d.md+1", "plan/d.md:12", "plan/d.md.~", "plan/d.md,x",
                        "plan/d.md*", "~plan/d.md", "#plan/d.md", "+plan/d.md",
                        "./plan/d.md", "=plan/d.md", "*plan/d.md"):
            with self.subTest(mention=mention):
                (units / f"{UNIT}.md").write_text(f"Lands with {mention} here.\n",
                                                  encoding="utf-8")
                self.assert_refused("neither the row's unit", self.v2(quote=quote))
        for mention in ("plan/d.md.", "plan/d.md, then", "`plan/d.md`", "(plan/d.md)",
                        "plan/d.md: the design", "[plan/d.md]", "{plan/d.md}", "<plan/d.md>",
                        "'plan/d.md'", '"plan/d.md"', "plan/d.md's phases", "`plan/d.md`.",
                        "(plan/d.md).", "plan/d.md?", "plan/d.md!", "plan/d.md;"):
            with self.subTest(mention=mention):
                (units / f"{UNIT}.md").write_text(f"Lands with {mention}\n", encoding="utf-8")
                self.assertEqual(self.validate(self.v2(quote=quote)).returncode, 0)

    def test_a_mention_at_either_end_of_the_unit_counts(self) -> None:
        units = self.docs / "decisions" / "units"
        (self.repo / "plan").mkdir(exist_ok=True)
        (self.repo / "plan/d.md").write_text("A unit is admitted\n", encoding="utf-8")
        quote = {"file": "plan/d.md", "text": "A unit is admitted"}
        for text in ("plan/d.md lands it.\n", "Lands with\nplan/d.md", "Lands with plan/d.md."):
            with self.subTest(text=text):
                (units / f"{UNIT}.md").write_text(text, encoding="utf-8")
                self.assertEqual(self.validate(self.v2(quote=quote)).returncode, 0)

    def test_a_missing_file_and_text_not_found_are_refused(self) -> None:
        (self.repo / DESIGN).unlink()
        self.assert_refused("does not exist",
                            self.v2(quote={"file": DESIGN, "text": "The queue."}))
        self.assert_refused("not found verbatim",
                            self.v2(quote={"file": f"docs/decisions/units/{UNIT}.md",
                                           "text": "A unit is admitted with exactly one row"}))

    def test_only_whitespace_runs_are_collapsed(self) -> None:
        unit = f"docs/decisions/units/{UNIT}.md"
        wrapped = "one TODO row per phase of its design,   ordered by\n`depends_on`"
        self.assertEqual(self.validate(self.v2(quote={"file": unit, "text": wrapped})).returncode, 0)
        design = {"file": DESIGN, "text": "`check_todo.py` and `new_todo.py`: status."}
        self.assertEqual(self.validate(self.v2(quote=design)).returncode, 0)
        for text in ("a unit is admitted", "A unit is admitted with one TODO row per phase of its design.",
                     "ordered by depends_on", "one TODO row per phase of itsdesign"):
            with self.subTest(text=text):
                self.assert_refused("not found verbatim",
                                    self.v2(quote={"file": unit, "text": text}))

    def test_quote_is_immutable_and_quote_from_fixed_once_committed(self) -> None:
        head = json.dumps(self.v2()) + "\n"
        policy = json.dumps({"grandfathered": [], "quote_from": QUOTE_FROM})
        changed = json.dumps(self.v2(quote={"file": DESIGN, "text": "The queue."})) + "\n"
        result = checker.check_staged(self.queue, checker.GitView(head, changed, policy, policy))
        self.assertTrue(any("alters 'quote'" in issue for issue in result.violations),
                        result.violations)
        for staged_policy in (json.dumps({"grandfathered": []}),
                              json.dumps({"grandfathered": [], "quote_from": "t-ah-20261012-000000"}),
                              None):
            with self.subTest(staged_policy=staged_policy):
                result = checker.check_staged(
                    self.queue, checker.GitView(head, head, policy, staged_policy))
                self.assertEqual(result.violations, (
                    f"{self.docs / 'TODO.policy.json'}: quote_from cannot be removed "
                    "or changed once committed",))
        added = checker.check_staged(self.queue, checker.GitView(
            head, head, json.dumps({"grandfathered": []}), policy))
        self.assertEqual(added.violations, ())

    def test_staged_initial_rows_form_one_order(self) -> None:
        policy = json.dumps({"grandfathered": [], "quote_from": QUOTE_FROM})
        first, second, third = ("t-ah-20261011-000001", "t-ah-20261011-000002",
                                "t-ah-20261011-000003")

        def staged(*rows: dict) -> list[str]:
            text = "".join(json.dumps(r) + "\n" for r in rows)
            result = checker.check_staged(self.queue, checker.GitView("", text, policy, policy))
            return [issue for issue in result.violations if "initial row" in issue]

        self.assertEqual(staged(self.v2(first)), [])
        self.assertEqual(staged(self.v2(first), self.v2(second, depends_on=[first])), [])
        self.assertEqual(staged(self.v2(first), self.v2(second, depends_on=[first]),
                                self.v2(third, depends_on=[second, first])), [])
        refused = staged(self.v2(first), self.v2(second))
        self.assertEqual(len(refused), 1)
        self.assertIn(f"{second} must list {first}", refused[0])
        refused = staged(self.v2(first), self.v2(second, depends_on=[first]),
                         self.v2(third, depends_on=[first]))
        self.assertIn(f"{third} must list {second}", refused[0])
        self.assertEqual(staged(self.v2(first), self.v2(second, origin=first)), [])

    def test_the_cli_names_the_policy_key(self) -> None:
        self.validate(self.v2(quote=None))
        result = subprocess.run([sys.executable, str(Path(checker.__file__)), str(self.queue)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"quote_from {QUOTE_FROM}", result.stderr)


if __name__ == "__main__":
    unittest.main()


class MoveGuardTests(unittest.TestCase):
    """d-ah-20261013-122756: a row leaves the queue only by moving its line
    unchanged to the end of TODO.done.jsonl in the same commit, through the
    queue scripts; TODO.done.jsonl is otherwise append-only."""
    TODAY = WaitsTests.TODAY
    setUp = WaitsTests.setUp
    git = WaitsTests.git
    commit = WaitsTests.commit
    gate = WaitsTests.gate

    def add(self, **fields):
        # Ordinary move tests use separate vines; shared-unit coverage is explicit.
        other = "d-ah-20261013-122756"
        (self.docs / "decisions" / "units" / f"{other}.md").write_text("# unit\n")
        fields.setdefault("decision", UNIT if self.second == 0 else other)
        return WaitsTests.add(self, **fields)

    @property
    def swept(self) -> Path:
        return self.docs / checker.DONE_NAME

    def line_of(self, row_id: str) -> str:
        return next(line for line in self.queue.read_text().splitlines()
                    if json.loads(line)["id"] == row_id)

    def done_and_committed(self, *, joined=False) -> tuple[str, str]:
        first = self.add()
        second = self.add(**({"decision": UNIT} if joined else {}))
        self.commit("rows")
        self.new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        self.commit("done")
        return first, second

    def test_a_scripted_move_passes_the_gate(self):
        first, second = self.done_and_committed()
        line = self.line_of(first)
        self.new_todo.move(self.queue, self.queue.read_text(), [line])
        self.git("add", "-A", "docs")
        code, out, err = self.gate()
        self.assertEqual(code, 0, err)
        self.assertIn("TODO-OK", out)
        self.assertEqual(self.swept.read_text(), line + "\n")

    def test_completion_and_move_in_one_commit_pass_the_gate(self):
        first = self.add()
        self.add()
        self.commit("rows")
        self.new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        self.new_todo.move(self.queue, self.queue.read_text(), [self.line_of(first)])
        self.git("add", "-A", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 0, err)

    def test_a_sweep_is_a_closing_for_the_expiry_gate(self):
        first = self.add()
        second = self.add()
        self.commit("rows")
        self.new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        self.new_todo.move(self.queue, self.queue.read_text(), [self.line_of(first)])
        self.git("add", "-A", "docs")
        code, _, err = self.gate("--today", "2026-12-01")
        self.assertEqual(code, 0, err)
        self.assertIn(f"expired row {second}", err)

    def test_a_removal_without_the_append_is_refused(self):
        first, second = self.done_and_committed()
        head = self.queue.read_text()
        after = self.line_of(second) + "\n"
        self.queue.write_text(after)
        checker.record_write(self.queue, head, after)  # a receipt does not help
        self.git("add", "-A", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("leaves the queue only by moving its line unchanged", err)

    def test_a_hand_move_is_refused(self):
        first, second = self.done_and_committed()
        line = self.line_of(first)
        self.queue.write_text(self.line_of(second) + "\n")
        self.swept.write_text(line + "\n")
        self.git("add", "-A", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("only through run_todo_done.py", err)

    def test_a_moved_line_must_be_unchanged(self):
        first, _ = self.done_and_committed()
        line = self.line_of(first)
        self.new_todo.move(self.queue, self.queue.read_text(), [line])
        for changed in (line.replace(", ", ",  ", 1),
                        json.dumps(json.loads(line) | {"kept": "edited"})):
            with self.subTest(changed=changed):
                self.swept.write_text(changed + "\n")
                self.git("add", "-A", "docs")
                code, _, err = self.gate()
                self.assertEqual(code, 1)
                self.assertIn("byte for byte", err)

    def test_the_done_file_only_grows_by_moves(self):
        first, second = self.done_and_committed()
        line = self.line_of(first)
        self.new_todo.move(self.queue, self.queue.read_text(), [line])
        self.commit("swept")
        stranger = json.dumps({"id": "t-ah-20261011-090059", "body": "x", "p": 2,
                               "status": "done", "decision": UNIT,
                               "owned_paths": ["x"]})
        for text, message in (
                (line + "\n" + stranger + "\n", "removed none, appended"),
                (stranger + "\n" + line + "\n", "append-only"),
                ("", "append-only"),
                (line, "append-only")):
            with self.subTest(text=text):
                self.swept.write_text(text)
                self.git("add", "-A", "docs")
                code, _, err = self.gate()
                self.assertEqual(code, 1)
                self.assertIn(message, err)
        self.swept.unlink()
        self.git("add", "-A", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("append-only and cannot be removed", err)

    def test_both_files_are_read_for_dependencies_and_ids(self):
        first, second = self.done_and_committed()
        done_line = self.line_of(first)
        queue_text = self.line_of(second) + "\n"
        waiting_row = json.loads(self.line_of(second)) | {"depends_on": [first]}
        text = json.dumps(waiting_row) + "\n"
        lanes = checker.Lanes(self.docs)
        self.assertEqual(checker.waiting(text, lanes, done_line + "\n"), [])
        self.assertEqual(checker.waiting(text, lanes)[0][2], [f"{first} (not in the queue)"])
        dropped = json.dumps(json.loads(done_line) | {"status": "dropped",
                                                       "reason": f"won't ({UNIT})"})
        self.assertEqual(checker.dropped_dependencies(text, dropped + "\n"),
                         [(second, first)])
        policy, _ = checker.load_policy(self.docs)
        issues = checker.check_text(self.queue, queue_text, policy,
                                    self.line_of(second) + "\n").violations
        self.assertTrue(any("is also in" in issue for issue in issues), issues)

    def test_a_move_cannot_split_a_vine_or_move_an_open_row(self):
        first, second = self.done_and_committed(joined=True)
        head = self.queue.read_text()
        line = self.line_of(first)
        after = self.line_of(second) + "\n"
        checker.record_write(self.queue, head, after)
        view = checker.git_view(self.queue)
        from dataclasses import replace
        result = checker.check_staged(self.queue, replace(
            view, staged_queue=after, staged_done=line + "\n"))
        self.assertTrue(any("finished whole vines" in v for v in result.violations), result)
        with self.assertRaisesRegex(SystemExit, "finished whole vines"):
            self.new_todo.move(self.queue, head, [line])
        open_line = self.line_of(second)
        with self.assertRaisesRegex(SystemExit, "finished whole vines"):
            self.new_todo.move(self.queue, head, [open_line])

    def test_a_move_cannot_reverse_queue_order(self):
        first, second = self.done_and_committed()
        self.new_todo.update(self.queue, second, {"status": "done"}, reviewer_ok=True)
        before = self.queue.read_text()
        with self.assertRaisesRegex(SystemExit, "queue order"):
            self.new_todo.move(self.queue, before, list(reversed(before.splitlines())))

    def test_the_done_file_stays_append_only_after_the_queue_is_empty(self):
        first = self.add()
        self.commit("row")
        self.new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        self.new_todo.move(self.queue, self.queue.read_text(), [self.line_of(first)])
        self.commit("swept")
        self.swept.write_text("")
        self.git("add", "-A", "docs")
        code, _, err = self.gate()
        self.assertEqual(code, 1)
        self.assertIn("append-only", err)

    def test_an_empty_swept_queue_cannot_be_deleted_from_the_index(self):
        first = self.add()
        self.commit("row")
        self.new_todo.update(self.queue, first, {"status": "done"}, reviewer_ok=True)
        self.new_todo.move(self.queue, self.queue.read_text(), [self.line_of(first)])
        self.commit("swept")
        from dataclasses import replace
        result = checker.check_staged(self.queue, replace(
            checker.git_view(self.queue), staged_queue=None))
        self.assertTrue(any("must be retained" in v for v in result.violations), result)
