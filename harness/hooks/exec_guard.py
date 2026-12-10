#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys

RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "powershell-encoded",
        re.compile(
            r"-encodedcommand\b|"
            r"(?:powershell|pwsh)\b(?:\\\n|[^\n])*?"
            r"(?:[ \t]+|[ \t]*\\\n[ \t]*|['\"])"
            r"-e(?:ncodedcommand|ncoded|nc|c)?\b",
            re.I),
        "runs a base64-encoded PowerShell payload, so the command text is not readable",
    ),
    (
        "executionpolicy-bypass",
        re.compile(r"-?executionpolicy\s+bypass\b", re.I),
        "disables PowerShell script policy for the call",
    ),
    (
        "hidden-elevation",
        re.compile(
            r"(?:powershell|pwsh|start-process)\b(?:\\\n|[^\n])*?"
            r"(?:"
            r"-w(?:indowstyle|indowstyl|indowsty|indowst|indows|indow|"
            r"indo|ind|in|i)?\b"
            r"(?:[ \t]*:[ \t]*|[ \t]+|[ \t]*\\\n[ \t]*)['\"]?"
            r"(?:h(?:idden)?|1)\b"
            r"|"
            r"-verb\b(?:[ \t]*:[ \t]*|[ \t]+|[ \t]*\\\n[ \t]*)['\"]?runas\b"
            r")",
            re.I),
        "elevates or hides the window, concealing the execution from the owner",
    ),
    (
        "fetch-piped-to-shell",
        re.compile(r"\b(?:curl|wget)\b[^|;&\n]*\|\s*(?:sudo\s+)?(?:ba|z|k|da)?sh\b", re.I),
        "pipes a network fetch straight into a shell, executing code never written to disk",
    ),
    (
        "decode-piped-to-shell",
        re.compile(r"\bbase64\b[^|;&\n]*(?:-d|-D|--decode)[^|;&\n]*\|\s*(?:sudo\s+)?(?:ba|z|k|da)?sh\b", re.I),
        "decodes and executes an encoded payload in one step",
    ),
    (
        "invoke-expression",
        re.compile(r"\binvoke-expression\b|\|\s*iex\b", re.I),
        "evaluates a fetched string as code (the PowerShell download-cradle shape)",
    ),
]

def find_violation(command: str) -> tuple[str, str] | None:
    for name, pattern, why in RULES:
        if pattern.search(command):
            return name, why
    return None


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        print(
            "exec-guard: check_failed, as the PreToolUse payload could not be parsed, "
            "so the call is denied",
            file=sys.stderr,
        )
        return 2

    if payload.get("tool_name") != "Bash":
        return 0

    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        print(
            "exec-guard: check_failed, as the bash call carried no readable tool_input, so the call is denied",
            file=sys.stderr,
        )
        return 2

    command = tool_input.get("command")
    if not isinstance(command, str):
        print(
            "exec-guard: check_failed, as the bash call carried no command string, so the call is denied",
            file=sys.stderr,
        )
        return 2

    hit = find_violation(command)
    if hit is None:
        return 0

    name, why = hit
    print(
        f"exec-guard: blocked [{name}], as this command {why}, so tell the "
        "owner what you were trying to run and why, without rewording it",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
