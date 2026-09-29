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
