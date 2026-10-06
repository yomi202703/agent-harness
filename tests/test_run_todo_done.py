"""Tests for the queue-needle runner: what it runs, and what it refuses to."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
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
        with mock.patch.object(runner.subprocess, "run") as ran:
            code, _, err = self.run_main()
        self.assertEqual(code, 2)
        ran.assert_not_called()
        self.assertIn("refusing to run", err)

    def test_a_needle_that_times_out_is_unevaluated_and_not_open(self) -> None:
        """A check that could not run has not said no, and filing it as open
        would be the same error as scoring a dead seat an empty finding."""
        self.write(row("test -d scripts"))
        with mock.patch.object(
                runner.subprocess, "run",
                side_effect=subprocess.TimeoutExpired(cmd="x", timeout=60)):
            code, out, _ = self.run_main()
        self.assertEqual(code, 2)
        self.assertIn("UNEVALUATED row 1", out)
        self.assertIn("no answer in 60s", out)

    def test_an_oserror_is_unevaluated_too(self) -> None:
        self.write(row("test -d scripts"))
        with mock.patch.object(runner.subprocess, "run",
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

    def test_the_real_queue_is_validated_and_every_row_is_evaluable(self) -> None:
        """Run the actual file. Nothing is asserted about how many rows are
        satisfied -- that moves with the work -- only that each needle gives an
        answer, which is what makes the route entry safe to keep."""
        real = Path(__file__).resolve().parents[1] / "docs" / "TODO.jsonl"
        out = io.StringIO()
        with redirect_stdout(out):
            code = runner.main([str(real)])
        self.assertIn(code, (0, 1))
        self.assertNotIn("UNEVALUATED", out.getvalue())


if __name__ == "__main__":
    unittest.main()
