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

A Spec draft has a size limit (docs/specs/review-rethink.md item 10). In the
same session a write onto its own draft `_dev/explore/NAME/NAME.md` is refused
when the draft after it would be over 20,480 bytes of UTF-8 and larger than it
is now; one that leaves it no larger passes, so a draft over the limit can be
cut but not grown. The draft after the write is computed for Write (its
content), Edit and MultiEdit (each old_string replaced by its new_string in the
draft as it is now, every occurrence under replace_all) and Codex's
`apply_patch`, as a tool or typed as a shell command (the patch's hunks for the
draft applied to it as Codex 0.174.0 applies them, a file moved onto it
included). A write onto the draft whose size after it cannot be judged is
refused: an Edit whose old_string is not in the draft, a patch for it that
does not parse or match, a draft that cannot be read as UTF-8. An adopted Spec
and its amendment, in a lane worktree, are no draft and are not judged.

Where it is registered, and how the investigate agent is known there
(docs/specs/tool-approval.md):
  - Claude: for every agent, by harness/config/claude-settings.json. The agent is known
    by its session id in the ledger entry of `_dev/explore/NAME/herdr/`, and its
    main checkout by `CLAUDE_PROJECT_DIR`. A session started in a linked
    worktree is not looked at, as an investigation that had a worktree before
    that Spec landed keeps it. An investigate agent the host runs
    (docs/specs/leave-herdr.md item 8) is known by the session id, investigation
    and repository of its `start.json` under `outputs/agents/` of the main
    checkout of the repository holding this hook. The `--settings` a Claude
    investigate agent in a herdr pane is launched with register the guard once
    more, its command holding `--investigation NAME --main CHECKOUT`
    (docs/specs/session-carry.md item 4): every call of every session of that
    launch, one its conversation was moved to in the background included, is
    judged by those two, with no question to the Supervisor.
  - Codex: for every agent, by harness/config/codex-hooks.json, which runs it
    with `--codex`. There a call is `Bash`, whose `cwd` is the folder the call
    runs in, or `apply_patch`, whose every file added, updated, deleted or moved
    to is looked at, as is that of an `apply_patch` typed as a shell command.
    The command of a Codex investigate agent also holds
    `--investigation NAME --main CHECKOUT` (docs/specs/stay-in-main.md item 2),
    and every call of that session is judged by those two, whatever folder it
    runs in and whether or not the ledger holds the session's id.

Known gaps, by design: a write from inside any interpreter (`python3 -c`,
a script file), `git checkout`/`restore`/`apply` of a Spec path, a path built
from a variable or a command substitution, and `cd` into a path this cannot
resolve. The size of a draft is not judged after a write whose result cannot
be known before it is made: a shell redirection, `tee`, `sed -i`, a copy, an
interpreter. This matches spellings, as exec-guard does; it is a fence against
the habit, not against a session determined to get round it.

Fail direction: OPEN on an unreadable payload or shell syntax it cannot
tokenize (exec-guard and heredoc-guard already deny an unreadable Bash
payload; doubling that would report one condition twice), and CLOSED once a
write onto a main-checkout Spec, or onto the draft with a size after it that
cannot be judged, is positively identified.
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
END_PATCH, END_OF_FILE = "*** End Patch", "*** End of File"
DRAFT_LIMIT = 20_480  # bytes of UTF-8 (docs/specs/review-rethink.md item 10)
# The punctuation Codex's apply_patch reads as its ASCII form when a hunk
# matches no other way.
PUNCTUATION = str.maketrans({
    **dict.fromkeys("‐‑‒–—―−", "-"),
    **dict.fromkeys("‘’‚‛", "'"),
    **dict.fromkeys("“”„‟", '"'),
    **dict.fromkeys("            　", " "),
})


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


