"""Writing workers: spawn --write, cleanup's review, worktrees.py.

Every test runs against a throwaway git repository and the fake herdr; the
real herdr and every real repository are untouched. Hooks are switched off
for the throwaway repositories so a machine-wide hooksPath does not judge
their commits.
"""
import contextlib
import json
import os
import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import fake_herdr as F

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@users.noreply.github.com",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@users.noreply.github.com",
    "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": "/dev/null",
}


def git(cwd, *args):
    env = {**os.environ, **GIT_ENV}
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True, env=env).stdout


def make_repo(base: Path, gitignore="data/\n.env\n.venv/\n", farm=False, marker=False) -> Path:
    repo = base / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / ".gitignore").write_text(gitignore)
    (repo / "src.txt").write_text("one\n")
    (repo / "data" / "raw").mkdir(parents=True)
    (repo / "data" / "raw" / "in.csv").write_text("precious\n")
    (repo / ".env").write_text("SECRET=1\n")
    if marker:
        (repo / "data" / "README.md").write_text("marker\n")
        git(repo, "add", "-f", "data/README.md")
    if farm:
        (repo / "contracts").mkdir()
        (repo / "contracts" / "lanes.jsonl").write_text("")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    return repo


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ho-wt-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.wtroot = self.tmp / "wt"
        self.ledger = str(self.tmp / "ledger.json")

    def _fake(self, entries):
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        return fake

    def env(self, fake):
        return {**fake.env(HERDR_OPS_WORKTREE_ROOT=str(self.wtroot)), **GIT_ENV}

    def spawn(self, fake, cwd, extra=()):
        return F.call("spawn.py", ["--kind", "claude", "--model", "m", "--name", "w1", "--created-file", self.ledger,
                                  "--cwd", str(cwd), *extra], self.env(fake))

    def ok_fake(self):
        return self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
        ])

    def led(self):
        with open(self.ledger, encoding="utf-8") as fh:
            return json.load(fh)


