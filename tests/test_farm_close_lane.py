"""close_lane ── a lane stops reading as open, and its worktree goes away.

Every test here builds a real repository with a real linked worktree, because
the three refusals this script exists for are all facts about git state that a
fixture dictionary cannot hold: a commit the target does not have, a dirty file,
and a receipt tree that must not count as either.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "harness" / "farm" / "close_lane.py"


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class CloseLaneTest(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = load_module(SCRIPT, "farm_close_lane")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.git(self.repo, "init", "-q", "-b", "main")
        self.git(self.repo, "config", "user.name", "Lane Fixture")
        self.git(self.repo, "config", "user.email", "fixture@example.invalid")
        self.git(self.repo, "config", "commit.gpgsign", "false")
        (self.repo / "README.md").write_text("base\n", encoding="utf-8")
        self.git(self.repo, "add", "README.md")
        self.git(self.repo, "commit", "-qm", "base")
        self.worktree = self.base / "lane-demo"
        self.git(self.repo, "worktree", "add", "-q", "-b", "lane/demo",
                 str(self.worktree))
        self.registry = self.base / "lanes.jsonl"
        self.registry.write_text(json.dumps({
            "lane": "demo", "worktree": str(self.worktree),
            "contract": "contracts/demo.toml", "contract_sha256": "a" * 64,
            "base_commit": "b" * 40, "opened_at": "2026-09-30T00:00:00Z",
        }, sort_keys=True) + "\n", encoding="utf-8")

    def git(self, repo: Path, *args: str) -> str:
        result = subprocess.run(("git", "-C", str(repo)) + args,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0,
                         f"git {' '.join(args)}: {result.stderr}")
        return result.stdout

    def run_close(self, *extra: str) -> int:
        return self.mod.main([
            "demo", "--repo", str(self.repo), "--registry", str(self.registry),
            "--now", "2026-10-01T12:00:00Z", *extra])

    def rows(self) -> list[dict]:
        return [json.loads(line) for line in
                self.registry.read_text(encoding="utf-8").splitlines() if line.strip()]

    # -- the clean case -----------------------------------------------------

    def test_a_landed_lane_closes_and_its_worktree_is_removed(self) -> None:
        self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")
        self.assertFalse(self.worktree.exists())
        self.assertNotIn("lane-demo", self.git(self.repo, "worktree", "list"))

    def test_keep_worktree_records_the_close_and_leaves_the_tree(self) -> None:
        self.assertEqual(self.run_close("--keep-worktree"), 0)
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")
        self.assertTrue(self.worktree.is_dir())

    def test_check_only_writes_nothing(self) -> None:
        before = self.registry.read_text(encoding="utf-8")
        self.assertEqual(self.run_close("--check-only"), 0)
        self.assertEqual(self.registry.read_text(encoding="utf-8"), before)
        self.assertTrue(self.worktree.is_dir())

    def test_a_missing_worktree_closes_the_registry_row_alone(self) -> None:
        self.git(self.repo, "worktree", "remove", str(self.worktree))
        self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")

    # -- the three refusals -------------------------------------------------

    def test_an_unlanded_commit_refuses_the_close(self) -> None:
        """Removing the worktree would abandon it, and git would not say so."""
        (self.worktree / "work.md").write_text("lane work\n", encoding="utf-8")
        self.git(self.worktree, "add", "work.md")
        self.git(self.worktree, "commit", "-qm", "lane work")
        self.assertEqual(self.run_close(), 1)
        self.assertNotIn("closed_at", self.rows()[0])
        self.assertTrue(self.worktree.is_dir())

    def test_a_dirty_tracked_file_refuses_the_close(self) -> None:
        (self.worktree / "README.md").write_text("edited\n", encoding="utf-8")
        self.assertEqual(self.run_close(), 1)
        self.assertNotIn("closed_at", self.rows()[0])
        self.assertTrue(self.worktree.is_dir())

    def test_an_untracked_file_outside_the_receipt_tree_refuses_the_close(self) -> None:
        (self.worktree / "stray.md").write_text("stray\n", encoding="utf-8")
        self.assertEqual(self.run_close(), 1)
        self.assertTrue(self.worktree.is_dir())

    def test_receipts_alone_do_not_refuse_the_close(self) -> None:
        """integrate.py treats the receipt tree as the one allowed exception."""
        receipts = self.worktree / "_dev" / "farm" / "receipts" / "demo"
        receipts.mkdir(parents=True)
        (receipts / "route.json").write_text("{}\n", encoding="utf-8")
        self.assertEqual(self.run_close(), 0)
        self.assertFalse(self.worktree.exists())

    def test_closing_twice_is_refused_and_keeps_the_first_timestamp(self) -> None:
        self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.mod.main([
            "demo", "--repo", str(self.repo), "--registry", str(self.registry),
            "--now", "2026-10-02T00:00:00Z"]), 2)
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")

    def test_an_unregistered_lane_is_refused(self) -> None:
        self.assertEqual(self.mod.main([
            "ghost", "--repo", str(self.repo), "--registry", str(self.registry)]), 2)

    def test_a_target_that_does_not_exist_is_refused_rather_than_assumed_empty(self) -> None:
        self.assertEqual(self.run_close("--target", "no-such-branch"), 1)
        self.assertNotIn("closed_at", self.rows()[0])
        self.assertTrue(self.worktree.is_dir())


if __name__ == "__main__":
    unittest.main()
