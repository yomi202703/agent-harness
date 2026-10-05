"""Tests for the leak-gate wiring check (f-ah-20261005-111717)."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_leak_wiring as checker  # noqa: E402

# The stub found in scripts/git-hooks-global/pre-push on 2026-10-05 at 10:59:
# lefthook's installer, falling through to exit 0 when lefthook is not on PATH.
LEFTHOOK_STUB = """#!/bin/sh
call_lefthook()
{
  if lefthook -h >/dev/null 2>&1
  then
    eval lefthook "$@"
  else
    echo "Can't find lefthook in PATH"
  fi
}
call_lefthook run "pre-push" "$@"
"""


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = checker.main(argv)
    return code, out.getvalue(), err.getvalue()


class HistoricalCaseTests(unittest.TestCase):
    """A repository whose hooks directory holds the real pre-commit beside the
    lefthook stub where pre-push should be: the state the record describes."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        self.repo = base / "repo"
        self.hooks = base / "hooks-global"
        self.repo.mkdir()
        self.hooks.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "core.hooksPath", str(self.hooks)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "user.email", "noreply@example.invalid"], check=True)
        for hook in ("pre-commit", "pre-push"):
            shutil.copy(ROOT / "scripts" / "git-hooks-global" / hook, self.hooks / hook)
            os.chmod(self.hooks / hook, 0o755)

    def test_the_wired_repository_passes(self):
        code, out, _ = run(["--root", str(self.repo)])
        self.assertEqual((code, out), (0, "LEAK-WIRING-OK\n"))

    def test_a_pre_push_taken_by_another_tool_is_refused_with_the_move(self):
        (self.hooks / "pre-push").write_text(LEFTHOOK_STUB, encoding="utf-8")
        os.chmod(self.hooks / "pre-push", 0o755)
        code, out, err = run(["--root", str(self.repo)])
        self.assertEqual(code, 1)
        self.assertNotIn("LEAK-WIRING-OK", out)
        self.assertIn("ERROR:", err)
        self.assertIn("NEXT:", err)
        self.assertIn("git-hooks-global", err)

    def test_a_missing_pre_push_is_refused(self):
        (self.hooks / "pre-push").unlink()
        code, _, err = run(["--root", str(self.repo)])
        self.assertEqual(code, 1)
        self.assertIn("NEXT:", err)


class UsageTests(unittest.TestCase):
    def test_a_root_that_is_not_a_directory_is_exit_two(self):
        code, _, err = run(["--root", "/nonexistent/tree"])
        self.assertEqual(code, 2)
        self.assertIn("ERROR:", err)
        self.assertIn("NEXT:", err)

    def test_a_root_that_is_not_a_git_repository_is_exit_two(self):
        with tempfile.TemporaryDirectory() as temporary:
            code, out, _ = run(["--root", temporary])
        self.assertEqual(code, 2)
        self.assertNotIn("LEAK-WIRING-OK", out)


class LiveTreeTests(unittest.TestCase):
    def test_this_repository_is_wired(self):
        code, out, _ = run([])
        self.assertEqual((code, out), (0, "LEAK-WIRING-OK\n"))


if __name__ == "__main__":
    unittest.main()
