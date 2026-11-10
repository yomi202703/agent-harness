#!/usr/bin/env python3
"""PreToolUse guard ── refuse a session writing docs/specs/*.md in the main
checkout. stdlib only.

The accident this closes: when the owner said "keep this as a TODO", the
queue had no row without a Spec, so the main session hand-wrote one (facts,
owner words, "Finished behaviour: not settled", a placeholder Acceptance) and
admitted it with `--hold`. Such a Spec can never be investigated under its own
name, because `investigate.py brief` then refused a Spec that already existed
(docs/failures/f-ah-20261107-033653.md). The queue now holds an `idea` row
instead (`todo_v3.py idea`), and the owner asked for a script that forbids
the main session writing Specs (owner, 2026-11-07: 「そしてspecをmainが書くことを
禁止するスクリプトを用意するべきだ。」).

What is refused, when the target resolves to a `.md` file under `docs/specs/`
of the main checkout (the main worktree of the repository holding this hook,
whose git directory is its common directory):

  - Write, Edit and MultiEdit on that path;
  - in a Bash command: redirection onto it (`>`, `>>`, `>|`, `&>`, `&>>`),
    `tee`, in-place `sed -i` / `perl -i`, `cp`, `mv`, `install`, `ln`,
    `rsync`, `ditto` with it (or the `docs/specs` directory) as destination,
    `touch`, `truncate` and `dd of=`.

What passes: the writers of Specs. `investigate.py start` prepares the
Spec and `todo_v3.py admit` writes derived Owned paths from inside Python;
their command lines name a Spec but write it with no shell operator, so
nothing here matches them. The investigate agent of investigation NAME edits
`docs/specs/NAME.md` with Write/Edit: that one path passes when this hook runs
in the herdr pane `_dev/explore/NAME/status.json` records for the agent
(`herdr.pane_id` equal to `HERDR_PANE_ID`; docs/specs/investigate-session.md).
Its permission rule names that relative spelling only, so the agent's write
spelt any other way (an absolute or `~` path) is refused here with the spelling
to retry, instead of by the permission mode with no hint.
A herdr worker writes in its lane worktree, which is not the main checkout.

Known gaps, by design: a write from inside any interpreter (`python3 -c`,
a script file), `git checkout`/`restore`/`apply` of a Spec path, a path built
from a variable or a command substitution, and `cd` into a path this cannot
resolve. This matches spellings, as exec-guard does; it is a fence against the
habit, not against a session determined to get round it.

Fail direction: OPEN on an unreadable payload or shell syntax it cannot
tokenize (exec-guard and heredoc-guard already deny an unreadable Bash
payload; doubling that would report one condition twice), and CLOSED once a
write onto a main-checkout Spec is positively identified. Claude only: codex
was not verified to carry PreToolUse.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

HOOK_REPO = Path(__file__).resolve().parents[2]
SPECS = ("docs", "specs")
REDIRECTS = {">", ">>", ">|", "&>", "&>>"}
SEPARATORS = {";", "&&", "||", "|", "&", "|&", "(", ")", ";;"}
WRAPPERS = {"sudo", "env", "command", "nohup", "time", "builtin", "exec"}
COPIERS = {"cp", "mv", "install", "ln", "rsync", "ditto", "gcp", "gmv"}
TOUCHERS = {"touch", "truncate"}
HEREDOC = re.compile(r"<<(-?)\s*(\\?)(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\3")
OWNER = ("「そしてspecをmainが書くことを禁止するスクリプトを用意するべきだ。」 "
         "(owner, 2026-11-07)")


def main_checkout(repo: Path = HOOK_REPO) -> Path | None:
    """The main worktree of the repository holding this hook."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, text=True, timeout=5,
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode:
        return None
    common = Path(result.stdout.strip())
    return Path(os.path.realpath(common.parent)) if common.name == ".git" else None


def resolve(raw: str, cwd: str) -> str:
    text = raw
    for spelling in ("${HOME}", "$HOME"):
        if text == spelling or text.startswith(spelling + "/"):
            text = os.path.expanduser("~") + text[len(spelling):]
    text = os.path.expanduser(text)
    if not os.path.isabs(text):
        text = os.path.join(cwd, text)
    return os.path.realpath(os.path.normpath(text))


def is_spec(raw: str, cwd: str, main: Path, *, directory=False) -> bool:
    """Whether raw names a Markdown file under main/docs/specs (or, with
    directory, that directory itself, as a copy destination)."""
    if not raw or raw.startswith("-"):
        return False
    path = Path(resolve(raw, cwd))
    specs = main.joinpath(*SPECS)
    if directory and (path == specs or raw.endswith("/") and path.is_relative_to(specs)):
        return True
    return path.suffix == ".md" and path.is_relative_to(specs)


def strip_heredocs(command: str) -> str:
    """Drop heredoc bodies; the opener line keeps its own redirections."""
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


def segments(command: str) -> list[list[str]] | None:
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


def operands(args: list[str]) -> list[str]:
    found, literal = [], False
    for arg in args:
        if literal or not arg.startswith("-"):
            found.append(arg)
        elif arg == "--":
            literal = True
    return found


