#!/usr/bin/env python3
"""PreToolUse hook on Bash: refuse unsafe herdr calls and raw key answers.

Declared in SKILL.md's frontmatter beside deny_delegation.py, so it is on for
the session once herdr-ops is in use. It reads the Bash command from the hook
input, splits it into shell segments, and refuses any segment that invokes
herdr (or $HERDR_BIN_PATH) as one of these:

  - herdr server stop | reload-config | update-agent-manifests, herdr update,
    herdr integration install | uninstall, herdr machine add | remove,
    herdr pane split, herdr workspace create | close, or any herdr call
    carrying --machine: their blast radius is the whole server.
  - a herdr group or leaf with no arguments (`herdr`, `herdr tab`,
    `herdr tab list`): several leaves execute with no arguments, so nothing
    is run "to see what it does". `--help` / `-h` is the way to learn a leaf
    and is allowed.
  - the socket method `command.invoke`, by name, however it is reached.
  - agent/pane send-keys: deliver.py owns answers; approvals stay external.

The scripts themselves call herdr through subprocess, not through Bash, so the
hook never touches them. The brief still carries the same rules for workers,
whose shells this hook does not see. Everything else passes in silence.
Measured on the Never list of 2026-10-05 (d-ah-20261003-095547 pattern).
"""
import json
import os
import re
import shlex
import sys

import _common as C

HERDR_NAMES = {"herdr", "$HERDR_BIN_PATH", "${HERDR_BIN_PATH}", '"$HERDR_BIN_PATH"'}
FORBIDDEN = {
    ("server", "stop"), ("server", "reload-config"), ("server", "update-agent-manifests"),
    ("update", None), ("integration", "install"), ("integration", "uninstall"),
    ("machine", "add"), ("machine", "remove"), ("pane", "split"),
    ("workspace", "create"), ("workspace", "close"),
    ("agent", "send-keys"), ("pane", "send-keys"),
}
SEGMENT_SPLIT = re.compile(r"\|\||&&|[;|&\n]")
ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "time", "caffeinate"}


# A heredoc body is text handed to a file or a program, not commands; a brief
# line that starts with "herdr" is not a herdr call (f-ah-20261023-145551).
# The opening line stays: commands after the delimiter still run.
HEREDOC_BODY = re.compile(r"(<<-?[ \t]*(['\"]?)(\w+)\2[^\n]*\n).*?^[ \t]*\3[ \t]*$", re.S | re.M)


def segments(command):
    command = HEREDOC_BODY.sub(lambda m: m.group(1), command)
    for part in SEGMENT_SPLIT.split(command):
        part = part.strip()
        if not part:
            continue
        try:
            yield shlex.split(part, posix=True)
        except ValueError:
            yield part.split()


def herdr_argv(tokens):
    """The tokens after the herdr binary, or None when the segment is not herdr."""
    i = 0
    while i < len(tokens) and (ENV_ASSIGN.match(tokens[i]) or tokens[i] in WRAPPERS):
        i += 1
    if i >= len(tokens):
        return None
    head = tokens[i]
    if head in HERDR_NAMES or os.path.basename(head) == "herdr":
        return tokens[i + 1:]
    return None


def refusal(argv):
    """The reason to refuse this herdr argv, or None."""
    if "--machine" in argv or any(t.startswith("--machine=") for t in argv):
        return "herdr --machine reaches another machine"
    if "--help" in argv or "-h" in argv:
        return None
    words = [t for t in argv if not t.startswith("-")]
    group = words[0] if words else None
    leaf = words[1] if len(words) > 1 else None
    if (group, None) in FORBIDDEN or (group, leaf) in FORBIDDEN:
        if leaf == "send-keys":
            return f"herdr {group} send-keys bypasses report-based answers and external approval"
        return f"herdr {group}{' ' + leaf if leaf else ''} acts on the whole server"
    rest = argv[1:] if group else argv
    if group is None:
        return "herdr with no arguments"
    if leaf is None and not rest:
        return f"herdr {group} with no arguments"
    if leaf is not None and len(words) == 2 and len(argv) == 2:
        return f"herdr {group} {leaf} with no arguments"
    return None


def decide(command):
    if "command.invoke" in command:
        return "the socket method command.invoke is never called from here"
    for tokens in segments(command):
        argv = herdr_argv(tokens)
        if argv is None:
            continue
        why = refusal(argv)
        if why:
            return why
    return None


def main():
    try:
        data = json.load(sys.stdin)
        command = str((data.get("tool_input") or {}).get("command") or "")
    except (ValueError, AttributeError):
        return 0
    why = decide(command)
    if why is None:
        return 0
    reason = C.error_diagnostic("deny_herdr_commands", {
        "code": "command_refused", "message": why,
        "next": "Use spawn.py / deliver.py / wait_any.py / cleanup.py; learn commands with --help. "
                "Resolve approvals externally and leave server-wide actions to the owner.",
    })
    json.dump({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                      "permissionDecisionReason": reason}}, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
