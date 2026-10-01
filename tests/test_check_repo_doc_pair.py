"""AGENTS.md is the real file and CLAUDE.md is a symlink to it."""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_repo_doc_pair as checker


class RepoDocPairTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def real(self, name: str = checker.REAL) -> Path:
        path = self.root / name
        path.write_text("# instructions\n", encoding="utf-8")
        return path

    def link(self, target: str, name: str = checker.LINK) -> Path:
        path = self.root / name
        os.symlink(target, path)
        return path

    def check(self):
        return checker.check_root(self.root)

    # -- the shape that passes ---------------------------------------------

    def test_the_pair_passes(self) -> None:
        self.real()
        self.link(checker.REAL)
        self.assertEqual(self.check().returncode, 0)

    def test_a_tree_with_neither_file_passes(self) -> None:
        """The rule is conditional: plenty of trees need no root instructions."""
        self.assertEqual(self.check().returncode, 0)

    # -- the five shapes that do not ---------------------------------------

    def test_claude_as_a_regular_file_is_two_documents(self) -> None:
        self.real()
        self.real(checker.LINK)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("regular file", result.violations[0])

    def test_claude_pointing_elsewhere_is_refused(self) -> None:
        self.real()
        self.real("OTHER.md")
        self.link("OTHER.md")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("'OTHER.md'", result.violations[0])

    def test_agents_as_a_symlink_is_refused(self) -> None:
        """A link INTO another tree is `~/.claude/CLAUDE.md`, not a root file."""
        self.real("ELSEWHERE.md")
        self.link("ELSEWHERE.md", checker.REAL)
        self.link(checker.REAL)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("is a symlink to" in v for v in result.violations))

    def test_claude_alone_is_the_pair_backwards(self) -> None:
        self.link(checker.REAL)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("with no AGENTS.md beside it", result.violations[0])

    def test_agents_alone_is_refused(self) -> None:
        self.real()
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("the other reads nothing", result.violations[0])

    def test_a_dangling_claude_symlink_is_seen_not_skipped(self) -> None:
        """lexists, not exists: a broken link must be inspected."""
        self.real()
        self.link("GONE.md")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("'GONE.md'", result.violations[0])

    # -- the command line ---------------------------------------------------

    def test_a_missing_directory_exits_two(self) -> None:
        self.assertEqual(
            checker.check_root(self.root / "absent").returncode, 2)

    def test_root_and_roots_together_exit_two(self) -> None:
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = checker.main(["--root", str(self.root), "--roots", str(self.root)])
        self.assertEqual(code, 2)

    def test_roots_reports_each_tree_by_path(self) -> None:
        self.real()
        self.real(checker.LINK)
        other = Path(tempfile.mkdtemp(dir=self.temporary.name))
        stderr = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            code = checker.main(["--roots", str(self.root), str(other)])
        self.assertEqual(code, 1)
        self.assertIn(str(self.root), stderr.getvalue())

    def test_this_repository_passes_and_prints_its_token(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            code = checker.main([])
        self.assertEqual(code, 0)
        self.assertIn("REPO-DOC-PAIR-OK", out.getvalue())


if __name__ == "__main__":
    unittest.main()