def bash_targets(command: str, cwd: str, main: Path) -> str | None:
    """The first main-checkout Spec this command writes, else None."""
    parts = segments(command)
    if parts is None:
        return None
    for tokens in parts:
        words = []
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if token in REDIRECTS:
                target = tokens[index + 1] if index + 1 < len(tokens) else ""
                if is_spec(target, cwd, main):
                    return target
                index += 2
                continue
            if token in {"<", "<<", "<<<", "<&", ">&"}:
                index += 2
                continue
            words.append(token)
            index += 1
        while words and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]) or words[0] in WRAPPERS):
            words.pop(0)
        if not words:
            continue
        name, args = os.path.basename(words[0]), words[1:]
        if name == "cd":
            rest = operands(args)
            cwd = resolve(rest[0], cwd) if rest else os.path.expanduser("~")
            continue
        hits: list[str] = []
        if name == "tee" or name in TOUCHERS:
            hits = [a for a in operands(args) if is_spec(a, cwd, main)]
        elif name in {"sed", "gsed", "perl"}:
            in_place = any(a == "--in-place" or a.startswith("--in-place=")
                           or (a.startswith("-") and not a.startswith("--") and "i" in a[1:])
                           for a in args)
            if in_place:
                hits = [a for a in args if is_spec(a, cwd, main)]
        elif name in COPIERS:
            for position, arg in enumerate(args):
                if arg in {"-t", "--target-directory"} and position + 1 < len(args):
                    if is_spec(args[position + 1], cwd, main, directory=True):
                        hits.append(args[position + 1])
                elif arg.startswith("--target-directory="):
                    value = arg.split("=", 1)[1]
                    if is_spec(value, cwd, main, directory=True):
                        hits.append(value)
            rest = operands(args)
            if len(rest) >= 2 and is_spec(rest[-1], cwd, main, directory=True):
                hits.append(rest[-1])
        elif name == "dd":
            hits = [a[3:] for a in args if a.startswith("of=") and is_spec(a[3:], cwd, main)]
        if hits:
            return hits[0]
    return None


def investigate_agent(path: str, cwd: str, main: Path) -> bool:
    """Whether this hook runs in the pane of the investigate agent whose
    Spec path is, as `investigate.py start` recorded it."""
    pane = os.environ.get("HERDR_PANE_ID")
    target = Path(resolve(path, cwd))
    if not pane or target.parent != main.joinpath(*SPECS):
        return False
    try:
        status = json.loads((main / "_dev/explore" / target.stem / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    herdr = status.get("herdr") if isinstance(status, dict) else None
    return (isinstance(herdr, dict) and herdr.get("pane_id") == pane
            and status.get("spec") == f"docs/specs/{target.name}")


def find_violation(payload: dict, main: Path | None) -> str | None:
    if main is None or not isinstance(payload, dict):
        return None
    tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    cwd = payload.get("cwd")
    if not isinstance(cwd, str):
        cwd = os.getcwd()
    if tool in {"Write", "Edit", "MultiEdit"}:
        path = tool_input.get("file_path")
        if isinstance(path, str) and is_spec(path, cwd, main) and not investigate_agent(path, cwd, main):
            return path
        return None
    if tool == "Bash":
        command = tool_input.get("command")
        if isinstance(command, str):
            return bash_targets(command, cwd, main)
    return None


def agent_spelling(payload: dict, main: Path | None) -> str | None:
    """The relative path the investigate agent must write its Spec as, when
    it spelt that Spec any other way; else None."""
    if main is None or not isinstance(payload, dict) or payload.get("tool_name") not in {"Write", "Edit", "MultiEdit"}:
        return None
    tool_input, cwd = payload.get("tool_input"), payload.get("cwd")
    path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(cwd, str):
        cwd = os.getcwd()
    if not isinstance(path, str) or not is_spec(path, cwd, main) or not investigate_agent(path, cwd, main):
        return None
    relative = f"docs/specs/{Path(resolve(path, cwd)).name}"
    return None if path == relative else relative


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    raw = json.dumps(payload, ensure_ascii=False) if isinstance(payload, dict) else ""
    if "specs" not in raw:
        return 0  # cheap: no git call unless a Spec path could be involved
    main_path = main_checkout()
    spelling = agent_spelling(payload, main_path)
    if spelling:
        print(f"spec-guard: write your Spec as the relative path {spelling}; your permission rule "
              "allows that spelling only, so retry with exactly that file_path.", file=sys.stderr)
        return 2
    hit = find_violation(payload, main_path)
    if hit is None:
        return 0
    print(
        f"spec-guard: blocked ── this writes {hit}, a Spec in the main checkout. A Spec there "
        "is written only by its scripts and agents: the investigate agent `scripts/investigate.py start` "
        "launches (the owner's /investigate NAME) and `scripts/todo_v3.py admit` (the owner's /adopt). To keep the owner's "
        "idea without a Spec, record an idea row: `python3 scripts/todo_v3.py idea --transcript "
        f"PATH [--owner-words WORDS]`. {OWNER}",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