class SpawnWriteTests(Base):
    def test_write_cuts_worktree_and_links_inputs(self):
        repo = make_repo(self.tmp)
        fake = self.ok_fake()
        code, out, _, err = self.spawn(fake, repo, ["--write"])
        self.assertEqual(code, 0, (out, err))
        w = out["result"]["writer"]
        wt = Path(w["worktree"])
        self.assertTrue(str(wt).startswith(str(self.wtroot)))
        self.assertTrue(w["branch"].startswith("deleg/w1-"))
        self.assertEqual(w["base_commit"], git(repo, "rev-parse", "HEAD").strip())
        self.assertEqual(sorted(w["linked"]), [".env", "data/raw"])
        self.assertTrue((wt / "data").is_dir() and not (wt / "data").is_symlink())
        self.assertEqual((wt / "data" / "raw" / "in.csv").read_text(), "precious\n")
        self.assertEqual(git(wt, "status", "--porcelain", "--untracked-files=all"), "")
        tab = [c for c in fake.calls() if c[:2] == ["tab", "create"]][0]
        self.assertEqual(tab[tab.index("--cwd") + 1], str(wt))
        entry = self.led()["created"][0]
        self.assertTrue(entry["write"])
        self.assertEqual(entry["writer"]["branch"], w["branch"])

    def test_vanished_start_keeps_writer_worktree_without_hidden_replacement(self):
        from tests.test_spawn import SpawnTests
        repo = make_repo(self.tmp)
        fake = self._fake(SpawnTests()._gone_start_entries())
        # spawn.py's own start loop runs only with --start-now (d-ah-20261009-120938).
        code, out, _, _ = self.spawn(fake, repo, ["--write", "--start-now"])
        self.assertEqual(code, 1, out)
        ledger = self.led()
        entry, = ledger["created"]
        self.assertEqual(entry["spawn_state"], "failed")
        self.assertTrue(Path(entry["writer"]["worktree"]).exists())
        self.assertEqual(entry["writer"]["base_commit"], git(repo, "rev-parse", "HEAD").strip())
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["tab", "create"]]), 1)
        self.assertEqual(git(repo, "worktree", "list").count("\n"), 2)
        self.assertEqual(len(git(repo, "branch", "--list", "deleg/*").splitlines()), 1)

    def test_reader_records_original_tree(self):
        repo = make_repo(self.tmp)
        fake = self.ok_fake()
        code, out, _, _ = self.spawn(fake, repo)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.led()["created"][0]["status_before"], [])
        self.assertEqual(git(repo, "worktree", "list").count("\n"), 1)

    def test_tracked_marker_stays_and_children_link(self):
        repo = make_repo(self.tmp, marker=True)
        code, out, _, _ = self.spawn(self.ok_fake(), repo, ["--write"])
        self.assertEqual(code, 0, out)
        wt = Path(out["result"]["writer"]["worktree"])
        self.assertFalse((wt / "data" / "README.md").is_symlink())
        self.assertTrue((wt / "data" / "raw").is_symlink())
        self.assertEqual(git(wt, "status", "--porcelain", "--untracked-files=all"), "")

    def test_allowlist_gitignore(self):
        repo = make_repo(self.tmp, gitignore="/*\n!/.gitignore\n!/src.txt\n")
        code, out, _, _ = self.spawn(self.ok_fake(), repo, ["--write"])
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(out["result"]["writer"]["linked"]), [".env", "data/raw"])

    def test_not_ignored_is_not_linked(self):
        repo = make_repo(self.tmp, gitignore="data/\n")
        code, out, _, _ = self.spawn(self.ok_fake(), repo, ["--write"])
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["writer"]["linked"], ["data/raw"])
        self.assertIn({"path": ".env", "reason": "not ignored in the main tree"}, out["result"]["writer"]["skipped"])

    def test_write_outside_git_refused_before_herdr(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        fake = self._fake([])
        code, out, _, _ = self.spawn(fake, plain, ["--write"])
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "not_git")
        self.assertEqual(fake.calls(), [])
        self.assertFalse(os.path.exists(self.ledger))

    def test_farm_needs_lane(self):
        repo = make_repo(self.tmp, farm=True)
        fake = self._fake([])
        code, out, _, _ = self.spawn(fake, repo, ["--write"])
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "farm_lane_required")
        self.assertEqual(fake.calls(), [])

    def test_farm_lane_adopted(self):
        repo = make_repo(self.tmp, farm=True)
        lane = self.tmp / "lane-x"
        git(repo, "worktree", "add", "-q", "-b", "lane/x", str(lane), "HEAD")
        code, out, _, _ = self.spawn(self.ok_fake(), repo, ["--write", "--worktree", str(lane)])
        self.assertEqual(code, 0, out)
        w = out["result"]["writer"]
        self.assertEqual(w["branch"], "lane/x")
        self.assertFalse(w["cut_by_spawn"])
        self.assertTrue((lane / "data" / "raw").is_symlink())

    def test_a_run_in_a_farm_lane_records_its_lane(self):
        repo = make_repo(self.tmp, farm=True)
        lane = self.tmp / "lane-x"
        git(repo, "worktree", "add", "-q", "-b", "lane/x", str(lane), "HEAD")
        (lane / "sub").mkdir()
        (repo / "contracts" / "lanes.jsonl").write_text(json.dumps({"lane": "x", "worktree": str(lane)}) + "\n")
        tied = {"name": "x", "repo": str(repo)}
        code, out, _, _ = self.spawn(self.ok_fake(), repo, ["--write", "--worktree", str(lane)])
        self.assertEqual(code, 0, out)
        reader = str(self.tmp / "reader" / "ledger.json")
        code, out, _, _ = F.call("spawn.py", ["--kind", "claude", "--model", "m", "--name", "w1",
                                              "--created-file", reader, "--cwd", str(lane / "sub")],
                                 self.env(self.ok_fake()))
        self.assertEqual(code, 0, out)
        with open(reader, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["created"][0]["lane"], tied)
        self.assertEqual(self.led()["created"][0]["lane"], tied)
        index = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
        self.assertEqual((index / "herdr-ops" / "lane-runs" / "x.txt").read_text().splitlines(),
                         [self.ledger, reader])
        code, out, _, _ = self.spawn(self.ok_fake(), repo, ["--cwd", str(self.tmp)])
        self.assertNotIn("lane", self.led()["created"][-1])

    def test_worktree_must_be_a_linked_worktree_of_this_repo(self):
        repo = make_repo(self.tmp)
        code, out, _, _ = self.spawn(self._fake([]), repo, ["--write", "--worktree", str(repo)])
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "bad_worktree")

    def test_worktree_without_write(self):
        repo = make_repo(self.tmp)
        code, out, _, _ = self.spawn(self._fake([]), repo, ["--worktree", str(repo)])
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "worktree_without_write")


