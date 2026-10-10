"""Landing revalidation (d-ah-20261006-162028), in temporary git repositories.

Two lanes are cut from one main and write disjoint paths, and each is green on
its own tree. Their acceptance reads both paths, so the merge of the two is red:
disjoint owned_paths, dependent behaviour, which is the case the decision names.
"""
from __future__ import annotations

import fcntl
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "harness" / "farm" / "integrate.py"

# Red only when both lanes' files are present, unless b has made itself safe:
# neither lane alone breaks it.
CLASH = ("import pathlib, sys; a = pathlib.Path('src/a.txt'); "
         "b = pathlib.Path('src/b.txt'); "
         "sys.exit(1 if a.exists() and b.exists() "
         "and b.read_text() != 'safe\\n' else 0)")
ACCEPT = [sys.executable, "-c", CLASH]


def contract(lane: str) -> str:
    return f"""
lane = "{lane}"
owned_paths = ["src/{lane}.txt"]
forbidden_paths = ["secret/**"]
on_deviation = "stop_and_report"

[[acceptance]]
name = "check"
command = {json.dumps(ACCEPT)}
"""


def load_module():
    spec = importlib.util.spec_from_file_location("farm_integrate_candidate",
                                                  SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CandidateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # integrate.py calls git with the inherited environment, so the
        # isolation from this machine's git config is set there, not per call.
        absent = str(self.root / "absent-gitconfig")
        for key, value in (("GIT_CONFIG_GLOBAL", absent),
                           ("GIT_CONFIG_SYSTEM", absent),
                           ("GIT_TERMINAL_PROMPT", "0")):
            old = os.environ.get(key)
            os.environ[key] = value
            self.addCleanup(self._restore, key, old)

        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git(self.repo, "init", "-q", "-b", "main")
        for key, value in (("user.email", "t@example.invalid"), ("user.name", "t"),
                           ("commit.gpgsign", "false")):
            self.git(self.repo, "config", key, value)

        farm = self.repo / "harness" / "farm"
        farm.mkdir(parents=True)
        for name in ("contract", "registry", "scope", "receipts", "fixgate",
                     "attest", "integrate"):
            (farm / f"{name}.py").write_text(
                (REPO / "harness" / "farm" / f"{name}.py").read_text(
                    encoding="utf-8"), encoding="utf-8")
        (self.repo / "contracts").mkdir()
        for lane in ("a", "b"):
            (self.repo / "contracts" / f"{lane}.toml").write_text(
                contract(lane), encoding="utf-8")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "base.txt").write_text("base\n", encoding="utf-8")
        (farm / "lanes.jsonl").write_text("", encoding="utf-8")
        (self.repo / ".gitignore").write_text("_dev/\n", encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "base")
        self.base = self.head(self.repo)

        self.mod = load_module()
        self.registry = self.mod._load("registry")
        contract_mod = self.mod._load("contract")
        self.worktrees = {}
        for lane in ("a", "b"):
            worktree = self.root / f"lane-{lane}"
            self.git(self.repo, "worktree", "add", "-q", "-b", f"lane/{lane}",
                     str(worktree), self.base)
            self.worktrees[lane] = worktree
            self.registry.append(farm / "lanes.jsonl", self.registry.LaneEntry(
                lane=lane, worktree=str(worktree),
                contract=f"contracts/{lane}.toml",
                contract_sha256=contract_mod.sha256_of(
                    self.repo / "contracts" / f"{lane}.toml"),
                base_commit=self.base, opened_at="2026-10-11T00:00:00Z"))
            self.work(lane)

    @staticmethod
    def _restore(key, old):
        if old is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = old

    # --- helpers ---------------------------------------------------------

    def git(self, cwd: Path, *args: str) -> str:
        result = subprocess.run(("git", "-C", str(cwd)) + args,
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise AssertionError(f"git {' '.join(args)}: {result.stderr}")
        return result.stdout

    def head(self, cwd: Path) -> str:
        return self.git(cwd, "rev-parse", "HEAD").strip()

    def work(self, lane: str, text: str | None = None) -> None:
        """One commit on the lane and a green receipt on its own tree, run the
        way run.sh runs it: the real command, in the lane worktree."""
        worktree = self.worktrees[lane]
        (worktree / "src" / f"{lane}.txt").write_text(text or f"{lane}\n",
                                                      encoding="utf-8")
        self.git(worktree, "add", "-A")
        self.git(worktree, "commit", "-q", "-m", f"feat: {lane}")
        code = subprocess.run(ACCEPT, cwd=str(worktree)).returncode
        self.assertEqual(code, 0, "each lane must be green on its own tree")
        directory = worktree / "_dev" / "farm" / "receipts" / lane
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "check.json").write_text(json.dumps({
            "argv": ACCEPT, "exit": code,
            "tree": self.git(worktree, "rev-parse", "HEAD^{tree}").strip(),
            "started_at": "2026-10-11T00:00:00Z",
            "finished_at": "2026-10-11T00:00:01Z", "cwd": str(worktree),
        }), encoding="utf-8")

    def run_integrate(self, lane: str, *extra: str) -> tuple[int, str, str]:
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.mod.main([lane, "--repo", str(self.repo), *extra])
        return code, out.getvalue(), err.getvalue()

    def candidate_receipt(self, lane: str) -> dict:
        path = self.repo / "_dev" / "farm" / "candidates" / f"{lane}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    # --- ready is relative to a main ------------------------------------

    def test_both_lanes_are_ready_against_the_main_they_were_cut_from(self):
        for lane in ("a", "b"):
            code, out, _ = self.run_integrate(lane, "--check-only")
            self.assertEqual(code, self.mod.EXIT_READY, out)
            self.assertNotIn("stale", out)

    def test_landing_a_lands_exactly_the_candidate_tree_and_records_it(self):
        main = self.head(self.repo)
        lane_head = self.head(self.worktrees["a"])
        code, out, err = self.run_integrate("a")
        self.assertEqual(code, self.mod.EXIT_READY, out + err)
        receipt = self.candidate_receipt("a")
        self.assertEqual(receipt["main"], main)
        self.assertEqual(receipt["lane_head"], lane_head)
        self.assertEqual(receipt["verdict"], "pass")
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD^{tree}").strip(),
                         receipt["tree"])
        self.assertEqual(self.head(self.repo), receipt["commit"])
        parents = self.git(self.repo, "log", "-1", "--format=%P").split()
        self.assertEqual(parents, [main, lane_head])
        # The reviewed commit is still the lane head: nothing was rewritten.
        self.assertEqual(self.head(self.worktrees["a"]), lane_head)

    def test_after_a_lands_b_is_stale_ready_not_ready(self):
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)
        code, out, _ = self.run_integrate("b", "--check-only")
        self.assertEqual(code, self.mod.EXIT_STALE)
        self.assertIn("stale-ready", out)
        self.assertNotIn("passes every check", out)

    def test_landing_a_names_b_as_stale(self):
        _, out, _ = self.run_integrate("a")
        self.assertIn("b is now stale-ready", out)

    def test_bs_old_receipt_does_not_authorise_landing_after_a(self):
        """The stale case: B's receipt is green on B's tree, the merge is red."""
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)
        main = self.head(self.repo)
        b_head = self.head(self.worktrees["b"])
        code, out, err = self.run_integrate("b")
        self.assertEqual(code, self.mod.EXIT_CANDIDATE, out + err)
        self.assertIn("main is unchanged", err)
        self.assertEqual(self.head(self.repo), main)
        self.assertFalse((self.repo / "src" / "b.txt").exists())
        receipt = self.candidate_receipt("b")
        self.assertEqual(receipt["verdict"], "fail")
        self.assertEqual(receipt["main"], main)
        self.assertEqual(receipt["lane_head"], b_head)
        # Nothing for the reference-transaction hook to consume.
        attest = self.repo / "_dev" / "farm" / "attest" / f"{b_head}.json"
        self.assertFalse(attest.exists())
        # And the lane was not rebased to make it fit.
        self.assertEqual(self.head(self.worktrees["b"]), b_head)

    def test_a_stale_lane_whose_merge_is_green_lands_after_revalidation(self):
        self.work("b", "safe\n")
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)
        main = self.head(self.repo)
        self.assertEqual(self.run_integrate("b", "--check-only")[0],
                         self.mod.EXIT_STALE)
        code, out, err = self.run_integrate("b")
        self.assertEqual(code, self.mod.EXIT_READY, out + err)
        self.assertIn("revalidating", out)
        receipt = self.candidate_receipt("b")
        self.assertEqual(receipt["main"], main)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD^{tree}").strip(),
                         receipt["tree"])
        self.assertTrue((self.repo / "src" / "a.txt").exists())
        self.assertTrue((self.repo / "src" / "b.txt").exists())

    def test_a_lane_that_is_not_ready_is_not_named_stale_ready(self):
        (self.worktrees["b"] / "stray.txt").write_text("x\n", encoding="utf-8")
        _, out, _ = self.run_integrate("a")
        self.assertNotIn("b is now stale-ready", out)

    def test_a_landed_lane_is_not_named_stale_ready(self):
        self.work("b", "safe\n")
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)
        self.assertEqual(self.run_integrate("b")[0], self.mod.EXIT_READY)
        self.work("a", "a again\n")
        _, out, _ = self.run_integrate("a")
        self.assertNotIn("b is now stale-ready", out)

    # --- a head main already carries ------------------------------------

    def test_landing_a_head_main_already_carries_lands_nothing(self):
        """The plain merge this replaced said "Already up to date" and made no
        commit; an empty merge and a token nobody spends would be worse."""
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)
        main = self.head(self.repo)
        a_head = self.head(self.worktrees["a"])
        # No hook is installed here to spend the first landing's token, so it
        # is removed by hand: what matters is that the second run mints none.
        attest = self.repo / "_dev" / "farm" / "attest" / f"{a_head}.json"
        attest.unlink(missing_ok=True)
        code, out, err = self.run_integrate("a")
        self.assertEqual(code, self.mod.EXIT_READY, out + err)
        self.assertIn("nothing to land", out)
        self.assertEqual(self.head(self.repo), main)
        self.assertFalse(attest.exists())
        code, out, _ = self.run_integrate("a", "--check-only")
        self.assertEqual(code, self.mod.EXIT_READY)
        self.assertNotIn("stale", out)

    # --- failure leaves main alone --------------------------------------

    def test_a_conflicting_candidate_is_not_landed(self):
        (self.repo / "src" / "a.txt").write_text("main's a\n", encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "main writes src/a.txt")
        main = self.head(self.repo)
        code, _, err = self.run_integrate("a")
        self.assertEqual(code, self.mod.EXIT_CANDIDATE)
        self.assertIn("do not merge cleanly", err)
        self.assertEqual(self.head(self.repo), main)
        self.assertEqual(self.git(self.repo, "status", "--porcelain").strip(), "")

    def test_the_candidate_never_runs_in_the_main_worktree(self):
        self.run_integrate("a")
        receipt = self.candidate_receipt("a")
        cwd = Path(receipt["acceptance"][0]["cwd"])
        self.assertNotEqual(cwd.resolve(), self.repo.resolve())
        self.assertFalse(cwd.exists(), "the temporary worktree is removed")
        listed = self.git(self.repo, "worktree", "list", "--porcelain")
        self.assertNotIn(str(cwd), listed)

    # --- one landing at a time ------------------------------------------

    def test_a_held_lock_refuses_a_second_landing(self):
        common = Path(self.git(self.repo, "rev-parse", "--git-common-dir").strip())
        if not common.is_absolute():
            common = self.repo / common
        main = self.head(self.repo)
        with open(common / self.mod.LOCK_NAME, "a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            code, _, err = self.run_integrate("a")
            fcntl.flock(fh, fcntl.LOCK_UN)
        self.assertEqual(code, self.mod.EXIT_BUSY)
        self.assertIn("integration lock", err)
        self.assertEqual(self.head(self.repo), main)
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)

    def test_the_wrapper_keeps_its_command_line(self):
        result = subprocess.run(
            ("bash", str(REPO / "harness" / "farm" / "integrate.sh"), "a",
             "--repo", str(self.repo), "--check-only"),
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    # --- acceptance runs on exactly the candidate tree ------------------

    def hook(self, body: str) -> None:
        """A post-checkout hook in the shared hooks directory, installed after
        the lanes are cut so only the candidate checkout runs it."""
        hooks = Path(self.git(self.repo, "rev-parse", "--git-path", "hooks")
                     .strip())
        if not hooks.is_absolute():
            hooks = self.repo / hooks
        hooks.mkdir(parents=True, exist_ok=True)
        path = hooks / "post-checkout"
        path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        path.chmod(0o755)

    def scratch_tmpdir(self) -> Path:
        """Point tempfile at a directory of our own, so anything left behind
        under it is visible."""
        scratch = self.root / "tmp"
        scratch.mkdir()
        old = tempfile.tempdir
        tempfile.tempdir = str(scratch)
        self.addCleanup(setattr, tempfile, "tempdir", old)
        return scratch

    def assert_refused_unchanged(self, lane: str, main: str, code: int,
                                 out: str, err: str) -> None:
        self.assertEqual(code, self.mod.EXIT_CANDIDATE, out + err)
        self.assertIn("main is unchanged", err)
        self.assertEqual(self.head(self.repo), main)
        head = self.head(self.worktrees[lane])
        attest = self.repo / "_dev" / "farm" / "attest" / f"{head}.json"
        self.assertFalse(attest.exists())

    def test_a_hook_that_rewrites_the_candidate_cannot_make_it_pass(self):
        """b's merge is red; a post-checkout hook that rewrites src/b.txt in
        the checkout would make acceptance pass on files that never land."""
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)
        main = self.head(self.repo)
        self.hook("printf 'safe\\n' > src/b.txt")
        code, out, err = self.run_integrate("b")
        self.assert_refused_unchanged("b", main, code, out, err)
        self.assertIn("src/b.txt", err)
        self.assertNotEqual(self.candidate_receipt("b")["verdict"], "pass")

    def test_a_hook_that_adds_a_file_to_the_candidate_is_refused(self):
        main = self.head(self.repo)
        self.hook("printf 'x\\n' > planted.txt")
        code, out, err = self.run_integrate("a")
        self.assert_refused_unchanged("a", main, code, out, err)
        self.assertIn("planted.txt", err)
        self.assertNotEqual(self.candidate_receipt("a")["verdict"], "pass")

    def test_a_hook_that_stages_a_new_file_is_refused(self):
        main = self.head(self.repo)
        self.hook("printf 'x\\n' > staged.txt && git add staged.txt")
        code, out, err = self.run_integrate("a")
        self.assert_refused_unchanged("a", main, code, out, err)
        self.assertIn("staged.txt", err)

    def test_a_hook_that_hides_its_rewrite_from_git_status_is_refused(self):
        """assume-unchanged hides a change from `git status`; the content is
        what is compared, so the rewrite is still seen."""
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)
        main = self.head(self.repo)
        self.hook("printf 'safe\\n' > src/b.txt && "
                  "git update-index --assume-unchanged src/b.txt")
        code, out, err = self.run_integrate("b")
        self.assert_refused_unchanged("b", main, code, out, err)
        self.assertIn("src/b.txt", err)

    def test_acceptance_that_rewrites_a_tracked_file_is_refused(self):
        """The receipt would describe a tree that acceptance changed while it
        ran, so the run does not attest the candidate."""
        main = self.head(self.repo)
        built = self.mod.build_candidate(self.repo, "a", main,
                                         self.head(self.worktrees["a"]))
        _, commit = built
        rewrite = [sys.executable, "-c",
                   "import pathlib; pathlib.Path('src/base.txt')"
                   ".write_text('rewritten\\n')"]
        entry = type("Entry", (), {"name": "rewrite", "command": rewrite})()
        err = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(err):
            results, problems = self.mod.run_acceptance(self.repo, commit,
                                                        [entry])
        self.assertEqual(results[0]["exit"], 0)
        self.assertTrue(any("src/base.txt" in p for p in problems), problems)
        receipt = self.mod._load("receipts").candidate_receipt(
            "a", main, "x", "t", commit, results, problems)
        self.assertEqual(receipt["verdict"], "fail")

    def test_a_failing_checkout_hook_refuses_and_leaves_nothing_behind(self):
        scratch = self.scratch_tmpdir()
        main = self.head(self.repo)
        before = self.git(self.repo, "worktree", "list", "--porcelain")
        self.hook("exit 1")
        try:
            code, out, err = self.run_integrate("a")
        except SystemExit as exc:
            self.fail(f"integrate died instead of refusing: {exc}")
        self.assert_refused_unchanged("a", main, code, out, err)
        self.assertEqual(list(scratch.iterdir()), [])
        self.assertEqual(self.git(self.repo, "worktree", "list", "--porcelain"),
                         before)
        self.assertNotEqual(self.candidate_receipt("a")["verdict"], "pass")

    def test_a_clean_candidate_leaves_no_temporary_directory(self):
        scratch = self.scratch_tmpdir()
        self.assertEqual(self.run_integrate("a")[0], self.mod.EXIT_READY)
        self.assertEqual(list(scratch.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
