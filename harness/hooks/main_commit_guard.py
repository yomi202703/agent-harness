#!/usr/bin/env python3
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
VALUED = {"-C", "-c", "--git-dir", "--work-tree"}
SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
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
    if not project_dir or not os.path.isdir(project_dir):
        return False
    dirs = _git_dirs(project_dir)
    return dirs is not None and os.path.realpath(dirs[0]) == os.path.realpath(dirs[1])


def strip_heredocs(command: str) -> str:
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
        return 0
    if not runs_commit(command) or not main_session(os.environ.get("CLAUDE_PROJECT_DIR")):
        return 0
    print(
        "main-commit-guard: blocked, as a main session does not commit itself, so commit nothing in a "
        "repository `.agent-harness.json` does not configure and, in one it configures, commit through the "
        f"script that writes what is committed: `python3 {SCRIPTS}/new_decision.py unit|relation|failure` "
        f"for a record, `python3 {SCRIPTS}/records.py carry` for the records left in the main checkout, "
        f"or `python3 {SCRIPTS}/todo_v3.py idea --summary TEXT` for an idea row",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
