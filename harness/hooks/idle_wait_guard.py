#!/usr/bin/env python3
"""PreToolUse Bash guard ── refuse hand waiting instead of an exit notification.

The measured donor spent 484 Bash calls (98 errors) polling an API probe and
started 56 background sleep timers that waited on no condition. A background
job already notifies Claude when it exits; one condition loop does the same for
a job started elsewhere. Monitor is for output that must be seen line by line.

Only recognizable shell command positions count. Quotes remain opaque while
splitting separators, and scripts, heredocs and uncertain syntax pass through.
This is a waste guard: refusing ordinary work would get it removed. Unreadable
payloads nevertheless deny, following heredoc-guard's convention for Bash;
unrecognized command syntax is different from having no command to inspect.
"""
from __future__ import annotations

import json
import re
import shlex
import sys

SEPARATORS = {";", "&&", "\n"}
TRAILERS = {"echo", "printf", "date", "true", ":"}
PEEKS = {"tail", "head", "cat", "grep", "wc", "ls", "date", "stat", "ps"}
DURATION = re.compile(r"(\d+(?:\.\d+)?)([smhd]?)\Z")
FIX = (
    "A: start the long job with run_in_background=true; "
    "B: run ONE `until <done condition>; do sleep 30; done; <print summary>` "
    "with run_in_background=true. Monitor is only for streaming lines."
)


def _parts(command: str) -> list[list[str]] | None:
    # Preserve quotes so a quoted argument containing separators or sleep is
    # never mistaken for shell code. Redirections/substitutions are uncertain.
    lexer = shlex.shlex(command, posix=False, punctuation_chars=";&|\n()<>")
    lexer.whitespace = " \t\r"
    lexer.commenters = "#"
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    parts: list[list[str]] = [[]]
    for token in tokens:
        if token in SEPARATORS or ("\n" in token and token.replace("\n", "") in {"", ";", "&&"}):
            if parts[-1]:
                parts.append([])
        elif (token in {"&", "|", "||", "(", ")"}
              or any(c in token for c in "<>`")
              or ("$(" in token and not token.startswith("'"))):
            return None
        else:
            parts[-1].append(token)
    return [part for part in parts if part]


def _sleep(part: list[str]) -> float | None:
    if len(part) != 2 or part[0] != "sleep":
        return None
    try:
        words = shlex.split(part[1])
    except ValueError:
        return None
    if len(words) != 1:
        return None
    match = DURATION.fullmatch(words[0])
    if match is None:
        return None
    return float(match[1]) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[match[2]]


def find_violation(command: str, run_in_background: bool = False) -> str | None:
    parts = _parts(command)
    if not parts:
        return None

    # Recognize complete while/until compounds, and only sleeps at command
    # positions in their bodies. The same condition loop in background passes.
    loop = False
    depth = 0
    sleeping = False
    for part in parts:
        body = part
        if part[0] in {"until", "while"}:
            loop = True
        if part[0] == "do":
            depth += 1
            body = part[1:]
        elif part == ["done"]:
            depth -= 1
            if depth < 0:
                return None
        if depth > 0 and _sleep(body) is not None:
            sleeping = True
    if loop:
        if depth != 0 or not any(p == ["done"] for p in parts):
            return None
        return "rule-3 foreground-loop" if sleeping and not run_in_background else None

    sleeps = [_sleep(part) for part in parts]
    if any(n is not None for n in sleeps) and all(
        n is not None or part[0] in TRAILERS for part, n in zip(parts, sleeps)
    ):
        return "rule-1 idle-sleep"
    if not run_in_background:
        for index, duration in enumerate(sleeps):
            after = parts[index + 1:]
            if duration is not None and duration >= 5 and after and all(
                p[0] in PEEKS or p[0] in TRAILERS or _sleep(p) is not None
                for p in after
            ):
                return "rule-2 foreground-peek"
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("payload is not an object")
        if payload.get("tool_name") != "Bash":
            return 0
        tool_input = payload.get("tool_input")
        if not isinstance(tool_input, dict) or not isinstance(tool_input.get("command"), str):
            raise ValueError("no readable Bash command")
    except Exception:
        print(
            "idle-wait-guard: check_failed ── could not read the PreToolUse Bash "
            "payload. Denying rather than guessing.", file=sys.stderr,
        )
        return 2

    hit = find_violation(tool_input["command"], tool_input.get("run_in_background") is True)
    if hit is None:
        return 0
    print(f"idle-wait-guard: blocked ── {hit}. {FIX}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
