"""collision_check ── lane を開く前の純関数判定。

純関数なので temp repo は建てない。呼び手が集めた材料を直接渡す。
見るのは 2 点。halt を出すべき所で出すことと、出してはいけない所で
出さないこと (過剰 halt は門が外される最短経路なので、両方 test する)。
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "harness" / "farm" / "collision_check.py"


def load_module():
    spec = importlib.util.spec_from_file_location("farm_collision_check", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class CollisionCheckTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def lane(self, name, owned=None, worktree=None, touched=()):
        return self.mod.Lane(lane=name, owned_paths=owned, worktree=worktree,
                             touched=list(touched))

    def check(self, new, existing=(), dirty=(), live_cwds=()):
        return self.mod.check(new, list(existing), list(dirty),
                              None if live_cwds is None else list(live_cwds))

    def codes(self, findings):
        return {f.check for f in findings}

    def halted(self, findings):
        return {f.check for f in findings if f.severity == "halt"}


class NothingToCollideWith(CollisionCheckTest):
    def test_a_lone_lane_on_a_clean_tree_produces_nothing(self):
        found = self.check(self.lane("new", ["src/**"]))
        self.assertEqual(found, [])

    def test_severity_vocabulary_is_only_halt_and_warn(self):
        found = self.check(
            self.lane("new", ["src/**"]),
            existing=[self.lane("old", ["src/**"], worktree="/w/old",
                                touched=["src/a.py"])],
            dirty=["src/b.py"], live_cwds=["/w/old"])
        self.assertTrue(found)
        self.assertEqual({f.severity for f in found} - {"halt", "warn"}, set())

    def test_halts_reports_whether_anything_refuses(self):
        self.assertFalse(self.mod.halts([]))
        self.assertFalse(self.mod.halts(
            [self.mod.Finding("d", "warn", "x")]))
        self.assertTrue(self.mod.halts(
            [self.mod.Finding("d", "warn", "x"),
             self.mod.Finding("a", "halt", "y")]))


class OwnedPathIntersection(CollisionCheckTest):
    """(a) 新 lane の owned_paths が既存 lane と交差 → halt。"""

    def test_an_identical_owned_path_halts(self):
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["src/**"])])
        self.assertEqual(self.halted(found), {"a"})
        self.assertIn("old", found[0].detail)

    def test_a_glob_that_swallows_a_sibling_subtree_halts(self):
        found = self.check(self.lane("new", ["harness/**"]),
                           existing=[self.lane("old", ["harness/farm/*.py"])])
        self.assertEqual(self.halted(found), {"a"})

    def test_a_concrete_file_inside_a_sibling_glob_halts(self):
        found = self.check(self.lane("new", ["src/a.py"]),
                           existing=[self.lane("old", ["src/**"])])
        self.assertEqual(self.halted(found), {"a"})

    def test_disjoint_subtrees_do_not_halt(self):
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["docs/**"])])
        self.assertEqual(found, [])

    def test_two_extensions_in_one_directory_do_not_halt(self):
        """過剰 halt の検出。同じ dir でも拡張子で割れていれば交差しない。"""
        found = self.check(self.lane("new", ["src/*.py"]),
                           existing=[self.lane("old", ["src/*.md"])])
        self.assertEqual(found, [])

    def test_a_single_star_does_not_cross_a_separator(self):
        found = self.check(self.lane("new", ["harness/*"]),
                           existing=[self.lane("old", ["harness/farm/x.py"])])
        self.assertEqual(found, [])

    def test_patterns_overlapping_only_in_the_middle_halt(self):
        """`src/*a*` と `src/*b*` は `src/ab` で交わる。"""
        found = self.check(self.lane("new", ["src/*a*"]),
                           existing=[self.lane("old", ["src/*b*"])])
        self.assertEqual(self.halted(found), {"a"})

    def test_a_sibling_whose_contract_could_not_be_read_halts(self):
        """交差が無いことを証明できない lane は通せない。"""
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", None)])
        self.assertEqual(self.halted(found), {"a"})
        self.assertIn("old", found[0].detail)

    def test_a_new_lane_with_no_readable_contract_halts(self):
        found = self.check(self.lane("new", None))
        self.assertEqual(self.halted(found), {"a"})

    def test_every_colliding_sibling_is_named_not_just_the_first(self):
        found = self.check(
            self.lane("new", ["src/**"]),
            existing=[self.lane("one", ["src/**"]), self.lane("two", ["src/a"])])
        named = " ".join(f.detail for f in found)
        self.assertIn("one", named)
        self.assertIn("two", named)


class DirtyIntersection(CollisionCheckTest):
    """(b) dirty file ∩ owned_paths が非空 → halt。"""

    def test_a_dirty_file_the_new_lane_owns_halts(self):
        found = self.check(self.lane("new", ["src/**"]), dirty=["src/a.py"])
        self.assertEqual(self.halted(found), {"b"})
        self.assertIn("src/a.py", found[0].detail)

    def test_a_dirty_file_outside_owned_paths_is_ignored(self):
        found = self.check(self.lane("new", ["src/**"]), dirty=["docs/a.md"])
        self.assertEqual(found, [])

    def test_every_dirty_file_is_listed(self):
        found = self.check(self.lane("new", ["src/**"]),
                           dirty=["src/a.py", "src/b.py"])
        named = " ".join(f.detail for f in found)
        self.assertIn("src/a.py", named)
        self.assertIn("src/b.py", named)


class LiveSibling(CollisionCheckTest):
    """(c) 生きた process の cwd が sibling worktree で、材料が重なる → halt。

    2026-10-06 まで (c) は重なりを見ずに live sibling だけで halt していた。
    idle な zsh が 1 本 worktree に残るだけで farm 全体が閉じたので、
    (d) と同じ touched の試験と (a) と同じ declared の試験に揃えた。
    """

    def test_a_live_process_in_a_sibling_worktree_halts(self):
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["docs/**"],
                                               worktree="/w/old",
                                               touched=["src/a.py"])],
                           live_cwds=["/w/old"])
        self.assertEqual(self.halted(found), {"c"})
        self.assertIn("old", found[0].detail)
        self.assertIn("src/a.py", found[0].detail)

    def test_a_live_process_below_a_sibling_worktree_halts(self):
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["docs/**"],
                                               worktree="/w/old",
                                               touched=["src/a.py"])],
                           live_cwds=["/w/old/src/deep"])
        self.assertEqual(self.halted(found), {"c"})

    def test_a_live_sibling_with_disjoint_paths_opens_in_silence(self):
        """重なりが無い live sibling は halt も warn も出さない。"""
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["docs/**"],
                                               worktree="/w/old",
                                               touched=["docs/a.md"])],
                           live_cwds=["/w/old", "/w/old/docs"])
        self.assertEqual(found, [])

    def test_a_live_sibling_declaring_an_owned_path_halts(self):
        """touched が空でも declared glob が重なれば (c) も halt する。"""
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["src/lib/**"],
                                               worktree="/w/old")],
                           live_cwds=["/w/old"])
        self.assertEqual(self.halted(found), {"a", "c"})

    def test_a_live_sibling_with_an_unreadable_contract_halts(self):
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", None,
                                               worktree="/w/old")],
                           live_cwds=["/w/old"])
        self.assertEqual(self.halted(found), {"a", "c"})

    def test_a_live_sibling_touching_an_unowned_file_is_silent(self):
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["docs/**"],
                                               worktree="/w/old",
                                               touched=["tests/x.py"])],
                           live_cwds=["/w/old"])
        self.assertEqual(found, [])

    def test_a_sibling_named_by_prefix_only_is_not_a_match(self):
        """`/w/old-2` は `/w/old` の中ではない。"""
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["docs/**"],
                                               worktree="/w/old")],
                           live_cwds=["/w/old-2"])
        self.assertEqual(found, [])

    def test_a_live_process_elsewhere_does_not_halt(self):
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["docs/**"],
                                               worktree="/w/old")],
                           live_cwds=["/elsewhere"])
        self.assertEqual(found, [])

    def test_unobtainable_live_cwds_warns_and_does_not_halt(self):
        """判定できなかったことを黙って通さない。warn として出す。"""
        found = self.check(self.lane("new", ["src/**"]),
                           existing=[self.lane("old", ["docs/**"],
                                               worktree="/w/old")],
                           live_cwds=None)
        self.assertEqual(self.halted(found), set())
        self.assertEqual(self.codes(found), {"c"})
        self.assertEqual(found[0].severity, "warn")


class IdleSibling(CollisionCheckTest):
    """(d) idle な sibling が同じ file を触っている → warn で通す。"""

    def test_an_idle_sibling_touching_an_owned_file_warns_only(self):
        found = self.check(
            self.lane("new", ["src/**"]),
            existing=[self.lane("old", ["docs/**"], worktree="/w/old",
                                touched=["src/a.py"])],
            live_cwds=[])
        self.assertEqual(self.codes(found), {"d"})
        self.assertFalse(self.mod.halts(found))
        self.assertIn("src/a.py", found[0].detail)

    def test_an_idle_sibling_touching_nothing_owned_is_silent(self):
        found = self.check(
            self.lane("new", ["src/**"]),
            existing=[self.lane("old", ["docs/**"], worktree="/w/old",
                                touched=["docs/a.md"])],
            live_cwds=[])
        self.assertEqual(found, [])

    def test_a_live_sibling_does_not_also_produce_the_idle_warning(self):
        """(c) と同じ材料から出る。halt を出した lane に warn を重ねない。"""
        found = self.check(
            self.lane("new", ["src/**"]),
            existing=[self.lane("old", ["docs/**"], worktree="/w/old",
                                touched=["src/a.py"])],
            live_cwds=["/w/old"])
        self.assertEqual(self.codes(found), {"c"})


class EveryCheckIsReported(CollisionCheckTest):
    def test_a_lane_failing_three_checks_reports_all_three(self):
        found = self.check(
            self.lane("new", ["src/**"]),
            existing=[self.lane("old", ["src/**"], worktree="/w/old")],
            dirty=["src/dirty.py"], live_cwds=["/w/old"])
        self.assertEqual(self.halted(found), {"a", "b", "c"})

    def test_findings_come_back_in_check_order(self):
        found = self.check(
            self.lane("new", ["src/**"]),
            existing=[self.lane("old", ["src/**"], worktree="/w/old")],
            dirty=["src/dirty.py"], live_cwds=["/w/old"])
        self.assertEqual([f.check for f in found], sorted(f.check for f in found))


if __name__ == "__main__":
    unittest.main()
