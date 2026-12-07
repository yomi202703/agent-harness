#!/usr/bin/env python3
"""PreToolUse guard ── refuse a session writing docs/specs/*.md in the main
checkout, and an investigate agent writing anything else there than its own
`_dev/explore/NAME/`. stdlib only.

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

What passes: the writers of Specs. `todo_v3.py admit` and the adoption write
Specs from inside Python; their command lines name a Spec but write it with no
shell operator, so nothing here matches them. An investigation's draft is
`_dev/explore/NAME/NAME.md`, no Spec path. A herdr worker writes in its lane
worktree, which is not the main checkout.

An investigate agent (docs/specs/keep-investigate.md item 14) works in the main
checkout of whichever repository it investigates. In its session the same
writes are refused onto any path of the main checkout the session started in
outside `_dev/explore/NAME/`.

Where it is registered, and how the investigate agent is known there:
  - Claude: for every session, by harness/config/hooks.toml. The agent is known
    by its session id in the ledger entry of `_dev/explore/NAME/herdr/`, and its
    main checkout by `CLAUDE_PROJECT_DIR`. A session started in a linked
    worktree is not looked at, as an investigation that had a worktree before
    that Spec landed keeps it.
  - Codex: only in the session of a Codex investigate agent, by the launch
    arguments harness/workers/scripts/providers.py makes, as
    `spec_guard.py --investigation NAME --main CHECKOUT`
    (docs/specs/stay-in-main.md item 2). Every call of that session is judged by
    those two, whatever folder it runs in and whether or not the ledger holds
    the session's id. There a call is `Bash`, whose `cwd` is the folder the call
    runs in, or `apply_patch`, whose every file added, updated, deleted or moved
    to is looked at, as is that of an `apply_patch` typed as a shell command.

Known gaps, by design: a write from inside any interpreter (`python3 -c`,
a script file), `git checkout`/`restore`/`apply` of a Spec path, a path built
from a variable or a command substitution, and `cd` into a path this cannot
resolve. This matches spellings, as exec-guard does; it is a fence against the
habit, not against a session determined to get round it.

Fail direction: OPEN on an unreadable payload or shell syntax it cannot
tokenize (exec-guard and heredoc-guard already deny an unreadable Bash
payload; doubling that would report one condition twice), and CLOSED once a
write onto a main-checkout Spec is positively identified.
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
PATCHERS = {"apply_patch", "applypatch"}
MOVE_TO, UPDATE_FILE = "*** Move to: ", "*** Update File: "
PATCH_MARKERS = ("*** Add File: ", UPDATE_FILE, "*** Delete File: ", MOVE_TO)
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


def started_in(payload: dict) -> Path | None:
    """The main checkout the session started in, or None for a session started
    in a linked worktree or outside git. Read without running git, as this is
    asked of every write."""
    where = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd")
    if not isinstance(where, str) or not where:
        return None
    path = Path(os.path.realpath(where))
    for directory in (path, *path.parents):
        marker = directory / ".git"
        if marker.exists():
            return directory if marker.is_dir() else None
    return None


def investigate_agent(payload: dict) -> tuple[Path, str] | None:
    """(main checkout, NAME) when this session is the investigate agent of
    investigation NAME there."""
    session = payload.get("session_id")
    if not isinstance(session, str) or not session:
        return None
    main = started_in(payload)
    if main is None:
        return None
    for ledger in sorted((main / "_dev/explore").glob("*/herdr/ledger.json")):
        try:
            text = ledger.read_text(encoding="utf-8")
            if session not in text:
                continue
            entries = json.loads(text).get("created", [])
            if any((entry.get("agent_session") or {}).get("value") == session for entry in entries):
                return main, ledger.parents[1].name
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return None


def outside_own(main: Path, name: str):
    """Whether raw names a path of main outside `_dev/explore/name/`."""
    own = Path(os.path.realpath(main / "_dev/explore" / name))

    def hit(raw: str, cwd: str, *, directory=False) -> bool:
        if not raw or raw.startswith("-"):
            return False
        path = Path(resolve(raw, cwd))
        return path.is_relative_to(main) and not path.is_relative_to(own)

    return hit


def spec_of(main: Path):
    return lambda raw, cwd, *, directory=False: is_spec(raw, cwd, main, directory=directory)


def patch_paths(patch: str) -> list[str]:
    """Each path a patch of Codex's `apply_patch` adds, updates, deletes or
    moves to, as written. As Codex 0.174.0 reads it (harness/workers/reference/codex-manual.md §13): a
    header stands whatever space is around its line, except inside an update,
    where a line that begins with a space is content."""
    paths, updating = [], False
    for line in patch.split("\n"):
        text = line.rstrip() if updating else line.strip()
        marker = next((each for each in PATCH_MARKERS if text.startswith(each)), None)
        if marker is None:
            continue
        paths.append(text[len(marker):])
        if marker != MOVE_TO:
            updating = marker == UPDATE_FILE
    return paths


def patch_violation(patch: str, cwd: str, refused) -> str | None:
    """The first path of the patch that `refused` names, else None. A relative
    path is read from `cwd`; a patch path is not expanded as a shell word is."""
    for path in patch_paths(patch):
        if path and refused(path if os.path.isabs(path) else os.path.join(cwd, path), cwd):
            return path
    return None


def strip_heredocs(command: str, bodies: list[str] | None = None) -> str:
    """Drop heredoc bodies; the opener line keeps its own redirections. Each
    body is added to `bodies`, in the order of the openers."""
    lines, out, index = command.split("\n"), [], 0
    while index < len(lines):
        line = lines[index]
        out.append(line)
        index += 1
        for match in HEREDOC.finditer(line):
            dash, delim = match.group(1), match.group(4)
            body = []
            while index < len(lines):
                probe = lines[index].lstrip("\t") if dash else lines[index]
                index += 1
                if probe.rstrip() == delim:
                    break
                body.append(probe)
            if bodies is not None:
                bodies.append("\n".join(body))
    return "\n".join(out)


def segments(command: str, bodies: list[str] | None = None) -> list[list[str]] | None:
    text = strip_heredocs(command, bodies).replace("\\\n", " ").replace("\n", " ; ")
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


def edited_files(args: list[str]) -> list[str]:
    """The files an in-place `sed` or `perl` names: its operands but for the
    program, whether that follows `-e`/`-f` or comes first."""
    files, given, skip = [], False, False
    for arg in args:
        if skip:
            skip = False
        elif arg.startswith("-") and len(arg) > 1:
            if re.fullmatch(r"-[A-Za-z]*[ef]", arg) or arg in {"--expression", "--file"}:
                skip = given = True
            elif arg.startswith(("--expression=", "--file=")):
                given = True
        elif arg:
            files.append(arg)
    return files if given else files[1:]


def bash_targets(command: str, cwd: str, refused, *, patches: bool = False) -> str | None:
    """The first path this command writes that `refused` names, else None. With
    `patches`, the shell is Codex's, where `apply_patch` is a command too."""
    bodies: list[str] = []
    parts = segments(command, bodies)
    if parts is None:
        return None
    heredocs = iter(bodies)
    for tokens in parts:
        words, fed = [], []
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if token in REDIRECTS:
                target = tokens[index + 1] if index + 1 < len(tokens) else ""
                if refused(target, cwd):
                    return target
                index += 2
                continue
            if token in {"<", "<<", "<<<", "<&", ">&"}:
                if token == "<<":
                    fed.append(next(heredocs, ""))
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
        if patches and name in PATCHERS:
            # The patch is the argument, whose newlines `segments` wrote as
            # ` ; `, or the heredoc the command reads.
            for patch in [*(a.replace(" ; ", "\n") for a in args), *fed]:
                if (hit := patch_violation(patch, cwd, refused)) is not None:
                    return hit
        elif name == "tee" or name in TOUCHERS:
            hits = [a for a in operands(args) if refused(a, cwd)]
        elif name in {"sed", "gsed", "perl"}:
            in_place = any(a == "--in-place" or a.startswith("--in-place=")
                           or (a.startswith("-") and not a.startswith("--") and "i" in a[1:])
                           for a in args)
            if in_place:
                hits = [a for a in edited_files(args) if refused(a, cwd)]
        elif name in COPIERS:
            for position, arg in enumerate(args):
                if arg in {"-t", "--target-directory"} and position + 1 < len(args):
                    if refused(args[position + 1], cwd, directory=True):
                        hits.append(args[position + 1])
                elif arg.startswith("--target-directory="):
                    value = arg.split("=", 1)[1]
                    if refused(value, cwd, directory=True):
                        hits.append(value)
            rest = operands(args)
            if len(rest) >= 2 and refused(rest[-1], cwd, directory=True):
                hits.append(rest[-1])
        elif name == "dd":
            hits = [a[3:] for a in args if a.startswith("of=") and refused(a[3:], cwd)]
        if hits:
            return hits[0]
    return None


