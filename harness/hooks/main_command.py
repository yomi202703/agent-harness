#!/usr/bin/env python3
"""Carry out the owner's `/main` and `$main` lines, with no tool call of the
agent (docs/specs/main-skill.md item 3). stdlib only.

In Claude Code this is a UserPromptExpansion hook matching the skill `main`,
which runs only for a line the owner types; in Codex it is a UserPromptSubmit
hook that acts on a prompt beginning `$main`, or `$agent-harness:main`, and
says nothing about any other.
It runs `scripts/main` with the session's directory and the text after `main`
as it came, as arguments and through no shell, and blocks the line with what
that printed. Where `scripts/main` says the line needs a text only the agent can
write, the line goes through with that said, and the skill has the agent do it.

Reading the owner's arguments is the exception the owner allows to
docs/specs/agent-supervisor2.md item 9; no transcript is opened.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

MAIN = Path(__file__).resolve().parents[2] / "scripts/main"
# The skill's names: its own, and the one in the plugin of an agent the host runs.
NAMES = ("main", "agent-harness:main")
# Codex names a skill of this repository `agent-harness:main`, which is what its
# composer puts in the prompt when the owner picks the skill there.
CODEX_LINE = re.compile(r"\$(?:agent-harness:)?main(?=\s|\Z)")
# The exit status of `scripts/main` for a line the agent has to finish.
AGENT_WRITES = 10


def typed(payload: dict) -> str | None:
    """The text after `main` of the owner's line, or None for any other input."""
    event = payload.get("hook_event_name")
    if event == "UserPromptExpansion":
        return (payload.get("command_args") or "") if payload.get("command_name") in NAMES else None
    if event == "UserPromptSubmit":
        prompt = payload.get("prompt")
        if isinstance(prompt, str) and (found := CODEX_LINE.match(prompt)):
            return prompt[found.end():]
    return None


def answer(payload: dict, text: str) -> dict:
    cwd = payload.get("cwd") or os.getcwd()
    try:
        done = subprocess.run([sys.executable, str(MAIN), "--line", cwd, text], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        printed, code = done.stdout.decode("utf-8", errors="replace").rstrip(), done.returncode
    except (OSError, ValueError) as error:
        printed, code = f"ERROR main did not run: {error}", 1
    if code == AGENT_WRITES:
        return {"hookSpecificOutput": {"hookEventName": payload["hook_event_name"], "additionalContext": printed}}
    return {"decision": "block", "reason": printed or f"main printed nothing and exited {code}."}


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        text = typed(payload)
    except (ValueError, AttributeError):
        # An input that cannot be read is nobody's `main` line: the prompt goes on.
        return 0
    if text is not None:
        print(json.dumps(answer(payload, text), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
