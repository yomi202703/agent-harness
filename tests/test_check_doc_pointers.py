"""Tests for the conditional-read pointer checker."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_doc_pointers as checker
import governance_docs


class PointerFixture(unittest.TestCase):
    """A two-document layer: one index, one role file it points at."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.role = self.base / "role.md"
        self.role.write_text("# role\n", encoding="utf-8")
        self.index = self.base / "index.md"

    def write_index(self, *lines: str) -> None:
        self.index.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def check(self):
        return checker.check_docs(
            (Path("index.md"), Path("role.md")), (Path("role.md"),), self.base
        )

    def pointer(self, target: str | None = None, trigger: str = "when the job is in hand") -> str:
        target = target if target is not None else f"`{self.role}`"
        return f"- Read {target} {trigger}."


class PointerRuleTests(PointerFixture):
    def test_one_resolving_pointer_with_a_condition_passes(self):
        self.write_index(self.pointer())
        self.assertEqual(self.check(), checker.Result())

    def test_a_relative_pointer_is_refused_because_the_reader_has_no_tree(self):
        """Measured 2026-10-01: the one pointer in the always-loaded document was
        repository-relative, and that document is read by every session whatever
        its working directory, so from ~/Projects and from ~/Projects/TDF it
        resolved to nothing."""
        self.write_index("- Read `harness/global/reference/role.md` when asked.")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("is relative, so it resolves only from the repository root",
                      result.violations[0])

    def test_a_pointer_to_an_absent_file_is_refused(self):
        self.write_index(self.pointer(target=f"`{self.base / 'absent.md'}`"))
        self.assertIn("has 0 target files", "\n".join(self.check().violations))

    def test_a_pointer_with_no_condition_is_refused(self):
        self.write_index(f"- Read `{self.role}` for the detail.")
        self.assertIn("says no condition", "\n".join(self.check().violations))

    def test_each_trigger_word_satisfies_the_condition_rule(self):
        for word in checker.TRIGGER_WORDS:
            with self.subTest(word=word):
                self.write_index(f"- Read `{self.role}` {word}the job is in hand.")
                self.assertEqual(self.check(), checker.Result())

    def test_two_paths_in_one_pointer_is_refused(self):
        self.write_index(f"- Read `{self.role}` and `{self.base / 'other.md'}` when asked.")
        self.assertIn("names 2 backticked paths", "\n".join(self.check().violations))

    def test_a_role_file_nothing_points_at_is_refused(self):
        self.write_index("# index\n")
        violations = "\n".join(self.check().violations)
        self.assertIn("role.md is pointed at by 0 Read pointers", violations)
        self.assertIn("nowhere", violations)

    def test_a_role_file_two_pointers_name_is_refused(self):
        """Two pointers mean two conditions for one document, and a reader
        following either cannot tell which one the layer meant."""
        self.write_index(self.pointer(), self.pointer(trigger="whenever it suits"))
        violations = "\n".join(self.check().violations)
        self.assertIn("is pointed at by 2 Read pointers", violations)
        self.assertIn("index.md:1", violations)
        self.assertIn("index.md:2", violations)

    def test_a_backticked_span_that_is_not_a_path_is_not_counted(self):
        self.write_index(f"- Read `{self.role}` when `p` is the lower one.")
        self.assertEqual(self.check(), checker.Result())

    def test_a_mention_that_is_not_a_read_bullet_is_not_a_pointer(self):
        self.write_index(
            f"The file `{self.role}` exists.",
            f"  - Read `{self.role}` when nested, which is not a pointer.",
            self.pointer(),
        )
        self.assertEqual(self.check(), checker.Result())

    def test_an_unreadable_document_is_exit_two_not_a_violation(self):
        self.index.write_bytes(b"\xff")
        result = self.check()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.violations, ())


class WorktreeTests(unittest.TestCase):
    """f-ah-20261005-120320: the layer is checked in a tree that is not the
    canonical checkout -- a farm lane's worktree -- and every pointer is written
    `~/harness/agent-harness/...`.  Before 2026-10-05 the pointer expanded to
    the canonical path and the role document resolved inside the worktree, so
    the two never compared equal and the suite was red in every lane."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.role = Path("harness/global/reference/role.md")
        (self.base / self.role).parent.mkdir(parents=True)
        (self.base / self.role).write_text("# role\n", encoding="utf-8")
        self.index = Path("index.md")

    def check(self):
        return checker.check_docs((self.index, self.role), (self.role,), self.base)

    def test_a_pointer_into_this_repository_is_read_against_the_tree_checked(self):
        (self.base / self.index).write_text(
            f"- Read `{checker.HOME_PREFIX}{self.role}` when the job is in hand.\n",
            encoding="utf-8")
        self.assertEqual(self.check(), checker.Result())

    def test_a_pointer_into_this_repository_at_an_absent_file_is_still_refused(self):
        (self.base / self.index).write_text(
            f"- Read `{checker.HOME_PREFIX}harness/absent.md` when asked.\n", encoding="utf-8")
        violations = "\n".join(self.check().violations)
        self.assertIn("has 0 target files", violations)
        self.assertIn(str(self.base / "harness/absent.md"), violations)

    def test_a_home_pointer_outside_this_repository_is_the_file_it_names(self):
        elsewhere = self.base / "elsewhere.md"
        elsewhere.write_text("# elsewhere\n", encoding="utf-8")
        self.assertEqual(checker.resolve_target(str(elsewhere), self.base), elsewhere)
        self.assertEqual(checker.resolve_target("~/x/y.md", self.base), Path("~/x/y.md").expanduser())

    def test_the_live_layer_passes_from_a_copy_of_the_tree(self):
        """The historical case: `python3 scripts/check_doc_pointers.py` in a
        detached worktree of main exited 1 while the same command at
        ~/harness/agent-harness exited 0."""
        copy = self.base / "worktree"
        for relative in governance_docs.GOVERNANCE_DOCS:
            (copy / relative).parent.mkdir(parents=True, exist_ok=True)
            (copy / relative).write_bytes((governance_docs.ROOT / relative).read_bytes())
        result = checker.check_docs(governance_docs.GOVERNANCE_DOCS, governance_docs.ROLE_DOCS, copy)
        self.assertEqual(result, checker.Result())


class LiveLayerTests(unittest.TestCase):
    def test_the_repositorys_own_layer_passes_and_prints_its_token(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = checker.main([])
        self.assertEqual((code, out.getvalue(), err.getvalue()),
                         (0, "DOC-POINTERS-OK\n", ""))

    def test_every_role_document_in_the_shared_list_exists(self):
        for relative in governance_docs.ROLE_DOCS:
            with self.subTest(relative=str(relative)):
                self.assertTrue((governance_docs.ROOT / relative).is_file())

    def test_the_index_is_not_one_of_the_role_documents(self):
        self.assertNotIn(governance_docs.ALWAYS_LOADED, governance_docs.ROLE_DOCS)


if __name__ == "__main__":
    unittest.main()
