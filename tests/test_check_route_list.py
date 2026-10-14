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

    def test_every_skill_test_suite_is_on_the_route(self) -> None:
        """The gap d-ah-20261002-123208 measured: 1483 tests no gate ran.

        A change inside skills/chatgpt-app broke a committed test inside the
        seats skill and the route reported green. Discovery, not a list, so a
        skill added tomorrow is covered without anyone remembering -- and a
        discovery that finds nothing cannot report a pass, so the floor is
        asserted here.
        """
        suites = checker.skill_test_suites()
        # Non-empty, not a count. Seven was the census on 2026-10-02, not a
        # requirement (d-ah-20261003-093006): skills/exsource left the tree the
        # next day and the count turned a correct removal into a red route,
        # while scripts/check.py needed no edit at all. What the floor has to
        # say is that discovery found something, because a discovery that finds
        # nothing cannot report a pass. The two names below are the content
        # check -- seats reached chatgpt-app's client through a symlink, which
        # is the path the measured breakage took; since d-ah-20261014-142644
        # the seat dispatch and its tests live inside grill-run, so grill-run's
        # suite is the one that has to be found.
        self.assertTrue(suites, "discovery found no skill test suite")
        names = {s.parents[1].name for s in suites}
        self.assertIn("grill-run", names)
        self.assertIn("chatgpt-app", names)
        route = {" ".join(c) for c in checker.route_commands()}
        for suite in suites:
            self.assertIn(
                f"{sys.executable} -m pytest -q {suite.relative_to(checker.ROOT)}",
                route)

    def test_the_route_runs_this_repositorys_own_tests_too(self) -> None:
        """The skill suites are additive: `tests/` is the other half."""
        route = [" ".join(c) for c in checker.route_commands()]
        self.assertTrue(any(c.endswith("-m unittest discover -s tests")
                            for c in route), route)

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
