"""close_lane ── a lane stops reading as open, and its worktree goes away.

Every test here builds a real repository with a real linked worktree, because
the three refusals this script exists for are all facts about git state that a
fixture dictionary cannot hold: a commit the target does not have, a dirty file,
and a receipt tree that must not count as either.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "harness" / "farm" / "close_lane.py"


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class LaneFixture(unittest.TestCase):
    """A real repository with a lane worktree; no tests of its own."""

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
        (self.base / "hooks").mkdir()
        self.git(self.repo, "config", "core.hooksPath", str(self.base / "hooks"))
        (self.repo / "README.md").write_text("base\n", encoding="utf-8")
        self.git(self.repo, "add", "README.md")
        self.git(self.repo, "commit", "-qm", "base")
        self.worktree = self.base / "lane-demo"
        self.git(self.repo, "worktree", "add", "-q", "-b", "lane/demo",
                 str(self.worktree))
        self.registry = self.repo / "contracts/lanes.jsonl"
        self.registry.parent.mkdir(parents=True)
        self.registry.write_text(json.dumps({
            "lane": "demo", "worktree": str(self.worktree),
            "contract": "contracts/demo.toml", "contract_sha256": "a" * 64,
            "base_commit": "b" * 40, "opened_at": "2026-09-30T00:00:00Z",
        }, sort_keys=True) + "\n", encoding="utf-8")
        self.contract = self.repo / "contracts/demo.toml"
        self.contract.write_text('lane = "demo"\n', encoding="utf-8")
        # close_lane.py removes the closed lane's Claude Code project; keep
        # every test away from this machine's real ~/.claude.
        self.claude = self.base / "claude-config"
        patcher = patch.dict("os.environ", {"CLAUDE_CONFIG_DIR": str(self.claude)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, repo: Path, *args: str) -> str:
        result = subprocess.run(("git", "-C", str(repo)) + args,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0,
                         f"git {' '.join(args)}: {result.stderr}")
        return result.stdout

    def run_close(self, *extra: str) -> int:
        # Ordinary close tests exercise legacy record-only behavior; abandon
        # must use a real close commit to preserve its recovery hashes.
        commit_option = [] if "--abandon" in extra else ["--no-commit"]
        return self.mod.main([
            "demo", "--repo", str(self.repo), "--registry", str(self.registry),
            "--now", "2026-10-01T12:00:00Z", *commit_option, *extra])

    def rows(self) -> list[dict]:
        return [json.loads(line) for line in
                self.registry.read_text(encoding="utf-8").splitlines() if line.strip()]

    def unlanded_commits(self) -> list[dict[str, str]]:
        commits = []
        for subject in ('first abandoned work', 'second work: "quoted" 日本語'):
            self.git(self.worktree, "commit", "--allow-empty", "-qm", subject)
            commits.insert(0, {
                "hash": self.git(self.worktree, "rev-parse", "HEAD").strip(),
                "subject": subject,
            })
        return commits

    def assert_abandon_refused(self, *extra: str) -> None:
        before = self.registry.read_bytes()
        tip = self.git(self.repo, "rev-parse", "lane/demo")
        self.assertEqual(self.run_close("--abandon", *extra), 1)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertTrue(self.worktree.is_dir())
        self.assertEqual(self.git(self.repo, "rev-parse", "lane/demo"), tip)


class CloseLaneTest(LaneFixture):
    def test_abandon_records_full_commits_and_deletes_only_lane(self) -> None:
        commits = self.unlanded_commits()
        original = self.rows()[0]
        self.git(self.repo, "branch", "unrelated")
        self.git(self.repo, "branch", "--set-upstream-to=main", "lane/demo")
        self.assertEqual(self.run_close("--abandon"), 0)
        row = self.rows()[0]
        self.assertEqual(row["abandoned"], commits)
        self.assertEqual(row["closed_at"], "2026-10-01T12:00:00Z")
        self.assertEqual({key: row[key] for key in original}, original)
        self.assertFalse(self.worktree.exists())
        self.assertNotIn("lane-demo", self.git(self.repo, "worktree", "list"))
        self.assertEqual(self.git(self.repo, "branch", "--format=%(refname:short)"),
                         "main\nunrelated\n")
        configured = subprocess.run(
            ("git", "-C", str(self.repo), "config", "--get", "branch.lane/demo.merge"),
            capture_output=True, text=True)
        self.assertEqual(configured.returncode, 1)
        for commit in commits:
            self.assertEqual(self.git(self.repo, "show", "-s", "--format=%s",
                                      commit["hash"]).strip(), commit["subject"])

    def test_abandon_prints_commits_before_deletion_when_record_close_fails(self) -> None:
        commits = self.unlanded_commits()
        before = self.registry.read_bytes()
        head = self.git(self.repo, "rev-parse", "HEAD")
        errors = io.StringIO()
        delete_branch = self.mod.delete_lane_branch

        def delete_after_output(*args):
            for commit in commits:
                self.assertIn(f"{commit['hash']} {commit['subject']}",
                              errors.getvalue())
            return delete_branch(*args)

        with redirect_stderr(errors), \
                patch.object(self.mod, "delete_lane_branch", side_effect=delete_after_output), \
                patch.object(self.mod, "record_close", side_effect=OSError("registry unwritable")), \
                self.assertRaisesRegex(OSError, "registry unwritable"):
            self.run_close("--abandon")
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertFalse(self.worktree.exists())
        self.assertEqual(self.git(self.repo, "branch", "--list", "lane/demo"), "")
        for commit in commits:
            self.assertIn(f"{commit['hash']} {commit['subject']}", errors.getvalue())

    def test_abandon_dirty_tracked_staged_and_untracked_files_refuse(self) -> None:
        self.unlanded_commits()
        (self.worktree / "README.md").write_text("edited\n", encoding="utf-8")
        self.assert_abandon_refused()
        self.git(self.worktree, "add", "README.md")
        self.assert_abandon_refused()
        self.git(self.worktree, "reset", "--hard", "HEAD")
        (self.worktree / "stray.md").write_text("stray\n", encoding="utf-8")
        self.assert_abandon_refused()

    def test_abandon_receipts_allow_worktree_removal(self) -> None:
        commits = self.unlanded_commits()
        receipts = self.worktree / "_dev/farm/receipts/demo"
        receipts.mkdir(parents=True)
        (receipts / "route.json").write_text("{}\n", encoding="utf-8")
        self.assertEqual(self.run_close("--abandon"), 0)
        self.assertFalse(self.worktree.exists())
        self.assertEqual(self.rows()[0]["abandoned"], commits)
        self.assertEqual(self.git(self.repo, "branch", "--list", "lane/demo"), "")

    def test_abandon_check_only_writes_nothing(self) -> None:
        self.unlanded_commits()
        before = self.registry.read_bytes()
        tip = self.git(self.repo, "rev-parse", "lane/demo")
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(self.run_close("--abandon", "--check-only"), 0)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertTrue(self.worktree.is_dir())
        self.assertEqual(self.git(self.repo, "rev-parse", "lane/demo"), tip)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        (self.worktree / "stray.md").write_text("stray\n", encoding="utf-8")
        self.assert_abandon_refused("--check-only")

    def test_abandon_incompatible_options_refuse_before_writing(self) -> None:
        self.unlanded_commits()
        before = self.registry.read_bytes()
        for option in ("--keep-worktree", "--commit-only", "--no-commit"):
            with self.subTest(option=option), self.assertRaises(SystemExit) as exc:
                self.run_close("--abandon", option)
            self.assertEqual(exc.exception.code, 2)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertTrue(self.worktree.is_dir())
        self.git(self.repo, "rev-parse", "lane/demo")

    def test_abandon_invalid_target_refuses(self) -> None:
        self.unlanded_commits()
        self.assert_abandon_refused("--target", "missing")

    def test_abandon_custom_target_records_only_missing_commits(self) -> None:
        commits = self.unlanded_commits()
        self.git(self.repo, "branch", "release", commits[1]["hash"])
        self.assertEqual(self.run_close("--abandon", "--target", "release"), 0)
        self.assertEqual(self.rows()[0]["abandoned"], commits[:1])
        self.assertEqual(self.git(self.repo, "branch", "--list", "lane/demo"), "")

    def test_abandon_without_missing_commits_refuses_without_writing(self) -> None:
        head = self.git(self.repo, "rev-parse", "HEAD")
        for extra in ((), ("--check-only",)):
            with self.subTest(extra=extra):
                errors = io.StringIO()
                with redirect_stderr(errors):
                    self.assert_abandon_refused(*extra)
                self.assertIn("without --abandon", errors.getvalue())
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        # The same refusal applies when only the branch remains.
        self.git(self.repo, "worktree", "remove", str(self.worktree))
        before = self.registry.read_bytes()
        tip = self.git(self.repo, "rev-parse", "lane/demo")
        self.assertEqual(self.run_close("--abandon"), 1)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(self.git(self.repo, "rev-parse", "lane/demo"), tip)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)

    def test_abandon_with_missing_worktree_still_records_and_deletes_branch(self) -> None:
        commits = self.unlanded_commits()
        self.git(self.repo, "worktree", "remove", str(self.worktree))
        self.assertEqual(self.run_close("--abandon"), 0)
        self.assertEqual(self.rows()[0]["abandoned"], commits)
        self.assertEqual(self.git(self.repo, "branch", "--list", "lane/demo"), "")

    def test_abandon_with_missing_branch_refuses_without_writing(self) -> None:
        self.git(self.repo, "worktree", "remove", str(self.worktree))
        self.git(self.repo, "branch", "-d", "lane/demo")
        before = self.registry.read_bytes()
        self.assertEqual(self.run_close("--abandon"), 1)
        self.assertEqual(self.registry.read_bytes(), before)

    def test_abandon_wrong_or_detached_worktree_branch_refuses(self) -> None:
        self.unlanded_commits()
        self.git(self.worktree, "checkout", "-qb", "unrelated")
        self.assert_abandon_refused()
        self.git(self.worktree, "checkout", "--detach", "-q")
        self.assert_abandon_refused()

    def test_abandon_does_not_delete_commits_added_after_removal(self) -> None:
        commits = self.unlanded_commits()
        before = self.registry.read_bytes()
        head = self.git(self.repo, "rev-parse", "HEAD")
        tree = self.git(self.repo, "rev-parse", "lane/demo^{tree}").strip()
        late = self.git(self.repo, "commit-tree", tree, "-p", commits[0]["hash"],
                        "-m", "late unrecorded work").strip()
        original_git = self.mod._git

        def race(repo, *args):
            result = original_git(repo, *args)
            if args[:2] == ("worktree", "remove") and result.returncode == 0:
                self.git(self.repo, "branch", "-f", "lane/demo", late)
            return result

        errors = io.StringIO()
        with patch.object(self.mod, "_git", side_effect=race), redirect_stderr(errors):
            self.assertEqual(self.run_close("--abandon"), 1)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertFalse(self.worktree.exists())
        self.assertIn("moved or deletion refused", errors.getvalue())
        self.assertEqual(self.git(self.repo, "rev-parse", "lane/demo").strip(), late)

    def test_abandon_branch_move_at_deletion_is_preserved_atomically(self) -> None:
        commits = self.unlanded_commits()
        before = self.registry.read_bytes()
        head = self.git(self.repo, "rev-parse", "HEAD")
        tree = self.git(self.repo, "rev-parse", "lane/demo^{tree}").strip()
        late = self.git(self.repo, "commit-tree", tree, "-p", commits[0]["hash"],
                        "-m", "last moment work").strip()
        original_git = self.mod._git

        def race(repo, *args):
            if args[:3] == ("update-ref", "--no-deref", "-d"):
                self.assertEqual(args[-1], commits[0]["hash"])
                self.git(self.repo, "branch", "-f", "lane/demo", late)
            return original_git(repo, *args)

        errors = io.StringIO()
        with patch.object(self.mod, "_git", side_effect=race), redirect_stderr(errors):
            self.assertEqual(self.run_close("--abandon"), 1)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertFalse(self.worktree.exists())
        self.assertIn("registry left open", errors.getvalue())
        self.assertEqual(self.git(self.repo, "rev-parse", "lane/demo").strip(), late)

    def test_abandon_branch_checked_out_elsewhere_after_removal_is_kept(self) -> None:
        self.unlanded_commits()
        before = self.registry.read_bytes()
        head = self.git(self.repo, "rev-parse", "HEAD")
        other_worktree = self.base / "other-worktree"
        original_git = self.mod._git

        def race(repo, *args):
            result = original_git(repo, *args)
            if args[:2] == ("worktree", "remove") and result.returncode == 0:
                self.git(self.repo, "worktree", "add", "-q", str(other_worktree),
                         "lane/demo")
            return result

        errors = io.StringIO()
        with patch.object(self.mod, "_git", side_effect=race), redirect_stderr(errors):
            self.assertEqual(self.run_close("--abandon"), 1)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertIn("registry left open", errors.getvalue())
        self.assertTrue(other_worktree.is_dir())
        self.git(self.repo, "rev-parse", "lane/demo")

    def test_abandon_worktree_removal_failure_leaves_registry_open(self) -> None:
        self.unlanded_commits()
        self.git(self.repo, "worktree", "lock", str(self.worktree))
        self.assert_abandon_refused()

    def test_abandon_record_survives_closing_another_lane(self) -> None:
        peer = {**self.rows()[0], "lane": "peer", "closed_at": "earlier",
                "abandoned": [{"hash": "c" * 40, "subject": "peer work"}]}
        with self.registry.open("a") as fh:
            fh.write(json.dumps(peer) + "\n")
        self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.rows()[1], peer)

    def test_unlanded_keep_worktree_still_refuses_without_abandon(self) -> None:
        self.unlanded_commits()
        self.assertEqual(self.run_close("--keep-worktree"), 1)
        self.assertNotIn("closed_at", self.rows()[0])
        self.assertNotIn("abandoned", self.rows()[0])
        self.assertTrue(self.worktree.is_dir())

    # -- the clean case -----------------------------------------------------

    def test_a_landed_lane_closes_and_its_worktree_is_removed(self) -> None:
        self.git(self.repo, "branch", "unrelated")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")
        self.assertFalse(self.worktree.exists())
        self.assertNotIn("lane-demo", self.git(self.repo, "worktree", "list"))
        self.assertEqual(self.git(self.repo, "branch", "--format=%(refname:short)"),
                         "main\nunrelated\n")
        self.assertIn("CLOSE-LANE-OK demo", output.getvalue())
        self.assertIn("branch deleted: lane/demo", output.getvalue())

    def close_after_removal(self, action) -> str:
        """Change real git state between removal and branch cleanup."""
        original_git = self.mod._git

        def git_with_action(repo, *args):
            result = original_git(repo, *args)
            if args[:2] == ("worktree", "remove") and result.returncode == 0:
                action()
            if args[:2] == ("branch", "-d"):
                self.assertIn("closed_at", self.rows()[0])
            return result

        output = io.StringIO()
        with patch.object(self.mod, "_git", side_effect=git_with_action):
            with redirect_stdout(output):
                self.assertEqual(self.run_close(), 0)
        self.assertFalse(self.worktree.exists())
        self.assertIn("closed_at", self.rows()[0])
        self.assertIn("CLOSE-LANE-OK demo", output.getvalue())
        return output.getvalue()

    def test_branch_moved_outside_target_after_removal_is_kept(self) -> None:
        base = self.git(self.repo, "rev-parse", "main").strip()
        tree = self.git(self.repo, "rev-parse", "main^{tree}").strip()
        unlanded = self.git(self.repo, "commit-tree", tree, "-p", base,
                            "-m", "unlanded").strip()
        # Even though -d would allow deletion against this upstream, the
        # explicit --target condition must still prevent it.
        self.git(self.repo, "branch", "upstream", unlanded)
        self.git(self.repo, "branch", "--set-upstream-to=upstream", "lane/demo")
        output = self.close_after_removal(
            lambda: self.git(self.repo, "branch", "-f", "lane/demo", unlanded))
        self.assertIn("branch kept: lane/demo (commits are not in main)", output)
        self.assertEqual(self.git(self.repo, "rev-parse", "lane/demo").strip(), unlanded)
        self.assertEqual(self.git(self.repo, "rev-parse", "upstream").strip(), unlanded)

    def test_branch_checked_out_elsewhere_after_removal_is_kept(self) -> None:
        other_worktree = self.base / "other-worktree"
        output = self.close_after_removal(lambda: self.git(
            self.repo, "worktree", "add", "-q", str(other_worktree), "lane/demo"))
        self.assertIn("branch kept: lane/demo", output)
        self.assertIn("other-worktree", output)
        self.assertTrue(other_worktree.is_dir())
        self.git(self.repo, "rev-parse", "lane/demo")

    def test_missing_branch_after_removal_does_not_fail_close(self) -> None:
        output = self.close_after_removal(
            lambda: self.git(self.repo, "branch", "-d", "lane/demo"))
        self.assertIn("branch kept: lane/demo (branch does not exist", output)

    def test_safe_delete_refusal_keeps_branch_even_when_in_target(self) -> None:
        self.git(self.repo, "branch", "upstream")
        self.git(self.worktree, "commit", "--allow-empty", "-qm", "landed")
        self.git(self.repo, "merge", "--ff-only", "lane/demo")
        self.git(self.repo, "branch", "--set-upstream-to=upstream", "lane/demo")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(self.run_close(), 0)
        self.assertIn("branch kept: lane/demo", output.getvalue())
        self.assertIn("not fully merged", output.getvalue())
        self.assertFalse(self.worktree.exists())
        self.assertIn("closed_at", self.rows()[0])
        self.git(self.repo, "rev-parse", "lane/demo")
        self.git(self.repo, "rev-parse", "upstream")

    def test_another_checked_out_branch_is_not_deleted(self) -> None:
        self.git(self.worktree, "checkout", "-qb", "unrelated")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(self.run_close(), 0)
        self.assertIn("branch kept: lane/demo (lane branch was not checked out)",
                      output.getvalue())
        self.git(self.repo, "rev-parse", "unrelated")
        self.git(self.repo, "rev-parse", "lane/demo")

    def test_branch_merged_into_custom_target_is_deleted(self) -> None:
        self.git(self.worktree, "commit", "--allow-empty", "-qm", "target work")
        self.git(self.repo, "branch", "release", "lane/demo")
        self.git(self.repo, "checkout", "-q", "release")
        self.assertEqual(self.run_close("--target", "release"), 0)
        self.assertEqual(self.git(self.repo, "branch", "--list", "lane/demo"), "")
        self.git(self.repo, "rev-parse", "main")
        self.git(self.repo, "rev-parse", "release")

    def test_keep_worktree_records_the_close_and_leaves_the_tree(self) -> None:
        self.assertEqual(self.run_close("--keep-worktree"), 0)
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")
        self.assertTrue(self.worktree.is_dir())
        self.git(self.repo, "rev-parse", "lane/demo")

    def test_check_only_writes_nothing(self) -> None:
        before = self.registry.read_text(encoding="utf-8")
        self.assertEqual(self.run_close("--check-only"), 0)
        self.assertEqual(self.registry.read_text(encoding="utf-8"), before)
        self.assertTrue(self.worktree.is_dir())
        self.git(self.repo, "rev-parse", "lane/demo")

    def test_a_missing_worktree_closes_the_registry_row_alone(self) -> None:
        self.git(self.repo, "worktree", "remove", str(self.worktree))
        self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")
        self.git(self.repo, "rev-parse", "lane/demo")

    # -- the three refusals -------------------------------------------------

    def test_an_unlanded_commit_refuses_the_close(self) -> None:
        """Removing the worktree would abandon it, and git would not say so."""
        (self.worktree / "work.md").write_text("lane work\n", encoding="utf-8")
        self.git(self.worktree, "add", "work.md")
        self.git(self.worktree, "commit", "-qm", "lane work")
        self.assertEqual(self.run_close(), 1)
        self.assertNotIn("closed_at", self.rows()[0])
        self.assertTrue(self.worktree.is_dir())
        self.git(self.repo, "rev-parse", "lane/demo")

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

    def test_external_registry_refusal_has_no_recovery_command(self) -> None:
        external = self.base / "external.jsonl"
        external.write_bytes(self.registry.read_bytes())
        self.registry = external
        self.assertEqual(self.run_close("--no-commit"), 0)
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close(), 2)
        self.assertEqual(errors.getvalue(),
                         "close-lane: lane 'demo' was already closed at "
                         "2026-10-01T12:00:00Z\n")

    def test_an_unregistered_lane_is_refused(self) -> None:
        self.assertEqual(self.mod.main([
            "ghost", "--repo", str(self.repo), "--registry", str(self.registry)]), 2)

    def test_a_target_that_does_not_exist_is_refused_rather_than_assumed_empty(self) -> None:
        self.assertEqual(self.run_close("--target", "no-such-branch"), 1)
        self.assertNotIn("closed_at", self.rows()[0])
        self.assertTrue(self.worktree.is_dir())


class CommitCloseLaneTest(CloseLaneTest):
    """Exercise commits in real repositories without inheriting machine hooks."""

    def setUp(self) -> None:
        super().setUp()
        self.hooks = self.base / "hooks"
        self.hooks.mkdir(exist_ok=True)
        self.git(self.repo, "config", "core.hooksPath", str(self.hooks))

    def run_close(self, *extra: str) -> int:
        return self.mod.main([
            "demo", "--repo", str(self.repo), "--registry", str(self.registry),
            "--now", "2026-10-01T12:00:00Z", *extra])

    def head_rows(self):
        return [json.loads(line) for line in self.git(
            self.repo, "show", "HEAD:contracts/lanes.jsonl").splitlines()]

    def track_open(self, contract=True):
        self.git(self.repo, "add", "contracts/lanes.jsonl")
        if contract:
            self.git(self.repo, "add", "contracts/demo.toml")
        self.git(self.repo, "commit", "-qm", "open lane")

    def hook(self, name, body):
        path = self.hooks / name
        path.write_text("#!/bin/sh\nset -e\n" + body, encoding="utf-8")
        path.chmod(0o755)

    def test_abandon_commit_names_every_hash_and_subject(self):
        self.track_open()
        commits = self.unlanded_commits()
        self.assertEqual(self.run_close("--abandon"), 0)
        self.assertEqual(self.head_rows()[0]["abandoned"], commits)
        message = self.git(self.repo, "log", "-1", "--format=%B")
        for commit in commits:
            self.assertIn(f"{commit['hash']} {commit['subject']}", message)
        self.assertEqual(self.git(self.repo, "diff", "--cached"), "")

    def test_abandon_failed_commit_recovers_metadata_and_message(self):
        self.track_open()
        commits = self.unlanded_commits()
        before = self.git(self.repo, "rev-parse", "HEAD")
        self.hook("pre-commit", "exit 1\n")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close("--abandon"), 1)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), before)
        self.assertFalse(self.worktree.exists())
        self.assertEqual(self.git(self.repo, "branch", "--list", "lane/demo"), "")
        self.assertEqual(self.rows()[0]["abandoned"], commits)
        self.assertIn("--commit-only", errors.getvalue())
        self.hook("pre-commit", "exit 0\n")
        self.assertEqual(self.run_close("--commit-only"), 0)
        self.assertEqual(self.head_rows()[0]["abandoned"], commits)
        message = self.git(self.repo, "log", "-1", "--format=%B")
        for commit in commits:
            self.assertIn(f"{commit['hash']} {commit['subject']}", message)
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(self.run_close("--commit-only"), 0)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)

    def test_abandon_no_commit_refuses_before_changes(self):
        self.track_open()
        self.unlanded_commits()
        head = self.git(self.repo, "rev-parse", "HEAD")
        before = self.registry.read_bytes()
        index = (self.repo / ".git/index").read_bytes()
        tip = self.git(self.repo, "rev-parse", "lane/demo")
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as exc:
            self.run_close("--abandon", "--no-commit")
        self.assertEqual(exc.exception.code, 2)
        self.assertIn("--no-commit", errors.getvalue())
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        self.assertTrue(self.worktree.is_dir())
        self.assertEqual(self.git(self.repo, "rev-parse", "lane/demo"), tip)

    def test_other_lanes_and_unrelated_staging_are_preserved(self):
        self.track_open()
        other = {**self.rows()[0], "lane": "other"}
        with self.registry.open("a") as fh:
            fh.write(json.dumps(other) + "\n")
        (self.repo / "README.md").write_text("staged peer work\n")
        self.git(self.repo, "add", "README.md")
        (self.repo / "README.md").write_text("unstaged peer work\n")
        before = self.git(self.repo, "ls-files", "-s", "README.md")
        self.assertEqual(self.run_close(), 0)
        self.assertEqual([r["lane"] for r in self.head_rows()], ["demo"])
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(self.git(self.repo, "diff", "--cached", "--",
                                  "contracts/lanes.jsonl", "contracts/demo.toml"), "")
        self.assertIn('"other"', self.git(self.repo, "diff", "--",
                                          "contracts/lanes.jsonl"))
        self.assertEqual(before, self.git(self.repo, "ls-files", "-s", "README.md"))
        self.assertEqual((self.repo / "README.md").read_text(), "unstaged peer work\n")
        self.assertEqual(self.git(self.repo, "show", "HEAD:README.md"), "base\n")

    def test_untracked_contract_and_registry_are_committed(self):
        other = {**self.rows()[0], "lane": "other"}
        with self.registry.open("a") as fh:
            fh.write(json.dumps(other) + "\n")
        self.assertEqual(self.run_close(), 0)
        self.assertEqual(len(self.head_rows()), 1)
        self.assertEqual(self.head_rows()[0]["closed_at"], "2026-10-01T12:00:00Z")
        self.assertEqual(self.git(self.repo, "show", "HEAD:contracts/demo.toml"),
                         self.contract.read_text())
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s").strip(),
                         "farm: close demo")
        self.assertEqual(self.git(self.repo, "diff", "--cached"), "")

    def test_changed_contract_is_committed(self):
        self.track_open()
        self.contract.write_text('lane = "demo"\n# changed\n')
        self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.git(self.repo, "show", "HEAD:contracts/demo.toml"),
                         self.contract.read_text())
        self.assertEqual(self.git(self.repo, "diff", "--cached"), "")

    def test_unchanged_contract_staging_is_not_reset(self):
        self.track_open()
        self.contract.write_text('lane = "demo"\n# staged peer change\n')
        self.git(self.repo, "add", "contracts/demo.toml")
        self.contract.write_text('lane = "demo"\n')
        before = self.git(self.repo, "ls-files", "-s", "contracts/demo.toml")
        self.assertEqual(self.run_close(), 0)
        self.assertEqual(before, self.git(self.repo, "ls-files", "-s", "contracts/demo.toml"))

    def test_concurrent_commit_retries_from_new_head(self):
        self.track_open()
        original = self.mod._commit_git
        raced = []
        def race(repo, env, *args, **kwargs):
            if args[0] == "update-ref" and not raced:
                # Build a concurrent tree independently, including a peer row.
                with tempfile.TemporaryDirectory() as tmp:
                    peer_env = {**env, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
                    old = original(repo, peer_env, "rev-parse", "HEAD").strip()
                    original(repo, peer_env, "read-tree", old)
                    peer = {**self.rows()[0], "lane": "peer"}
                    peer.pop("closed_at")
                    rows = original(repo, peer_env, "show", f"{old}:contracts/lanes.jsonl")
                    blob = original(repo, peer_env, "hash-object", "-w", "--stdin",
                                    input=rows + json.dumps(peer) + "\n").strip()
                    original(repo, peer_env, "update-index", "--cacheinfo", "100644", blob,
                             "contracts/lanes.jsonl")
                    tree = original(repo, peer_env, "write-tree").strip()
                    commit = original(repo, peer_env, "commit-tree", tree, "-p", old,
                                      "-m", "concurrent peer").strip()
                    self.git(repo, "update-ref", "refs/heads/main", commit, old)
                    raced.append(commit)
            return original(repo, env, *args, **kwargs)
        with patch.object(self.mod, "_commit_git", side_effect=race):
            self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD^").strip(), raced[0])
        self.assertEqual([r["lane"] for r in self.head_rows()], ["demo", "peer"])
        self.assertEqual(self.git(self.repo, "diff", "--cached"), "")

    def test_index_lock_warns_after_successful_commit(self):
        self.track_open()
        lock = self.repo / ".git/index.lock"
        lock.touch()
        errors = io.StringIO()
        before = self.git(self.repo, "rev-parse", "HEAD")
        with redirect_stderr(errors), patch.object(self.mod.time, "sleep") as sleep:
            self.assertEqual(self.run_close(), 0)
        self.assertNotEqual(before, self.git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(sleep.call_count, 10)
        self.assertIn("WARNING: commit succeeded", errors.getvalue())
        self.assertIn("reset -q HEAD -- contracts/lanes.jsonl", errors.getvalue())
        self.assertTrue(lock.exists())

    def test_index_sync_retries_until_lock_released(self):
        self.track_open()
        lock = self.repo / ".git/index.lock"
        lock.touch()
        with patch.object(self.mod.time, "sleep", side_effect=lambda _: lock.unlink()):
            self.assertEqual(self.run_close(), 0)
        self.assertEqual(self.git(self.repo, "diff", "--cached"), "")

    def test_no_commit_leaves_head_and_index_unchanged(self):
        self.track_open()
        head = self.git(self.repo, "rev-parse", "HEAD")
        index = (self.repo / ".git/index").read_bytes()
        self.assertEqual(self.run_close("--no-commit"), 0)
        self.assertEqual(head, self.git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(index, (self.repo / ".git/index").read_bytes())
        self.assertIn("closed_at", self.rows()[0])

    def test_detached_head_refused_before_removal(self):
        self.git(self.repo, "checkout", "--detach", "-q")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close(), 1)
        self.assertIn("detached HEAD", errors.getvalue())
        self.assertTrue(self.worktree.exists())
        self.assertNotIn("closed_at", self.rows()[0])

    def test_configured_commit_hooks_receive_private_index(self):
        self.track_open()
        self.hook("pre-commit", 'git diff --cached --name-only > pre.paths\n'
                  'printf "%s" "$GIT_INDEX_FILE" > private.index\n')
        self.hook("prepare-commit-msg", 'test "$2" = message\nprintf "prepared" > prepared\n')
        self.hook("commit-msg", 'grep -q "farm: close demo" "$1"\nprintf "checked" > checked\n')
        self.hook("post-commit", 'git rev-parse HEAD > post.head\n')
        self.hook("reference-transaction", 'printf "%s\\n" "$1" >> transactions\n')
        self.assertEqual(self.run_close(), 0)
        self.assertEqual((self.repo / "pre.paths").read_text(), "contracts/lanes.jsonl\n")
        self.assertNotEqual((self.repo / "private.index").read_text(), str(self.repo / ".git/index"))
        self.assertTrue((self.repo / "prepared").exists())
        self.assertTrue((self.repo / "checked").exists())
        self.assertEqual((self.repo / "post.head").read_text(),
                         self.git(self.repo, "rev-parse", "HEAD"))
        self.assertIn("prepared", (self.repo / "transactions").read_text())

    def test_pre_commit_refusal_does_not_commit(self):
        self.track_open(contract=False)
        other = {**self.rows()[0], "lane": "other"}
        with self.registry.open("a") as fh:
            fh.write(json.dumps(other) + "\n")
        before = self.git(self.repo, "rev-parse", "HEAD")
        self.hook("pre-commit", 'echo "fixture gate refused" >&2\nexit 1\n')
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close(), 1)
        self.assertEqual(before, self.git(self.repo, "rev-parse", "HEAD"))
        self.assertIn("fixture gate refused", errors.getvalue())
        command = errors.getvalue().split("After fixing the cause, run: ", 1)[1].strip()
        self.assertIn("demo", shlex.split(command))
        self.assertIn("--commit-only", shlex.split(command))
        self.assertFalse(self.worktree.exists())
        self.assertIn("closed_at", self.rows()[0])
        refusal = io.StringIO()
        with redirect_stderr(refusal):
            self.assertEqual(self.run_close(), 2)
        self.assertIn(command, refusal.getvalue())

        self.hook("pre-commit", "exit 0\n")
        registry = self.registry.read_bytes()
        branches = self.git(self.repo, "branch", "--format=%(refname:short)")
        result = subprocess.run(shlex.split(command), capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.registry.read_bytes(), registry)
        # Recovery only advances the current branch to commit the record.
        self.assertEqual(self.git(self.repo, "branch", "--format=%(refname:short)"),
                         branches)
        self.assertFalse(self.worktree.exists())
        self.assertEqual(self.head_rows(), [self.rows()[0]])
        self.assertEqual(self.git(self.repo, "show", "HEAD:contracts/demo.toml"),
                         self.contract.read_text())
        self.assertEqual(self.git(self.repo, "diff", "--cached", "--",
                                  "contracts/lanes.jsonl", "contracts/demo.toml"), "")
        self.assertIn('"other"', self.git(self.repo, "diff", "--",
                                          "contracts/lanes.jsonl"))
        refusal = io.StringIO()
        with redirect_stderr(refusal):
            self.assertEqual(self.run_close(), 2)
        self.assertEqual(refusal.getvalue(),
                         "close-lane: lane 'demo' was already closed at "
                         "2026-10-01T12:00:00Z\n")

    def test_recovery_of_missing_closed_row_keeps_live_worktree_and_branch(self):
        self.assertEqual(self.run_close("--no-commit", "--keep-worktree"), 0)
        registry = self.registry.read_bytes()
        branch = self.git(self.repo, "rev-parse", "lane/demo")
        refusal = io.StringIO()
        with redirect_stderr(refusal):
            self.assertEqual(self.run_close(), 2)
        self.assertIn("--commit-only", refusal.getvalue())
        self.assertEqual(self.run_close("--commit-only"), 0)
        self.assertEqual(self.registry.read_bytes(), registry)
        self.assertTrue(self.worktree.exists())
        self.assertEqual(self.git(self.repo, "rev-parse", "lane/demo"), branch)
        self.assertEqual(self.head_rows(), self.rows())

    def test_recovery_commits_missing_contract_with_row_already_in_head(self):
        self.track_open(contract=False)
        self.assertEqual(self.run_close("--no-commit", "--keep-worktree"), 0)
        self.git(self.repo, "add", "contracts/lanes.jsonl")
        self.git(self.repo, "commit", "-qm", "record close only")
        self.assertEqual(self.run_close("--commit-only"), 0)
        self.assertEqual(self.git(self.repo, "show", "HEAD:contracts/demo.toml"),
                         self.contract.read_text())
        self.assertEqual(self.git(self.repo, "diff", "--cached"), "")

    def test_recovery_already_committed_is_a_noop(self):
        self.track_open()
        self.assertEqual(self.run_close(), 0)
        head = self.git(self.repo, "rev-parse", "HEAD")
        registry = self.registry.read_bytes()
        index = (self.repo / ".git/index").read_bytes()
        for _ in range(2):
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(self.run_close("--commit-only"), 0)
            self.assertIn("already committed", output.getvalue())
            self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
            self.assertEqual(self.registry.read_bytes(), registry)
            self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        # A matching closed row alone must not suppress contract repairs.
        self.contract.write_text('lane = "demo"\n# recovery change\n')
        self.assertEqual(self.run_close("--commit-only"), 0)
        self.assertNotEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual(self.git(self.repo, "show", "HEAD:contracts/demo.toml"),
                         self.contract.read_text())
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.contract.chmod(0o755)
        self.assertEqual(self.run_close("--commit-only"), 0)
        self.assertNotEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertTrue(self.git(self.repo, "ls-tree", "HEAD", "--",
                                 "contracts/demo.toml").startswith("100755 "))

    def test_malformed_head_registry_does_not_crash_closed_refusal(self):
        self.registry.write_text("not json\n", encoding="utf-8")
        self.track_open()
        row = {
            "lane": "demo", "worktree": str(self.worktree),
            "contract": "contracts/demo.toml", "contract_sha256": "a" * 64,
            "base_commit": "b" * 40, "opened_at": "2026-09-30T00:00:00Z",
            "closed_at": "2026-10-01T12:00:00Z",
        }
        self.registry.write_text(json.dumps(row) + "\n", encoding="utf-8")
        result = subprocess.run([
            "python3", str(SCRIPT), "demo", "--repo", str(self.repo),
            "--registry", str(self.registry)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("was already closed at 2026-10-01T12:00:00Z", result.stderr)
        self.assertIn("--commit-only", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_recovery_refuses_open_lane_without_changes(self):
        self.track_open()
        head = self.git(self.repo, "rev-parse", "HEAD")
        registry = self.registry.read_bytes()
        index = (self.repo / ".git/index").read_bytes()
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close("--commit-only"), 2)
        self.assertIn("requires a closed row", errors.getvalue())
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual(self.registry.read_bytes(), registry)
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)
        self.assertTrue(self.worktree.exists())
        self.git(self.repo, "rev-parse", "lane/demo")

    def test_hook_cannot_stage_extra_paths(self):
        self.track_open()
        before = self.git(self.repo, "rev-parse", "HEAD")
        self.hook("pre-commit", 'echo "hook change" > README.md\ngit add README.md\n')
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close(), 1)
        self.assertEqual(before, self.git(self.repo, "rev-parse", "HEAD"))
        self.assertIn("hook changed the private index", errors.getvalue())


HERDR_OPS = ROOT / "skills" / "herdr-ops" / "scripts"


class CloseLaneClaudeProjectTest(LaneFixture):
    """Closing a lane removes that worktree's Claude Code project and nothing else.

    d-ah-20261015-144840; expected names come from Claude Code 2.1.301's own
    Z0 run under node, not from close_lane.py.
    """

    def project(self, name: str, cwd: Path | None = None) -> Path:
        directory = self.claude / "projects" / name
        directory.mkdir(parents=True)
        (self.claude / "sessions").mkdir(exist_ok=True)
        if cwd is not None:
            (directory / "s-1.jsonl").write_text(
                json.dumps({"type": "summary"}) + "\n"
                + json.dumps({"type": "user", "cwd": str(cwd), "sessionId": "s-1"}) + "\n",
                encoding="utf-8")
        return directory

    def mine(self) -> Path:
        return self.project(self.mod.claude_project_name(self.worktree), self.worktree)

    def test_names_match_claude_code_encoding(self) -> None:
        self.assertEqual(self.mod.claude_project_name(Path("/Users/x/harness/lane.a_b é😀")),
                         "-Users-x-harness-lane-a-b----")
        self.assertEqual(
            self.mod.claude_project_name(Path("/Users/x/" + "long-segment/" * 20 + "lane-demo")),
            "-Users-x" + "-long-segment" * 14 + "-long-segm-sih9qv")

    def test_landed_close_removes_only_the_lane_project(self) -> None:
        mine = self.mine()
        name = mine.name
        others = [self.project(name + "-2", Path(str(self.worktree) + "-2")),
                  self.project(name + "x", Path(str(self.worktree) + "x")),
                  self.project(name[:-1], self.worktree.parent / self.worktree.name[:-1]),
                  self.project("-srv-owner-harness", Path("/srv/owner/harness"))]
        self.assertEqual(self.run_close(), 0)
        self.assertFalse(mine.exists())
        for other in others:
            self.assertTrue((other / "s-1.jsonl").is_file(), other)

    def test_abandoned_close_removes_the_lane_project(self) -> None:
        self.unlanded_commits()
        mine = self.mine()
        other = self.project(mine.name + "-other", Path(str(self.worktree) + "-other"))
        self.assertEqual(self.run_close("--abandon"), 0)
        self.assertFalse(mine.exists())
        self.assertTrue(other.is_dir())

    def session(self, pid: int, data: dict | None = None) -> Path:
        sessions = self.claude / "sessions"
        sessions.mkdir(parents=True, exist_ok=True)
        record = sessions / f"{pid}.json"
        if data is None:
            data = {"pid": pid, "sessionId": "live", "cwd": str(self.worktree)}
        record.write_text(json.dumps(data), encoding="utf-8")
        return record

    def claude_process(self, seconds: float = 60) -> subprocess.Popen:
        """A live process whose argv names claude, as Claude Code's does."""
        process = subprocess.Popen([sys.executable, "-c", "import sys, time; "
                                    "time.sleep(float(sys.argv[1]))", str(seconds), "claude"])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def test_a_live_session_keeps_the_project_and_the_close_says_so(self) -> None:
        mine = self.mine()
        worker = self.claude_process()
        record = self.session(worker.pid)
        errors = io.StringIO()
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0), redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        self.assertTrue((mine / "s-1.jsonl").is_file())
        self.assertIn(f"Claude project kept: {mine} (live session pid={worker.pid}",
                      errors.getvalue())
        self.assertEqual(self.rows()[0]["closed_at"], "2026-10-01T12:00:00Z")
        self.assertFalse(self.worktree.exists())

    def test_a_kept_project_names_the_command_that_removes_it_later(self) -> None:
        # Rerunning the close refuses a closed lane, so the report must name
        # a command that removes the kept project once its session ends.
        mine = self.mine()
        record = self.session(self.claude_process().pid)
        errors = io.StringIO()
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0), redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        retry = errors.getvalue().split("once the cause is gone, run: ")[1].splitlines()[0]
        argv = shlex.split(retry)
        self.assertEqual(argv[-1], "--claude-project-only")
        record.unlink()
        self.assertEqual(self.mod.main(argv[2:]), 0)
        self.assertFalse(mine.exists())

    def test_a_worker_still_exiting_is_waited_for(self) -> None:
        # Closing the lane has just closed this worker's tab; its process ends
        # a moment later, and the close must not report a spurious keep.
        mine = self.mine()
        worker = self.claude_process(1)
        record = self.session(worker.pid)
        reaper = threading.Thread(target=lambda: (worker.wait(), record.unlink()))
        reaper.start()
        self.addCleanup(reaper.join)
        self.assertEqual(self.run_close(), 0)
        self.assertFalse(mine.exists())

    def test_an_impossible_session_pid_is_not_a_live_session(self) -> None:
        # No Claude Code process runs as pid 0 or 1 or beyond the pid range,
        # so a stray record with such a name must not keep every lane's
        # project on every close and retry.
        for pid in (0, 1, 2 ** 80):
            mine = self.mine()
            self.session(pid)
            self.assertEqual(self.mod.close_claude_project(self.worktree), "", pid)
            self.assertFalse(mine.exists())

    def test_a_worktree_reached_through_a_symlink_uses_its_physical_path(self) -> None:
        # Claude Code names a project from its physical cwd (getcwd), so a
        # registry path through a symlink must resolve before encoding.
        mine = self.mine()
        link = self.base / "link"
        link.symlink_to(self.base)
        self.assertEqual(self.mod.close_claude_project(link / self.worktree.name), "")
        self.assertFalse(mine.exists())

    def test_a_kept_project_lets_a_landing_finish(self) -> None:
        # integrate.py treats a nonzero close as unfinished and tells the user
        # to rerun close_lane.py, which refuses a closed lane; the kept project
        # is reported with its own retry instead.
        mine = self.mine()
        self.session(self.claude_process().pid)
        errors = io.StringIO()
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0), redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        self.assertTrue(mine.is_dir())
        self.assertIn("--claude-project-only", errors.getvalue())

    def test_a_run_kept_for_a_working_worker_keeps_the_project(self) -> None:
        # The kept run's worker may still be writing its transcript, whatever
        # its sessions record says; the close keeps the project and names
        # the retry.
        mine = self.mine()
        errors = io.StringIO()
        with patch.object(self.mod, "close_herdr_runs",
                          return_value="herdr runs tied to the lane were kept: working"), \
                redirect_stderr(errors):
            self.assertEqual(self.run_close(), 1)
        self.assertTrue((mine / "s-1.jsonl").is_file())
        self.assertIn(f"Claude project kept: {mine} (herdr runs tied to the lane were kept)",
                      errors.getvalue())
        self.assertIn("--claude-project-only", errors.getvalue())

    def test_a_keep_worktree_close_removes_the_lane_project(self) -> None:
        # The decision removes the project when a lane closes; --keep-worktree
        # still closes it, and a session live in that worktree keeps it.
        mine = self.mine()
        self.assertEqual(self.run_close("--keep-worktree"), 0)
        self.assertTrue(self.worktree.is_dir())
        self.assertFalse(mine.exists())

    def test_an_unrelated_session_record_in_another_shape_does_not_keep_it(self) -> None:
        mine = self.mine()
        self.session(self.claude_process().pid, {"version": 9, "where": "/srv/other"})
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_session_record_in_another_shape_naming_the_lane_keeps_it(self) -> None:
        mine = self.mine()
        self.session(self.claude_process().pid, {"workingDirectory": str(self.worktree)})
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0):
            self.assertIn("live session", self.mod.close_claude_project(self.worktree))
        self.assertTrue(mine.is_dir())

    def test_a_missing_sessions_directory_keeps_the_project(self) -> None:
        # Without sessions/ no live session can be ruled out, so a build that
        # does not write it must not have its live worker's project removed.
        mine = self.mine()
        (self.claude / "sessions").rmdir()
        problem = self.mod.close_claude_project(self.worktree)
        self.assertIn("cannot establish session liveness", problem)
        self.assertTrue((mine / "s-1.jsonl").is_file())

    def test_a_reused_pid_that_is_not_claude_does_not_keep_the_project(self) -> None:
        mine = self.mine()
        other = subprocess.Popen(["sleep", "60"])
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        self.session(other.pid)
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_transcript_without_a_cwd_does_not_keep_the_project(self) -> None:
        mine = self.mine()
        (mine / "s-2.jsonl").write_text(json.dumps({"type": "summary"}) + "\n",
                                        encoding="utf-8")
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_project_whose_transcripts_name_no_cwd_is_kept(self) -> None:
        # lane.demo and lane-demo share one directory; a summary-only
        # transcript there may be the other cwd's, and nothing ties it here.
        mine = self.project(self.mod.claude_project_name(self.worktree))
        (mine / "s-2.jsonl").write_text(json.dumps({"type": "summary"}) + "\n",
                                        encoding="utf-8")
        self.assertIn("cannot establish project ownership",
                      self.mod.close_claude_project(self.worktree))
        self.assertTrue((mine / "s-2.jsonl").is_file())

    def test_an_empty_project_directory_is_removed(self) -> None:
        # A directory holding no file holds no one's record, so removing it
        # touches nothing another cwd keeps; a worker that died before
        # writing anything leaves exactly this.
        mine = self.project(self.mod.claude_project_name(self.worktree))
        (mine / "s-1").mkdir()
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_project_with_no_session_record_is_kept(self) -> None:
        # Nothing here ties the directory to this worktree; the lossy slug
        # may share it with another cwd, as with a summary-only transcript.
        mine = self.project(self.mod.claude_project_name(self.worktree))
        (mine / "memory").mkdir()
        (mine / "memory" / "notes.md").write_text("kept\n", encoding="utf-8")
        self.assertIn("cannot establish project ownership",
                      self.mod.close_claude_project(self.worktree))
        self.assertTrue((mine / "memory" / "notes.md").is_file())

    def nested(self, project: Path, session: str, cwd: Path) -> Path:
        record = project / session / "subagents" / "agent-1.jsonl"
        record.parent.mkdir(parents=True)
        record.write_text(json.dumps({"type": "user", "cwd": str(cwd),
                                      "sessionId": session}) + "\n", encoding="utf-8")
        return record

    def test_a_nested_record_for_another_cwd_keeps_the_project(self) -> None:
        mine = self.mine()
        record = self.nested(mine, "s-2", self.base / "lane.demo")
        self.assertIn("another cwd owns", self.mod.close_claude_project(self.worktree))
        self.assertTrue(record.is_file())

    def test_a_nested_record_from_inside_the_worktree_is_owned(self) -> None:
        # A worker that cd's into its own worktree's subdirectory and starts a
        # subagent writes a record whose cwd is that subdirectory.
        mine = self.mine()
        self.nested(mine, "s-2", self.worktree / "sub")
        self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_a_malformed_record_keeps_the_project_without_a_retry(self) -> None:
        # The record on disk never changes, so a retry could never remove it.
        mine = self.mine()
        (mine / "s-3.jsonl").write_text(
            "{not json\n" + json.dumps({"cwd": str(self.worktree)}) + "\n",
            encoding="utf-8")
        problem = self.mod.close_claude_project(self.worktree, "retry-command")
        self.assertIn("cannot establish project ownership", problem)
        self.assertNotIn("retry-command", problem)
        self.assertTrue((mine / "s-3.jsonl").is_file())

    def test_a_nested_record_of_a_live_session_keeps_the_project(self) -> None:
        mine = self.mine()
        record = self.nested(mine, "s-2", self.worktree)
        self.session(self.claude_process().pid, {"sessionId": "s-2", "cwd": "/srv/other"})
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0):
            self.assertIn("live session", self.mod.close_claude_project(self.worktree))
        self.assertTrue(record.is_file())

    def test_a_subdirectory_holding_no_record_is_not_a_session_id(self) -> None:
        # memory/ holds no session record, so a live session of another cwd
        # whose record carries that word is not this lane's.
        mine = self.mine()
        (mine / "memory").mkdir()
        (mine / "memory" / "notes.md").write_text("kept\n", encoding="utf-8")
        self.session(self.claude_process().pid, {"sessionId": "memory", "cwd": "/srv/other"})
        with patch.object(self.mod, "CLAUDE_EXIT_GRACE", 0.0):
            self.assertEqual(self.mod.close_claude_project(self.worktree), "")
        self.assertFalse(mine.exists())

    def test_the_retry_keeps_the_project_while_herdr_runs_are_kept(self) -> None:
        # The close kept the project with a run whose worker was working; the
        # retry rechecks those runs instead of trusting the sessions record.
        mine = self.mine()
        kept = "herdr runs tied to the lane were kept: working"
        retry = ["demo", "--repo", str(self.repo), "--registry", str(self.registry),
                 "--claude-project-only"]
        errors = io.StringIO()
        with patch.object(self.mod, "close_herdr_runs", return_value=kept), \
                redirect_stderr(errors):
            self.assertEqual(self.run_close(), 1)
            self.assertEqual(self.mod.main(retry), 1)
        self.assertTrue((mine / "s-1.jsonl").is_file())
        self.assertEqual(errors.getvalue().count(
            f"Claude project kept: {mine} (herdr runs tied to the lane were kept)"), 2)
        self.assertEqual(self.mod.main(retry), 0)
        self.assertFalse(mine.exists())

    def long_worktree(self) -> Path:
        long = self.base / ("long-segment-" * 16) / "lane-demo"
        long.mkdir(parents=True)
        return long

    def test_a_long_path_project_under_another_hash_is_removed(self) -> None:
        # The native Bun build hashes a long path with Bun.hash, not the JS
        # string hash, so its directory has the same slug and another suffix.
        long = self.long_worktree()
        name = self.mod.claude_project_name(long)
        bun = self.project(name[:201] + "zz9bun", long)
        self.assertEqual(self.mod.close_claude_project(long), "")
        self.assertFalse(bun.exists())

    def test_a_long_path_project_another_cwd_owns_is_untouched(self) -> None:
        long = self.long_worktree()
        name = self.mod.claude_project_name(long)
        other = self.project(name[:201] + "zz9bun", long.parent / "lane.demo")
        empty = self.project(name[:201] + "abc")
        self.assertEqual(self.mod.close_claude_project(long), "")
        self.assertTrue((other / "s-1.jsonl").is_file())
        self.assertTrue(empty.is_dir())

    def test_a_project_another_cwd_owns_is_kept(self) -> None:
        # lane.demo and lane-demo encode to one name; the transcript tells them apart.
        shared = self.project(self.mod.claude_project_name(self.worktree),
                              self.base / "lane.demo")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        self.assertTrue((shared / "s-1.jsonl").is_file())
        self.assertIn("another cwd owns", errors.getvalue())

    def test_an_ownership_keep_names_no_retry(self) -> None:
        # Ownership never changes on its own, so the --claude-project-only
        # retry could never remove these; the report must not point to it.
        shared = self.project(self.mod.claude_project_name(self.worktree),
                              self.base / "lane.demo")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.run_close(), 0)
        self.assertIn("another cwd owns", errors.getvalue())
        self.assertNotIn("once the cause is gone", errors.getvalue())
        self.assertIn("a retry will not remove it", errors.getvalue())
        (shared / "s-1.jsonl").write_text(json.dumps({"type": "summary"}) + "\n",
                                          encoding="utf-8")
        problem = self.mod.close_claude_project(self.worktree, "retry-command")
        self.assertIn("cannot establish project ownership", problem)
        self.assertNotIn("retry-command", problem)


