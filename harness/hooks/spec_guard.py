#!/usr/bin/env python3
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
DRAFT_LIMIT = 20_480
PUNCTUATION = str.maketrans({
    **dict.fromkeys("‐‑‒–—―−", "-"),
    **dict.fromkeys("‘’‚‛", "'"),
    **dict.fromkeys("“”„‟", '"'),
    **dict.fromkeys("            　", " "),
})


def main_checkout(repo: Path = HOOK_REPO) -> Path | None:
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
    if not raw or raw.startswith("-"):
        return False
    path = Path(resolve(raw, cwd))
    specs = main.joinpath(*SPECS)
    if directory and (path == specs or raw.endswith("/") and path.is_relative_to(specs)):
        return True
    return path.suffix == ".md" and path.is_relative_to(specs)


def started_in(payload: dict) -> Path | None:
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


def entry_session(entry) -> dict | None:
    scripts = str(HOOK_REPO / "harness/workers/scripts")
    if scripts not in sys.path:
        sys.path.append(scripts)
    import _reports
    return _reports.entry_session(entry)


def investigate_agent(payload: dict) -> tuple[Path, str] | None:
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
            if any((entry_session(entry) or {}).get("value") == session for entry in entries):
                return main, ledger.parents[1].name
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return None


def outside_own(main: Path, name: str):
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
    for path in patch_paths(patch):
        if path and refused(path if os.path.isabs(path) else os.path.join(cwd, path), cwd):
            return path
    return None


def strip_heredocs(command: str, bodies: list[str] | None = None) -> str:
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
    pass


def read_text(path: str) -> str | None:
    try:
        return Path(path).read_bytes().decode("utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise Unjudged(f"{path} cannot be read as UTF-8 ({type(exc).__name__})") from None


def size_now(path: str) -> int:
    try:
        return os.stat(path).st_size
    except FileNotFoundError:
        return 0
    except OSError as exc:
        raise Unjudged(f"{path} cannot be read ({type(exc).__name__})") from None


def edited(text: str | None, edits: list) -> str:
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
    given = dict(zip(argv[::2], argv[1::2]))
    name, tree = given.get("--investigation"), given.get("--main")
    return (Path(os.path.realpath(tree)), name) if name and tree else None


def main() -> int:
    given = sys.argv[1:]
    codex = given[:1] == ["--codex"]
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("it is not a JSON object")
    except Exception as why:
        if codex and named_agent(given[1:]):
            print(f"spec-guard: blocked, as its input cannot be read ({why}), so repeat the call", file=sys.stderr)
            return 2
        return 0
    agent = named_agent(given[1:] if codex else given) or investigate_agent(payload)
    if agent:
        tree, name = agent
        hit = find_violation(payload, outside_own(tree, name) if codex else spec_of(tree), codex=codex)
        if hit is not None:
            print(
                f"spec-guard: blocked, as this writes {hit} outside _dev/explore/{name}/ of the main checkout "
                f"{tree}, so make the change under that directory, in a clone there for an experiment"
                if codex else
                f"spec-guard: blocked, as this writes {hit}, a Spec in the main checkout {tree}, so write the Spec "
                f"in _dev/explore/{name}/{name}.md, which the owner's `/inv adopt` takes to its place",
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
        return 0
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
