"""hookcheck ── reference-transaction hook の判断部。

ここで守りたいのは 2 方向。lane の統合を素通しさせないことと、lane と無関係な
merge を巻き込まないこと。後者を外すと、farm を 1 本開いた瞬間に repo の
あらゆる merge が attestation 待ちになる。
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "harness" / "farm" / "hookcheck.py"


def load_module():
    spec = importlib.util.spec_from_file_location("farm_hookcheck", SCRIPT)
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


class HookCheckTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir(parents=True)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.email", "t@example.invalid")
        git(self.root, "config", "user.name", "t")
        git(self.root, "config", "commit.gpgsign", "false")
        # farm のコードは repo に置かない。repo が持つのは contracts/ の data だけ
        # (d-ah-20261015-132529)。hookcheck は自分の隣の registry.py を読む。
        self.registry_path = self.root / "contracts" / "lanes.jsonl"
        self.registry_path.parent.mkdir()
        self.registry_path.write_text("", encoding="utf-8")
        (self.root / "a.txt").write_text("1\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "base")
        self.base = git(self.root, "rev-parse", "HEAD").strip()

    def branch_with_commit(self, name: str, filename: str) -> str:
        git(self.root, "checkout", "-q", "-b", name, self.base)
        (self.root / filename).write_text("x\n", encoding="utf-8")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", f"work on {name}")
        head = git(self.root, "rev-parse", "HEAD").strip()
        git(self.root, "checkout", "-q", "main")
        return head

    def register(self, lane: str) -> None:
        registry = self.mod._load(
            REPO / "harness" / "farm" / "registry.py", "farm_registry")
        registry.append(self.registry_path, registry.LaneEntry(
            lane=lane, worktree=str(self.root / "w"),
            contract=f"contracts/{lane}.toml", contract_sha256="a" * 64,
            base_commit=self.base, opened_at="2026-08-05T00:00:00Z"))

    def test_empty_registry_allows_everything(self):
        head = self.branch_with_commit("anything", "b.txt")
        self.assertEqual(self.mod.main(["x", str(self.root), head]), 0)

    def test_a_lane_head_without_attestation_is_refused(self):
        head = self.branch_with_commit("lane/demo", "b.txt")
        self.register("demo")
        self.assertEqual(self.mod.main(["x", str(self.root), head]), 1)

    def test_a_lane_head_with_attestation_is_allowed(self):
        head = self.branch_with_commit("lane/demo", "b.txt")
        self.register("demo")
        attest = self.mod._load(
            REPO / "harness" / "farm" / "attest.py", "farm_attest")
        attest.mint(self.root / "_dev" / "farm" / "attest", head, now=time.time())
        self.assertEqual(self.mod.main(["x", str(self.root), head]), 0)

    def test_an_unrelated_branch_is_not_swept_up(self):
        """lane を 1 本開いただけで repo 中の merge が止まってはならない。"""
        self.branch_with_commit("lane/demo", "b.txt")
        self.register("demo")
        other = self.branch_with_commit("feature/unrelated", "c.txt")
        self.assertEqual(self.mod.main(["x", str(self.root), other]), 0)

    def test_a_commit_already_in_main_is_not_treated_as_lane_work(self):
        self.branch_with_commit("lane/demo", "b.txt")
        self.register("demo")
        self.assertEqual(self.mod.main(["x", str(self.root), self.base]), 0)

    def test_a_missing_lane_branch_does_not_crash(self):
        """registry にあるが branch が消えている lane。判断不能で止めない。"""
        head = self.branch_with_commit("feature/x", "b.txt")
        self.register("gone")
        self.assertEqual(self.mod.main(["x", str(self.root), head]), 0)

    def test_a_lane_branch_missing_from_the_registry_is_still_lane_work(self):
        """registry が空でも lane ref があれば lane work。

        open-lane は追記した entry を main に commit するが、`git reset --hard` で
        その commit より前へ戻せば registry は空の姿に戻る。lane の判定を
        registry に頼ると、その reset だけで門が開く。
        """
        head = self.branch_with_commit("lane/demo", "b.txt")
        self.assertEqual(self.mod.main(["x", str(self.root), head]), 1)

    def test_a_corrupt_registry_refuses(self):
        head = self.branch_with_commit("lane/demo", "b.txt")
        self.registry_path.write_text("{not json\n", encoding="utf-8")
        self.assertEqual(self.mod.main(["x", str(self.root), head]), 1)


class TransactionBatchTest(HookCheckTest):
    """ref batch の解析。sh の loop では test できなかった部分。"""

    def batch(self, merge_commit: str) -> list[str]:
        """本物の git が出す形。main の行だけが判断対象。"""
        zero = "0" * 40
        return [
            f"{zero} {zero} AUTO_MERGE",
            f"{self.base} {merge_commit} ORIG_HEAD",
            f"{self.base} {merge_commit} refs/heads/main",
        ]

    def make_merge(self, lane_head: str) -> str:
        git(self.root, "merge", "--no-ff", "--no-verify", "-q", "-m", "m",
            lane_head)
        head = git(self.root, "rev-parse", "HEAD").strip()
        git(self.root, "reset", "-q", "--hard", self.base)
        return head

    def test_the_branch_line_is_found_after_other_lines(self):
        """ORIG_HEAD と AUTO_MERGE が先に来ても main の行を取りこぼさない。"""
        lane_head = self.branch_with_commit("lane/demo", "b.txt")
        merge = self.make_merge(lane_head)
        found = self.mod.second_parents(self.root, self.batch(merge),
                                        "refs/heads/main")
        self.assertEqual(found, [lane_head])

    def test_lines_for_other_refs_are_ignored(self):
        lane_head = self.branch_with_commit("lane/demo", "b.txt")
        merge = self.make_merge(lane_head)
        lines = [f"{self.base} {merge} refs/heads/other"]
        self.assertEqual(
            self.mod.second_parents(self.root, lines, "refs/heads/main"), [])

    def test_a_non_merge_update_yields_nothing(self):
        head = self.branch_with_commit("feature/x", "b.txt")
        lines = [f"{self.base} {head} refs/heads/main"]
        self.assertEqual(
            self.mod.second_parents(self.root, lines, "refs/heads/main"), [])

    def test_a_malformed_line_is_skipped_not_fatal(self):
        self.assertEqual(
            self.mod.second_parents(self.root, ["garbage", ""],
                                    "refs/heads/main"), [])

    def test_transaction_mode_refuses_an_unattested_lane_merge(self):
        lane_head = self.branch_with_commit("lane/demo", "b.txt")
        merge = self.make_merge(lane_head)
        self.register("demo")
        import io
        stdin = sys.stdin
        sys.stdin = io.StringIO("\n".join(self.batch(merge)) + "\n")
        try:
            code = self.mod.main(["x", "--transaction", str(self.root)])
        finally:
            sys.stdin = stdin
        self.assertEqual(code, 1)


class ReplayTest(HookCheckTest):
    """attestation は 1 度きり ── 本物の hook を入れた repo で replay を試す。

    hooksPath には `reference-transaction` だけを置く。`scripts/git-hooks` を
    そのまま指すと pre-commit 系まで付いてきて、他所の repo では refuse する。
    hook は install root の hookcheck を呼ぶので、install root の形
    (scripts/git-hooks/ と harness/farm/) を repo の外に組む。
    """

    def setUp(self):
        super().setUp()
        install = Path(self.tmp.name) / "install"
        hooks = install / "scripts" / "git-hooks"
        hooks.mkdir(parents=True)
        hook = hooks / "reference-transaction"
        hook.write_text(
            (REPO / "scripts" / "git-hooks" / "reference-transaction").read_text(
                encoding="utf-8"), encoding="utf-8")
        hook.chmod(0o755)
        farm = install / "harness" / "farm"
        farm.mkdir(parents=True)
        for name in ("registry", "attest", "hookcheck"):
            (farm / f"{name}.py").write_text(
                (REPO / "harness" / "farm" / f"{name}.py").read_text(
                    encoding="utf-8"), encoding="utf-8")
        git(self.root, "config", "core.hooksPath", str(hooks))

    def merge(self, ref: str, message: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["GIT_CONFIG_GLOBAL"] = str(self.root / ".absent")
        env["GIT_CONFIG_SYSTEM"] = str(self.root / ".absent")
        return subprocess.run(
            ("git", "-C", str(self.root), "merge", "--no-ff", "-m", message, ref),
            capture_output=True, text=True, env=env)

    def test_a_consumed_attestation_cannot_be_replayed(self):
        """mint → merge → reset → 同じ lane を merge。2 度目は拒否。

        reset は registry も戻す ── lane を登録する前の commit まで戻れば、
        その tree にある空の lanes.jsonl が上書きしてくる。lane の判定が
        registry ではなく ref store に載っていることを、この経路で確かめる。
        """
        lane_head = self.branch_with_commit("lane/demo", "b.txt")
        self.register("demo")
        attest = self.mod._load(
            REPO / "harness" / "farm" / "attest.py", "farm_attest")
        attest.mint(self.root / "_dev" / "farm" / "attest", lane_head,
                    now=time.time())

        first = self.merge(lane_head, "Merge lane demo")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(git(self.root, "rev-parse", "HEAD^2").strip(), lane_head)

        git(self.root, "reset", "-q", "--hard", "HEAD~1")
        self.assertEqual(self.registry_path.read_text(encoding="utf-8"), "",
                         "reset が registry を空へ戻していること自体が前提")

        second = self.merge(lane_head, "second attempt")
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("no attestation", second.stderr)
        self.assertEqual(git(self.root, "rev-parse", "HEAD").strip(), self.base)


if __name__ == "__main__":
    unittest.main()
