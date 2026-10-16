"""The farm acts on a repository that holds only its data (d-ah-20261015-132529).

A throwaway repository outside agent-harness holds `contracts/` (one contract
and an empty `contracts/lanes.jsonl`) and nothing of the farm's code. Every
farm script is run from this tree's install root with `--repo`, and the hooks
are installed the way the machine installs them: a global `core.hooksPath`
pointing at `scripts/git-hooks-global` of the install root. A lane opens (its
registry row committed, the main tree clean, d-ah-20261015-140655),
integrates and closes there, and a bare merge of a lane is refused by the
reference-transaction gate. A repository without `contracts/lanes.jsonl` is not
judged by that gate at all.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

INSTALL = Path(__file__).resolve().parents[1]
FARM = INSTALL / "harness" / "farm"
LANE = "demo-1"

CONTRACT = f"""lane = "{LANE}"
owned_paths = ["src/**"]
forbidden_paths = ["contracts/**"]
on_deviation = "stop_and_report"

[[acceptance]]
name = "check"
command = ["true"]
"""


class AnyRepositoryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="farm-any-repo-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.assertFalse(self.root.is_relative_to(INSTALL))
        config = self.root / "gitconfig"
        config.write_text(
            "[core]\n"
            f"\thooksPath = {INSTALL / 'scripts' / 'git-hooks-global'}\n"
            "[user]\n\tname = Farm Fixture\n\temail = farm@example.invalid\n"
            "[commit]\n\tgpgsign = false\n"
            "[init]\n\tdefaultBranch = main\n", encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env["GIT_CONFIG_GLOBAL"] = str(config)
        self.env["GIT_CONFIG_SYSTEM"] = str(self.root / "absent")
        # Lane cleanup must only inspect this test's temporary Claude config.
        self.env["CLAUDE_CONFIG_DIR"] = str(self.root / "claude-config")
        self.repo = self.root / "repo"
        self.worktree = self.root / f"lane-{LANE}"

    # --- helpers ---------------------------------------------------------

    def run_command(self, *argv: str, cwd: Path | None = None
                    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(argv, cwd=cwd or self.root, env=self.env,
                              capture_output=True, text=True)

    def git(self, cwd: Path, *args: str) -> str:
        result = self.run_command("git", "-C", str(cwd), *args)
        self.assertEqual(result.returncode, 0,
                         f"git {' '.join(args)}: {result.stdout}{result.stderr}")
        return result.stdout

    def make_repository(self, farm: bool = True) -> None:
        self.repo.mkdir()
        self.git(self.repo, "init", "-q")
        (self.repo / "README.md").write_text("throwaway\n", encoding="utf-8")
        if farm:
            (self.repo / "contracts").mkdir()
            (self.repo / "contracts" / f"{LANE}.toml").write_text(
                CONTRACT, encoding="utf-8")
            (self.repo / "contracts" / "lanes.jsonl").write_text("", encoding="utf-8")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "base")

    def open_lane(self) -> None:
        result = self.run_command(
            sys.executable, str(FARM / "open_lane.py"), LANE,
            "--repo", str(self.repo), "--worktree", str(self.worktree),
            "--independent-of")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def lane_work(self) -> str:
        (self.worktree / "src").mkdir()
        (self.worktree / "src" / "a.txt").write_text("work\n", encoding="utf-8")
        self.git(self.worktree, "add", "src/a.txt")
        self.git(self.worktree, "commit", "-q", "-m", "lane work")
        return self.git(self.worktree, "rev-parse", "HEAD").strip()

    def status(self) -> list[str]:
        return self.git(self.repo, "status", "--porcelain",
                        "--untracked-files=all").splitlines()

    def registry_rows(self, revision: str = "HEAD") -> list[dict]:
        text = self.git(self.repo, "show", f"{revision}:contracts/lanes.jsonl")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    # --- the lane's life -------------------------------------------------

    def test_a_lane_opens_integrates_and_closes(self):
        self.make_repository()
        base = self.git(self.repo, "rev-parse", "HEAD").strip()

        self.open_lane()
        self.assertEqual(self.status(), [], "open leaves the main tree clean")
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s").strip(),
                         f"farm: open {LANE}")
        self.assertEqual([(r["lane"], r["base_commit"]) for r in self.registry_rows()],
                         [(LANE, base)])

        head = self.lane_work()
        receipts = self.worktree / "_dev" / "farm" / "receipts" / LANE
        receipts.mkdir(parents=True)
        made = self.run_command(
            "bash", str(INSTALL / "harness" / "verify" / "run.sh"),
            "--out", str(receipts / "check.json"), "--", "true", cwd=self.worktree)
        self.assertEqual(made.returncode, 0, made.stderr)

        landed = self.run_command("bash", str(FARM / "integrate.sh"), LANE,
                                  "--repo", str(self.repo))
        self.assertEqual(landed.returncode, 0, landed.stdout + landed.stderr)
        # The landing closes the lane itself: HEAD is the close, on the merge.
        self.assertIn("CLOSE-LANE-OK", landed.stdout)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD^1^2").strip(), head)
        self.assertTrue((self.repo / "src" / "a.txt").is_file())

        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s").strip(),
                         f"farm: close {LANE}")
        self.assertTrue(self.registry_rows()[0].get("closed_at"))
        self.assertFalse(self.worktree.exists())
        self.assertEqual(self.git(self.repo, "branch", "--list", f"lane/{LANE}"), "")
        # What stays is the farm's untracked record of the landing.
        self.assertEqual([line for line in self.status()
                          if not line.startswith("?? _dev/farm/")], [])
        self.assertFalse((self.repo / "harness").exists(),
                         "the repository never held the farm's code")

    # --- the bare-merge gate ---------------------------------------------

    def merge(self, ref: str) -> subprocess.CompletedProcess[str]:
        return self.run_command("git", "-C", str(self.repo), "merge", "--no-ff",
                                "-m", f"merge {ref}", ref)

    def test_a_bare_merge_of_a_lane_is_refused(self):
        self.make_repository()
        self.open_lane()
        self.lane_work()
        before = self.git(self.repo, "rev-parse", "HEAD").strip()
        result = self.merge(f"lane/{LANE}")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no attestation", result.stderr)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD").strip(), before)

    def test_a_repository_without_the_registry_is_not_judged(self):
        self.make_repository(farm=False)
        self.git(self.repo, "checkout", "-q", "-b", "lane/other")
        (self.repo / "b.txt").write_text("b\n", encoding="utf-8")
        self.git(self.repo, "add", "b.txt")
        self.git(self.repo, "commit", "-q", "-m", "work")
        self.git(self.repo, "checkout", "-q", "main")
        result = self.merge("lane/other")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD^2").strip(),
                         self.git(self.repo, "rev-parse", "lane/other").strip())


if __name__ == "__main__":
    unittest.main()
