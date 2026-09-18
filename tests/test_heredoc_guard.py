"""PreToolUse Bash guard ── blocks an unquoted heredoc that would run its own prose.

Two obligations, and the second matters as much as the first: the accident is
caught, and the ordinary heredoc keeps working. A guard that refuses the normal
form is removed by the owner within a day, so the false-positive floor is part
of the contract.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[1] / "harness" / "hooks" / "heredoc_guard.py"


def _load_guard():
    spec = importlib.util.spec_from_file_location("heredoc_guard", GUARD)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


guard = _load_guard()

BLOCKED = 2
ALLOWED = 0


def run(payload: object) -> subprocess.CompletedProcess[str]:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run(
        [sys.executable, str(GUARD)], input=text, capture_output=True, text=True
    )


def bash(command: str) -> dict[str, object]:
    return {"tool_name": "Bash", "tool_input": {"command": command}}


# The measured donor, from rika-chan's MEMORY: a skip reason that quotes a
# command name, inside a heredoc whose delimiter was left unquoted. The
# quotation ran, the observation target moved, and the run lost its verdict.
DONOR = """python3 - <<PY
reason = "target moved by `graphify update .` during the sweep"
print(reason)
PY"""


@pytest.mark.parametrize(
    "command",
    [
        DONOR,
        "cat <<EOF > note.md\nsee `ls -la` for the listing\nEOF",
        "python3 - <<-PY\n\tx = `date`\n\tPY",
        # A doubled backslash makes the backslash literal, so the backtick is live.
        "cat <<EOF\nliteral backslash then live \\\\`date`\nEOF",
        # Second heredoc offends; the first is clean.
        "cat <<'A'\nsafe `x`\nA\ncat <<B\nunsafe `x`\nB",
    ],
)
def test_live_backtick_in_unquoted_heredoc_is_blocked(command):
    assert run(bash(command)).returncode == BLOCKED


@pytest.mark.parametrize(
    "command",
    [
        # The correct form of the donor: quoting the delimiter is the whole fix.
        DONOR.replace("<<PY", "<<'PY'").replace("\nPY", "\nPY"),
        'cat <<"EOF"\nsee `ls -la`\nEOF',
        "cat <<\\EOF\nsee `ls -la`\nEOF",
        # Already escaped, so the shell writes a literal backtick.
        "cat <<EOF\nsee \\`ls -la\\` for the listing\nEOF",
        # Out of scope by design: substitution in an unquoted heredoc is
        # ordinarily what the author meant.
        "cat <<EOF\nbuilt on $(date)\nEOF",
        # Expansion of a variable is the reason to leave a delimiter unquoted.
        "cat <<EOF\nhome is $HOME\nEOF",
        "echo `date`",                      # backticks outside any heredoc
        "git status && ls -la",
        "python3 scripts/blind_sweep.py init ~/.local/state/x run-1 /tmp/t",
    ],
)
def test_ordinary_commands_pass(command):
    assert run(bash(command)).returncode == ALLOWED


def test_the_donor_and_its_fix_differ_only_by_the_quotes():
    # Guards against the fixture drifting into two unrelated commands.
    fixed = DONOR.replace("<<PY", "<<'PY'")
    assert guard.find_violation(DONOR) is not None
    assert guard.find_violation(fixed) is None


def test_message_names_the_remedy():
    err = run(bash(DONOR)).stderr
    assert "<<'PY'" in err


def test_non_bash_tool_is_untouched():
    payload = {"tool_name": "Write", "tool_input": {"file_path": "x", "content": "`x`"}}
    assert run(payload).returncode == ALLOWED


@pytest.mark.parametrize("payload", ["not json", {"tool_name": "Bash"},
                                     {"tool_name": "Bash", "tool_input": {}}])
def test_unreadable_payload_denies(payload):
    assert run(payload).returncode == BLOCKED
