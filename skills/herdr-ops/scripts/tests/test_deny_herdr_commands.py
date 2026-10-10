"""The Bash hook refuses exactly the Never list and nothing else (sweep of 2026-10-05)."""
import json
import os
import subprocess
import sys
import unittest

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deny_herdr_commands.py")
sys.path.insert(0, os.path.dirname(HOOK))
import deny_herdr_commands as D  # noqa: E402
from tests.inproc import process_level  # noqa: E402

REFUSED = [
    "herdr server stop",
    "herdr update",
    "herdr server reload-config --json",
    "herdr server update-agent-manifests",
    "herdr integration install claude",
    "herdr integration uninstall",
    "herdr machine add box2",
    "herdr machine remove box2",
    "herdr --machine box2 tab list --json",
    "herdr pane split --target w1",
    "herdr workspace create",
    "herdr workspace close ws_1",
    "herdr",
    "herdr tab",
    "herdr tab list",
    "herdr agent read",
    "herdr status",
    "cd ~/x && herdr server stop",
    "herdr tab list --json; herdr server stop",
    "HERDR_ENV=1 herdr update",
    "sudo herdr update",
    "$HERDR_BIN_PATH server stop",
    "/opt/homebrew/bin/herdr pane split",
    "python3 -c 'send(\"command.invoke\")'",
]
ALLOWED = [
    "herdr status --json",
    "herdr tab list --json",
    "herdr agent explain w1",
    "herdr agent read w1 --source visible",
    "herdr agent get w1 --json",
    "herdr api schema --output /tmp/schema.json",
    "herdr tab list --help",
    "herdr server stop --help",
    "herdr pane split -h",
    "python3 ~/.claude/skills/herdr-ops/scripts/spawn.py --kind claude --name w1 --created-file /tmp/l.json",
    "echo 'herdr server stop'",
    "grep -n 'herdr update' reference/ops/hot-path.md",
    "git status && ls",
    "",
]


def hook(command):
    done = subprocess.run([sys.executable, HOOK], input=json.dumps({"tool_name": "Bash",
                                                                   "tool_input": {"command": command}}),
                         capture_output=True, text=True)
    return done.returncode, done.stdout


class DenyHerdrCommandsTests(unittest.TestCase):
    def test_the_never_list_is_refused(self):
        for command in REFUSED:
            with self.subTest(command=command):
                self.assertIsNotNone(D.decide(command), command)

    def test_everything_else_passes(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertIsNone(D.decide(command), command)

    @process_level
    def test_the_hook_output_is_a_deny_decision_with_the_move(self):
        code, out = hook("herdr server stop")
        self.assertEqual(code, 0)
        decision = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("acts on the whole server", decision["permissionDecisionReason"])
        self.assertIn("spawn.py", decision["permissionDecisionReason"])
        code, out = hook("herdr agent explain w1")
        self.assertEqual((code, out), (0, ""))

    @process_level
    def test_malformed_input_passes(self):
        done = subprocess.run([sys.executable, HOOK], input="not json", capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
