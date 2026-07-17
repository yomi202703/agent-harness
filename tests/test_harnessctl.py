import importlib.util
import sys
import tempfile
import unittest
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
root = "{self.home / '.claude' / 'skills'}"
[targets.codex]
root = "{self.home / '.agents' / 'skills'}"
[inventory_roots]
claude = "{self.home / '.claude' / 'skills'}"
codex = "{self.home / '.agents' / 'skills'}"
codex_legacy = "{self.home / '.codex' / 'skills'}"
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
            "packages/tabby-claude-status/hooks/tabby-claude-hook": "#!/bin/sh\nexit 0\n",
            "harness/machines/default.toml": '''version = 1
device = "test-device"
python = "python3"
personal_ops_home = "{home}/personal-ops"
telemetry_home = "{home}/telemetry"
''',
            "harness/config/hooks.toml": '''version = 1
[[hooks]]
id = "test"
script = "hook.py"
claude_events = ["Stop"]
codex_events = ["Stop"]
args = ["--event", "{event}", "--surface", "{surface}"]
default_timeout = 5
''',
            "harness/config/settings.toml": '''version = 1
[env]
[statusLine]
type = "command"
command = '{python} "$HOME/.claude/statusline.py"'
''',
            "harness/config/mcp.toml": "version = 1\nservers = []\n",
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
        self.manager = harnessctl.HarnessManager(self.repo, self.home, self.state)

    def tearDown(self):
        self.temp.cleanup()

    def test_group_install_and_rollback(self):
        transaction, _ = self.manager.install(replace=True, retire_legacy=False, dry_run=False)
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
        self.assertTrue(any("AGENT_HARNESS_HOOK=test" in command for command in commands))
        self.assertEqual(
            {row["status"] for row in self.manager.audit()},
            {"ok-link", "ok-merge", "not-managed"},
        )
        self.manager.rollback(transaction)
        self.assertFalse((self.home / ".claude" / "CLAUDE.md").is_symlink())
        self.assertEqual((self.home / ".claude" / "CLAUDE.md").read_text(), "old global\n")
        self.assertFalse((self.home / ".agents" / "skills" / "demo").exists())
        restored = harnessctl.read_json(self.home / ".claude" / "settings.json", {})
        self.assertEqual(harnessctl.hook_commands(restored["hooks"]["Stop"][0]), ["keep-me"])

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
        fragment = harnessctl.read_json(self.manager.render_dir / "claude-hooks.json", {})
        merged = harnessctl.merge_hooks(settings, fragment)
        commands = [
            command
            for group in merged["hooks"]["Stop"]
            for command in harnessctl.hook_commands(group)
        ]
        self.assertIn("keep-me", commands)
        self.assertEqual(sum("AGENT_HARNESS_HOOK=test" in command for command in commands), 1)
        self.assertTrue(any("AGENT_HARNESS_HOOK=test" in command for command in commands))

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

    def test_declared_hooks_would_discard_the_merged_tree_which_is_why_render_refuses(self):
        # The damage the render guard prevents, pinned rather than asserted in
        # prose: install composes these two in this order, and merge_settings
        # takes a declared key whole. An empty [hooks] declaration would erase
        # the merged tree, the foreign group with it. The order is right for
        # every other key, so the guard belongs at render, and this test fails
        # if anyone removes it and reaches for a merge-side fix instead.
        live = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "keep-me"}]}]}}
        rendered = harnessctl.read_json(self.manager.render_dir / "claude-hooks.json", {})
        merged = harnessctl.merge_settings(harnessctl.merge_hooks(live, rendered), {"hooks": {}})
        self.assertEqual(merged, {})

    def test_managed_mcp_block_is_replaced_not_duplicated(self):
        original = 'model = "test"\n\n# BEGIN agent-harness managed MCP\nold = true\n# END agent-harness managed MCP\n'
        merged = harnessctl.replace_managed_mcp_block(
            original, '[mcp_servers."demo"]\ncommand = "demo"\n'
        )
        self.assertEqual(merged.count(harnessctl.MCP_BEGIN), 1)
        self.assertIn('model = "test"', merged)
        self.assertIn('[mcp_servers."demo"]', merged)


if __name__ == "__main__":
    unittest.main()
