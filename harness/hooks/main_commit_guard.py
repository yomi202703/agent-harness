#!/usr/bin/env python3
"""PreToolUse Bash guard ── refuse `git commit` typed by a main session.
stdlib only.

A main session makes no commit itself (docs/specs/hands-off.md): the records
it used to commit by hand are committed and landed by the scripts that write
or carry them, `scripts/new_decision.py` for a decision or failure record and
`scripts/records.py carry` for the records left in the main checkout. Owner,
2026-11-16: 「私が結局避けたいのはmainが直接commitすることなんですよね。」

Refused (exit 2) when both hold:

  - the session is a main session: the directory it started in, which
    Claude Code passes as `CLAUDE_PROJECT_DIR`, is inside the main worktree
    of a git repository (its git directory is the common directory). The
    payload's `cwd` follows Claude's `cd` and worktree moves, so it is not
    read for this; a session started in a linked worktree (a lane's) is not
    a main session. An investigate agent starts in the main checkout, so it is
    one here (docs/specs/keep-investigate.md item 14).
  - a command in the Bash command line is `git`, after any leading variable
    assignments, whose subcommand is `commit`. The subcommand is the first
    word after git's global options (`-C PATH`, `-c NAME=VALUE`,
    `--git-dir=…`, `--work-tree=…`, and flags such as `--no-pager`, `-P`).

Passes: every other git subcommand, every other command, and git run inside a
script or interpreter (`investigate.py`, `todo_v3.py`, `new_decision.py`),
whose command line does not run `git commit`.

Fail direction: OPEN on an unreadable payload or shell syntax it cannot
tokenize (exec-guard already denies an unreadable Bash payload), and CLOSED
once a main session's `git commit` is identified. Claude only: codex was not
verified to carry PreToolUse.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

SEPARATORS = {";", "&&", "||", "|", "&", "|&", "(", ")", ";;"}
HEREDOC = re.compile(r"<<(-?)\s*(\\?)(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\3")
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")
# Global options whose value is the next word when not joined by `=`.
VALUED = {"-C", "-c", "--git-dir", "--work-tree"}
# The scripts that commit, in the tree this hook runs from.
SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
OWNER = "「私が結局避けたいのはmainが直接commitすることなんですよね。」 (owner, 2026-11-16)"


def _git_dirs(directory: str) -> tuple[str, str] | None:
    try:
        result = subprocess.run(
            ["git", "-C", directory, "rev-parse", "--path-format=absolute",
             "--absolute-git-dir", "--git-common-dir"],
            capture_output=True, text=True, timeout=5,
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
    except (OSError, subprocess.SubprocessError):
        return None
    lines = result.stdout.split("\n")
    if result.returncode or len(lines) < 2:
        return None
    return lines[0], lines[1]


def main_session(project_dir: str | None) -> bool:
    """Whether the session started inside a repository's main worktree."""
    if not project_dir or not os.path.isdir(project_dir):
        return False
    dirs = _git_dirs(project_dir)
    return dirs is not None and os.path.realpath(dirs[0]) == os.path.realpath(dirs[1])


def strip_heredocs(command: str) -> str:
    """Drop heredoc bodies; the opener line stays."""
    lines, out, index = command.split("\n"), [], 0
    while index < len(lines):
        line = lines[index]
        out.append(line)
        index += 1
        for match in HEREDOC.finditer(line):
            dash, delim = match.group(1), match.group(4)
            while index < len(lines):
                probe = lines[index].lstrip("\t") if dash else lines[index]
                index += 1
                if probe.rstrip() == delim:
                    break
    return "\n".join(out)


def commands(command: str) -> list[list[str]] | None:
    """The words of each simple command, or None when it cannot be tokenized."""
    text = strip_heredocs(command).replace("\\\n", " ").replace("\n", " ; ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = list(lexer)
    except ValueError:
        return None
    out, current = [], []
    for token in tokens:
        if token in SEPARATORS:
            if current:
                out.append(current)
            current = []
        else:
            current.append(token)
    if current:
        out.append(current)
    return out


def subcommand(args: list[str]) -> str | None:
    """The first word after git's global options."""
    index = 0
    while index < len(args):
        word = args[index]
        if word in VALUED:
            index += 2
        elif word.startswith("-"):
            index += 1
        else:
            return word
    return None


def runs_commit(command: str) -> bool:
    for words in commands(command) or []:
        while words and ASSIGNMENT.fullmatch(words[0]):
            words = words[1:]
        if words and os.path.basename(words[0]) == "git" and subcommand(words[1:]) == "commit":
            return True
    return False


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return 0
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or "commit" not in command:
        return 0  # cheap: no git call unless a commit could be involved
    if not runs_commit(command) or not main_session(os.environ.get("CLAUDE_PROJECT_DIR")):
        return 0
    print(
        "main-commit-guard: blocked ── a main session does not commit itself; a commit is made by "
        "the script that writes or carries what is committed. In a repository configured by "
        "`.agent-harness.json`: a decision or failure record, "
        f"`python3 {SCRIPTS}/new_decision.py unit|relation|failure`, which commits and lands it; "
        f"the records left in the main checkout, `python3 {SCRIPTS}/records.py carry`; an idea "
        f"row, `python3 {SCRIPTS}/todo_v3.py idea --summary TEXT`. In any other repository a main "
        "session commits nothing. Other work is committed in a lane's worktree by "
        f"the session started there. {OWNER}",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
