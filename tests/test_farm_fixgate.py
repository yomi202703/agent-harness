"""fix 門 ── subject の正規表現のみで判定し、本文からは推測しない。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "fixgate.py"
TEST_PATHS = ["tests/**", "**/test_*.py"]


def load_module():
    spec = importlib.util.spec_from_file_location("farm_fixgate", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class SubjectTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_plain_fix(self):
        self.assertTrue(self.mod.is_fix_subject("fix: stop the leak"))

    def test_scoped_fix(self):
        self.assertTrue(self.mod.is_fix_subject("fix(farm): stop the leak"))

    def test_breaking_fix(self):
        self.assertTrue(self.mod.is_fix_subject("fix!: stop the leak"))

    def test_feat_is_not_a_fix(self):
        self.assertFalse(self.mod.is_fix_subject("feat: add a thing"))

    def test_a_word_starting_with_fix_is_not_a_fix(self):
        """`fixture` を fix と読むと、門が無関係な commit を落とし始める。"""
        self.assertFalse(self.mod.is_fix_subject("fixture: add sample data"))

    def test_prose_mentioning_a_fix_is_not_a_fix(self):
        self.assertFalse(self.mod.is_fix_subject("Correct the fix from yesterday"))


class FixGateTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_fix_with_a_test_change_passes(self):
        commits = [("a" * 40, "fix: x", ["harness/farm/a.py", "tests/test_a.py"])]
        self.assertEqual(self.mod.check_fix_commits(commits, TEST_PATHS), [])

    def test_fix_without_a_test_change_is_reported(self):
        commits = [("a" * 40, "fix: x", ["harness/farm/a.py"])]
        issues = self.mod.check_fix_commits(commits, TEST_PATHS)
        self.assertEqual(len(issues), 1)
        self.assertIn("a" * 7, issues[0])

    def test_a_non_fix_without_tests_passes(self):
        commits = [("a" * 40, "feat: x", ["harness/farm/a.py"])]
        self.assertEqual(self.mod.check_fix_commits(commits, TEST_PATHS), [])

    def test_each_offending_commit_gets_its_own_line(self):
        commits = [("a" * 40, "fix: x", ["p.py"]), ("b" * 40, "fix: y", ["q.py"])]
        self.assertEqual(len(self.mod.check_fix_commits(commits, TEST_PATHS)), 2)

    def test_a_fix_that_only_changes_tests_passes(self):
        commits = [("a" * 40, "fix: flaky test", ["tests/test_a.py"])]
        self.assertEqual(self.mod.check_fix_commits(commits, TEST_PATHS), [])


if __name__ == "__main__":
    unittest.main()
