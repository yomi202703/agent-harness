"""integrate.py ── 六門。本物の git repo を temp に建てて通す。

pure 関数側は各 module の test が押さえているので、ここが見るのは
「門が正しい順で全部走り、落ちた門を全部並べて出すか」の一点。
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "harness" / "farm" / "integrate.py"

CONTRACT = """
lane = "demo"
owned_paths = ["src/**"]
forbidden_paths = ["secret/**"]
on_deviation = "stop_and_report"

[[acceptance]]
name = "check"
command = ["true"]
"""


def load_module():
    spec = importlib.util.spec_from_file_location("farm_integrate", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(cwd: Path, *args: str) -> str:
    env = dict(os.environ)
    # 本体の hook 設定を temp repo に持ち込まない。
    env["GIT_CONFIG_GLOBAL"] = str(cwd / ".gitconfig-absent")
    env["GIT_CONFIG_SYSTEM"] = str(cwd / ".gitconfig-absent")
    result = subprocess.run(("git", "-C", str(cwd)) + args, capture_output=True,
                            text=True, env=env)
    if result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {result.stderr}")
    return result.stdout


class IntegrateTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # Lane cleanup must only inspect this test's temporary Claude config.
        patcher = patch.dict(os.environ, {
            "CLAUDE_CONFIG_DIR": str(self.root / "claude-config"),
        })
        patcher.start()
        self.addCleanup(patcher.stop)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.invalid")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "config", "commit.gpgsign", "false")

        # farm の実体を temp repo に写す。integrate.py は隣の module を読む。
        farm = self.repo / "harness" / "farm"
        farm.mkdir(parents=True)
        for name in ("contract", "registry", "scope", "receipts", "fixgate",
                     "attest", "integrate"):
            (farm / f"{name}.py").write_text(
                (REPO / "harness" / "farm" / f"{name}.py").read_text(
                    encoding="utf-8"), encoding="utf-8")
        (self.repo / "contracts").mkdir()
        (self.repo / "contracts" / "demo.toml").write_text(CONTRACT,
                                                           encoding="utf-8")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / "contracts" / "lanes.jsonl").write_text("", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        self.base = git(self.repo, "rev-parse", "HEAD").strip()

        self.worktree = self.root / "lane"
        git(self.repo, "worktree", "add", "-q", "-b", "lane", str(self.worktree),
            "HEAD")
        git(self.worktree, "config", "user.email", "t@example.invalid")
        git(self.worktree, "config", "user.name", "t")

        self.registry_path = self.repo / "contracts" / "lanes.jsonl"
        contract_mod = self.mod._load("contract")
        self.sha = contract_mod.sha256_of(self.repo / "contracts" / "demo.toml")
        registry_mod = self.mod._load("registry")
        registry_mod.append(self.registry_path, registry_mod.LaneEntry(
            lane="demo", worktree=str(self.worktree),
            contract="contracts/demo.toml", contract_sha256=self.sha,
            base_commit=self.base, opened_at="2026-08-05T00:00:00Z"))

    # --- helpers ---------------------------------------------------------

    def lane_commit(self, subject: str, path: str, text: str) -> None:
        target = self.worktree / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        git(self.worktree, "add", "-A")
        git(self.worktree, "commit", "-q", "-m", subject)

    def write_receipt(self, tree: str | None = None, code: int = 0) -> None:
        if tree is None:
            tree = git(self.worktree, "rev-parse", "HEAD^{tree}").strip()
        directory = self.worktree / "_dev" / "farm" / "receipts" / "demo"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "check.json").write_text(json.dumps({
            "argv": ["true"], "exit": code, "tree": tree,
            "started_at": "2026-08-05T00:00:00Z",
            "finished_at": "2026-08-05T00:00:01Z", "cwd": str(self.worktree),
        }), encoding="utf-8")

    def issues(self) -> list[str]:
        found, _ = self.mod.gather_issues(self.repo, "demo")
        return found

    # --- the gates -------------------------------------------------------

    def test_a_clean_lane_inside_its_contract_passes(self):
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.write_receipt()
        self.assertEqual(self.issues(), [])

    def test_an_unknown_lane_is_refused(self):
        found, head = self.mod.gather_issues(self.repo, "nope")
        self.assertIsNone(head)
        self.assertIn("registry", found[0])

    def close_lane(self, when: str = "2026-10-01T12:00:00Z") -> None:
        registry = self.repo / "contracts" / "lanes.jsonl"
        rows = [json.loads(line) for line in
                registry.read_text(encoding="utf-8").splitlines() if line.strip()]
        for row in rows:
            if row["lane"] == "demo":
                row["closed_at"] = when
        registry.write_text("".join(json.dumps(r, sort_keys=True) + "\n"
                                    for r in rows), encoding="utf-8")

    def test_a_closed_lane_is_refused(self):
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.write_receipt()
        self.assertEqual(self.issues(), [])
        self.close_lane()
        found, head = self.mod.gather_issues(self.repo, "demo")
        self.assertIsNone(head)
        self.assertEqual(len(found), 1)
        self.assertIn("was closed at 2026-10-01T12:00:00Z", found[0])

    def test_a_closed_lane_is_refused_by_name_not_by_its_contract_hash(self):
        """The reason this gate exists: a closed lane's contract may be edited.

        d-ah-20261001-230202 edited doc-script-gate-1's contract while closing
        it, which breaks the anchor check (b). Without the closed-lane gate the
        refusal would name a rewritten contract, which is true and is not why
        the lane cannot be integrated.
        """
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.write_receipt()
        self.close_lane()
        (self.repo / "contracts" / "demo.toml").write_text(
            CONTRACT.replace('["src/**"]', '["src/**", "secret/**"]'),
            encoding="utf-8")
        found, _ = self.mod.gather_issues(self.repo, "demo")
        self.assertEqual(len(found), 1)
        self.assertIn("was closed", found[0])
        self.assertFalse(any(i.startswith("(b)") for i in found))

    def test_an_open_lane_is_unaffected_by_the_closed_check(self):
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.write_receipt()
        self.close_lane(when="")
        self.assertEqual(self.issues(), [])

    def test_a_dirty_worktree_is_reported(self):
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.write_receipt()
        (self.worktree / "src" / "c.py").write_text("z = 3\n", encoding="utf-8")
        self.assertTrue(any(i.startswith("(a)") for i in self.issues()))

    def test_a_rewritten_contract_is_reported(self):
        """開設後に契約を広げても、錨は registry 側にあるので合わない。"""
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.write_receipt()
        (self.repo / "contracts" / "demo.toml").write_text(
            CONTRACT.replace('["src/**"]', '["src/**", "secret/**"]'),
            encoding="utf-8")
        self.assertTrue(any(i.startswith("(b)") for i in self.issues()))

    def test_a_change_outside_owned_paths_is_reported(self):
        self.lane_commit("feat: stray", "docs/x.md", "hi\n")
        self.write_receipt()
        self.assertTrue(any(i.startswith("(c)") for i in self.issues()))

    def test_a_forbidden_path_is_reported(self):
        self.lane_commit("feat: stray", "secret/x", "hi\n")
        self.write_receipt()
        self.assertTrue(any("forbidden" in i for i in self.issues()))

    def test_a_missing_receipt_is_reported(self):
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.assertTrue(any(i.startswith("(d)") for i in self.issues()))

    def test_a_receipt_from_an_earlier_tree_is_reported(self):
        self.lane_commit("feat: one", "src/b.py", "y = 2\n")
        self.write_receipt()
        self.lane_commit("feat: two", "src/c.py", "z = 3\n")
        self.assertTrue(any(i.startswith("(d)") for i in self.issues()))

    def test_a_fix_without_a_test_is_reported(self):
        self.lane_commit("fix: broken", "src/b.py", "y = 2\n")
        self.write_receipt()
        self.assertTrue(any(i.startswith("(f)") for i in self.issues()))

    def test_every_failing_gate_is_reported_not_just_the_first(self):
        self.lane_commit("fix: broken", "docs/x.md", "hi\n")
        prefixes = {i.split()[0] for i in self.issues()}
        self.assertIn("(c)", prefixes)
        self.assertIn("(d)", prefixes)
        self.assertIn("(f)", prefixes)

    def test_check_only_does_not_merge(self):
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.write_receipt()
        before = git(self.repo, "rev-parse", "HEAD").strip()
        code = self.mod.main(["demo", "--repo", str(self.repo), "--check-only"])
        self.assertEqual(code, 0)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD").strip(), before)

    def test_a_landing_closes_its_lane(self):
        # Landing runs close_lane.py beside it, and close_lane herdr-ops'
        # scratch.py; give the throwaway repository both, and keep the
        # machine's git hooks out of its commits.
        farm = self.repo / "harness" / "farm"
        (farm / "close_lane.py").write_text(
            (REPO / "harness" / "farm" / "close_lane.py").read_text(encoding="utf-8"),
            encoding="utf-8")
        (self.repo / "skills").symlink_to(REPO / "skills")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "farm: close_lane")
        self.lane_commit("feat: work", "src/b.py", "y = 2\n")
        self.write_receipt()
        absent = str(self.root / "absent-gitconfig")
        with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": absent, "GIT_CONFIG_SYSTEM": absent}):
            code = self.mod.main(["demo", "--repo", str(self.repo)])
        self.assertEqual(code, 0)
        self.assertTrue((self.repo / "src" / "b.py").is_file())
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s").strip(), "farm: close demo")
        rows = [json.loads(line) for line in git(
            self.repo, "show", "HEAD:contracts/lanes.jsonl").splitlines() if line.strip()]
        self.assertTrue(rows[0].get("closed_at"))
        self.assertFalse(self.worktree.exists())

    def test_a_refused_lane_exits_1(self):
        self.lane_commit("feat: stray", "docs/x.md", "hi\n")
        code = self.mod.main(["demo", "--repo", str(self.repo), "--check-only"])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
