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

    The repo currently declares none. The last one was Tabby's attention hook,
    removed with Tabby on 2026-07-30. The hook stays as the seam: the next
    external script the harness declares belongs here, and finding this empty
    is cheaper than rediscovering why probe fails.
    """
    home.mkdir(parents=True, exist_ok=True)


def audit_status(manager, name: str) -> str:
    """The status audit gives one surface, or `absent` when it reports on none.

    A missing row is the failure this file is about, so it reads as a value
    rather than raising: an undeclared key is not audited, and silence is
    exactly what it looked like the day nobody noticed.
    """
    for row in manager.audit():
        if row["name"] == name:
            return row["status"]
    return "absent"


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
            # The seeded stale personal-ops hook must be gone: managed legacy is
            # stripped on install. Asserted against the whole projection rather
            # than against whichever Stop hook the repo currently declares. The
            # form that named the successor has now broken three times: once when
            # Tabby was removed and no Stop hook was left, again minutes later
            # when a new one was registered, and again at the merge that brought
            # the session-cut watcher back onto Stop. What this test is about is
            # the strip, not the successor.
            self.assertNotIn("hook_collect.py", json.dumps(projection))
            # exec-guard reaching PreToolUse is a separate property and does not
            # depend on what else is declared.
            guard = [
                group
                for group in projection["hooks"]["PreToolUse"]
                if any("exec_guard.py" in hook["command"] for hook in group["hooks"])
            ]
            self.assertEqual(len(guard), 1)
            manager.rollback(transaction)
            restored = json.loads(settings.read_text(encoding="utf-8"))
            self.assertIn("/old/personal-ops-skill/", restored["hooks"]["Stop"][0]["hooks"][0]["command"])
            self.assertFalse((home / ".codex" / "hooks.json").exists())

    def test_injected_env_key_is_reported_as_drift_and_clears_when_removed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            settings = home / ".claude" / "settings.json"
            settings.parent.mkdir(parents=True)
            provision_external_hook_scripts(home)
            settings.write_text("{}\n", encoding="utf-8")
            manager = harnessctl.HarnessManager(
                ROOT, home=home, state_root=root / "state", machine="mac-main"
            )
            manager.install(replace=True, retire_legacy=True, dry_run=False)
            self.assertEqual(audit_status(manager, "claude/settings-env"), "ok-merge")
            installed = json.loads(settings.read_text(encoding="utf-8"))
            declared = installed["env"]
            # The table stopped being empty on 2026-07-30 when the compaction
            # override moved into it (d-ah-20260730-040, superseded by d-ah-20260930-191617). What is being tested
            # is unchanged: the declaration is the whole value, so a foreign key
            # is drift whether or not the table already carries one of ours.
            installed["env"] = dict(declared, CLAUDE_CODE_EFFORT_LEVEL="max")
            settings.write_text(json.dumps(installed) + "\n", encoding="utf-8")
            self.assertEqual(audit_status(manager, "claude/settings-env"), "drift")
            installed["env"] = declared
            settings.write_text(json.dumps(installed) + "\n", encoding="utf-8")
            self.assertEqual(audit_status(manager, "claude/settings-env"), "ok-merge")
            # Removing our own declared key is drift too, which is what the
            # first attempt at holding this value never had: it lived only in
            # the live file, so its disappearance was invisible.
            del installed["env"]
            settings.write_text(json.dumps(installed) + "\n", encoding="utf-8")
            self.assertEqual(audit_status(manager, "claude/settings-env"), "drift")

    def test_seized_status_line_is_reported_as_drift_and_clears_when_restored(self):
        # The other half of the accident, and the other branch of
        # settings_key_matches: env exercises the empty declaration, where
        # absence is the match, and this exercises the declared value, where
        # equality is. The seized command is the shape the bootstrap actually
        # wrote, routing the status line through its own `_python` shim.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            settings = home / ".claude" / "settings.json"
            settings.parent.mkdir(parents=True)
            provision_external_hook_scripts(home)
            settings.write_text("{}\n", encoding="utf-8")
            manager = harnessctl.HarnessManager(
                ROOT, home=home, state_root=root / "state", machine="mac-main"
            )
            manager.install(replace=True, retire_legacy=True, dry_run=False)
            self.assertEqual(audit_status(manager, "claude/settings-statusLine"), "ok-merge")
            installed = json.loads(settings.read_text(encoding="utf-8"))
            declared = installed["statusLine"]
            installed["statusLine"] = {
                "type": "command",
                "command": '"$HOME/.claude/hooks/_python" "$HOME/.claude/statusline.py"',
            }
            settings.write_text(json.dumps(installed) + "\n", encoding="utf-8")
            self.assertEqual(audit_status(manager, "claude/settings-statusLine"), "drift")
            # A machine that simply lacks the registration reads as drift too,
            # which is why install now writes the key on a machine that never
            # carried it rather than leaving the gap the accident arrived in.
            del installed["statusLine"]
            settings.write_text(json.dumps(installed) + "\n", encoding="utf-8")
            self.assertEqual(audit_status(manager, "claude/settings-statusLine"), "drift")
            installed["statusLine"] = declared
            settings.write_text(json.dumps(installed) + "\n", encoding="utf-8")
            self.assertEqual(audit_status(manager, "claude/settings-statusLine"), "ok-merge")

    def test_probe_reports_broken_claude_status_line(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / "home"
            state = root / "state"
            settings = home / ".claude" / "settings.json"
            settings.parent.mkdir(parents=True)
            provision_external_hook_scripts(home)
            settings.write_text("{}\n", encoding="utf-8")
            manager = harnessctl.HarnessManager(
                ROOT, home=home, state_root=state, machine="mac-main"
            )
            manager.install(replace=True, retire_legacy=True, dry_run=False)
            # The harness declares statusLine, so install repairs a broken value
            # rather than keeping it: the way to hold one now is to be handed it
            # after install, which is how the accident this detects arrived.
            installed = json.loads(settings.read_text(encoding="utf-8"))
            installed["statusLine"] = {
                "type": "command",
                "command": '"$HOME/.claude/hooks/missing"',
            }
            settings.write_text(json.dumps(installed) + "\n", encoding="utf-8")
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
