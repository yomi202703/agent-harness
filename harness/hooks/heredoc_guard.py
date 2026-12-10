#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys

OPENER = re.compile(r"<<(-?)\s*(\\?)(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\3")


def _unescaped_backtick(body: str) -> bool:
    for m in re.finditer(r"`", body):
        i = m.start()
        slashes = 0
        while i - 1 - slashes >= 0 and body[i - 1 - slashes] == "\\":
            slashes += 1
        if slashes % 2 == 0:
            return True
    return False


def find_violation(command: str) -> tuple[str, str] | None:
    lines = command.split("\n")
    for n, line in enumerate(lines):
        for m in OPENER.finditer(line):
            dash, backslash, quote, delim = m.groups()
            if quote or backslash:
                continue
            body: list[str] = []
            for rest in lines[n + 1:]:
                probe = rest.lstrip("\t") if dash else rest
                if probe.rstrip() == delim:
                    break
                body.append(rest)
            if _unescaped_backtick("\n".join(body)):
                return (
                    delim,
                    f"opens an unquoted heredoc `<<{delim}` whose body contains a "
                    "live backtick, so the shell will run what reads as a quotation",
                )
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print(
            "heredoc-guard: check_failed, as the PreToolUse payload could not be parsed, "
            "so the call is denied",
            file=sys.stderr,
        )
        return 2

    if payload.get("tool_name") != "Bash":
        return 0

    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        print(
            "heredoc-guard: check_failed, as the bash call carried no readable tool_input, so the call is denied",
            file=sys.stderr,
        )
        return 2

    command = tool_input.get("command")
    if not isinstance(command, str):
        print(
            "heredoc-guard: check_failed, as the bash call carried no command string, so the call is denied",
            file=sys.stderr,
        )
        return 2

    hit = find_violation(command)
    if hit is None:
        return 0

    delim, why = hit
    print(
        f"heredoc-guard: blocked, as this command {why}, so quote the delimiter "
        f"(`<<'{delim}'`) to stop expansion",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
