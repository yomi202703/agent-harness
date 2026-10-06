"""PreToolUse Bash guard ── idle waiting refuses, ordinary work still passes."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "harness" / "hooks" / "idle_wait_guard.py"
spec = importlib.util.spec_from_file_location("idle_wait_guard", GUARD)
assert spec is not None and spec.loader is not None
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def run(payload):
    return subprocess.run([sys.executable, str(GUARD)],
                          input=payload if isinstance(payload, str) else json.dumps(payload),
                          capture_output=True, text=True)


@pytest.mark.parametrize("command", [
    "sleep 5; echo .", "sleep 23; echo .", "sleep 24; echo .",
    "sleep 3599; echo waited", "sleep 10", "sleep 2", "sleep 0.5",
    "sleep 5 && echo .", "sleep 5\nprintf '.'\ndate\ntrue\n:",
    "sleep 5; sleep 23; echo .", "sleep 1m; echo waited",
    "sleep '5'; echo .", "sleep 5;\necho .", "sleep 5 &&\necho .",
])
@pytest.mark.parametrize("background", [False, True])
def test_idle_wait_refuses_in_both_modes(command, background):
    assert guard.find_violation(command, background) == "rule-1 idle-sleep"


@pytest.mark.parametrize("command", [
    "sleep 30; grep -c x log; date",
    "sleep 5; tail -8 log", "sleep 5 && head log", "sleep 5\ncat log",
    "sleep 5; wc -l log; ls; stat log; ps -p 123", "date; sleep 5; grep -c x log",
])
def test_foreground_peek_refuses(command):
    assert guard.find_violation(command) == "rule-2 foreground-peek"
    assert guard.find_violation(command, True) is None


@pytest.mark.parametrize("command", [
    "until test -f done; do sleep 30; done; tail log",
    "while kill -0 123; do sleep 30; done; echo finished",
    "until [ -f done ]; do\nsleep 30\ndone\ncat summary",
    "while true; do date; sleep 1; done",
])
def test_condition_loops_notify_in_background(command):
    assert guard.find_violation(command) == "rule-3 foreground-loop"
    assert guard.find_violation(command, True) is None


@pytest.mark.parametrize("command", [
    "sleep 2; curl https://example.com", "sleep 1 && open file",
    "sleep 4; tail log", "sleep 5; curl https://example.com",
    'python3 -c "time.sleep(3)"', 'git commit -m "sleep 5"',
    "python3 - <<'PY'\nimport time\ntime.sleep(30)\nPY",
    "bash script.sh", "cat /tmp/sleep", "grep -c 'sleep 5' log",
    "grep -c ... <log>", "date", "grep -c ... log",
    'echo "until true; do sleep 30; done"', 'printf "sleep 5\\n"',
    "sleep $WAIT; tail log", "sleep 5 | cat", "sleep 5; curl x; tail log",
    "sleep 5; tail -8 <log>", 'sleep 5; echo "$(curl x)"',
    "until test -f done; do echo sleep 30; done",
    "while true; do sleep 30", "sleep 5; echo 'unterminated",
])
def test_ordinary_or_uncertain_commands_pass(command):
    assert guard.find_violation(command) is None


def test_message_teaches_both_notified_shapes():
    result = run({"tool_name": "Bash", "tool_input": {"command": "sleep 23; echo ."}})
    assert result.returncode == 2
    assert "rule-1" in result.stderr
    assert "start the long job with run_in_background=true" in result.stderr
    assert "until <done condition>; do sleep 30; done; <print summary>" in result.stderr
    assert "Monitor is only for streaming lines" in result.stderr


def test_payload_background_flag_reaches_decision():
    command = "until test -f done; do sleep 30; done"
    for background, expected in [(True, 0), (False, 2)]:
        assert run({"tool_name": "Bash", "tool_input": {
            "command": command, "run_in_background": background}}).returncode == expected


@pytest.mark.parametrize("payload", ["not json", [], {"tool_name": "Bash"},
    {"tool_name": "Bash", "tool_input": {}},
    {"tool_name": "Bash", "tool_input": {"command": 123}}])
def test_unreadable_payload_denies_like_heredoc_guard(payload):
    assert run(payload).returncode == 2


def test_other_tools_pass():
    assert run({"tool_name": "Write", "tool_input": {"content": "sleep 5"}}).returncode == 0


def test_registration_is_claude_only_bash():
    hooks = tomllib.loads((ROOT / "harness/config/hooks.toml").read_text())["hooks"]
    hook = next(h for h in hooks if h["id"] == "idle-wait-guard")
    assert hook["script"] == "harness/hooks/idle_wait_guard.py"
    assert hook["claude_events"] == ["PreToolUse"]
    assert hook["codex_events"] == []
    assert hook["matchers"] == {"PreToolUse": "Bash"}
