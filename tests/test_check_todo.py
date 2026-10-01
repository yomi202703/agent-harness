"""Tests for the three-key JSONL TODO validator."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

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
        return returncode, stdout.getvalue(), stderr.getvalue()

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


if __name__ == "__main__":
    unittest.main()