def hosted_agents(repo: Path = HOOK_REPO) -> Path:
    """`outputs/agents/` of the main checkout of the repository holding this
    hook. Read without running git, as this is asked of every write."""
    marker = repo / ".git"
    if marker.is_file():
        try:
            gitdir = Path(marker.read_text(encoding="utf-8").partition("gitdir:")[2].strip())
        except (OSError, UnicodeDecodeError):
            gitdir = Path()
        if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
            repo = gitdir.parent.parent.parent
    return repo / "outputs" / "agents"


def hosted_investigate_agent(session: str) -> tuple[Path, str] | None:
    """(main checkout, NAME) when the host runs this session as the investigate
    agent of investigation NAME there."""
    for record in hosted_agents().glob("*/start.json"):
        try:
            text = record.read_text(encoding="utf-8")
            if session not in text:
                continue
            start = json.loads(text)
            harness = start.get("harness") or {}
            if start.get("session_id") == session and harness.get("role") == "investigate":
                return Path(os.path.realpath(harness["repository"])), str(harness["investigation"])
        except (OSError, ValueError, AttributeError, TypeError, KeyError):
            continue
    return None


def investigate_agent(payload: dict) -> tuple[Path, str] | None:
    """(main checkout, NAME) when this session is the investigate agent of
    investigation NAME there."""
    session = payload.get("session_id")
    if not isinstance(session, str) or not session:
        return None
    if hosted := hosted_investigate_agent(session):
        return hosted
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


def bash_targets(command: str, cwd: str, refused, *, patches: bool = False,
                 seen: list | None = None) -> str | None:
    """The first path this command writes that `refused` names, else None. With
    `patches`, the shell is Codex's, where `apply_patch` is a command too, and
    each patch it is given is added to `seen` with the folder it runs in."""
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
                if seen is not None:
                    seen.append((patch, cwd))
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


class Unjudged(Exception):
    """The size of the draft after a write onto it cannot be judged; the text
    says why."""


def read_text(path: str) -> str | None:
    """The file's text, None when there is no file. Raises Unjudged when it
    cannot be read as UTF-8."""
    try:
        return Path(path).read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise Unjudged(f"{path} cannot be read as UTF-8 ({type(exc).__name__})") from None


def size_now(path: str) -> int:
    """The file's bytes, 0 when there is no file. Raises Unjudged when it
    cannot be read."""
    try:
        return os.stat(path).st_size
    except FileNotFoundError:
        return 0
    except OSError as exc:
        raise Unjudged(f"{path} cannot be read ({type(exc).__name__})") from None


def edited(text: str | None, edits: list) -> str:
    """The text after Claude's Edit or MultiEdit edits, applied in turn: the
    first occurrence of each old_string replaced, every one under replace_all."""
    for edit in edits:
        old = edit.get("old_string") if isinstance(edit, dict) else None
        new = edit.get("new_string") if isinstance(edit, dict) else None
        if not isinstance(old, str) or not isinstance(new, str):
            raise Unjudged("an edit gives no old_string or new_string")
        if text is None:
            if old:
                raise Unjudged("the edit's old_string is not in it, as it does not exist")
            text = new
        elif not old:
            raise Unjudged("the edit's old_string is empty and the draft exists")
        elif old not in text:
            raise Unjudged("the edit's old_string is not in it")
        else:
            text = text.replace(old, new) if edit.get("replace_all") is True else text.replace(old, new, 1)
    if text is None:
        raise Unjudged("the call gives no edit")
    return text


def patch_files(patch: str) -> list[list]:
    """The file operations of a patch of Codex's `apply_patch`, in order, each
    as [marker, path, path moved to or None, its lines], headers read as
    `patch_paths` reads them."""
    files: list[list] = []
    current, updating = None, False
    for line in patch.split("\n"):
        text = line.rstrip() if updating else line.strip()
        marker = next((each for each in PATCH_MARKERS if text.startswith(each)), None)
        if marker == MOVE_TO:
            if current is not None and current[0] == UPDATE_FILE and current[2] is None:
                current[2] = text[len(MOVE_TO):]
        elif marker is not None:
            current = [marker, text[len(marker):], None, []]
            files.append(current)
            updating = marker == UPDATE_FILE
        elif text in {END_PATCH, "*** Begin Patch"}:
            current, updating = None, False
        elif current is not None:
            current[3].append(line)
    for each in files:
        while each[3] and not each[3][-1].strip():
            each[3].pop()
    return files


