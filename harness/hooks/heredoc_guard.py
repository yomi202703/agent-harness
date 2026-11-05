#!/usr/bin/env python3
"""PreToolUse Bash guard ── refuse an unquoted heredoc whose body holds a live
backtick. stdlib only.

The accident this closes: `python3 - <<PY` leaves the delimiter unquoted, so the
shell expands the body before the interpreter ever sees it. A backtick pair in
that body is command substitution, not prose. Writing a skip reason that quotes
a command name -- ``some-tool update .`` -- therefore RUNS it, the observation
target moves, and the blind sweep's snapshot guard refuses to finalize. The
failure is silent: nothing appears in `git status` when the generated directory
is already ignored, and the run simply never reaches a verdict.

Why a hook and not a rule. rika-chan's MEMORY carried the rule in prose and
recorded, in the same paragraph, that it recurred in a run that had just read
it: "散文だから安全" is the whole trap, and a sentence about prose cannot catch
prose. The one prescription that held was structural -- do not pass variables
through a heredoc at all, write a script file and call it -- and that is a shape
a hook can check where a reader cannot.

Scope is one shape, deliberately. Only an UNESCAPED backtick inside an UNQUOTED
heredoc body is refused. `<<'PY'` and `<<\\PY` are quoted and pass untouched;
`\\`` inside an unquoted body is already literal and passes; `$(...)` is not
touched at all, because substitution in an unquoted heredoc is ordinarily what
the author meant, while a bare backtick pair there never is. That asymmetry is
the reason this rule can block instead of warn: satisfying it costs two quote
characters, and no correct command is made harder to write.

Fail direction follows exec-guard: an unreadable payload exits 2 (deny), because
a guard that cannot tell what it is about to permit must not permit it. If this
script itself dies the tool call proceeds, so it stays stdlib-only.
"""
from __future__ import annotations

import json
import re
import sys

# `<<` or `<<-`, then the delimiter. A leading quote or backslash on the
# delimiter turns expansion off, which is the whole point of the check.
OPENER = re.compile(r"<<(-?)\s*(\\?)(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\3")


def _unescaped_backtick(body: str) -> bool:
    """True if the body holds a backtick the shell would act on.

    A backslash before it makes it literal, and a doubled backslash makes the
    backslash literal and the backtick live again, so parity is what decides.
    """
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
                continue                      # quoted: the shell expands nothing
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
            "heredoc-guard: check_failed ── could not parse the PreToolUse payload, "
            "so the command was not inspected. Denying rather than guessing.",
            file=sys.stderr,
        )
        return 2

    if payload.get("tool_name") != "Bash":
        return 0

    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        print(
            "heredoc-guard: check_failed ── Bash call carried no readable tool_input. "
            "Denying rather than guessing.",
            file=sys.stderr,
        )
        return 2

    command = tool_input.get("command")
    if not isinstance(command, str):
        print(
            "heredoc-guard: check_failed ── Bash call carried no command string. "
            "Denying rather than guessing.",
            file=sys.stderr,
        )
        return 2

    hit = find_violation(command)
    if hit is None:
        return 0

    delim, why = hit
    print(
        f"heredoc-guard: blocked ── this command {why}. "
        f"Quote the delimiter (`<<'{delim}'`) to stop expansion. If the body needs "
        "a shell variable, do not use a heredoc at all: write the script to a file "
        "and call it with the values as arguments. Running this as written can "
        "move an observation target and silently cost a run its verdict.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
