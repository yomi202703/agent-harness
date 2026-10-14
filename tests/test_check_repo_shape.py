"""A repository's shape, for the rules one git command decides.

Every fixture is a real git repository. The rules include answers
git gives about ignore state, history and the index, and a dictionary standing
in for git would be testing the stand-in.
"""
from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_repo_shape as checker

ROOT = Path(__file__).resolve().parents[1]

# What every fixture ignores, so a test that rewrites .gitignore keeps the
# drawn `.env` and `data/` out of git and breaks only what it means to break.
IGNORE = checker.COMMON_IGNORE.read_text(encoding="utf-8") + "*.pyc\n"


def build_complete(root: Path) -> None:
    """Every drawn shape entry, each the smallest thing that is that entry."""
    for entry in checker.REQUIRED:
        path = root / entry.rstrip("/")
        if entry.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")
    (root / ".gitignore").write_text(IGNORE, encoding="utf-8")
    (root / "README.md").write_text("# fixture\n", encoding="utf-8")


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
        # Fixtures exercise git's index and history, not the machine's hooks.
        self.git("config", "core.hooksPath", "/dev/null")
        build_complete(self.root)
        self.git("add", "-A")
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

    def test_gitignore_must_begin_with_the_verbatim_common_block(self) -> None:
        block = checker.COMMON_IGNORE.read_text(encoding="utf-8")
        for broken in ("# comment\n" + block, "".join(reversed(block.splitlines(True))),
                       block.replace("/.env\n", ".env\n")):
            with self.subTest(block=broken):
                self.write(".gitignore", broken)
                self.assertOneViolation("does not begin with the common block")

    def test_a_missing_gitignore_is_a_violation(self) -> None:
        (self.root / ".gitignore").unlink()
        # The drawn .env is then unignored too, which its own rule reports.
        result = self.check()
        self.assertEqual(result.returncode, 1, result)
        self.assertIn("no .gitignore", result.violations[0])

    def test_a_tree_with_neither_orientation_file_is_a_violation(self) -> None:
        (self.root / "README.md").unlink()
        self.assertOneViolation("none of README.md or AGENTS.md")

    def test_agents_md_alone_is_orientation(self) -> None:
        """The vault's shape: AGENTS.md opens by saying what lives here."""
        (self.root / "README.md").unlink()
        self.write("AGENTS.md", "# vault - repository instructions\n")
        self.assertEqual(self.check().returncode, 0)