def hunks(lines: list[str]) -> list[dict]:
    """The hunks of an update: its context after `@@`, the lines it replaces,
    those it puts in their place, and whether it ends at the end of the file."""
    found: list[dict] = []
    current = None
    for line in lines:
        if line.strip() == END_OF_FILE and current is not None:
            current["eof"] = True
            continue
        if line.startswith("@@"):
            current = {"context": line[2:].strip() or None, "old": [], "new": [], "eof": False}
            found.append(current)
            continue
        if current is None:
            current = {"context": None, "old": [], "new": [], "eof": False}
            found.append(current)
        head, body = line[:1], line[1:]
        if head in {" ", ""}:
            current["old"].append(body)
            current["new"].append(body)
        elif head == "-":
            current["old"].append(body)
        elif head == "+":
            current["new"].append(body)
        else:
            raise Unjudged("a line of its patch begins with none of a space, -, + or @@")
    if any(not hunk["old"] and not hunk["new"] for hunk in found):
        raise Unjudged("a hunk of its patch holds no line")
    return found


def seek(lines: list[str], pattern: list[str], start: int, eof: bool) -> int | None:
    """Where `pattern` stands in `lines` from `start`, matched as Codex's
    `apply_patch` matches it: exactly, then without trailing space, then
    without space around, then with its punctuation read as ASCII."""
    if not pattern:
        return start
    if len(pattern) > len(lines):
        return None
    first = len(lines) - len(pattern) if eof else start
    for read in (lambda s: s, str.rstrip, str.strip, lambda s: s.strip().translate(PUNCTUATION)):
        wanted = [read(each) for each in pattern]
        for at in range(first, len(lines) - len(pattern) + 1):
            if all(read(lines[at + offset]) == want for offset, want in enumerate(wanted)):
                return at
    return None


