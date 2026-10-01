"""A repository's shape, for the rules one git command decides.

Every fixture is a real git repository. Four of the seven rules are answers
git gives about ignore state, history and the index, and a dictionary standing
in for git would be testing the stand-in.
"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_repo_shape as checker

ROOT = Path(__file__).resolve().parents[1]


class RepoFixture(unittest.TestCase):
    """A tree that passes every rule, which each test then breaks one way."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Shape Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.write(".gitignore", "*.pyc\n")
        self.write("README.md", "# fixture\n")
        self.git("add", ".gitignore", "README.md")
        self.git("commit", "-qm", "base")

    def git(self, *args: str) -> str:
        result = subprocess.run(("git", "-C", str(self.root)) + args,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0,
                         f"git {' '.join(args)}: {result.stderr}")
        return result.stdout

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check(self):
        return checker.check_root(self.root)

    def assertOneViolation(self, needle: str):
        result = self.check()
        self.assertEqual(result.returncode, 1, result.violations)
        self.assertEqual(len(result.violations), 1, result.violations)
        self.assertIn(needle, result.violations[0])
        return result.violations[0]


class ShapeTests(RepoFixture):
    def test_a_well_shaped_tree_passes(self) -> None:
        self.assertEqual(self.check().returncode, 0)

    def test_a_missing_gitignore_is_a_violation(self) -> None:
        (self.root / ".gitignore").unlink()
        self.assertOneViolation("no .gitignore")

    def test_a_missing_readme_is_a_violation(self) -> None:
        (self.root / "README.md").unlink()
        self.assertOneViolation("no README.md")


class EnvTests(RepoFixture):
    def test_an_unignored_env_is_a_violation(self) -> None:
        self.write(".env", "TOKEN=x\n")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("NOT gitignored" in v for v in result.violations))

    def test_an_ignored_env_with_its_example_passes(self) -> None:
        self.write(".gitignore", "*.pyc\n.env\n")
        self.write(".env", "TOKEN=x\n")
        self.write(".env.example", "TOKEN=\n")
        self.assertEqual(self.check().returncode, 0)

    def test_an_ignored_env_without_an_example_is_a_violation(self) -> None:
        self.write(".gitignore", "*.pyc\n.env\n")
        self.write(".env", "TOKEN=x\n")
        self.assertOneViolation(".env.example is not")

    def test_no_env_needs_no_example(self) -> None:
        """Measured 6 of 9: the trees with no secrets carry no template."""
        self.assertFalse((self.root / ".env.example").exists())
        self.assertEqual(self.check().returncode, 0)

    def test_env_in_history_is_a_violation_even_once_it_is_gone(self) -> None:
        """Ignoring it now does not uncommit it, which is the whole point."""
        self.write(".env", "TOKEN=x\n")
        self.git("add", "-f", ".env")
        self.git("commit", "-qm", "oops")
        self.git("rm", "-q", ".env")
        self.git("commit", "-qm", "removed")
        self.write(".gitignore", "*.pyc\n.env\n")
        self.assertFalse((self.root / ".env").exists())
        self.assertOneViolation("appears in the available history")

    def test_env_on_another_branch_is_still_found(self) -> None:
        """--all, not the current branch: a secret on a side branch is a leak."""
        self.git("checkout", "-q", "-b", "side")
        self.write(".env", "TOKEN=x\n")
        self.git("add", "-f", ".env")
        self.git("commit", "-qm", "side secret")
        self.git("checkout", "-q", "main")
        self.assertOneViolation("appears in the available history")


class DevTests(RepoFixture):
    def test_a_dev_directory_that_is_not_ignored_passes(self) -> None:
        self.write("_dev/plan/x.md", "draft\n")
        self.assertEqual(self.check().returncode, 0)

    def test_a_wholesale_ignored_dev_is_a_violation(self) -> None:
        self.write("_dev/plan/x.md", "draft\n")
        self.write(".gitignore", "*.pyc\n_dev/\n")
        self.assertOneViolation("ignored wholesale")

    def test_ignoring_a_path_inside_dev_is_not_a_violation(self) -> None:
        """The rule is about the directory, not about everything under it."""
        self.write("_dev/plan/x.md", "draft\n")
        self.write("_dev/scratch.bin", "noise\n")
        self.write(".gitignore", "*.pyc\n_dev/scratch.bin\n")
        self.assertEqual(self.check().returncode, 0)

    def test_no_dev_directory_at_all_passes(self) -> None:
        """Conditional: `_dev/` exists only when the repo has drafts."""
        self.write(".gitignore", "*.pyc\n_dev/\n")
        self.assertFalse((self.root / "_dev").exists())
        self.assertEqual(self.check().returncode, 0)


