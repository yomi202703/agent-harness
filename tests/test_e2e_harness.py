import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location("harnessctl_e2e", SCRIPTS / "harnessctl.py")
harnessctl = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = harnessctl
SPEC.loader.exec_module(harnessctl)


def provision_external_hook_scripts(home: Path) -> None:
    """Create the hook scripts the harness declares but does not own.

    A HOME the harness manages has to carry them, so an isolated one does too.
    Probe reports any that are absent, which would otherwise read as an
    unhealthy install for a reason none of these tests are about.
    """
    external = home / ".local" / "bin" / "tabby-claude-hook"
    external.parent.mkdir(parents=True, exist_ok=True)
    external.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    external.chmod(0o755)


class HarnessE2ETest(unittest.TestCase):
    def test_semantic_version_parser_handles_cli_output(self):
        self.assertEqual(
            harnessctl.parse_semantic_version("codex-cli 0.144.4"),
            (0, 144, 4),
        )
        self.assertIsNone(harnessctl.parse_semantic_version("codex unknown"))

    def test_real_repo_installs_probes_and_rolls_back_in_isolated_home(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            state = root / "state"
            settings = home / ".claude" / "settings.json"
            settings.parent.mkdir(parents=True)
            provision_external_hook_scripts(home)
            settings.write_text(
                json.dumps(
                    {
                        "permissions": {"allow": ["Read"]},
                        "hooks": {
                            "Stop": [
                                {
                                    "hooks": [
                                        {
                                            "type": "command",
                                            "command": "python3 /old/personal-ops-skill/skills/stream/scripts/hook_collect.py --event Stop",
                                        }
                                    ]
                                }
                            ]
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            manager = harnessctl.HarnessManager(
                ROOT, home=home, state_root=state, machine="mac-main"
            )
            transaction, _ = manager.install(
                replace=True, retire_legacy=True, dry_run=False
            )
            self.assertIsNotNone(transaction)
            self.assertEqual(manager.probe(), [])
            installed = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(installed["permissions"], {"allow": ["Read"]})
            projection = harnessctl.managed_hook_projection(installed)
            stop_command = projection["hooks"]["Stop"][0]["hooks"][0]["command"]
            self.assertIn(str(ROOT), stop_command)
            self.assertIn(str(home / "personal-ops"), stop_command)
            self.assertNotIn("/Users/user/Projects/personal-ops-skill", stop_command)
            manager.rollback(transaction)
            restored = json.loads(settings.read_text(encoding="utf-8"))
            self.assertIn("/old/personal-ops-skill/", restored["hooks"]["Stop"][0]["hooks"][0]["command"])
            self.assertFalse((home / ".codex" / "hooks.json").exists())

    def test_probe_reports_broken_claude_status_line(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            state = root / "state"
            settings = home / ".claude" / "settings.json"
            settings.parent.mkdir(parents=True)
            provision_external_hook_scripts(home)
            settings.write_text(
                json.dumps(
                    {
                        "statusLine": {
                            "type": "command",
                            "command": '"$HOME/.claude/hooks/missing"',
                        }
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            manager = harnessctl.HarnessManager(
                ROOT, home=home, state_root=state, machine="mac-main"
            )
            manager.install(replace=True, retire_legacy=True, dry_run=False)
            self.assertTrue(
                any("statusLine command failed" in failure for failure in manager.probe())
            )

    def test_probe_reports_missing_claude_hook_dependency(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            state = root / "state"
            settings = home / ".claude" / "settings.json"
            settings.parent.mkdir(parents=True)
            provision_external_hook_scripts(home)
            settings.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "Bash",
                                    "hooks": [
                                        {
                                            "type": "command",
                                            "command": '"$HOME/.claude/hooks/_python" "$HOME/.claude/hooks/guard.py"',
                                        }
                                    ],
                                }
                            ]
                        }
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            manager = harnessctl.HarnessManager(
                ROOT, home=home, state_root=state, machine="mac-main"
            )
            manager.install(replace=True, retire_legacy=True, dry_run=False)
            failures = manager.probe()
            self.assertTrue(any("guard.py" in failure for failure in failures))
            self.assertTrue(any("_python" in failure for failure in failures))

    def test_git_transport_is_fast_forward_only_and_refuses_dirty_tree(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            remote = root / "remote.git"
            first = root / "first"
            second = root / "second"
            subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)
            subprocess.run(["git", "clone", str(remote), str(first)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(first), "config", "user.email", "test@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(first), "config", "user.name", "Harness Test"], check=True)
            (first / "state.txt").write_text("one\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(first), "add", "state.txt"], check=True)
            subprocess.run(["git", "-C", str(first), "commit", "-m", "initial"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(first), "push", "-u", "origin", "HEAD"], check=True, capture_output=True)
            subprocess.run(["git", "clone", str(remote), str(second)], check=True, capture_output=True)
            (first / "state.txt").write_text("two\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(first), "commit", "-am", "update"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(first), "push"], check=True, capture_output=True)
            harnessctl.git_sync(second, "pull", False)
            self.assertEqual((second / "state.txt").read_text(encoding="utf-8"), "two\n")
            (second / "state.txt").write_text("dirty\n", encoding="utf-8")
            with self.assertRaisesRegex(harnessctl.SkillError, "clean worktree"):
                harnessctl.git_sync(second, "pull", False)


if __name__ == "__main__":
    unittest.main()
