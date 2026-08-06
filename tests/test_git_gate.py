"""git_gate ── leak gate の無い repo での commit / push を止める。

判定材料が repo の state(hook が在るか、実行可能か、leak-check の物か)なので、
test も本物の git repo を作って回す。command 文字列だけを見る test は、この hook が
避けようとしている「綴りを変えれば抜けられる」性質をそのまま test に持ち込む。
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "hooks" / "git_gate.py"
LEAK_HOOK_BODY = "#!/bin/sh\n# leak-check ── stub for tests\nexit 0\n"

# このマシンには global の core.hooksPath があり、その先は本物の leak-check hook。
# 素で test repo を作ると全部が「gate 済み」になり、hooks-absent の test が一つも
# 意味を持たなくなる(最初に書いた時これで通ってしまった)。git 2.32 以降の
# GIT_CONFIG_GLOBAL / GIT_CONFIG_SYSTEM で config 階層を切り、repo-local だけを見る。
ISOLATED = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def run_gate(command: str, cwd: str) -> tuple[int, str]:
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": cwd,
    }
    done = subprocess.run(
        ["python3", str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        env=ISOLATED,
    )
    return done.returncode, done.stderr


def git(repo: str, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env=ISOLATED)


class GitGateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(self.tmp.name)
        git(self.repo, "init", "-q")
        self.addCleanup(self.tmp.cleanup)

    def hooks_dir(self) -> Path:
        path = Path(self.repo) / ".git" / "hooks"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def install_gate(self, *, executable: bool = True, body: str = LEAK_HOOK_BODY) -> None:
        for name in ("pre-commit", "pre-push"):
            target = self.hooks_dir() / name
            target.write_text(body)
            target.chmod(0o755 if executable else 0o644)

    # ── hooks-absent ────────────────────────────────────────────────────────

    def test_commit_without_hooks_is_blocked(self):
        rc, err = run_gate("git commit -m wip", self.repo)
        self.assertEqual(rc, 2)
        self.assertIn("hooks-absent", err)

    def test_push_without_hooks_is_blocked(self):
        rc, _ = run_gate("git push origin main", self.repo)
        self.assertEqual(rc, 2)

    def test_commit_with_hooks_installed_is_allowed(self):
        self.install_gate()
        rc, err = run_gate("git commit -m wip", self.repo)
        self.assertEqual(rc, 0, err)

    def test_hook_without_exec_bit_is_blocked(self):
        """git は実行ビットの無い hook を黙って飛ばす ── 在るのに効いていない状態。"""
        self.install_gate(executable=False)
        rc, err = run_gate("git commit -m wip", self.repo)
        self.assertEqual(rc, 2)
        self.assertIn("not executable", err)

    def test_someone_elses_hook_does_not_satisfy_the_gate(self):
        self.install_gate(body="#!/bin/sh\nnpx lint-staged\n")
        rc, err = run_gate("git commit -m wip", self.repo)
        self.assertEqual(rc, 2)
        self.assertIn("not a leak-check hook", err)

    def test_core_hookspath_is_honoured(self):
        elsewhere = Path(self.repo) / "tooling" / "hooks"
        elsewhere.mkdir(parents=True)
        for name in ("pre-commit", "pre-push"):
            target = elsewhere / name
            target.write_text(LEAK_HOOK_BODY)
            target.chmod(0o755)
        git(self.repo, "config", "core.hooksPath", "tooling/hooks")
        rc, err = run_gate("git commit -m wip", self.repo)
        self.assertEqual(rc, 0, err)

    def test_global_hookspath_with_a_tilde_is_honoured(self):
        """global 設定 + `~` 始まりの path。このマシンの実際の形であり、最初の実装が
        `config --get` の生テキストを repo に join して `<repo>/~/…` を作り、
        完全に gate されている repo を hooks-absent と誤判定した経路そのもの。"""
        home = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", home]))
        hooks = Path(home) / "gate-hooks"
        hooks.mkdir()
        for name in ("pre-commit", "pre-push"):
            target = hooks / name
            target.write_text(LEAK_HOOK_BODY)
            target.chmod(0o755)
        config = Path(home) / "gitconfig"
        config.write_text("[core]\n\thooksPath = ~/gate-hooks\n")
        env = {
            **os.environ,
            "HOME": home,
            "GIT_CONFIG_GLOBAL": str(config),
            "GIT_CONFIG_SYSTEM": os.devnull,
        }
        done = subprocess.run(
            ["python3", str(SCRIPT)],
            input=json.dumps({
                "tool_name": "Bash",
                "tool_input": {"command": "git commit -m wip"},
                "cwd": self.repo,
            }),
            capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_optout_marker_releases_the_gate(self):
        (Path(self.repo) / ".git" / "leak-check-optout").write_text("")
        rc, err = run_gate("git commit -m wip", self.repo)
        self.assertEqual(rc, 0, err)

    # ── どの repo を見るか ──────────────────────────────────────────────────

    def test_git_c_names_the_repo_from_outside(self):
        outside = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", outside]))
        rc, err = run_gate(f"git -C {self.repo} commit -m wip", outside)
        self.assertEqual(rc, 2)
        self.assertIn(self.repo, err)

    def test_leading_cd_names_the_repo(self):
        outside = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", outside]))
        rc, _ = run_gate(f"cd {self.repo} && git commit -m wip", outside)
        self.assertEqual(rc, 2)

    def test_outside_any_work_tree_is_allowed(self):
        """repo でないなら git 自身が失敗する ── ここで止める物は無い。"""
        outside = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", outside]))
        rc, err = run_gate("git commit -m wip", outside)
        self.assertEqual(rc, 0, err)

    # ── verify-bypassed ─────────────────────────────────────────────────────

    def test_no_verify_is_blocked_even_with_hooks_installed(self):
        self.install_gate()
        rc, err = run_gate("git commit --no-verify -m wip", self.repo)
        self.assertEqual(rc, 2)
        self.assertIn("verify-bypassed", err)

    def test_push_no_verify_is_blocked(self):
        self.install_gate()
        rc, err = run_gate("git push --no-verify origin main", self.repo)
        self.assertEqual(rc, 2)
        self.assertIn("verify-bypassed", err)

    def test_commit_short_n_is_blocked(self):
        """commit の -n は --no-verify。"""
        self.install_gate()
        rc, err = run_gate("git commit -n -m wip", self.repo)
        self.assertEqual(rc, 2)
        self.assertIn("verify-bypassed", err)

    def test_an_unrelated_dash_n_elsewhere_on_the_line_is_not_a_bypass(self):
        """`-n` は head/sort/grep/sh の常用 flag。行のどこかに在るだけで bypass 扱いに
        すると、hook を live にした直後に書いた最初のコマンドが落ちる(実際に落ちた)。"""
        self.install_gate()
        for command in (
            "sh -n hooks/pre-commit && git commit -m wip",
            "git commit -m wip && git log -n 1",
            "grep -n leak hooks/pre-commit; git commit -m wip",
        ):
            with self.subTest(command=command):
                rc, err = run_gate(command, self.repo)
                self.assertEqual(rc, 0, err)

    def test_merely_mentioning_no_verify_is_not_a_bypass(self):
        self.install_gate()
        rc, err = run_gate(
            "grep -- --no-verify hooks/pre-commit && git commit -m wip", self.repo)
        self.assertEqual(rc, 0, err)

    def test_push_short_n_is_a_dry_run_and_is_allowed(self):
        """push の -n は --dry-run ── 何も公開しないので止める理由が無い。"""
        self.install_gate()
        rc, err = run_gate("git push -n origin main", self.repo)
        self.assertEqual(rc, 0, err)

    # ── 対象外 ──────────────────────────────────────────────────────────────

    def test_git_add_is_not_gated(self):
        rc, err = run_gate("git add -A", self.repo)
        self.assertEqual(rc, 0, err)

    def test_read_only_git_is_not_gated(self):
        for command in ("git log --oneline", "git status", "git diff HEAD"):
            with self.subTest(command=command):
                rc, err = run_gate(command, self.repo)
                self.assertEqual(rc, 0, err)

    def test_non_bash_tool_is_ignored(self):
        payload = {"tool_name": "Read", "tool_input": {"file_path": "/x"}, "cwd": self.repo}
        done = subprocess.run(
            ["python3", str(SCRIPT)],
            input=json.dumps(payload), capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0)

    def test_unparseable_payload_is_allowed(self):
        """parse 失敗は exec-guard が同じ event で deny する ── 二重に鳴らさない。"""
        done = subprocess.run(
            ["python3", str(SCRIPT)],
            input="not json", capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0)


if __name__ == "__main__":
    unittest.main()
