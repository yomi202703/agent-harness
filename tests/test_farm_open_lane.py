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
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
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
        # open は registry の行を commit するので、hook はこの repo の空の
        # hooksPath に限る。利用者の global hook を temp repo で走らせない。
        (self.root / "hooks").mkdir()
        git(self.repo, "config", "core.hooksPath", str(self.root / "hooks"))
        (self.repo / "contracts").mkdir()
        self.registry_path = self.repo / "contracts" / "lanes.jsonl"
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


class BaseAcceptance(OpenLaneTest):
    def set_acceptance(self, script: str, reason: str | None = None):
        path = self.repo / "contracts" / "alpha.toml"
        text = CONTRACT.format(lane="alpha", owned='["src/**"]')
        text = text.replace('["true"]', json.dumps([sys.executable, "-c", script]))
        if reason is not None:
            text += f"red_at_base = {json.dumps(reason)}\n"
        path.write_text(text, encoding="utf-8")
        git(self.repo, "add", "contracts/alpha.toml")
        git(self.repo, "commit", "-q", "-m", "acceptance")

    def assert_nothing_opened(self):
        self.assertEqual(self.registry_lanes(), [])
        self.assertFalse((self.root / "wt-alpha").exists())
        self.assertEqual(git(self.repo, "branch", "--list", "lane/alpha"), "")

    def run_and_check_cleanup(self):
        before = git(self.repo, "worktree", "list", "--porcelain")
        # Keep temporary directories under the test root, outside its repo,
        # so both the filesystem and git's worktree records can be inspected.
        with patch.object(self.mod.tempfile, "tempdir", str(self.root)):
            code, text = self.open_lane("alpha")
        self.assertEqual(list(self.root.glob("farm-base-check-*")), [])
        after = git(self.repo, "worktree", "list", "--porcelain")
        if code:
            self.assertEqual(before, after)
        else:
            self.assertNotIn("detached", after)
            self.assertEqual(after.count("worktree "), 2)
        return code, text

    def test_red_at_base_refuses_without_writing_and_bounds_output(self):
        self.set_acceptance(
            "import sys; [print(f'base-output-{i}') for i in range(35)]; "
            "sys.stdout.flush(); print('base-stderr', file=sys.stderr); sys.exit(7)")
        code, text = self.run_and_check_cleanup()
        self.assertEqual(code, 1, text)
        self.assertIn("refusing alpha", text)
        self.assertIn("check: exit 7 at base", text)
        self.assertIn("NEXT: fix the base, narrow the command", text)
        self.assertIn('red_at_base = "<reason>"', text)
        tail = [line for line in text.splitlines() if "base-output-" in line
                or "base-stderr" in line]
        self.assertEqual(len(tail), 20)
        self.assertIn("base-output-34", text)
        self.assertIn("base-stderr", text)
        self.assertNotIn("base-output-0\n", text)
        self.assert_nothing_opened()

    def test_declared_red_opens_and_names_the_reason(self):
        self.set_acceptance("print('hidden-output'); raise SystemExit(3)",
                            "lane adds the missing test")
        code, text = self.run_and_check_cleanup()
        self.assertEqual(code, 0, text)
        self.assertIn("check: exit 3 at base", text)
        self.assertIn("lane adds the missing test", text)
        self.assertNotIn("hidden-output", text)
        self.assertEqual(len(self.registry_lanes()), 1)

    def test_green_opens_using_the_detached_base_as_cwd(self):
        # A dirty file outside owned paths must not reach the base check.
        self.set_acceptance(
            "import pathlib, subprocess; "
            "assert pathlib.Path('docs/a.md').read_text() == 'hi\\n'; "
            "assert subprocess.run(['git', 'symbolic-ref', '-q', 'HEAD'], "
            "capture_output=True).returncode != 0; print('hidden-output'); "
            "pathlib.Path('generated').write_text('untracked')")
        (self.repo / "docs" / "a.md").write_text("dirty\n", encoding="utf-8")
        code, text = self.run_and_check_cleanup()
        self.assertEqual(code, 0, text)
        self.assertNotIn("hidden-output", text)
        self.assertEqual((self.repo / "docs" / "a.md").read_text(), "dirty\n")

    def test_stale_declaration_opens_with_a_note(self):
        self.set_acceptance("print('hidden-output')", "lane adds the test")
        code, text = self.run_and_check_cleanup()
        self.assertEqual(code, 0, text)
        self.assertIn("check: passes at base", text)
        self.assertIn("stale red_at_base: lane adds the test", text)
        self.assertNotIn("hidden-output", text)

    def test_all_acceptances_run_even_when_one_refuses(self):
        self.set_acceptance("raise SystemExit(2)")
        path = self.repo / "contracts" / "alpha.toml"
        with path.open("a", encoding="utf-8") as fh:
            fh.write('\n[[acceptance]]\nname = "second"\ncommand = ["false"]\n')
        git(self.repo, "add", "contracts/alpha.toml")
        git(self.repo, "commit", "-q", "-m", "second acceptance")
        code, text = self.run_and_check_cleanup()
        self.assertEqual(code, 1, text)
        self.assertIn("check: exit 2 at base", text)
        self.assertIn("second: exit 1 at base", text)
        self.assert_nothing_opened()

    def test_command_cannot_start_refuses_and_cleans_up(self):
        self.set_acceptance("pass")
        path = self.repo / "contracts" / "alpha.toml"
        path.write_text(path.read_text().replace(
            json.dumps([sys.executable, "-c", "pass"]),
            '["/nonexistent-farm-command"]'), encoding="utf-8")
        code, text = self.run_and_check_cleanup()
        self.assertEqual(code, 1, text)
        self.assertIn("check: cannot run command", text)
        self.assert_nothing_opened()

    def test_exception_after_worktree_add_cleans_registration(self):
        for error in (RuntimeError, KeyboardInterrupt):
            for directory_state in ("complete", "incomplete", "missing"):
                with self.subTest(error=error, directory_state=directory_state):
                    before = git(self.repo, "worktree", "list", "--porcelain")
                    original_git = self.mod._git

                    def interrupted_add(repo, *args):
                        result = original_git(repo, *args)
                        if args[:2] == ("worktree", "add"):
                            self.assertEqual(result.returncode, 0, result.stderr)
                            if directory_state == "missing":
                                self.mod.shutil.rmtree(Path(args[-2]))
                            elif directory_state == "incomplete":
                                (Path(args[-2]) / ".git").unlink()
                            raise error("interrupted after registration")
                        return result

                    with patch.object(self.mod.tempfile, "tempdir", str(self.root)), \
                            patch.object(self.mod, "_git", side_effect=interrupted_add):
                        with self.assertRaises(error):
                            self.open_lane("alpha")
                    self.assertEqual(git(self.repo, "worktree", "list", "--porcelain"),
                                     before)
                    self.assertEqual(list(self.root.glob("farm-base-check-*")), [])
                    self.assert_nothing_opened()

    def test_tmpdir_inside_repository_is_refused_before_worktree_add(self):
        inside = self.repo / "temporary"
        inside.mkdir()
        alias = self.root / "temporary-alias"
        alias.symlink_to(inside, target_is_directory=True)
        for parent in (inside, alias):
            with self.subTest(parent=parent):
                before = git(self.repo, "worktree", "list", "--porcelain")
                with patch.dict(os.environ, {"TMPDIR": str(parent)}), \
                        patch.object(self.mod.tempfile, "tempdir", None), \
                        patch.object(self.mod, "_git", wraps=self.mod._git) as calls:
                    code, text = self.open_lane("alpha")
                self.assertEqual(code, 1, text)
                self.assertIn("temporary directory is inside the repository", text)
                self.assertIn("NEXT: set TMPDIR", text)
                self.assertFalse(any(call.args[1:3] == ("worktree", "add")
                                     for call in calls.call_args_list))
                self.assertEqual(list(inside.iterdir()), [])
                self.assertEqual(git(self.repo, "worktree", "list", "--porcelain"),
                                 before)
                self.assert_nothing_opened()

    def test_existing_refusals_do_not_run_base_commands(self):
        self.set_acceptance("raise SystemExit(8)")
        (self.repo / "src" / "a.py").write_text("dirty\n", encoding="utf-8")
        with patch.object(self.mod, "check_base") as check:
            code, text = self.open_lane("alpha")
        self.assertEqual(code, 1, text)
        check.assert_not_called()
        self.assert_nothing_opened()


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