class DocsShapeTests(RepoFixture):
    def docs_violations(self) -> list[str]:
        return [v for v in self.check().violations
                if "not named by the docs/" in v]

    def track(self, *paths: str) -> None:
        for path in paths:
            self.write(path, "fixture\n")
        self.git("add", "--", *paths)

    def test_docs_shape_accepts_exact_files_and_direct_children(self) -> None:
        self.track(
            "docs/TODO.jsonl", "docs/TODO.policy.json", "docs/sources.md",
            "docs/decisions/README.md", "docs/decisions/units/one.md",
            "docs/decisions/units/arbitrary.txt",
            "docs/decisions/relations/one.json", "docs/failures/one.md",
        )
        self.assertEqual(self.check().returncode, 0)

    def test_docs_shape_accepts_the_swept_queue_beside_the_queue(self) -> None:
        self.track("docs/TODO.jsonl", "docs/TODO.done.jsonl")
        self.assertEqual(self.check().returncode, 0)

    def test_docs_shape_accepts_json_specs_directly_under_docs_specs(self) -> None:
        self.track("docs/specs/leak-scan-no-writes.json", "docs/specs/other.json")
        self.assertEqual(self.check().returncode, 0)

    def test_docs_shape_refuses_other_kinds_under_docs_specs(self) -> None:
        paths = ("docs/specs/notes.md", "docs/specs/spec.json.bak",
                 "docs/specs/README.md")
        self.track("docs/specs/ok.json", *paths)
        result = self.check()
        self.assertEqual(len(result.violations), len(paths), result)
        for path in paths:
            self.assertTrue(any(repr(path) in v for v in result.violations), path)

    def test_docs_shape_refuses_directories_under_docs_specs(self) -> None:
        self.track("docs/specs/nested/a.json", "docs/specs/nested/deeper/b.json",
                   "docs/specs/x.json/c.json")
        result = self.check()
        self.assertEqual(len(result.violations), 2, result)
        self.assertIn("'docs/specs/nested/'", result.violations[0])
        self.assertIn("'docs/specs/x.json/'", result.violations[1])

    def test_docs_shape_untracked_and_ignored_files_do_not_count(self) -> None:
        self.write("docs/API.md", "untracked\n")
        self.write("docs/reference/ignored.md", "ignored\n")
        self.write(".gitignore", IGNORE + "docs/reference/\n")
        self.assertEqual(self.check().returncode, 0)

    def test_docs_shape_reports_each_unnamed_file(self) -> None:
        paths = ("docs/API.md", "docs/TODO.jsonl.bak",
                 "docs/decisions/decisions.md", "docs/decisions/decisions-index.md")
        self.track(*paths)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(result.violations), len(paths))
        for path in paths:
            self.assertTrue(any(repr(path) in v for v in result.violations))

    def test_docs_shape_collapses_first_unnamed_directory_once(self) -> None:
        self.track("docs/reference/a.md", "docs/reference/b.md",
                   "docs/reference/deeper/c.md", "docs/archive/a.md")
        result = self.check()
        self.assertEqual(len(result.violations), 2, result)
        self.assertIn("'docs/archive/'", result.violations[0])
        self.assertIn("'docs/reference/'", result.violations[1])

    def test_docs_shape_direct_children_only_and_file_names_are_not_directories(self) -> None:
        directories = ("docs/decisions/units/nested",
                       "docs/decisions/relations/nested", "docs/failures/nested",
                       "docs/decisions/other", "docs/TODO.jsonl",
                       "docs/TODO.policy.json", "docs/sources.md",
                       "docs/decisions/README.md")
        for directory in directories:
            # The fixture holds the drawn files; a directory takes their name.
            if (self.root / directory).is_file():
                self.git("rm", "-q", "--", directory)
            self.track(f"{directory}/a.md", f"{directory}/deeper/b.md")
        violations = self.docs_violations()
        self.assertEqual(len(violations), len(directories), violations)
        for directory in directories:
            self.assertTrue(any(repr(directory + "/") in v
                                for v in violations), directory)

    def test_docs_shape_existing_committed_files_are_not_exempt(self) -> None:
        self.track("docs/decisions/2026-01-01.md")
        self.git("commit", "-qm", "legacy ledger")
        self.assertOneViolation("docs/decisions/2026-01-01.md")

    def test_docs_shape_uses_index_even_when_file_is_missing_on_disk(self) -> None:
        self.track("docs/API.md")
        (self.root / "docs/API.md").unlink()
        self.assertOneViolation("docs/API.md")
        self.git("add", "-u")
        self.assertEqual(self.check().returncode, 0)

    def test_docs_shape_unusual_paths_remain_one_line_each(self) -> None:
        paths = ("docs/line\nbreak.md", 'docs/quote".md', "docs/日本語.md")
        self.track(*paths)
        result = self.check()
        self.assertEqual(len(result.violations), len(paths))
        for path in paths:
            self.assertTrue(any(repr(path) in v for v in result.violations))
        self.assertTrue(all("\n" not in v for v in result.violations))

    def test_docs_shape_cli_reports_violations_and_returns_one(self) -> None:
        self.track("docs/API.md")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = checker.main(["--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("docs/API.md", err.getvalue())
        self.assertEqual(out.getvalue(), "")


class EnvTests(RepoFixture):
    def test_an_unignored_env_is_a_violation(self) -> None:
        self.write(".gitignore", IGNORE + "!/.env\n")
        self.write(".env", "TOKEN=x\n")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("NOT gitignored" in v for v in result.violations))

    def test_an_ignored_env_with_its_example_passes(self) -> None:
        self.write(".gitignore", IGNORE + ".env\n")
        self.write(".env", "TOKEN=x\n")
        self.write(".env.example", "TOKEN=\n")
        self.assertEqual(self.check().returncode, 0)

    def test_an_ignored_env_without_an_example_is_a_violation(self) -> None:
        self.write(".gitignore", IGNORE + ".env\n")
        self.write(".env", "TOKEN=x\n")
        self.git("rm", "-q", ".env.example")
        self.assertOneViolation("drawn shape entry: .env.example")

    def test_env_in_history_is_a_violation_even_once_it_is_gone(self) -> None:
        """Ignoring it now does not uncommit it, which is the whole point."""
        self.write(".env", "TOKEN=x\n")
        self.git("add", "-f", ".env")
        self.git("commit", "-qm", "oops")
        self.git("rm", "-q", "--cached", ".env")
        self.git("commit", "-qm", "removed")
        self.assertOneViolation("appears in the available history")

    def test_env_on_another_branch_is_still_found(self) -> None:
        """--all, not the current branch: a secret on a side branch is a leak."""
        self.git("checkout", "-q", "-b", "side")
        self.write(".env", "TOKEN=x\n")
        self.git("add", "-f", ".env")
        self.git("commit", "-qm", "side secret")
        self.git("checkout", "-q", "main")
        self.write(".env", "TOKEN=x\n")
        self.assertOneViolation("appears in the available history")


class DevTests(RepoFixture):
    def setUp(self) -> None:
        super().setUp()
        # The fixture tracks the ledger; these tests decide whether it is.
        self.git("rm", "-q", "--cached", "docs/TODO.jsonl",
                 "docs/decisions/README.md")
        self.git("commit", "-qm", "untrack the ledger")
    def test_a_dev_directory_that_is_not_ignored_passes(self) -> None:
        self.write("_dev/plan/x.md", "draft\n")
        self.assertEqual(self.check().returncode, 0)

    def test_a_wholesale_ignored_dev_with_no_ledger_is_a_violation(self) -> None:
        self.write("_dev/plan/x.md", "draft\n")
        self.write(".gitignore", IGNORE + "_dev/\n")
        self.assertOneViolation("no ledger is tracked either")

    def test_a_wholesale_ignored_dev_passes_when_the_ledger_is_tracked(self) -> None:
        """ivy's shape, by an owner ruling of 2026-10-01 (d-ah-20261001-121754).

        The governance left `_dev/` for `docs/`, so the writing that needs
        history has it and the drafts are deliberately run on disk.
        """
        self.write("_dev/plan/x.md", "draft\n")
        self.write(".gitignore", IGNORE + "_dev/\n")
        self.write("docs/TODO.jsonl", '{"body": "x", "p": 1, "done": "test -f x"}\n')
        self.git("add", "docs/TODO.jsonl")
        self.git("commit", "-qm", "queue")
        self.assertEqual(self.check().returncode, 0)

    def test_an_untracked_ledger_does_not_excuse_the_ignored_drafts(self) -> None:
        """On disk is not in history, which is the whole distinction."""
        self.write("_dev/plan/x.md", "draft\n")
        self.write(".gitignore", IGNORE + "_dev/\n")
        self.write("docs/TODO.jsonl", '{"body": "x", "p": 1, "done": "test -f x"}\n')
        self.assertOneViolation("no ledger is tracked either")

    def test_ignoring_a_path_inside_dev_is_not_a_violation(self) -> None:
        """The rule is about the directory, not about everything under it."""
        self.write("_dev/plan/x.md", "draft\n")
        self.write("_dev/scratch.bin", "noise\n")
        self.write(".gitignore", IGNORE + "_dev/scratch.bin\n")
        self.assertEqual(self.check().returncode, 0)



class RequiredEntryTests(RepoFixture):
    """Every drawn entry, required on disk (d-ah-20261014-121625)."""

    def test_each_missing_drawn_entry_is_refused_by_name(self) -> None:
        for entry in checker.REQUIRED:
            if entry == ".gitignore":
                continue  # its own rule and message, tested above
            with self.subTest(entry=entry):
                backup = Path(tempfile.mkdtemp(dir=self.temporary.name))
                path = self.root / entry.rstrip("/")
                moved = backup / "held"
                path.rename(moved)
                try:
                    result = self.check()
                    self.assertEqual(len(result.violations), 1, result)
                    violation = result.violations[0]
                    self.assertIn("drawn shape entr", violation)
                    named = violation.split(": ", 2)[2].split(", ")
                    # A directory takes the entries drawn inside it along.
                    self.assertEqual(
                        named, [e for e in checker.REQUIRED
                                if e == entry or (entry.endswith("/")
                                                   and e.startswith(entry))])
                finally:
                    moved.rename(path)

    def test_a_drawn_file_held_as_a_directory_is_missing(self) -> None:
        self.git("rm", "-q", "tests/EVIDENCE.jsonl")
        (self.root / "tests/EVIDENCE.jsonl").mkdir(parents=True)
        self.assertOneViolation("drawn shape entry: tests/EVIDENCE.jsonl")

    def test_every_missing_entry_is_named_on_one_line(self) -> None:
        empty = Path(tempfile.mkdtemp(dir=self.temporary.name))
        subprocess.run(("git", "-C", str(empty), "init", "-q"), check=True)
        (empty / ".gitignore").write_text(IGNORE, encoding="utf-8")
        (empty / "README.md").write_text("# bare\n", encoding="utf-8")
        result = checker.check_root(empty)
        self.assertEqual(result.returncode, 1, result)
        self.assertEqual(len(result.violations), 1, result.violations)
        expected = [e for e in checker.REQUIRED if e != ".gitignore"]
        self.assertIn(f"missing {len(expected)} drawn shape entries: "
                      + ", ".join(expected), result.violations[0])

    def test_the_source_directory_is_not_checked_by_name(self) -> None:
        for name in ("src", "scripts", "source"):
            self.assertFalse((self.root / name).exists())
        self.assertEqual(self.check().returncode, 0)


class ExploreTests(RepoFixture):
    """`_dev/explore/` is disposable and never lands (d-ah-20261014-120258)."""

    def test_a_tracked_explore_gitignore_is_refused(self) -> None:
        self.write("_dev/explore/.gitignore", "*\n!.gitignore\n")
        self.git("add", "-f", "_dev/explore/.gitignore")
        self.assertOneViolation("'_dev/explore/.gitignore' is tracked")

    def test_a_tracked_file_under_explore_is_refused(self) -> None:
        self.write("_dev/explore/probe_test.py", "def test_x(): pass\n")
        self.git("add", "-f", "_dev/explore/probe_test.py")
        self.assertOneViolation("'_dev/explore/probe_test.py' is tracked")

    def test_a_committed_file_under_explore_is_refused(self) -> None:
        self.write("_dev/explore/deep/notes.md", "x\n")
        self.git("add", "-f", "_dev/explore/deep/notes.md")
        self.git("commit", "-qm", "explore leaked")
        self.assertOneViolation("'_dev/explore/deep/notes.md' is tracked")

    def test_an_explore_that_git_does_not_ignore_is_refused(self) -> None:
        self.write(".gitignore", IGNORE + "!/_dev/explore/\n!/_dev/explore/**\n")
        self.assertOneViolation("_dev/explore/ is not ignored by git")

    def test_an_explore_ignored_from_the_root_gitignore_passes(self) -> None:
        self.assertFalse((self.root / "_dev/explore/.gitignore").exists())
        self.write("_dev/explore/probe_test.py", "def test_x(): pass\n")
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
        (self.root / "_dev/archive").mkdir(exist_ok=True)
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


class IgnoreProbeTests(RepoFixture):
    """Both reasons asking git about a bare directory name answers wrongly."""

    def test_with_nothing_tracked_both_forms_agree(self) -> None:
        """The case that hid the defect: git does stat, so the bare name works."""
        self.write("_data/x.txt", "content\n")
        self.write(".gitignore", IGNORE + "_data/\n")
        self.assertTrue(checker.is_ignored(self.root, "_data"))
        self.assertTrue(checker.ignores_contents(self.root, "_data"))

    def test_one_tracked_marker_does_not_make_the_directory_unignored(self) -> None:
        """The arrangement that lets an ignored directory survive a clone.

        check-ignore will not call a path ignored while the index holds it, so
        the bare name reads as not ignored for exactly the trees that got this
        right. Measured on lab_akatsuki_pipeline 2026-10-01.
        """
        self.write(".gitignore", IGNORE + "_data/\n")
        self.write("_data/README.md", "what belongs here\n")
        self.git("add", "-f", "_data/README.md")
        self.git("commit", "-qm", "marker")
        self.assertFalse(checker.is_ignored(self.root, "_data"))
        self.assertTrue(checker.ignores_contents(self.root, "_data"))

    def test_a_blanket_root_deny_also_ignores_the_directory(self) -> None:
        """TDF ignores `_data` through `/*`, not through a named pattern."""
        self.write(".gitignore", "/*\n!/.gitignore\n!/README.md\n")
        self.write("_data/x.txt", "content\n")
        self.assertTrue(checker.ignores_contents(self.root, "_data"))


class ClientDataTests(RepoFixture):
    """--client only. Measured against the three client trees 2026-10-01."""

    def arrange(self, name: str, *, ignored: bool = True) -> None:
        self.write(f"{name}/received.xlsx", "client material\n")
        if ignored:
            self.write(".gitignore", IGNORE + f"{name}/\n")

    def client(self):
        return checker.check_root(self.root, client=True)

    def test_the_rule_is_off_without_the_flag(self) -> None:
        self.write("data/received/x.xlsx", "client material\n")
        self.write(".gitignore", IGNORE + "!/data/\n!/data/**\n")
        self.assertEqual(self.check().returncode, 0)

    def test_an_ignored_data_directory_with_nothing_tracked_passes(self) -> None:
        """TDF's shape."""
        self.arrange("_data")
        self.assertEqual(self.client().returncode, 0)

    def test_one_tracked_readme_marker_is_allowed(self) -> None:
        """lab_akatsuki_pipeline's shape."""
        self.arrange("_data")
        self.write("_data/README.md", "what belongs here\n")
        self.git("add", "-f", "_data/README.md")
        self.assertEqual(self.client().returncode, 0)

    def test_the_legacy_name_is_accepted(self) -> None:
        # `_data/` is the legacy name since d-ah-20261003-090732; trees move off it on their own queues.
        self.arrange("_data")
        self.assertEqual(self.client().returncode, 0)

    def test_no_data_directory_at_all_is_a_violation(self) -> None:
        shutil.rmtree(self.root / "data")
        result = self.client()
        self.assertEqual(result.returncode, 1)
        self.assertTrue(any("a client engagement and no data/" in v
                            for v in result.violations), result.violations)

    def test_an_unignored_data_directory_is_a_violation(self) -> None:
        self.arrange("_data", ignored=False)
        result = self.client()
        self.assertTrue(any("is not gitignored" in v for v in result.violations))

    def test_tracked_content_beneath_it_is_a_violation(self) -> None:
        """MSprimary's shape: 16 tracked files under the data directory."""
        self.arrange("data")
        self.write("data/transcripts/call.md", "a meeting\n")
        self.git("add", "-f", "data/transcripts/call.md")
        result = self.client()
        self.assertEqual(result.returncode, 1)
        violation = next(v for v in result.violations if "tracked file" in v)
        self.assertIn("1 tracked file(s) under data/", violation)
        self.assertIn("data/transcripts/call.md", violation)

    def test_the_count_is_named_and_the_list_is_cut_at_three(self) -> None:
        self.arrange("data")
        for index in range(5):
            self.write(f"data/f{index}.md", "x\n")
            self.git("add", "-f", f"data/f{index}.md")
        violation = next(v for v in self.client().violations if "tracked" in v)
        self.assertIn("5 tracked file(s)", violation)
        self.assertIn("and 2 more", violation)


class EdgeTests(RepoFixture):
    def test_a_repository_with_no_commits_does_not_crash(self) -> None:
        empty = Path(tempfile.mkdtemp(dir=self.temporary.name))
        subprocess.run(("git", "-C", str(empty), "init", "-q"), check=True)
        build_complete(empty)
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

    def test_the_client_flag_reaches_the_rule(self) -> None:
        shutil.rmtree(self.root / "data")
        stderr = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            code = checker.main(["--root", str(self.root), "--client"])
        self.assertEqual(code, 1)
        self.assertIn("a client engagement and no data/", stderr.getvalue())

    def test_a_clean_repository_passes_and_prints_its_token(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            code = checker.main(["--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("REPO-SHAPE-OK", out.getvalue())


if __name__ == "__main__":
    unittest.main()
