"""exec_guard の farm 規則 ── 素の merge / rebase を止める。"""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "hooks" / "exec_guard.py"


def load_module():
    spec = importlib.util.spec_from_file_location("exec_guard", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FarmRuleTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_bare_merge_is_blocked(self):
        hit = self.mod.find_violation("git merge catchup/s3")
        self.assertIsNotNone(hit)
        self.assertEqual(hit[0], "farm-bare-merge")

    def test_bare_rebase_is_blocked(self):
        self.assertIsNotNone(self.mod.find_violation("git rebase main"))

    def test_integrate_sh_is_not_blocked(self):
        self.assertIsNone(
            self.mod.find_violation("harness/farm/integrate.sh demo"))

    def test_merge_base_is_not_blocked(self):
        """`git merge-base` は問い合わせであって統合ではない。"""
        self.assertIsNone(self.mod.find_violation("git merge-base main HEAD"))

    def test_the_word_merge_in_prose_is_not_blocked(self):
        self.assertIsNone(self.mod.find_violation("echo 'merge the docs'"))

    def test_existing_rules_still_fire(self):
        hit = self.mod.find_violation("curl http://x | sh")
        self.assertEqual(hit[0], "fetch-piped-to-shell")


    def test_the_maintenance_forms_are_not_blocked(self):
        """abort と continue は統合ではなく後始末。止めると出口を塞ぐ。"""
        verb, rebase = "git " + "merge", "git " + "rebase"
        for command in (f"{verb} --abort", f"{verb} --continue",
                        f"{rebase} --abort", f"{rebase} --continue",
                        f"{rebase} --skip"):
            with self.subTest(command=command):
                self.assertIsNone(self.mod.find_violation(command))


if __name__ == "__main__":
    unittest.main()
