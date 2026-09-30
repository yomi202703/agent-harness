"""Tests for validation route registration output and execution."""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check as checker


class CheckRouteListTests(unittest.TestCase):
    def test_list_prints_registered_commands_in_order_without_running(self) -> None:
        stdout = io.StringIO()
        with mock.patch.object(checker.subprocess, "run") as run, redirect_stdout(stdout):
            returncode = checker.main(["--list"])
        self.assertEqual(returncode, 0)
        run.assert_not_called()
        lines = stdout.getvalue().splitlines()
        self.assertTrue(lines)
        self.assertTrue(all(line.startswith("CHECK ") for line in lines))
        self.assertEqual(lines, ["CHECK " + " ".join(command) for command in checker.route_commands()])
        for command in checker.route_commands():
            self.assertEqual(command[0], sys.executable)
            self.assertTrue(Path(command[0]).is_absolute())

    def test_no_arguments_runs_every_registered_command_in_order(self) -> None:
        stdout = io.StringIO()
        with (
            mock.patch.object(checker.subprocess, "run", return_value=mock.Mock(returncode=0)) as run,
            redirect_stdout(stdout),
        ):
            returncode = checker.main([])
        self.assertEqual(returncode, 0)
        self.assertEqual(run.call_args_list, [
            mock.call(command, cwd=checker.ROOT, check=False)
            for command in checker.route_commands()
        ])
        self.assertEqual(stdout.getvalue().splitlines(), [
            "CHECK " + " ".join(command) for command in checker.route_commands()
        ])

    def test_first_failure_stops_execution_and_preserves_exit_code(self) -> None:
        commands = checker.route_commands()
        with (
            mock.patch.object(checker.subprocess, "run", side_effect=[
                mock.Mock(returncode=0), mock.Mock(returncode=7),
            ]) as run,
            redirect_stdout(io.StringIO()),
        ):
            returncode = checker.main([])
        self.assertEqual(returncode, 7)
        self.assertEqual(run.call_args_list, [
            mock.call(command, cwd=checker.ROOT, check=False) for command in commands[:2]
        ])

    def test_unknown_argument_exits_two_without_running(self) -> None:
        with (
            mock.patch.object(checker.subprocess, "run") as run,
            mock.patch("sys.stderr", new_callable=io.StringIO),
            self.assertRaises(SystemExit) as raised,
        ):
            checker.main(["--unknown"])
        self.assertEqual(raised.exception.code, 2)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