class TheOpenRowIsCommitted(OpenLaneTest):
    """open は追記した registry の行を、それだけ main に commit する
    (d-ah-20261015-140655)。commit が拒まれたら行も worktree も branch も残さない。"""

    def status(self) -> str:
        return git(self.repo, "status", "--porcelain", "--untracked-files=all")

    def test_the_row_is_committed_alone_and_the_main_tree_is_clean(self):
        base = git(self.repo, "rev-parse", "HEAD").strip()
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.status(), "")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD~1").strip(), base)
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s").strip(),
                         "farm: open alpha")
        self.assertEqual(git(self.repo, "diff", "--name-only", "HEAD~1", "HEAD"),
                         "contracts/lanes.jsonl\n")
        rows = [json.loads(line) for line in git(
            self.repo, "show", "HEAD:contracts/lanes.jsonl").splitlines()]
        self.assertEqual([(r["lane"], r["base_commit"]) for r in rows],
                         [("alpha", base)])
        # lane は登録 commit の前から切る。base_commit と一致する。
        self.assertEqual(git(self.repo, "rev-parse", "lane/alpha").strip(), base)

    def test_a_refused_commit_leaves_nothing_behind(self):
        hook = self.root / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\necho refused by fixture >&2\nexit 1\n",
                        encoding="utf-8")
        hook.chmod(0o755)
        head = git(self.repo, "rev-parse", "HEAD").strip()
        worktrees = git(self.repo, "worktree", "list", "--porcelain")
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 1, text)
        self.assertIn("refused by fixture", text)
        self.assertIn("nothing was left", text)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD").strip(), head)
        self.assertEqual(self.registry_lanes(), [])
        self.assertEqual(self.status(), "")
        self.assertFalse((self.root / "wt-alpha").exists())
        self.assertEqual(git(self.repo, "worktree", "list", "--porcelain"), worktrees)
        self.assertEqual(git(self.repo, "branch", "--list", "lane/alpha"), "")

    def test_a_detached_head_refuses_before_anything_is_written(self):
        git(self.repo, "checkout", "-q", "--detach")
        code, text = self.open_lane("alpha")
        self.assertEqual(code, 1, text)
        self.assertIn("detached HEAD", text)
        self.assertEqual(self.registry_lanes(), [])
        self.assertFalse((self.root / "wt-alpha").exists())
        self.assertEqual(git(self.repo, "branch", "--list", "lane/alpha"), "")

    def test_a_refused_commit_preserves_concurrent_peer_registry_changes(self):
        close = self.mod._load("close_lane")
        original_load = self.mod._load
        original_git = close._commit_git
        hook = self.root / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\necho refused by fixture >&2\nexit 1\n",
                        encoding="utf-8")
        hook.chmod(0o755)
        base = git(self.repo, "rev-parse", "HEAD").strip()
        worktrees = git(self.repo, "worktree", "list", "--porcelain")
        peer = dict(lane="peer", worktree=str(self.root / "wt-peer"),
                    contract="contracts/peer.toml", contract_sha256="b" * 64,
                    base_commit=base, opened_at="2026-10-15T00:00:00Z",
                    closed_at="2026-10-15T00:01:00Z",
                    abandoned=[dict(hash="c" * 40, subject="peer work")])
        # Keep the peer's formatting and metadata, not just LaneEntry fields.
        committed_peer = json.dumps(peer) + "\n"
        pending_peer = json.dumps({**peer, "lane": "pending-peer"}) + "\n"
        peer_head = None

        def commit_peer_then_refuse(repo, env, *args, **kwargs):
            nonlocal peer_head
            if args[:4] == ("hook", "run", "--ignore-missing", "pre-commit"):
                # A separate index models a peer committing after open appended
                # its row, before the target's pre-commit hook refuses the open.
                peer_env = {**env, "GIT_INDEX_FILE": str(self.root / "peer-index")}
                original_git(repo, peer_env, "read-tree", "HEAD")
                blob = original_git(repo, peer_env, "hash-object", "-w", "--stdin",
                                    input=committed_peer).strip()
                original_git(repo, peer_env, "update-index", "--cacheinfo",
                             "100644", blob, "contracts/lanes.jsonl")
                tree = original_git(repo, peer_env, "write-tree").strip()
                peer_head = original_git(repo, peer_env, "commit-tree", tree,
                                         "-p", base, "-m", "concurrent peer").strip()
                original_git(repo, peer_env, "update-ref", "refs/heads/main",
                             peer_head, base)
                git(repo, "reset", "-q", "HEAD", "--", "contracts/lanes.jsonl")
                with self.registry_path.open("a", encoding="utf-8") as fh:
                    fh.write(committed_peer + pending_peer)
            return original_git(repo, env, *args, **kwargs)

        def load(name):
            return close if name == "close_lane" else original_load(name)

        with patch.object(self.mod, "_load", side_effect=load), \
                patch.object(close, "_commit_git", side_effect=commit_peer_then_refuse):
            code, text = self.open_lane("alpha")
        self.assertEqual(code, 1, text)
        self.assertIn("refused by fixture", text)
        self.assertIsNotNone(peer_head)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD").strip(), peer_head)
        self.assertEqual(git(self.repo, "show", "HEAD:contracts/lanes.jsonl"),
                         committed_peer)
        self.assertEqual(self.registry_path.read_text(encoding="utf-8"),
                         committed_peer + pending_peer)
        self.assertEqual(git(self.repo, "diff", "--cached"), "")
        self.assertEqual(git(self.repo, "diff", "--numstat"),
                         "1\t0\tcontracts/lanes.jsonl\n")
        self.assertFalse((self.root / "wt-alpha").exists())
        self.assertEqual(git(self.repo, "worktree", "list", "--porcelain"),
                         worktrees.replace(base, peer_head))
        self.assertEqual(git(self.repo, "branch", "--list", "lane/alpha"), "")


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
    def test_a_live_process_in_a_sibling_worktree_touching_an_owned_file_halts(self):
        path = self.existing_lane("beta", ["docs/**"], worktree=True,
                                  touched=["src/shared.py"])
        self.mod.live_cwds = lambda: [str(path.resolve())]
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 1)
        self.assertIn("(c)", text)
        self.assertIn("src/shared.py", text)
        self.assertEqual(self.registry_lanes(), [])

    def test_a_live_process_in_a_disjoint_sibling_worktree_opens(self):
        """2026-10-06 まで halt。idle な shell 1 本で farm が閉じた形。"""
        path = self.existing_lane("beta", ["docs/**"], worktree=True)
        self.mod.live_cwds = lambda: [str(path.resolve())]
        code, text = self.open_lane("alpha", independent_of=["beta"])
        self.assertEqual(code, 0, text)
        self.assertNotIn("(c)", text)
        self.assertEqual(len(self.registry_lanes()), 1)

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
