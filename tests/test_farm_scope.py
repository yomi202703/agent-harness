"""diff の範囲判定。`**` が区切りをまたぐことをここで保証する。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "scope.py"


def load_module():
    spec = importlib.util.spec_from_file_location("farm_scope", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class MatchTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_double_star_crosses_separators(self):
        """fnmatch の * は / をまたぐが、単独の * にはまたがせない。"""
        self.assertTrue(self.mod.matches("harness/farm/a/b.py", ["harness/farm/**"]))

    def test_single_star_does_not_cross_separators(self):
        self.assertFalse(self.mod.matches("harness/farm/a/b.py", ["harness/*"]))
        self.assertTrue(self.mod.matches("harness/farm", ["harness/*"]))

    def test_exact_path_matches(self):
        self.assertTrue(self.mod.matches("a/b.py", ["a/b.py"]))

    def test_no_patterns_matches_nothing(self):
        self.assertFalse(self.mod.matches("a/b.py", []))


class ScopeTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_a_change_inside_owned_passes(self):
        issues = self.mod.check_scope(
            ["harness/farm/x.py"], ["harness/farm/**"], ["docs/**"])
        self.assertEqual(issues, [])

    def test_a_change_outside_owned_is_reported(self):
        issues = self.mod.check_scope(["docs/STATUS.md"], ["harness/farm/**"], [])
        self.assertEqual(len(issues), 1)
        self.assertIn("docs/STATUS.md", issues[0])
        self.assertIn("outside owned_paths", issues[0])

    def test_forbidden_wins_over_owned(self):
        """owned と forbidden が重なった時、通すのではなく落とす。"""
        issues = self.mod.check_scope(
            ["harness/farm/lanes.jsonl"], ["harness/farm/**"],
            ["harness/farm/lanes.jsonl"])
        self.assertEqual(len(issues), 1)
        self.assertIn("forbidden_paths", issues[0])

    def test_every_offending_path_gets_its_own_line(self):
        issues = self.mod.check_scope(
            ["a.py", "b.py"], ["harness/farm/**"], [])
        self.assertEqual(len(issues), 2)

    def test_no_changes_passes(self):
        self.assertEqual(self.mod.check_scope([], ["x/**"], []), [])


if __name__ == "__main__":
    unittest.main()
