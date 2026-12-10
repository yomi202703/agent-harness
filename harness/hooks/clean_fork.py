#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys

BULK_CHARS = 4_000

MIN_REASON_CHARS = 20

SPAWN_TOOLS = ("Agent", "Task")

REASON = re.compile(r"^[ \t]*parent-context[ \t]*:[ \t]*(\S.*)$", re.M | re.I)

ADVICE = (
    "give the child the path of a file it needs in place of its text, or add "
    "one line `parent-context: REASON` saying why the parent's material "
    "travels with the spawn"
)


def stated_reason(prompt: str) -> str | None:
    match = REASON.search(prompt)
    if match is None:
        return None
    reason = match.group(1).strip()
    return reason if len(reason) >= MIN_REASON_CHARS else None


def refuse(size: int) -> int:
    print(
        f"clean-fork: this spawn prompt is {size:,} characters, past the "
        f"{BULK_CHARS:,} mark, and states no reason for carrying the parent's "
        f"material, so {ADVICE}",
        file=sys.stderr,
    )
    return 2


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0

    if payload.get("tool_name") not in SPAWN_TOOLS:
        return 0

    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0

    prompt = tool_input.get("prompt")
    if not isinstance(prompt, str):
        return 0

    if len(prompt) <= BULK_CHARS:
        return 0
    if stated_reason(prompt) is not None:
        return 0
    return refuse(len(prompt))


if __name__ == "__main__":
    sys.exit(main())