class FrozenArchiveTests(RepoFixture):
    def setUp(self) -> None:
        super().setUp()
        self.write("_dev/archive/frozen.md", "as it was\n")
        self.git("add", "_dev/archive/frozen.md")
        self.git("commit", "-qm", "freeze")

    def test_a_clean_index_says_nothing(self) -> None:
        self.assertEqual(self.check().returncode, 0)

    def test_a_staged_modification_is_a_violation(self) -> None:
        self.write("_dev/archive/frozen.md", "rewritten\n")
        self.git("add", "_dev/archive/frozen.md")
        self.assertOneViolation("(modified)")

    def test_a_staged_deletion_is_a_violation(self) -> None:
        self.git("rm", "-q", "_dev/archive/frozen.md")
        self.assertOneViolation("(deleted)")

    def test_a_staged_rename_out_of_the_archive_is_a_violation(self) -> None:
        (self.root / "_dev" / "plan").mkdir(parents=True, exist_ok=True)
        self.git("mv", "_dev/archive/frozen.md", "_dev/plan/thawed.md")
        violation = self.assertOneViolation("_dev/archive/frozen.md ->")
        self.assertIn("_dev/plan/thawed.md", violation)

    def test_freezing_a_new_draft_is_not_a_rewrite(self) -> None:
        """The directory grows by addition; that is what it is for."""
        self.write("_dev/archive/second.md", "newly frozen\n")
        self.git("add", "_dev/archive/second.md")
        self.assertEqual(self.check().returncode, 0)

    def test_a_staged_change_outside_the_archive_is_not_a_rewrite(self) -> None:
        self.write("README.md", "# changed\n")
        self.git("add", "README.md")
        self.assertEqual(self.check().returncode, 0)


class EdgeTests(RepoFixture):
    def test_a_repository_with_no_commits_does_not_crash(self) -> None:
        empty = Path(tempfile.mkdtemp(dir=self.temporary.name))
        subprocess.run(("git", "-C", str(empty), "init", "-q"), check=True)
        (empty / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
        (empty / "README.md").write_text("# new\n", encoding="utf-8")
        self.assertEqual(checker.check_root(empty).returncode, 0)

    def test_a_directory_that_is_not_a_repository_exits_two(self) -> None:
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        result = checker.check_root(Path(outside.name).resolve())
        self.assertEqual(result.returncode, 2)
        self.assertIn("not a git repository", result.errors[0])

    def test_a_subdirectory_of_a_repository_is_refused_not_misreported(self) -> None:
        """git answers from inside a tree, so the root has to be checked.

        Without this the checker reports a missing README and a missing
        .gitignore for every subdirectory of every repository on the machine.
        """
        inside = self.root / "scripts"
        inside.mkdir()
        result = checker.check_root(inside)
        self.assertEqual(result.returncode, 2, result.violations)
        self.assertIn("not its root", result.errors[0])
        self.assertIn(str(self.root), result.errors[0])

    def test_a_missing_directory_exits_two(self) -> None:
        self.assertEqual(checker.check_root(self.root / "absent").returncode, 2)

    def test_check_ignore_failing_is_an_error_not_a_pass(self) -> None:
        """128 from check-ignore is "cannot answer", never "not ignored"."""
        with self.assertRaises(RuntimeError):
            checker.is_ignored(self.root, "../outside-the-tree")


class CommandLineTests(RepoFixture):
    def test_root_and_roots_together_exit_two(self) -> None:
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            code = checker.main(["--root", str(self.root),
                                 "--roots", str(self.root)])
        self.assertEqual(code, 2)

    def test_roots_reports_each_tree_by_path(self) -> None:
        (self.root / "README.md").unlink()
        stderr = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            code = checker.main(["--roots", str(self.root), str(ROOT)])
        self.assertEqual(code, 1)
        self.assertIn(str(self.root), stderr.getvalue())

    def test_this_repository_passes_and_prints_its_token(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            code = checker.main([])
        self.assertEqual(code, 0)
        self.assertIn("REPO-SHAPE-OK", out.getvalue())


if __name__ == "__main__":
    unittest.main()
