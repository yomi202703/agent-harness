import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import json
import os
import shutil
from contextlib import chdir, redirect_stderr, redirect_stdout
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
MODULE_PATH = SCRIPTS / "harnessctl.py"
SPEC = importlib.util.spec_from_file_location("harnessctl", MODULE_PATH)
harnessctl = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = harnessctl
SPEC.loader.exec_module(harnessctl)


class HarnessctlTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.home = self.root / "home"
        self.state = self.root / "state"
        (self.repo / "skills" / "demo").mkdir(parents=True)
        (self.repo / "skills" / "demo" / "SKILL.md").write_text(
            "---\nname: demo\ndescription: Demo skill.\n---\n", encoding="utf-8"
        )
        (self.repo / "registry.toml").write_text(
            f'''version = 1
protected_runtime_paths = ["_dev"]
[targets.claude]
root = "{self.home / ".claude" / "skills"}"
[targets.codex]
root = "{self.home / ".agents" / "skills"}"
[inventory_roots]
claude = "{self.home / ".claude" / "skills"}"
codex = "{self.home / ".agents" / "skills"}"
codex_legacy = "{self.home / ".codex" / "skills"}"
[skills.demo]
source = "skills/demo"
targets = ["claude", "codex"]
''',
            encoding="utf-8",
        )
        files = {
            "harness/global/CLAUDE.md": "# Global\n",
            "harness/generated/AGENTS.md": "# Global\n# Codex adapter\n",
            "harness/agents/claude/demo.md": "---\nname: demo\n---\n",
            "harness/agents/codex/demo.toml": 'name = "demo"\n',
            "harness/quota/quota_common.py": "CLAUDE_PCT_FIELD = 'used_percentage'\n",
            "harness/quota/statusline.py": "raise SystemExit(0)\n",
            "harness/quota/agent-quota.py": "raise SystemExit(0)\n",
            "harness/quota/governor.py": "raise SystemExit(0)\n",
            "harness/machines/default.toml": """version = 1
device = "test-device"
python = "python3"
personal_ops_home = "{home}/personal-ops"
telemetry_home = "{home}/telemetry"
""",
            "harness/config/hooks.toml": """version = 1
[[hooks]]
id = "test"
script = "hook.py"
claude_events = ["Stop"]
codex_events = ["Stop"]
args = ["--event", "{event}", "--surface", "{surface}"]
default_timeout = 5
""",
            "harness/config/settings.toml": """version = 1
[env]
[statusLine]
type = "command"
command = '{python} "$HOME/.claude/statusline.py"'
""",
            "harness/config/mcp.toml": "version = 1\nservers = []\n",
            "harness/config/surfaces.toml": """version = 1
[surfaces.claude]
events = ["Stop"]
[surfaces.codex]
events = ["Stop"]
[surfaces.opencode]
events = []
""",
            "hook.py": "raise SystemExit(0)\n",
            "scripts/render_harness.py": "raise SystemExit(0)\n",
        }
        for relative, text in files.items():
            path = self.repo / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        global_file = self.home / ".claude" / "CLAUDE.md"
        global_file.parent.mkdir(parents=True)
        global_file.write_text("old global\n", encoding="utf-8")
        (self.home / ".claude" / "settings.json").write_text(
            '{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"keep-me"}]}]}}\n',
            encoding="utf-8",
        )
        self._prev_git_config_global = os.environ.get("GIT_CONFIG_GLOBAL")
        self._gitconfig_file = self.root / "gitconfig-global"
        self._gitconfig_file.write_text("", encoding="utf-8")
        os.environ["GIT_CONFIG_GLOBAL"] = str(self._gitconfig_file)
        self.manager = harnessctl.HarnessManager(self.repo, self.home, self.state)

    def tearDown(self):
        if self._prev_git_config_global is None:
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
        else:
            os.environ["GIT_CONFIG_GLOBAL"] = self._prev_git_config_global
        self.temp.cleanup()

    def test_retiring_the_last_surface_in_a_directory_is_allowed(self):
        # The guard built its safe roots only from the entries that still
        # exist, so removing the last entry under a directory also removed the
        # authority to clean that directory. The harness could install a file
        # and then never retire it, which is the state `tabby/claude-hook` was
        # found in: the only entry under ~/.local/bin, so dropping it raised
        # "refusing unsafe managed retirement path" on the file it had placed.
        # Tabby is gone, so the case is built here rather than borrowed.
        source = self.repo / "packages" / "solo" / "only-hook"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        dest = self.home / ".local" / "bin" / "only-hook"
        entry = harnessctl.SurfaceEntry("solo/only-hook", source, dest)

        base = self.manager.entries()
        self.manager.entries = lambda: [*base, entry]
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        self.assertTrue(dest.is_symlink())

        self.manager.entries = lambda: list(base)
        self.manager.install(replace=True, retire_legacy=True, dry_run=False)
        self.assertFalse(harnessctl.lexists(dest))

    def test_retiring_a_relatively_written_link_is_not_a_collision(self):
        # The managed record is written from the intended source, which is
        # always absolute; a link put there by an earlier tool can be relative
        # and still point at the same file. Comparing the two records verbatim
        # called that a collision and refused the retirement, which is what
        # blocked search-methods on 2026-07-31 (d-ah-20260731-001). 27 of the
        # 61 live entries were in this state.
        source = self.repo / "packages" / "solo" / "relative-hook"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        dest = self.home / ".local" / "bin" / "relative-hook"
        entry = harnessctl.SurfaceEntry("solo/relative-hook", source, dest)

        base = self.manager.entries()
        self.manager.entries = lambda: [*base, entry]
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        self.assertEqual(os.readlink(dest), str(source))

        relative = os.path.relpath(source, dest.parent)
        dest.unlink()
        dest.symlink_to(relative)
        self.assertEqual(os.readlink(dest), relative)

        self.manager.entries = lambda: list(base)
        self.manager.install(replace=True, retire_legacy=True, dry_run=False)
        self.assertFalse(harnessctl.lexists(dest))

    def test_retiring_a_link_that_moved_is_still_a_collision(self):
        # The companion: forgiving the spelling must not forgive a link that
        # now points somewhere else, which is the case the guard exists for.
        source = self.repo / "packages" / "solo" / "moved-hook"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        dest = self.home / ".local" / "bin" / "moved-hook"
        entry = harnessctl.SurfaceEntry("solo/moved-hook", source, dest)

        base = self.manager.entries()
        self.manager.entries = lambda: [*base, entry]
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)

        elsewhere = self.repo / "packages" / "solo" / "someone-elses-hook"
        elsewhere.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        dest.unlink()
        dest.symlink_to(elsewhere)

        self.manager.entries = lambda: list(base)
        with self.assertRaises(harnessctl.SkillError):
            self.manager.install(replace=True, retire_legacy=True, dry_run=False)
        self.assertTrue(harnessctl.lexists(dest))

    def test_a_path_the_harness_never_managed_is_still_refused(self):
        # The companion to the test above: widening the roots to cover what was
        # managed before must not widen them to cover anything at all.
        self.assertFalse(
            self.manager._managed_path_allowed(self.home / "unrelated" / "file.txt")
        )

    def test_group_install_and_rollback(self):
        transaction, _ = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        self.assertTrue((self.home / ".claude" / "CLAUDE.md").is_symlink())
        self.assertTrue((self.home / ".codex" / "AGENTS.md").is_symlink())
        self.assertTrue((self.home / ".agents" / "skills" / "demo").is_symlink())
        settings = harnessctl.read_json(self.home / ".claude" / "settings.json", {})
        commands = [
            command
            for group in settings["hooks"]["Stop"]
            for command in harnessctl.hook_commands(group)
        ]
        self.assertIn("keep-me", commands)
        self.assertTrue(
            any("AGENT_HARNESS_HOOK=test" in command for command in commands)
        )
        self.assertEqual(
            {row["status"] for row in self.manager.audit()},
            {"ok-link", "ok-merge", "ok-policy", "not-managed"},
        )
        self.manager.rollback(transaction)
        self.assertFalse((self.home / ".claude" / "CLAUDE.md").is_symlink())
        self.assertEqual(
            (self.home / ".claude" / "CLAUDE.md").read_text(), "old global\n"
        )
        self.assertFalse((self.home / ".agents" / "skills" / "demo").exists())
        restored = harnessctl.read_json(self.home / ".claude" / "settings.json", {})
        self.assertEqual(
            harnessctl.hook_commands(restored["hooks"]["Stop"][0]), ["keep-me"]
        )

    def test_new_render_directory_does_not_make_equal_installed_hooks_drift(self):
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        manager = harnessctl.HarnessManager(self.repo, self.home, self.state)
        rows = {
            row["name"]: row["status"]
            for row in manager.audit()
            if row["target"] == "surface"
        }
        self.assertEqual(rows["codex/hooks"], "ok-link")

    def test_group_rollback_preflights_all_children_before_restoring_any(self):
        transaction, _ = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        skill = self.home / ".agents" / "skills" / "demo"
        skill.unlink()
        skill.write_text("foreign change", encoding="utf-8")
        with self.assertRaisesRegex(harnessctl.SkillError, "harness rollback conflict"):
            self.manager.rollback(transaction)
        self.assertTrue((self.home / ".claude" / "CLAUDE.md").is_symlink())
        self.assertEqual(skill.read_text(encoding="utf-8"), "foreign change")

    def test_legacy_personal_ops_hook_is_replaced_without_touching_other_hooks(self):
        settings = {
            "hooks": {
                "Stop": [
                    {"hooks": [{"type": "command", "command": "keep-me"}]},
                    {
                        "hooks": [
                            {
                                "type": "command",
                                "command": "python3 /old/personal-ops-skill/skills/stream/scripts/hook_collect.py --event Stop",
                            }
                        ]
                    },
                ]
            }
        }
        fragment = harnessctl.read_json(
            self.manager.render_dir / "claude-hooks.json", {}
        )
        merged = harnessctl.merge_hooks(settings, fragment)
        commands = [
            command
            for group in merged["hooks"]["Stop"]
            for command in harnessctl.hook_commands(group)
        ]
        self.assertIn("keep-me", commands)
        self.assertEqual(
            sum("AGENT_HARNESS_HOOK=test" in command for command in commands), 1
        )
        self.assertTrue(
            any("AGENT_HARNESS_HOOK=test" in command for command in commands)
        )

    def test_declaring_a_key_empty_removes_it_rather_than_writing_it_empty(self):
        # An empty declaration says the key must carry nothing, and the JSON
        # shape of nothing is absence. Writing "env": {} back would leave the
        # file in a state audit reads as drift on every run.
        merged = harnessctl.merge_settings(
            {"env": {"CLAUDE_CODE_EFFORT_LEVEL": "max"}}, {"env": {}}
        )
        self.assertNotIn("env", merged)

    def test_declared_key_replaces_a_foreign_value_outright(self):
        declared = {"statusLine": {"type": "command", "command": "declared"}}
        merged = harnessctl.merge_settings(
            {"statusLine": {"type": "command", "command": "foreign"}}, declared
        )
        self.assertEqual(merged["statusLine"], declared["statusLine"])

    def test_declared_hooks_would_discard_the_merged_tree_which_is_why_render_refuses(
        self,
    ):
        # The damage the render guard prevents, pinned rather than asserted in
        # prose: install composes these two in this order, and merge_settings
        # takes a declared key whole. An empty [hooks] declaration would erase
        # the merged tree, the foreign group with it. The order is right for
        # every other key, so the guard belongs at render, and this test fails
        # if anyone removes it and reaches for a merge-side fix instead.
        live = {
            "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "keep-me"}]}]}
        }
        rendered = harnessctl.read_json(
            self.manager.render_dir / "claude-hooks.json", {}
        )
        merged = harnessctl.merge_settings(
            harnessctl.merge_hooks(live, rendered), {"hooks": {}}
        )
        self.assertEqual(merged, {})

    def test_managed_mcp_block_is_replaced_not_duplicated(self):
        original = 'model = "test"\n\n# BEGIN agent-harness managed MCP\nold = true\n# END agent-harness managed MCP\n'
        merged = harnessctl.replace_managed_mcp_block(
            original, '[mcp_servers."demo"]\ncommand = "demo"\n'
        )
        self.assertEqual(merged.count(harnessctl.MCP_BEGIN), 1)
        self.assertIn('model = "test"', merged)
        self.assertIn('[mcp_servers."demo"]', merged)

    def test_removed_agent_is_retired_from_both_surfaces(self):
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        claude_agent = self.home / ".claude" / "agents" / "demo.md"
        codex_agent = self.home / ".codex" / "agents" / "demo.toml"
        self.assertTrue(claude_agent.is_symlink())
        (self.repo / "harness" / "agents" / "claude" / "demo.md").unlink()
        (self.repo / "harness" / "agents" / "codex" / "demo.toml").unlink()
        manager = harnessctl.HarnessManager(self.repo, self.home, self.state)
        _, messages = manager.install(replace=True, retire_legacy=False, dry_run=False)
        self.assertFalse(os.path.lexists(claude_agent))
        self.assertFalse(os.path.lexists(codex_agent))
        self.assertTrue(any("RETIRE managed" in message for message in messages))

    def test_reconcile_after_pull_installs_retires_and_audits(self):
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        (self.repo / "skills" / "demo" / "new.txt").write_text(
            "pulled\n", encoding="utf-8"
        )
        messages = harnessctl.reconcile_after_pull(self.manager, dry_run=False)
        self.assertTrue((self.home / ".agents" / "skills" / "demo").is_symlink())
        self.assertTrue(
            (self.home / ".agents" / "skills" / "demo" / "new.txt").is_file()
        )
        self.assertTrue(any(message.startswith("transaction=") for message in messages))
        self.assertTrue(any("status=ok-link" in message for message in messages))

    def test_reconcile_after_pull_dry_run_does_not_mutate(self):
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        before = (self.home / ".claude" / "settings.json").read_bytes()
        messages = harnessctl.reconcile_after_pull(self.manager, dry_run=True)
        self.assertEqual(
            (self.home / ".claude" / "settings.json").read_bytes(), before
        )
        self.assertEqual(messages[-1], "DRY-RUN audit after install")

    def test_sync_pull_requires_machine_before_git_mutation(self):
        error = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"AGENT_HARNESS_MACHINE": ""}),
            mock.patch.object(harnessctl, "git_sync") as git_sync,
            redirect_stderr(error),
        ):
            result = harnessctl.main(
                ["--repo", str(self.repo), "sync", "pull", "--dry-run"]
            )
        self.assertEqual(result, 2)
        git_sync.assert_not_called()
        self.assertIn("sync pull requires --machine", error.getvalue())

    def test_removed_skill_is_retired_and_group_rollback_restores_it(self):
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        claude_skill = self.home / ".claude" / "skills" / "demo"
        codex_skill = self.home / ".agents" / "skills" / "demo"
        registry = self.repo / "registry.toml"
        registry.write_text(
            registry.read_text(encoding="utf-8").split("[skills.demo]", 1)[0],
            encoding="utf-8",
        )
        shutil.rmtree(self.repo / "skills" / "demo")
        manager = harnessctl.HarnessManager(self.repo, self.home, self.state)
        transaction, _ = manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        self.assertFalse(os.path.lexists(claude_skill))
        self.assertFalse(os.path.lexists(codex_skill))
        manager.rollback(transaction)
        self.assertTrue(claude_skill.is_symlink())
        self.assertTrue(codex_skill.is_symlink())

    def test_incomplete_group_is_recovered_before_next_mutation(self):
        group_id = "interrupted-group"
        harnessctl.atomic_write_json(
            self.state / "groups" / f"{group_id}.json",
            {"id": group_id, "status": "prepared"},
        )
        transaction, _ = self.manager.skills.install(group_id=group_id)
        self.assertIsNotNone(transaction)
        self.assertTrue((self.home / ".agents" / "skills" / "demo").is_symlink())
        messages = self.manager.recover_incomplete_groups()
        self.assertFalse(os.path.lexists(self.home / ".agents" / "skills" / "demo"))
        self.assertIn(f"RECOVERED {group_id}", messages)

    def test_legacy_group_without_status_is_already_committed(self):
        group_id = "legacy-committed"
        path = self.state / "groups" / f"{group_id}.json"
        harnessctl.atomic_write_json(
            path,
            {
                "id": group_id,
                "skill_transaction": "old-skill",
                "surface_transaction": "old-surface",
            },
        )
        self.assertEqual(self.manager.recover_incomplete_groups(), [])
        self.assertNotIn("status", harnessctl.read_json(path, {}))

    def test_removed_mcp_server_is_retired_but_foreign_server_survives(self):
        mcp = self.repo / "harness" / "config" / "mcp.toml"
        mcp.write_text(
            """version = 1
[[servers]]
name = "demo"
command = "demo-server"
""",
            encoding="utf-8",
        )
        (self.home / ".claude.json").write_text(
            json.dumps({"mcpServers": {"foreign": {"command": "keep"}}}),
            encoding="utf-8",
        )
        manager = harnessctl.HarnessManager(self.repo, self.home, self.state)
        manager.install(replace=True, retire_legacy=False, dry_run=False)
        installed = harnessctl.read_json(self.home / ".claude.json", {})["mcpServers"]
        self.assertIn("demo", installed)
        self.assertIn("foreign", installed)
        mcp.write_text("version = 1\nservers = []\n", encoding="utf-8")
        manager = harnessctl.HarnessManager(self.repo, self.home, self.state)
        manager.install(replace=True, retire_legacy=False, dry_run=False)
        retired = harnessctl.read_json(self.home / ".claude.json", {})["mcpServers"]
        self.assertNotIn("demo", retired)
        self.assertEqual(retired["foreign"], {"command": "keep"})

    def test_missing_mcp_environment_reference_fails_closed(self):
        variable = "AGENT_HARNESS_TEST_MISSING_SECRET"
        os.environ.pop(variable, None)
        (self.repo / "harness" / "config" / "mcp.toml").write_text(
            f"""version = 1
[[servers]]
name = "demo"
command = "demo-server"
[servers.env]
API_KEY = "{{env:{variable}}}"
""",
            encoding="utf-8",
        )
        manager = harnessctl.HarnessManager(self.repo, self.home, self.state)
        with self.assertRaisesRegex(harnessctl.SkillError, "undefined MCP environment"):
            manager.install_surfaces(replace=True, dry_run=False)

    def test_surface_manifest_rejects_unknown_hook_event(self):
        (self.repo / "harness" / "config" / "surfaces.toml").write_text(
            """version = 1
[surfaces.claude]
events = []
[surfaces.codex]
events = ["Stop"]
""",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(
            harnessctl.SkillError, "does not support hook event"
        ):
            harnessctl.HarnessManager(self.repo, self.home, self.state)

    def _gitconfig(self, hooks_path: str | None) -> Path:
        gitconfig = self.root / "gitconfig-global"
        gitconfig.write_text("", encoding="utf-8")
        if hooks_path is not None:
            subprocess.run(
                [
                    "git",
                    "config",
                    "--file",
                    str(gitconfig),
                    "core.hooksPath",
                    hooks_path,
                ],
                check=True,
                capture_output=True,
            )
        return gitconfig

    def _doctor_source_only(self, gitconfig: Path) -> tuple[int, str]:
        previous = os.environ.get("GIT_CONFIG_GLOBAL")
        os.environ["GIT_CONFIG_GLOBAL"] = str(gitconfig)
        argv = [
            "--repo",
            str(self.repo),
            "--home",
            str(self.home),
            "--state-root",
            str(self.state),
            "--machine",
            "default",
            "doctor",
            "--source-only",
        ]
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                code = harnessctl.main(argv)
        finally:
            if previous is None:
                os.environ.pop("GIT_CONFIG_GLOBAL", None)
            else:
                os.environ["GIT_CONFIG_GLOBAL"] = previous
        return code, buf.getvalue()

    def test_doctor_hooks_ok_when_global_hooksPath_is_present(self):
        hooks = self.root / "hooks"
        hooks.mkdir()
        for name in ("pre-commit", "pre-push"):
            path = hooks / name
            path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            path.chmod(0o755)
        gitconfig = self._gitconfig(str(hooks))
        code, out = self._doctor_source_only(gitconfig)
        self.assertEqual(code, 0, out)
        self.assertIn(f"HOOKS ok {hooks}", out)
        self.assertIn("SOURCE valid", out)

    def test_doctor_hooks_missing_when_global_hooksPath_is_absent(self):
        missing = self.root / "no-such-hooks"
        gitconfig = self._gitconfig(str(missing))
        code, out = self._doctor_source_only(gitconfig)
        self.assertEqual(code, 1, out)
        self.assertIn(f"HOOKS-MISSING {missing}", out)

    def test_doctor_hooks_unset_when_global_hooksPath_is_unset(self):
        gitconfig = self._gitconfig(None)
        code, out = self._doctor_source_only(gitconfig)
        self.assertEqual(code, 0, out)
        self.assertIn("HOOKS unset", out)
        self.assertIn("SOURCE valid", out)

    def _desired_hooks_dir(self) -> Path:
        return (self.manager.repo / "scripts" / "git-hooks-global")

    def _write_dispatcher(self) -> Path:
        hooks = self._desired_hooks_dir()
        hooks.mkdir(parents=True, exist_ok=True)
        for name in ("pre-commit", "pre-push"):
            path = hooks / name
            path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            path.chmod(0o755)
        return hooks

    def _read_global_hooks_path(self) -> str:
        return subprocess.run(
            ["git", "config", "--global", "core.hooksPath"],
            text=True,
            capture_output=True,
            check=False,
        ).stdout.strip()

    def test_install_sets_unset_global_hooksPath(self):
        gitconfig = self._gitconfig(None)
        os.environ["GIT_CONFIG_GLOBAL"] = str(gitconfig)
        _, messages = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        desired = self._desired_hooks_dir()
        self.assertIn(f"LINK git-hooks-global -> {desired}", messages)
        self.assertEqual(self._read_global_hooks_path(), str(desired))

    def test_global_hooks_rollback_restores_unset_key_and_preserves_other_keys(self):
        self._gitconfig_file.write_text('[test]\n\tkeep = untouched\n')
        transaction, _ = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        with self._gitconfig_file.open('a') as stream:
            stream.write('[later]\n\tkeep = also-untouched\n')
        self.manager.rollback(transaction)
        self.assertEqual(self._read_global_hooks_path(), '')
        self.assertIn('keep = untouched', self._gitconfig_file.read_text())
        self.assertIn('keep = also-untouched', self._gitconfig_file.read_text())

    def test_global_hooks_write_failure_restores_both_child_transactions_immediately(self):
        real_run = subprocess.run

        def fail_hook_write(args, **kwargs):
            if args[:2] == ['git', 'config'] and '--replace-all' in args and str(self._desired_hooks_dir()) in args:
                raise subprocess.CalledProcessError(4, args)
            return real_run(args, **kwargs)

        with mock.patch.object(harnessctl.subprocess, 'run', side_effect=fail_hook_write):
            with self.assertRaises(subprocess.CalledProcessError):
                self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        self.assertEqual((self.home / '.claude/CLAUDE.md').read_text(), 'old global\n')
        self.assertFalse(os.path.lexists(self.home / '.agents/skills/demo'))
        self.assertEqual(self._read_global_hooks_path(), '')
        groups = list((self.state / 'groups').glob('*.json'))
        self.assertEqual(len(groups), 1)
        self.assertEqual(harnessctl.read_json(groups[0], {})['status'], 'failed-restored')

    def test_global_hooks_foreign_change_blocks_rollback_before_child_restoration(self):
        transaction, _ = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        subprocess.run(['git', 'config', '--global', 'core.hooksPath', '/foreign/hooks'], check=True)
        with self.assertRaisesRegex(harnessctl.SkillError, 'global hooks rollback conflict'):
            self.manager.rollback(transaction)
        self.assertTrue((self.home / '.claude/CLAUDE.md').is_symlink())
        self.assertTrue((self.home / '.agents/skills/demo').is_symlink())
        self.assertEqual(self._read_global_hooks_path(), '/foreign/hooks')

    def test_global_hooks_incomplete_group_recovers_after_hook_write(self):
        transaction, _ = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        path = self.state / 'groups' / f'{transaction}.json'
        group = harnessctl.read_json(path, {})
        group['status'] = 'surfaces-committed'
        harnessctl.atomic_write_json(path, group)
        self.manager.recover_incomplete_groups()
        self.assertEqual(self._read_global_hooks_path(), '')
        self.assertFalse(os.path.lexists(self.home / '.agents/skills/demo'))

    def test_global_hooks_rollback_uses_original_config_selection(self):
        transaction, _ = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        other = self.root / 'other.gitconfig'
        other.write_text('[core]\n\thooksPath = /other/hooks\n')
        with mock.patch.dict(os.environ, {'GIT_CONFIG_GLOBAL': str(other)}):
            self.manager.rollback(transaction)
        self.assertEqual(self._read_global_hooks_path(), '')
        self.assertIn('/other/hooks', other.read_text())

    def test_global_hooks_rollback_preserves_explicit_empty_value(self):
        self._gitconfig_file.write_text('[core]\n\thooksPath =\n')
        transaction, _ = self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        self.manager.rollback(transaction)
        result = subprocess.run(['git', 'config', '--global', '--null', '--get-all', 'core.hooksPath'], capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout), (0, '\0'))

    def test_global_hooks_rollback_keeps_original_file_after_global_fallback_changes(self):
        git_home = self.root / 'git-home'
        xdg = git_home / '.config'
        original = xdg / 'git/config'
        original.parent.mkdir(parents=True)
        original.write_text('[test]\nkeep = original\n')
        env = dict(os.environ, HOME=str(git_home), XDG_CONFIG_HOME=str(xdg))
        env.pop('GIT_CONFIG_GLOBAL', None)
        with mock.patch.dict(os.environ, env, clear=True):
            transaction, _ = self.manager.install(replace=True, retire_legacy=False, dry_run=False)
            added = git_home / '.gitconfig'
            added.write_text('[test]\nkeep = new-file\n')
            self.manager.rollback(transaction)
        result = subprocess.run(['git', 'config', '--file', str(original), '--get', 'core.hooksPath'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('keep = original', original.read_text())
        self.assertEqual(added.read_text(), '[test]\nkeep = new-file\n')

    def test_global_hooks_preserves_foreign_value_in_other_global_file(self):
        git_home = self.root / 'git-home'
        xdg = git_home / '.config'
        foreign = xdg / 'git/config'
        foreign.parent.mkdir(parents=True)
        foreign.write_text('[core]\nhooksPath = /foreign/hooks\n')
        selected = git_home / '.gitconfig'
        selected.write_text('[test]\nkeep = selected\n')
        env = dict(os.environ, HOME=str(git_home), XDG_CONFIG_HOME=str(xdg))
        env.pop('GIT_CONFIG_GLOBAL', None)
        with mock.patch.dict(os.environ, env, clear=True):
            transaction, messages = self.manager.install(replace=True, retire_legacy=False, dry_run=False)
            self.assertIn('HOOKS-FOREIGN /foreign/hooks', messages)
            self.manager.rollback(transaction)
        self.assertEqual(foreign.read_text(), '[core]\nhooksPath = /foreign/hooks\n')
        self.assertEqual(selected.read_text(), '[test]\nkeep = selected\n')

    def test_global_hooks_preserves_included_foreign_and_empty_values(self):
        included = self.root / 'included.gitconfig'
        for value in ('/foreign/hooks', ''):
            with self.subTest(value=value):
                included.write_text(f'[core]\nhooksPath = {value}\n')
                self._gitconfig_file.write_text('[include]\npath = ' + json.dumps(str(included)) + '\n')
                before = (self._gitconfig_file.read_bytes(), included.read_bytes())
                transaction, messages = self.manager.install(replace=True, retire_legacy=False, dry_run=False)
                self.assertIn('HOOKS-FOREIGN included core.hooksPath', messages)
                self.manager.rollback(transaction)
                self.assertEqual((self._gitconfig_file.read_bytes(), included.read_bytes()), before)

    def test_global_hooks_relative_value_is_foreign_from_any_invocation_directory(self):
        self._gitconfig_file.write_text('[core]\nhooksPath = scripts/git-hooks-global\n')
        before = self._gitconfig_file.read_bytes()
        for directory in (self.repo, self.root):
            with self.subTest(directory=directory), chdir(directory):
                messages = self.manager._install_global_hooks(dry_run=True, group={})
                self.assertEqual(messages, ['HOOKS-FOREIGN scripts/git-hooks-global'])
        self.assertEqual(self._gitconfig_file.read_bytes(), before)

    def test_global_hooks_prewrite_crash_keeps_durable_recovery_record(self):
        real_run = subprocess.run

        def crash_hook_write(args, **kwargs):
            if args[:2] == ['git', 'config'] and '--replace-all' in args and str(self._desired_hooks_dir()) in args:
                group = harnessctl.read_json(next((self.state / 'groups').glob('*.json')), {})
                self.assertEqual(group['global_hooks_edit']['before'], [])
                raise SystemExit('simulated process death')
            return real_run(args, **kwargs)

        with mock.patch.object(harnessctl.subprocess, 'run', side_effect=crash_hook_write):
            with self.assertRaises(SystemExit):
                self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        self.manager.recover_incomplete_groups()
        self.assertEqual((self.home / '.claude/CLAUDE.md').read_text(), 'old global\n')
        self.assertFalse(os.path.lexists(self.home / '.agents/skills/demo'))
        self.assertEqual(self._read_global_hooks_path(), '')

    def test_global_hooks_restore_failure_leaves_children_for_recovery(self):
        transaction, _ = self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        real_run = subprocess.run

        def fail_hook_restore(args, **kwargs):
            if args[:2] == ['git', 'config'] and '--unset-all' in args:
                raise subprocess.CalledProcessError(4, args)
            return real_run(args, **kwargs)

        with mock.patch.object(harnessctl.subprocess, 'run', side_effect=fail_hook_restore):
            with self.assertRaises(subprocess.CalledProcessError):
                self.manager.rollback(transaction)
        self.assertTrue((self.home / '.claude/CLAUDE.md').is_symlink())
        self.assertTrue((self.home / '.agents/skills/demo').is_symlink())
        self.manager.recover_incomplete_groups()
        self.assertEqual((self.home / '.claude/CLAUDE.md').read_text(), 'old global\n')
        self.assertFalse(os.path.lexists(self.home / '.agents/skills/demo'))
        self.assertEqual(self._read_global_hooks_path(), '')

    def test_install_reports_already_wired_global_hooksPath(self):
        desired = self._desired_hooks_dir()
        gitconfig = self._gitconfig(str(desired))
        os.environ["GIT_CONFIG_GLOBAL"] = str(gitconfig)
        before = gitconfig.read_bytes()
        _, messages = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        self.assertIn("OK git-hooks-global already wired", messages)
        self.assertEqual(gitconfig.read_bytes(), before)
        self.assertEqual(self._read_global_hooks_path(), str(desired))

    def test_install_does_not_overwrite_foreign_global_hooksPath(self):
        foreign = str(self.root / "someone-elses-hooks")
        gitconfig = self._gitconfig(foreign)
        os.environ["GIT_CONFIG_GLOBAL"] = str(gitconfig)
        before = gitconfig.read_bytes()
        _, messages = self.manager.install(
            replace=True, retire_legacy=False, dry_run=False
        )
        self.assertIn(f"HOOKS-FOREIGN {foreign}", messages)
        self.assertEqual(gitconfig.read_bytes(), before)
        self.assertEqual(self._read_global_hooks_path(), foreign)

    def test_install_dry_run_does_not_write_global_hooksPath(self):
        gitconfig = self._gitconfig(None)
        os.environ["GIT_CONFIG_GLOBAL"] = str(gitconfig)
        before = gitconfig.read_bytes()
        _, messages = self.manager.install(
            replace=True, retire_legacy=False, dry_run=True
        )
        desired = self._desired_hooks_dir()
        self.assertIn(f"LINK git-hooks-global -> {desired}", messages)
        self.assertEqual(gitconfig.read_bytes(), before)
        self.assertEqual(self._read_global_hooks_path(), "")

    def test_install_then_doctor_does_not_report_hooks_missing(self):
        hooks = self._write_dispatcher()
        gitconfig = self._gitconfig(None)
        os.environ["GIT_CONFIG_GLOBAL"] = str(gitconfig)
        self.manager.install(replace=True, retire_legacy=False, dry_run=False)
        code, out = self._doctor_source_only(gitconfig)
        self.assertNotIn("HOOKS-MISSING", out)
        self.assertIn(f"HOOKS ok {hooks}", out)
        self.assertEqual(code, 0, out)

    def test_opencode_probe_reads_existing_agents_skill_surface(self):
        executable = self.root / "bin" / "opencode"
        executable.parent.mkdir()
        location = self.repo / "skills" / "demo" / "SKILL.md"
        executable.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, stat, sys\n"
            "assert os.environ.get('OPENCODE_DISABLE_CLAUDE_CODE_SKILLS') == '1'\n"
            "if sys.argv[1:] == ['--version']:\n"
            " print('1.18.3')\n"
            "elif sys.argv[1:] == ['debug', 'skill']:\n"
            " assert stat.S_ISREG(os.fstat(sys.stdout.fileno()).st_mode)\n"
            f" print(json.dumps([{{'name':'demo','location':{str(location)!r}}}]))\n"
            "elif sys.argv[1:] == ['debug', 'config']:\n"
            " print(json.dumps({'ok': True}))\n"
            "else:\n"
            " raise SystemExit(2)\n",
            encoding="utf-8",
        )
        executable.chmod(0o755)
        previous = os.environ.get("PATH", "")
        os.environ["PATH"] = str(executable.parent) + os.pathsep + previous
        try:
            self.assertEqual(self.manager.probe(surface="opencode"), [])
        finally:
            os.environ["PATH"] = previous

    def test_opencode_off_name_collision_is_reported_without_deleting_foreign(self):
        self.manager.set_skill_enabled('demo', False)
        foreign = self.home / 'foreign/demo/SKILL.md'
        foreign.parent.mkdir(parents=True)
        foreign.write_text('foreign')
        executable = self.root / 'bin/opencode'
        executable.parent.mkdir()
        executable.write_text('#!' + sys.executable + '\nimport json, sys\n'
                              'if sys.argv[1:] == ["--version"]: print("1.18.35")\n'
                              'elif sys.argv[1:] == ["debug", "skill"]: print(json.dumps([{'
                              '"name":"demo","location":' + repr(str(foreign)) + '}]))\n'
                              'else: print("{}")\n')
        executable.chmod(0o755)
        with mock.patch.dict(os.environ, {'PATH': str(executable.parent) + os.pathsep + os.environ['PATH']}):
            findings = self.manager.probe_opencode()
        self.assertTrue(any('foreign name conflict' in row for row in findings))
        self.assertEqual(foreign.read_text(), 'foreign')

    def test_cli_native_policy_error_has_no_traceback(self):
        gemini = self.home / '.gemini/settings.json'
        gemini.parent.mkdir()
        gemini.write_text('{"skills":{"enabled":false}}')
        stderr = io.StringIO()
        with redirect_stderr(stderr), redirect_stdout(io.StringIO()):
            code = harnessctl.main(['--repo', str(self.repo), '--home', str(self.home), '--state-root', str(self.state), 'install', '--replace'])
        self.assertEqual(code, 2)
        self.assertIn('ERROR', stderr.getvalue())
        self.assertNotIn('Traceback', stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
