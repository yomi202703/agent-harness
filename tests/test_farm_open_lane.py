"""open_lane ── lane を開く唯一の入口。本物の git repo を temp に建てて通す。

判定そのものは collision_check の test が押さえている。ここが見るのは
material の集め方と、halt した時に何も残らないこと。
とくに「開いている lane の集合を ref store から読む」ことを、
registry を空にした状態で確かめる ── 作業ツリーの registry を信じる門は
`git reset --hard` 1 回で黙って開く (d-ah-20260805-008)。
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "harness" / "farm" / "open_lane.py"


def load_module():
    spec = importlib.util.spec_from_file_location("farm_open_lane", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def git(cwd: Path, *args: str) -> str:
    env = dict(os.environ)
    env["GIT_CONFIG_GLOBAL"] = str(cwd / ".absent")
    env["GIT_CONFIG_SYSTEM"] = str(cwd / ".absent")
    result = subprocess.run(("git", "-C", str(cwd)) + args, capture_output=True,
                            text=True, env=env)
    if result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {result.stderr}")
    return result.stdout


CONTRACT = """lane = "{lane}"
owned_paths = {owned}
forbidden_paths = []
on_deviation = "stop_and_report"

[[acceptance]]
name = "check"
command = ["true"]
"""


class OpenLaneTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        # 実 process 走査は (c) の test だけで使う。既定は「誰も居ない」。
        self.mod.live_cwds = lambda: []
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.invalid")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "config", "commit.gpgsign", "false")
        (self.repo / "contracts").mkdir()
        farm = self.repo / "harness" / "farm"
        farm.mkdir(parents=True)
        self.registry_path = farm / "lanes.jsonl"
        self.registry_path.write_text("", encoding="utf-8")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "a.md").write_text("hi\n", encoding="utf-8")
        self.write_contract("alpha", ["src/**"])
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")

    # --- helpers ---------------------------------------------------------

    def write_contract(self, lane: str, owned: list[str]) -> None:
        rendered = ", ".join(f'"{p}"' for p in owned)
        (self.repo / "contracts" / f"{lane}.toml").write_text(
            CONTRACT.format(lane=lane, owned=f"[{rendered}]"), encoding="utf-8")

    def commit_contract(self, lane: str, owned: list[str]) -> None:
        self.write_contract(lane, owned)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", f"contract {lane}")

    def open_lane(self, lane: str, independent_of=(), worktree=None):
        argv = [lane, "--repo", str(self.repo),
                "--worktree", str(worktree or self.root / f"wt-{lane}"),
                "--now", "2026-08-05T00:00:00Z", "--independent-of",
                *independent_of]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.mod.main(argv)
        return code, out.getvalue() + err.getvalue()

    def existing_lane(self, name: str, owned: list[str], touched=(),
                      worktree: bool = False, register: bool = False) -> Path:
        """既存 lane を 1 本作る。branch は必ず、registry は指定した時だけ。"""
        self.commit_contract(name, owned)
        git(self.repo, "branch", f"lane/{name}")
        path = self.root / f"open-{name}"
        if worktree or touched:
            git(self.repo, "worktree", "add", "-q", str(path), f"lane/{name}")
            git(path, "config", "user.email", "t@example.invalid")
            git(path, "config", "user.name", "t")
            for rel in touched:
                target = path / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("touched\n", encoding="utf-8")
            if touched:
                git(path, "add", "-A")
                git(path, "commit", "-q", "-m", f"work on {name}")
        if register:
            registry = self.mod._load("registry")
            registry.append(self.registry_path, registry.LaneEntry(
                lane=name, worktree=str(path), contract=f"contracts/{name}.toml",
                contract_sha256="a" * 64,
                base_commit=git(self.repo, "rev-parse", "HEAD").strip(),
                opened_at="2026-08-05T00:00:00Z"))
        return path

    def registry_lanes(self) -> list[str]:
        text = self.registry_path.read_text(encoding="utf-8")
        return [line for line in text.splitlines() if line.strip()]


class HappyPath(OpenLaneTest):
    def test_a_lane_with_no_siblings_opens(self):
        code, _ = self.open_lane("alpha")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "wt-alpha" / ".git").exists())
        self.assertEqual(len(self.registry_lanes()), 1)

    def test_a_lane_beside_a_disjoint_sibling_opens(self):
        self.existing_lane("beta", ["docs/**"])
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 0, text)
        self.assertEqual(len(self.registry_lanes()), 1)

    def test_an_unparseable_contract_still_refuses(self):
        (self.repo / "contracts" / "alpha.toml").write_text("not toml =",
                                                            encoding="utf-8")
        code, _ = self.open_lane("alpha")
        self.assertEqual(code, 1)
        self.assertEqual(self.registry_lanes(), [])


class IndependenceMustBeNamed(OpenLaneTest):
    def test_the_flag_is_required(self):
        with self.assertRaises(SystemExit):
            out = io.StringIO()
            with contextlib.redirect_stderr(out):
                self.mod.main([
                    "alpha", "--repo", str(self.repo),
                    "--worktree", str(self.root / "wt")])

    def test_an_unnamed_open_lane_halts_and_is_named_in_the_message(self):
        self.existing_lane("beta", ["docs/**"])
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 1)
        self.assertIn("independent-of", text)
        self.assertIn("beta", text)

    def test_naming_every_open_lane_passes(self):
        self.existing_lane("beta", ["docs/**"])
        self.existing_lane("gamma", ["etc/**"])
        code, text = self.open_lane("alpha", independent_of=["beta", "gamma"])
        self.assertEqual(code, 0, text)

    def test_every_missing_lane_is_named_not_just_the_first(self):
        self.existing_lane("beta", ["docs/**"])
        self.existing_lane("gamma", ["etc/**"])
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 1)
        self.assertIn("gamma", text)


class LanesComeFromTheRefStore(OpenLaneTest):
    """作業ツリーの registry ではなく ref store から数える。"""

    def test_a_lane_absent_from_the_registry_still_counts(self):
        self.existing_lane("beta", ["docs/**"], register=False)
        self.assertEqual(self.registry_lanes(), [],
                         "registry が空であること自体が前提")
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 1)
        self.assertIn("beta", text)

    def test_a_reset_that_empties_the_registry_does_not_open_the_gate(self):
        """registry を作って commit 前の状態へ戻す ── ref は残る。"""
        self.existing_lane("beta", ["src/**"], register=True)
        self.registry_path.write_text("", encoding="utf-8")
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 1)
        self.assertIn("(a)", text)

    def test_a_corrupt_registry_refuses(self):
        self.registry_path.write_text("{not json\n", encoding="utf-8")
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 1)
        self.assertIn("registry", text)


class FanOutCeiling(OpenLaneTest):
    def test_four_open_lanes_refuse_a_fifth(self):
        names = ["b1", "b2", "b3", "b4"]
        for index, name in enumerate(names):
            self.existing_lane(name, [f"d{index}/**"])
        code, text = self.open_lane("alpha", independent_of=names)
        self.assertEqual(code, 1)
        self.assertIn("fan-out", text)
        self.assertEqual(self.registry_lanes(), [])

    def test_three_open_lanes_allow_a_fourth(self):
        names = ["b1", "b2", "b3"]
        for index, name in enumerate(names):
            self.existing_lane(name, [f"d{index}/**"])
        code, text = self.open_lane("alpha", independent_of=names)
        self.assertEqual(code, 0, text)


class CollisionIsRefusedBeforeAnythingIsWritten(OpenLaneTest):
    def test_an_intersecting_owned_path_halts(self):
        self.existing_lane("beta", ["src/**"])
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 1)
        self.assertIn("(a)", text)

    def test_a_halt_leaves_no_registry_entry_and_no_worktree(self):
        self.existing_lane("beta", ["src/**"])
        code, _ = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 1)
        self.assertEqual(self.registry_lanes(), [])
        self.assertFalse((self.root / "wt-alpha").exists())
        self.assertNotIn("lane/alpha", git(self.repo, "branch", "--list",
                                           "lane/alpha"))

    def test_a_dirty_file_inside_owned_paths_halts(self):
        (self.repo / "src" / "a.py").write_text("dirty\n", encoding="utf-8")
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 1)
        self.assertIn("(b)", text)
        self.assertIn("src/a.py", text)

    def test_a_dirty_file_outside_owned_paths_does_not_halt(self):
        (self.repo / "docs" / "a.md").write_text("dirty\n", encoding="utf-8")
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 0, text)

    def test_an_untracked_file_inside_owned_paths_halts(self):
        (self.repo / "src" / "new.py").write_text("y = 2\n", encoding="utf-8")
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 1)
        self.assertIn("(b)", text)

    def test_a_sibling_whose_contract_is_gone_halts(self):
        self.existing_lane("beta", ["docs/**"])
        (self.repo / "contracts" / "beta.toml").unlink()
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 1)
        self.assertIn("(a)", text)


class LiveAndIdleSiblings(OpenLaneTest):
    def test_a_live_process_in_a_sibling_worktree_halts(self):
        path = self.existing_lane("beta", ["docs/**"], worktree=True)
        self.mod.live_cwds = lambda: [str(path.resolve())]
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 1)
        self.assertIn("(c)", text)
        self.assertEqual(self.registry_lanes(), [])

    def test_an_idle_sibling_touching_an_owned_file_warns_and_opens(self):
        self.existing_lane("beta", ["docs/**"], touched=["src/shared.py"])
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 0, text)
        self.assertIn("(d)", text)
        self.assertIn("src/shared.py", text)
        self.assertEqual(len(self.registry_lanes()), 1)

    def test_unobtainable_process_state_warns_and_opens(self):
        self.existing_lane("beta", ["docs/**"], worktree=True)
        self.mod.live_cwds = lambda: None
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 0, text)
        self.assertIn("(c)", text)

    def test_live_cwds_returns_a_list_or_none(self):
        """実装が実際に process を数えられるか。数えられない環境は None。"""
        found = load_module().live_cwds()
        self.assertTrue(found is None or isinstance(found, list))


class EveryFailingCheckIsReported(OpenLaneTest):
    def test_a_lane_failing_three_checks_shows_all_three(self):
        self.existing_lane("beta", ["src/**"])
        (self.repo / "src" / "a.py").write_text("dirty\n", encoding="utf-8")
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 1)
        for label in ("(a)", "(b)", "(independent-of)"):
            self.assertIn(label, text)


if __name__ == "__main__":
    unittest.main()