def apply_hunks(text: str, found: list[dict]) -> str:
    """The text after an update's hunks, applied as Codex's `apply_patch`
    applies them. Raises Unjudged when one does not match."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    replacements, index = [], 0
    for hunk in found:
        if hunk["context"] is not None:
            at = seek(lines, [hunk["context"]], index, False)
            if at is None:
                raise Unjudged("the context after @@ of a hunk of its patch is not in it")
            index = at + 1
        old, new = hunk["old"], hunk["new"]
        if not old:
            replacements.append((len(lines) - 1 if lines and lines[-1] == "" else len(lines), 0, new))
            continue
        at = seek(lines, old, index, hunk["eof"])
        if at is None and old[-1] == "":
            old = old[:-1]
            new = new[:-1] if new and new[-1] == "" else new
            at = seek(lines, old, index, hunk["eof"])
        if at is None:
            raise Unjudged("a hunk of its patch does not match it")
        replacements.append((at, len(old), new))
        index = at + len(old)
    for at, length, new in sorted(replacements, reverse=True):
        lines[at:at + length] = new
    if not lines or lines[-1] != "":
        lines.append("")
    return "\n".join(lines)


def patched(patch: str, cwd: str, draft: str, files: dict) -> None:
    """Record in `files` the text after the patch of each file whose operation
    adds, updates, deletes or moves onto the draft (None when it is gone)."""
    def where(path: str) -> str:
        return os.path.realpath(os.path.normpath(path if os.path.isabs(path) else os.path.join(cwd, path)))

    for marker, path, moved, lines in patch_files(patch):
        if not path:
            continue
        source = where(path)
        target = where(moved) if moved else source
        if draft not in {source, target}:
            continue
        if marker == UPDATE_FILE:
            text = files[source] if source in files else read_text(source)
            if text is None:
                raise Unjudged("its patch updates a file that does not exist")
            after = apply_hunks(text, hunks(lines))
            files[source] = None
            files[target] = after
        elif marker == "*** Delete File: ":
            files[source] = None
        else:
            if any(line.strip() and not line.startswith("+") for line in lines):
                raise Unjudged("a line of its patch that adds it does not begin with +")
            files[source] = "".join(line[1:] + "\n" for line in lines if line.startswith("+"))


def draft_after(payload: dict, draft: str, *, codex: bool = False) -> tuple[bool, str | None]:
    """(whether the call writes the draft, the draft's text after it, None when
    it is gone), for a write whose result is known before it is made. Raises
    Unjudged when the call writes the draft and its size after cannot be judged."""
    tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return False, None
    cwd = payload.get("cwd")
    if not isinstance(cwd, str):
        cwd = os.getcwd()
    if tool in {"Write", "Edit", "MultiEdit"}:
        path = tool_input.get("file_path")
        if not isinstance(path, str) or resolve(path, cwd) != draft:
            return False, None
        if tool == "Write":
            content = tool_input.get("content")
            if not isinstance(content, str):
                raise Unjudged("the Write gives no content")
            return True, content
        edits = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
        if not isinstance(edits, list):
            raise Unjudged("the MultiEdit gives no list of edits")
        return True, edited(read_text(draft), edits)
    patches: list[tuple[str, str]] = []
    command = tool_input.get("command")
    if codex and tool == "apply_patch" and isinstance(command, str):
        patches.append((command, cwd))
    elif codex and tool == "Bash" and isinstance(command, str):
        bash_targets(command, cwd, lambda *_, **__: False, patches=True, seen=patches)
    files: dict[str, str | None] = {}
    for patch, where in patches:
        patched(patch, where, draft, files)
    return draft in files, files.get(draft)


def named_agent(argv: list[str]) -> tuple[Path, str] | None:
    """(main checkout, NAME) of the arguments in the guard's command of an
    investigate agent. Read by hand: a parser's usage error exits 2, which
    would refuse the call."""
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
    given = sys.argv[1:]
    codex = given[:1] == ["--codex"]
    agent = named_agent(given[1:] if codex else given) or investigate_agent(payload)
    if agent:
        tree, name = agent
        hit = find_violation(payload, outside_own(tree, name), codex=codex)
        if hit is not None:
            print(
                f"spec-guard: blocked, as this writes {hit} outside _dev/explore/{name}/ of the main checkout "
                f"{tree}, so make the change under that directory, in a clone there for an experiment",
                file=sys.stderr,
            )
            return 2
        draft, shown = os.path.realpath(tree / "_dev/explore" / name / f"{name}.md"), f"_dev/explore/{name}/{name}.md"
        try:
            touched, text = draft_after(payload, draft, codex=codex)
            after = len(text.encode("utf-8")) if text is not None else 0
            now = size_now(draft) if touched and after > DRAFT_LIMIT else 0
        except Unjudged as why:
            print(
                f"spec-guard: blocked, as the size of `{shown}` after this write cannot be judged, since {why}, "
                "so read the draft again and write against it as it is now",
                file=sys.stderr,
            )
            return 2
        if touched and after > DRAFT_LIMIT and after > now:
            print(
                f"`{shown}` would be {after:,} bytes, over the limit of 20,480 (it is {now:,} now): delete other "
                "parts of the Spec first, cutting the files, functions and steps the worker finds in the code and "
                "the cases a rule lists, and move nothing you cut into another file",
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
        f"spec-guard: blocked, as this writes {hit}, a Spec in the main checkout, so record the topic as an "
        "idea row with `python3 scripts/todo_v3.py idea --summary TEXT`",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