def find_violation(payload: dict, refused, *, codex: bool = False) -> str | None:
    """The first path the call writes that `refused` names, else None."""
    if not isinstance(payload, dict):
        return None
    tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    cwd = payload.get("cwd")
    if not isinstance(cwd, str):
        cwd = os.getcwd()
    if tool in {"Write", "Edit", "MultiEdit"}:
        path = tool_input.get("file_path")
        if isinstance(path, str) and refused(path, cwd):
            return path
        return None
    if tool == "Bash":
        command = tool_input.get("command")
        if isinstance(command, str):
            return bash_targets(command, cwd, refused, patches=codex)
    if codex and tool == "apply_patch":
        patch = tool_input.get("command")
        if isinstance(patch, str):
            return patch_violation(patch, cwd, refused)
    return None


def codex_agent(argv: list[str]) -> tuple[Path, str] | None:
    """(main checkout, NAME) of the arguments that register the guard for a
    Codex investigate agent. Read by hand: a parser's usage error exits 2,
    which would refuse the call."""
    given = dict(zip(argv[::2], argv[1::2]))
    name, tree = given.get("--investigation"), given.get("--main")
    return (Path(os.path.realpath(tree)), name) if name and tree else None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    named = codex_agent(sys.argv[1:])
    codex = named is not None
    agent = named or investigate_agent(payload)
    if agent:
        tree, name = agent
        hit = find_violation(payload, outside_own(tree, name), codex=codex)
        if hit is not None:
            print(
                f"spec-guard: blocked ── this writes {hit}. The investigate agent of {name} changes nothing in the "
                f"main checkout {tree} outside _dev/explore/{name}/, its draft Spec there included; an experiment "
                "that changes files of the repository runs in a clone under that directory.",
                file=sys.stderr,
            )
            return 2
    if "specs" not in json.dumps(payload, ensure_ascii=False):
        return 0  # cheap: no git call unless a Spec path could be involved
    main_tree = main_checkout()
    hit = find_violation(payload, spec_of(main_tree), codex=codex) if main_tree else None
    if hit is None:
        return 0
    print(
        f"spec-guard: blocked ── this writes {hit}, a Spec in the main checkout. A Spec is written only by "
        "its scripts and agents: the investigate agent `scripts/investigate.py start` launches (the owner's "
        "/investigate NAME) drafts one under _dev/explore/NAME/, and the adoption and `scripts/todo_v3.py admit` "
        "write it where it is committed. To keep the topic without a Spec, record an idea row holding your "
        f"summary of it: `python3 scripts/todo_v3.py idea --summary TEXT`. {OWNER}",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