def tab_list(tab_ids: list[str]) -> str:
    return json.dumps({"id": "cli:tab:list", "result": {"type": "tab_list", "tabs": [
        {"tab_id": t, "workspace_id": "w8T", "label": t, "number": i + 1, "pane_count": 1,
         "focused": False, "agent_status": "idle"} for i, t in enumerate(tab_ids)]}}) + "\n"


class CloseLaneHerdrRunsTest(unittest.TestCase):
    """Closing a lane closes its runs' worker tabs and removes their scratch.

    herdr is herdr-ops' fake (tests/fake_core.py) run as the executable, and
    every run sits in a throwaway directory listed in the throwaway
    repository's own lane index, the way spawn.py lists it.
    """

    def setUp(self) -> None:
        self.mod = load_module(SCRIPT, "farm_close_lane")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / "repo"
        self.worktree = self.base / "lane-demo"
        for args in (("init", "-q", "-b", "main", str(self.repo)),
                     ("-C", str(self.repo), "commit", "-q", "--allow-empty", "-m", "base"),
                     ("-C", str(self.repo), "worktree", "add", "-q", "-b", "lane/demo",
                      str(self.worktree))):
            subprocess.run(("git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                            "-c", "core.hooksPath=/dev/null", *args), check=True)
        self.registry = self.repo / "contracts/lanes.jsonl"
        self.registry.parent.mkdir()
        self.registry.write_text(json.dumps({
            "lane": "demo", "worktree": str(self.worktree), "contract": "contracts/demo.toml",
            "contract_sha256": "a" * 64, "base_commit": "b" * 40,
            "opened_at": "2026-09-30T00:00:00Z"}) + "\n", encoding="utf-8")
        sys.path.insert(0, str(HERDR_OPS))
        self.addCleanup(sys.path.remove, str(HERDR_OPS))
        import scratch
        self.scratch = scratch
        self.fake = self.base / "fake"
        self.fake.mkdir()
        herdr = self.fake / "herdr"
        herdr.write_text(f"#!{sys.executable}\nimport os, sys\nsys.path.insert(0, "
                         f"{str(HERDR_OPS / 'tests')!r})\nimport fake_core\nsys.exit(fake_core.main("
                         "sys.argv[1:], os.environ, sys.stdout, sys.stderr))\n", encoding="utf-8")
        herdr.chmod(0o755)
        (self.fake / "calls.log").write_text("")
        env = {"HERDR_BIN_PATH": str(herdr), "FAKE_HERDR_SCRIPT": str(self.fake / "script.json"),
               "FAKE_HERDR_LOG": str(self.fake / "calls.log"), "HERDR_TAB_ID": "w8T:t1",
               "HERDR_OPS_RUNS_ROOT": str(self.base / "runs"),
               "CLAUDE_CONFIG_DIR": str(self.base / "claude-config")}
        patcher = patch.dict("os.environ", env)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_for(self, name: str, tab: str, lane: str) -> tuple[Path, Path]:
        directory = self.base / "runs" / name
        attempt = directory / "w1-a"
        (attempt / "scratch" / "clone").mkdir(parents=True)
        (attempt / "scratch" / "clone" / "big.bin").write_text("x" * 4096)
        (attempt / "brief.txt").write_text("brief\n")
        report = attempt / "report.md"
        report.write_text("done\n")
        (attempt / "report.md.status").write_text("paused: tests until done\n")
        outside = self.base / f"tmp-{name}"
        outside.mkdir()
        (attempt / "report.md.scratch").write_text(f"{outside}\n")
        tied = {"name": lane, "repo": str(self.repo)}
        ledger = directory / "ledger.json"
        ledger.write_text(json.dumps({"run_id": name, "workspace": "w8T", "created": [{
            "tab_id": tab, "pane_id": tab.replace(":t", ":p"), "name": "w1", "attempt_id": "a",
            "report": str(report), "status_file": f"{report}.status", "lane": tied}]}))
        (directory / "trace.jsonl").write_text("{}\n")
        (directory / "events.jsonl").write_text("")
        self.scratch.record_lane_run(tied, str(ledger))
        return directory, outside

    def calls(self) -> list[list[str]]:
        return [json.loads(line) for line in
                (self.fake / "calls.log").read_text().splitlines() if line.strip()]

    def test_closing_a_lane_closes_its_worker_tabs_and_removes_their_scratch(self) -> None:
        mine, mine_tmp = self.run_for("mine", "w8T:tA", "demo")
        other, other_tmp = self.run_for("other", "w8T:tB", "other")
        (self.fake / "script.json").write_text(json.dumps([
            {"match": ["tab", "list", "--workspace", "w8T"],
             "stdout": tab_list(["w8T:t1", "w8T:tA", "w8T:tB"])},
            {"match": ["tab", "close", "w8T:tA"],
             "stdout": json.dumps({"id": "cli:tab:close", "result": {"type": "ok"}}) + "\n"},
            {"match": ["tab", "list", "--workspace", "w8T"],
             "stdout": tab_list(["w8T:t1", "w8T:tB"])}]))
        self.assertEqual(self.mod.main(["demo", "--repo", str(self.repo), "--registry",
                                        str(self.registry), "--no-commit"]), 0)

        self.assertEqual([c for c in self.calls() if c[:2] == ["tab", "close"]],
                         [["tab", "close", "w8T:tA"]])
        self.assertFalse((mine / "w1-a" / "scratch").exists())
        self.assertFalse((mine / "w1-a" / "brief.txt").exists())
        self.assertFalse(mine_tmp.exists())
        for kept in ("ledger.json", "trace.jsonl", "events.jsonl", "w1-a/report.md",
                     "w1-a/report.md.status"):
            self.assertTrue((mine / kept).is_file(), kept)
        self.assertIn("scratch_removed_at", json.loads((mine / "ledger.json").read_text()))
        self.assertTrue((other / "w1-a" / "scratch" / "clone" / "big.bin").is_file())
        self.assertTrue(other_tmp.is_dir())
        self.assertFalse(self.worktree.exists())

    def test_a_run_with_an_open_question_is_kept_and_the_close_says_so(self) -> None:
        mine, mine_tmp = self.run_for("mine", "w8T:tA", "demo")
        (mine / "w1-a" / "report.md.status").write_text("needs-decision: which?\n")
        (self.fake / "script.json").write_text("[]")
        errors = io.StringIO()
        with redirect_stderr(errors):
            self.assertEqual(self.mod.main(["demo", "--repo", str(self.repo), "--registry",
                                            str(self.registry), "--no-commit"]), 1)
        self.assertIn("runs_kept", errors.getvalue())
        self.assertIn("closed_at", self.registry.read_text())
        self.assertEqual(self.calls(), [])
        self.assertTrue((mine / "w1-a" / "scratch" / "clone" / "big.bin").is_file())
        self.assertTrue(mine_tmp.is_dir())

    def test_a_working_worker_keeps_the_whole_run_before_any_tab_is_closed(self) -> None:
        mine, mine_tmp = self.run_for("mine", "w8T:tA", "demo")
        ledger_path = mine / "ledger.json"
        ledger = json.loads(ledger_path.read_text())
        ledger["created"].append({**ledger["created"][0], "name": "w2", "attempt_id": "b",
                                  "tab_id": "w8T:tB", "pane_id": "w8T:pB"})
        ledger_path.write_text(json.dumps(ledger))
        before = {str(p): p.read_bytes() for p in mine.rglob("*") if p.is_file()}
        listing = json.loads(tab_list(["w8T:t1", "w8T:tA", "w8T:tB"]))
        listing["result"]["tabs"][-1]["agent_status"] = "working"
        (self.fake / "script.json").write_text(json.dumps([
            {"match": ["tab", "list"], "stdout": json.dumps(listing)},
            {"match": ["tab", "close"], "count": 2,
             "stdout": json.dumps({"result": {"type": "ok"}})},
            {"match": ["tab", "list"], "stdout": tab_list(["w8T:t1"])}]))
        errors = io.StringIO()
        with redirect_stderr(errors):
            code = self.mod.main(["demo", "--repo", str(self.repo), "--no-commit"])
        self.assertEqual([c for c in self.calls() if c[:2] == ["tab", "close"]], [])
        self.assertEqual(code, 1)
        self.assertIn("working", errors.getvalue())
        self.assertIn("w8T:tB", errors.getvalue())
        self.assertEqual({str(p): p.read_bytes() for p in mine.rglob("*") if p.is_file()}, before)
        self.assertTrue(mine_tmp.is_dir())

    def test_close_from_the_lane_it_removes_uses_cleanup_outside_that_lane(self) -> None:
        # Both checkouts hold the code, as after a landing. Only temporary
        # repositories are changed or removed by this regression.
        for relative in ("harness/farm", "skills/herdr-ops/scripts"):
            shutil.copytree(ROOT / relative, self.repo / relative,
                            ignore=shutil.ignore_patterns("__pycache__", "tests"))
        for args in (("add", "--", "harness/farm", "skills/herdr-ops/scripts"),
                     ("commit", "-qm", "install cleanup")):
            subprocess.run(("git", "-C", str(self.repo), "-c", "user.name=t",
                            "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null",
                            *args), check=True)
        subprocess.run(("git", "-C", str(self.worktree), "reset", "--hard", "main"),
                       check=True, capture_output=True)
        mine, mine_tmp = self.run_for("mine", "w8T:tA", "demo")
        (self.fake / "script.json").write_text(json.dumps([
            {"match": ["tab", "list"], "stdout": tab_list(["w8T:tA"])},
            {"match": ["tab", "close", "w8T:tA"],
             "stdout": json.dumps({"result": {"type": "ok"}})},
            {"match": ["tab", "list"], "stdout": tab_list([])}]))
        script = self.worktree / "harness/farm/close_lane.py"
        result = subprocess.run((sys.executable, "-B", str(script), "demo", "--repo", str(self.repo),
                                 "--no-commit"), cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(script.exists())
        self.assertEqual([c for c in self.calls() if c[:2] == ["tab", "close"]],
                         [["tab", "close", "w8T:tA"]])
        self.assertFalse((mine / "w1-a/scratch").exists())
        self.assertFalse(mine_tmp.exists())
        self.assertTrue((mine / "w1-a/report.md").is_file())


if __name__ == "__main__":
    unittest.main()