class CleanupReviewTests(Base):
    def _cleanup(self):
        fake = self._fake([
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t1", "w8T:tR"])},
            {"match": ["tab", "close", "w8T:tR"], "stdout": F.TAB_CLOSE_OK},
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t1"])},
        ])
        return F.call("cleanup.py", ["--created-file", self.ledger], self.env(fake))

    def test_writer_reported_and_worktree_kept(self):
        repo = make_repo(self.tmp)
        _, out, _, _ = self.spawn(self.ok_fake(), repo, ["--write"])
        wt = Path(out["result"]["writer"]["worktree"])
        (wt / "src.txt").write_text("two\n")
        git(wt, "commit", "-qam", "work")
        code, res, _, _ = self._cleanup()
        self.assertEqual(code, 0, res)
        [writer] = res["result"]["writers"]
        self.assertEqual(writer["commits"], 1)
        self.assertEqual(writer["uncommitted"], [])
        self.assertTrue(wt.is_dir())
        self.assertEqual((repo / "src.txt").read_text(), "one\n")

    def test_reader_wrote_is_reported(self):
        repo = make_repo(self.tmp)
        self.spawn(self.ok_fake(), repo)
        (repo / "new.txt").write_text("x\n")
        code, res, _, _ = self._cleanup()
        self.assertEqual(code, 0, res)
        self.assertEqual(res["result"]["reader_wrote"], [{"name": "w1", "cwd": str(repo), "new": ["?? new.txt"]}])


class WorktreesTests(Base):
    def _wt(self, *args):
        return F.call("worktrees.py", list(args), {**os.environ, **GIT_ENV})

    def _writer(self, repo):
        _, out, _, _ = self.spawn(self.ok_fake(), repo, ["--write"])
        w = out["result"]["writer"]
        (Path(w["worktree"]) / "src.txt").write_text("two\n")
        git(w["worktree"], "commit", "-qam", "work")
        return w

    def test_git_launch_failure_list_and_close_have_envelope(self):
        import _worktree as W
        import worktrees
        fake = self._fake([])
        for args, stage in ((["list", "--repo", str(self.tmp)], "resolve"),
                            (["close", "--repo", str(self.tmp), "--branch", "deleg/kept"], "remove")):
            with self.subTest(stage=stage), contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(W.subprocess, "run",
                                                 side_effect=OSError("git executable unavailable")))
                if stage == "remove":
                    stack.enter_context(patch.object(worktrees, "resolve", lambda *a: (self.tmp, "main")))
                    stack.enter_context(patch.object(W, "worktree_paths", lambda *a: {"deleg/kept": "/kept/worktree"}))
                    stack.enter_context(patch.object(W, "deleg_branches", lambda *a: ["deleg/kept"]))
                    stack.enter_context(patch.object(worktrees, "describe", lambda *a: {
                        "worktree": "/kept/worktree", "merged": True, "ahead": 0}))
                code, out, _, stderr = F.call("worktrees.py", args, fake.env())
                self.assertEqual((code, out["error"]["code"]), (1, "git_failed"), stderr)
                self.assertIn("repository", out["error"]["next"])
                self.assertIn("git", out["error"]["message"])
                self.assertEqual(fake.calls(), [])

    def test_list_and_unmerged_refused(self):
        repo = make_repo(self.tmp)
        w = self._writer(repo)
        code, out, _, _ = self._wt("list", "--repo", str(repo))
        self.assertEqual(code, 0, out)
        [row] = out["result"]["worktrees"]
        self.assertEqual((row["branch"], row["merged"], row["ahead"]), (w["branch"], False, 1))
        code, out, _, _ = self._wt("close", "--repo", str(repo), "--branch", w["branch"])
        self.assertEqual(out["error"]["code"], "unmerged")
        self.assertTrue(Path(w["worktree"]).is_dir())

    def test_close_after_merge_keeps_inputs(self):
        repo = make_repo(self.tmp)
        w = self._writer(repo)
        git(repo, "merge", "-q", "--ff-only", w["branch"])
        code, out, _, _ = self._wt("close", "--repo", str(repo), "--branch", w["branch"])
        self.assertEqual(code, 0, out)
        self.assertFalse(Path(w["worktree"]).exists())
        self.assertEqual((repo / "data" / "raw" / "in.csv").read_text(), "precious\n")
        self.assertEqual((repo / ".env").read_text(), "SECRET=1\n")
        self.assertNotIn(w["branch"], git(repo, "branch"))

    def test_discard_and_dirty(self):
        repo = make_repo(self.tmp)
        w = self._writer(repo)
        (Path(w["worktree"]) / "src.txt").write_text("three\n")
        code, out, _, _ = self._wt("close", "--repo", str(repo), "--branch", w["branch"], "--discard")
        self.assertEqual(out["error"]["code"], "dirty")
        git(w["worktree"], "checkout", "--", "src.txt")
        code, out, _, _ = self._wt("close", "--repo", str(repo), "--branch", w["branch"], "--discard")
        self.assertEqual(code, 0, out)
        self.assertTrue(out["result"]["discarded"])
        self.assertEqual((repo / "data" / "raw" / "in.csv").read_text(), "precious\n")

    def test_close_refuses_non_deleg(self):
        repo = make_repo(self.tmp)
        code, out, _, _ = self._wt("close", "--repo", str(repo), "--branch", "main")
        self.assertEqual((code, out["error"]["code"]), (2, "not_deleg"))
