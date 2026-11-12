#!/usr/bin/env python3
"""Spec-driven TODO operations (docs/specs/todo-v3.md).

The controller uses admit, after, drop, contract, ready, input and reconcile; workers only
read the spec and run acceptance. Every row change is one new state record
under docs/rows/ and every human-input item, answer and withdrawal one new file
under docs/human-input/ (scripts/records.py); nothing is rewritten.
--root makes copied rehearsals explicit.
"""
from __future__ import annotations

import sys as _supervisor_sys
from pathlib import Path as _SupervisorPath
_supervisor_sys.path.insert(0, str(_SupervisorPath(__file__).resolve().parents[1]))

import argparse
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import tempfile
import time
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records  # noqa: E402

INSTALL_ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = "docs/archive/TODO.v2.jsonl"
CONSOLIDATED_SPEC = "docs/specs/todo-reconciliation-v02.md"
FAILURE_RECORDS = "docs/failures/f-*.md"
FIELDS = {"id", "spec", "status", "p", "depends_on", "reason"}
OPTIONAL_FIELDS = {"runtime", "session", "hold", "owner_words", "owner_date", "next_step_of", "landed", "yolo",
                   "merged_from", "failures"}
# A yolo row's lane PR is merged by the farm once it is ready, without the
# owner's merge; only the owner's own `/adopt NAME yolo` sets it. Owner,
# 2026-11-11: 「それぞれのtodo自体にyoloかどうかの項目を追加し、yoloのものは承認不要」.
YOLO_WORD = "yolo"
# Fields of a state record that are not the row's: a reconciliation's note.
RECORD_ONLY = {"note"}
# `idea` is a row with no Spec yet: the owner's verbatim words and their date,
# never handed to a lane. Owner, 2026-11-07: 「todoってstatusがまだ構想段階なら
# specなしでも受け入れるんじゃないの？……statusを追加するべきだと思う。」
IDEA = "idea"
STATUSES = {"open", "waiting_owner", "blocked", "done", "dropped", IDEA}
TERMINAL = {"done", "dropped"}
INPUT_TYPES = {"LANDING", "IRREVERSIBLE", "RECURRENCE"}
HEADINGS = ("Scope", "Owned paths")
# A lane is judged by the repository's common check, not by a check its Spec
# names; a Spec carries no test case (owner, 2026-11-08: 「specでtestを作成する
# こと自体が間違いだろう」, 「共通の検査で判定」; d-ah-20261108-054540).
COMMON_CHECK = "python3 scripts/check.py"
ID_RE = re.compile(r"t-ah-(\d{8}-\d{6})\Z")


class V3Error(ValueError):
    pass


def read_utf8(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def object_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise V3Error(f"duplicate JSON key {key!r}")
        out[key] = value
    return out


def rows_from(text: str) -> list[dict]:
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            raise V3Error(f"queue line {number} is empty")
        try:
            row = json.loads(line, object_pairs_hook=object_pairs)
        except (ValueError, V3Error) as error:
            raise V3Error(f"queue line {number}: {error}") from error
        if not isinstance(row, dict):
            raise V3Error(f"queue line {number} must be an object")
        rows.append(row)
    return rows


def is_v3(text: str) -> bool:
    return any("spec" in row for row in rows_from(text))


def queue_root(queue: Path) -> Path:
    queue = queue.resolve()
    return queue.parent.parent if queue.parent.name == "docs" else queue.parent


def v3_queue(queue: Path) -> bool:
    """Whether the repository a queue path names keeps its rows as state records.

    The path is only a locator now: `docs/TODO.jsonl` is read by no tool."""
    return (queue_root(queue) / records.ROWS).is_dir()


def git(root: Path, *args: str, check=True, input: bytes | None = None) -> subprocess.CompletedProcess:
    # Like check_failure_records: a linked-worktree hook inherits GIT_DIR with
    # no GIT_WORK_TREE, so drop both; GIT_INDEX_FILE stays, since a partial
    # commit stages into a temporary index the staged guard has to read.
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE")}
    result = subprocess.run(["git", "-C", str(root), *args], env=env,
                            capture_output=True, input=input)
    if check and result.returncode:
        raise V3Error(result.stderr.decode(errors="replace").strip() or "git failed")
    return result


def normal_path(name: str, *, spec=False) -> str:
    if not isinstance(name, str) or not name or "\\" in name or "\x00" in name:
        raise V3Error(f"invalid relative path {name!r}")
    pure = PurePosixPath(name)
    if not pure.parts or pure.is_absolute() or pure.as_posix() != name or ".." in pure.parts:
        raise V3Error(f"path must be normalized and repository relative: {name!r}")
    # Directly under docs/specs/, the only place check_repo_shape admits one.
    if spec and (pure.parent.as_posix() != "docs/specs" or pure.suffix != ".md"):
        raise V3Error(f"spec must be a Markdown file directly under docs/specs/: {name!r}")
    return name


def file_text(root: Path, name: str) -> str:
    normal_path(name)
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()):
        raise V3Error(f"path escapes repository: {name}")
    return read_utf8(path)


def header_positions(text: str):
    """Exact level-two headings outside fences, stopping at opaque source."""
    headers, fence, offset = [], None, 0
    for raw in text.splitlines(keepends=True):
        line = raw.rstrip("\r\n")
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
        heading = re.fullmatch(r"## ([^\r\n]+)", line) if fence is None else None
        if heading:
            name = heading.group(1)
            headers.append((name, offset, offset + len(raw)))
            if name == "Source text":
                break
        offset += len(raw)
    return headers


def sections(text: str) -> dict[str, str]:
    """Exact level-two headings, outside fences; Source text is opaque."""
    found, headers = {}, header_positions(text)
    for index, (name, start, body) in enumerate(headers):
        if name == "Source text":
            break
        if name in found:
            raise V3Error(f"duplicate heading ## {name}")
        end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
        found[name] = text[body:end].strip()
    return found


def command_line(text: str) -> str:
    """The one Acceptance command line."""
    value = text.strip()
    # Execution headers may explain the command in prose. Exactly one marked
    # command is allowed; examples in Source text never reach this parser.
    block_re = r"^```[^\n]*\n(.*?)\n```[ \t]*$"
    blocks = re.findall(block_re, value, re.M | re.S)
    outside = re.sub(block_re, "", value, flags=re.M | re.S)
    inline = re.findall(r"(?<!`)`([^`\n]+)`(?!`)", outside)
    if blocks:
        if len(blocks) != 1 or inline:
            raise V3Error("Acceptance needs exactly one command")
        value = blocks[0]
    elif inline:
        if len(inline) != 1:
            raise V3Error("Acceptance needs exactly one command")
        value = inline[0]
    if value.startswith("```"):
        lines = value.splitlines()
        if len(lines) != 3 or lines[-1] != "```":
            raise V3Error("Acceptance needs one command in one code block")
        value = lines[1]
    elif value.startswith("`") and value.endswith("`"):
        value = value[1:-1]
    if not value or "\n" in value or "\r" in value:
        raise V3Error("Acceptance must be one nonempty command line")
    return value


def owned_globs(text: str) -> list[str]:
    patterns = []
    for line in text.splitlines():
        match = re.fullmatch(r"\s*[-*]\s+`([^`]+)`\s*", line)
        if not match:
            continue
        pattern = match.group(1)
        # A trailing-slash directory, as v2 rows may write one, owns what is
        # under it; the farm glob would otherwise match no file at all.
        if pattern.endswith("/") and not pattern.endswith("//"):
            pattern = normal_path(pattern[:-1]) + "/**"
        else:
            pattern = normal_path(pattern)
        if pattern.count("[") != pattern.count("]"):
            raise V3Error(f"invalid Owned paths glob {pattern!r}")
        try:
            farm_modules()[0]._translate(pattern)
        except re.error as error:
            raise V3Error(f"invalid Owned paths glob {pattern!r}: {error}") from error
        patterns.append(pattern)
    return list(dict.fromkeys(patterns))


def literal_glob(path: str) -> str:
    """An Owned paths glob matching this file name, which may hold glob syntax."""
    # `*` and `?` match themselves inside a class; a bracket, backslash or
    # backtick cannot be spelled in a farm glob bullet, so one `?` stands in.
    return re.sub(r"[*?]|[][\\`]", lambda m: f"[{m[0]}]" if m[0] in "*?" else "?", path)


def farm_modules():
    # Reuse the existing glob and collision semantics, including their
    # conservative refusal when an intersection cannot be ruled out.
    if str(INSTALL_ROOT) not in sys.path:
        sys.path.insert(0, str(INSTALL_ROOT))
    from harness.farm import scope, collision_check
    return scope, collision_check


def tracked_files(root: Path) -> list[str]:
    if git(root, "rev-parse", "--absolute-git-dir", check=False).returncode:
        # A copied non-git rehearsal, as queue_lock allows, tracks what it holds.
        return sorted(path.relative_to(root).as_posix() for path in root.rglob("*")
                      if path.is_file() or path.is_symlink())
    names = git(root, "ls-files", "--cached", "-z").stdout.decode("utf-8").split("\0")
    return sorted(set(names) - {""})


def ownership_excluded(path: str) -> bool:
    # The controller and the tools write the records, and existing Plans stay
    # unchanged reference material (todo-v3.md 5.4, 8.2).
    parts = PurePosixPath(path).parts
    return (path.startswith(("docs/decisions/", "contracts/", "_dev/plan/"))
            or path.startswith(tuple(f"{d}/" for d in records.ALL_DIRS))
            or any(part.lower() in {"archive", "archives", "_archive"} for part in parts[:-1])
            or path in {"docs/TODO.jsonl", "docs/TODO.done.jsonl"})


def checkout_names(root: Path) -> set[str]:
    """Where this repository is checked out, linked worktree included, as
    absolute and home-relative spellings; another directory of the same name
    is no checkout of it."""
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir", check=False)
    places = {root.absolute(), root.resolve()}
    if not common.returncode:
        places.add(Path(common.stdout.decode().strip()).parent)
    home = Path.home()
    spelled = set()
    for place in places | {place.resolve() for place in places}:
        spelled.add(place.as_posix())
        if place.is_relative_to(home) and place != home:
            spelled.add("~/" + place.relative_to(home).as_posix())
    return spelled


def alternatives(items) -> str:
    return "|".join(re.escape(item) for item in sorted(set(items), key=lambda n: (-len(n), n)))


def expression_directory(expression: str, name: str, checkouts=()) -> str | None:
    """The repository directory a path expression in file name denotes, '.'
    for the root, or None when it may be any directory. dirname, __file__,
    .parent, parents[k] and '..' count levels up from name itself, so
    $(cd "$(dirname "$0")/.." && pwd) in scripts/x.sh is the root while
    $(dirname "$0") in skills/x/scripts/y.sh is skills/x/scripts."""
    homes = {"$HOME/" + place[2:] for place in checkouts if place.startswith("~/")}
    homes |= {"${HOME}/" + place[6:] for place in homes}
    if re.search(r"git\s+rev-parse\s+--show-toplevel", expression) or (checkouts and re.search(
            r"(?<![\w./~-])(?:" + alternatives({*checkouts, *homes}) + r")/?(?=[\"'\s)]|$)", expression)):
        return "."
    levels = (len(re.findall(r"\bdirname\b|\.parent\b|%/\*", expression))
              + sum(int(k) + 1 for k in re.findall(r"\.parents\[(\d+)\]", expression))
              + len(re.findall(r"(?<![\w.])\.\.(?![\w.])", expression)))
    if not re.search(r"\$0\b|\$\{0\}|__file__|BASH_SOURCE", expression):
        # Levels from another path, as $(dirname "$CONFIG"), lead anywhere; a
        # bare pwd is the directory the caller runs from, the root by convention.
        return "." if re.fullmatch(r"\W*pwd\W*", expression) else None
    if not levels:
        return None  # The file itself, as Path(__file__), is no directory.
    parts = PurePosixPath(name).parent.parts
    kept = len(parts) - (levels - 1)
    return None if kept < 0 else PurePosixPath(*parts[:kept]).as_posix() if kept else "."


def command_substitutions(content: str):
    """Each $(...) on one line, nested ones included."""
    for match in re.finditer(r"\$\(", content):
        depth = 0
        for index in range(match.start() + 1, len(content)):
            if content[index] == "\n":
                break
            depth += {"(": 1, ")": -1}.get(content[index], 0)
            if not depth:
                yield content[match.start():index + 1]
                break


def assigned_directory(value: str, name: str, checkouts=()) -> str | None:
    """The directory an assigned value denotes, with any literal path after
    its anchor, as "$(dirname "$0")/hooks" or Path(__file__).parents[2] / "scripts"."""
    value = value.strip()
    tail = (re.fullmatch(r"(.*[)}])[\"']?((?:/[\w.-]+)+)/?[\"']?", value)
            or re.fullmatch(r"(.*?)((?:\s*/\s*[\"'][\w./-]+[\"'])+)", value)
            or re.fullmatch(r"(.*(?:os\.path\.join|\.joinpath)\(.*?)((?:\s*,\s*[\"'][\w./-]+[\"'])+)\s*\)", value)
            or (checkouts and re.fullmatch(r"([\"']?(?:" + alternatives(checkouts) + r"))((?:/[\w.-]+)+)/?[\"']?", value)))
    head, rest = (tail.group(1), tail.group(2)) if tail else (value, "")
    directory = expression_directory(head, name, checkouts)
    if directory is None:
        return None
    parts = list(PurePosixPath(directory).parts) if directory != "." else []
    for part in re.findall(r"[\w.-]+", rest):
        if part == "..":
            if not parts:
                return None  # Above the repository root.
            parts.pop()
        elif part != ".":
            parts.append(part)
    return PurePosixPath(*parts).as_posix() if parts else "."


def anchored_prefixes(content: str, name: str, checkouts=()) -> dict[str, set[str]]:
    """Prefixes that build a path from a known directory, by that directory:
    a $(...) expression, or a variable the file assigns from one, as
    ROOT="$(cd "$(dirname "$0")/.." && pwd)", top="$(git rev-parse --show-toplevel)",
    ROOT = Path(__file__).resolve().parents[1] or H=~/harness/agent-harness.
    A variable the file does not assign, as $SKILL_DIR or $VENV from the
    environment, may hold any directory, so it anchors nothing."""
    prefixes = {}
    for expression in set(command_substitutions(content)):
        if (directory := expression_directory(expression, name, checkouts)) is not None:
            prefixes.setdefault(directory, set()).add(re.escape(expression))
    assignment = (r"(?:^|;)[ \t]*(?:(?:export|local|readonly)\s+)?([A-Za-z_]\w*)"
                  r"(?:[ \t]*:[ \t]*[\w\[\]., |]+?)?[ \t]*=(?!=)([^\n;]*)")
    for match in re.finditer(assignment, content, re.M):
        if (directory := assigned_directory(match.group(2), name, checkouts)) is not None:
            variable = re.escape(match.group(1))
            prefixes.setdefault(directory, set()).add(rf"\${variable}\b|\$?\{{{variable}\}}")
    return prefixes


def anchored_pattern(prefixes: dict[str, set[str]], seeds) -> re.Pattern:
    """A seed reached from an anchored prefix by its path relative to that
    prefix's directory; a directory name before the slash, as in
    $(dirname "$0")/scripts/x.py read from elsewhere, names another file."""
    patterns = [r"(?:" + "|".join(sorted(spellings)) + r")[\"']?/(?:"
                + alternatives(os.path.relpath(seed, directory) for seed in seeds) + ")"
                for directory, spellings in prefixes.items()]
    return re.compile("(?:" + ("|".join(patterns) or r"(?!)") + r")(?![\w/-]|\.[\w])", re.A)


def named_file_pattern(names, checkouts=(), full=()) -> re.Pattern:
    # Full paths and bare filenames are distinct: naming other/check.py must
    # not also select scripts/check.py. A final prose period is punctuation.
    # A repository path in full may also be spelled through a checkout, as in
    # ~/harness/agent-harness/scripts/check.py or ~/harness/agent-harness/README.md.
    # An empty alternation would match everywhere, so it matches nothing.
    names = set(names)
    patterns = [r"(?<![\w./-])(?:" + alternatives(names) + ")"] if names else []
    if checkouts and full:
        patterns.append(r"(?<![\w./~-])(?:" + alternatives(checkouts) + ")/(?:" + alternatives(full) + ")")
    # ASCII boundaries: prose such as scripts/x.pyを変更する ends the path.
    return re.compile("(?:" + ("|".join(patterns) or r"(?!)") + r")(?![\w/-]|\.[\w])", re.A)


# Extensionless root files by convention; any other capitalized word is prose.
CONVENTIONAL_ROOT = (r"(?:Makefile|GNUmakefile|Dockerfile|Containerfile|Gemfile|Rakefile|Procfile|Pipfile"
                     r"|Brewfile|Justfile|justfile|Vagrantfile|Jenkinsfile|LICENSE|COPYING|NOTICE|AUTHORS"
                     r"|CODEOWNERS|README|CHANGELOG|CONTRIBUTING|VERSION)")


def created_paths(scope: str, tracked, checkouts=()) -> set[str]:
    """Explicit file-creation clauses, not arbitrary missing path mentions."""
    paths = set()
    # A path spelled through a checkout, as ~/harness/agent-harness/x.py, is x.py.
    through = re.compile("(?:" + "|".join(map(re.escape, checkouts)) + ")/(.+)") if checkouts else None
    directories = {parent.as_posix() for name in tracked for parent in PurePosixPath(name).parents}
    suffixes = {PurePosixPath(name).suffix for name in tracked} - {""}
    token = r"[\w.-]+(?:/[\w.-]+)*"
    # Earlier members of a list after the verb, as in 'Create a.py, b.py and
    # c.py', leave the verb governing each later member.
    # An unquoted member is path-like or a conventional root file, so a prose
    # word cannot extend the list.
    listed = r"(?:(?:\x60[^\x60\n]+\x60|\"[^\"\n]+\"|'[^'\n]+'|[\w-]*[./][\w./-]*|" + CONVENTIONAL_ROOT + r")\s*(?:,\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+))*"
    # 'Add' alone also means appending to something, so it creates a file
    # only when it says so, as in 'Add a new file' or 'Add script x.py'.
    # A colon may introduce the paths, as in 'Create a new file: x.py'.
    filler = r"(?:(?:a|an|the|new|following|files?|scripts?|modules?|at|named|called)(?:\s*:\s*|\s+))*"
    before = re.compile(
        r"(?:\b(?:(?:creat|introduc)(?:e|es|ing)\s+|add(?:s|ing)?\s+(?:(?:a|an|the)\s+)?(?:new|files?|scripts?|modules?)\s+)"
        r"|(?:新規(?:作成|追加)|作成|新設)(?:する|します)?(?:ファイル)?\s*[:：]\s*|新規ファイル\s*[:：]?\s*)"
        + filler + listed + r"[\x60\"']?$", re.I)
    after = re.compile(
        r"^[\x60\"']?\s+(?:(?:is|will be|must be|should be|as)\s+)?"
        r"(?:created|a (?:new )?file to create|a new file)\b", re.I)
    # A Japanese reply puts the verb after its paths, as in
    # 'scripts/a.py と scripts/b.py を新規作成する', and negates it after the
    # verb, as in '作成しない' or '作らない'.
    member = r"[\x60\"'「」]?\s*(?:、|,|と|および|及び|や)\s*[\x60\"'「]?[\w-]*[./][\w./-]*"
    after_ja = re.compile(
        r"^(?:" + member + r")*[\x60\"'」』]?\s*(?:を|は|が|も)?\s*"
        r"(?:(?:新規に?|新しく|新たに)?\s*(?:作成|新設|作(?=[らりるれろっ]))|(?:新規に?|新しく|新たに)\s*追加)"
        r"(?![^\s。、]{0,4}?(?:ない|ず|ません|ぬ|なら))", re.A)
    # Negation governs the creation verb only when it directly precedes it.
    directory = re.compile(r"^[\x60\"']?\s+(?:as\s+)?(?:an?\s+|the\s+)?(?:new\s+)?(?:directory|folder)\b", re.I)
    # A list item continues a clause that introduces the list with a colon,
    # as in 'Create the following files:' followed by bullets.
    item = r"[ \t]*(?:[-*+]|\d+[.)])[ \t]+"
    introduced = re.compile(r"([^\n]*[:：])[ \t]*\n(?:[ \t]*\n)*(?:" + item + r"[^\n]*\n(?:[ \t]*\n)*)*"
                            + item + r"[\x60\"']?$")
    negative = re.compile(r"(?:\b(?:not|never|no|without|avoid|cannot)|n't)\s+(?:\w+\s+)?$", re.I)
    # A wrapped line continues its clause; a blank line, list item or heading ends it.
    clause_end = r"[;.!?](?:\s|$)|[。！？]|\n\s*\n|\n[ \t]*(?:[-*+]|\d+[.)]|#+)[ \t]"
    candidates = r"`([^`\n]+)`|(?<![\w./*?\[\]~-])(~?/?" + token + r")(?![\w./*?\[\]-])"
    for match in re.finditer(candidates, scope, re.A):
        raw = (match.group(1) or match.group(2)).rstrip(".")
        name = through.fullmatch(raw).group(1) if through and through.fullmatch(raw) else raw
        name = name[2:] if name.startswith("./") else name
        if name.startswith(("~", "/")):
            continue  # Outside every checkout, so no repository file.
        if any(char in name for char in "*?[]") or name.endswith("/"):
            continue
        # A file to create carries an extension the repository already uses
        # or sits in an existing directory; option names, versions and
        # identifiers such as numpy.ndarray do not. At the root, where any
        # prose word would sit, an extensionless name must be conventional,
        # as Makefile, Dockerfile or LICENSE are. A dotted module path such
        # as harness.farm.spec names no file even with a known extension.
        path = PurePosixPath(name)
        in_directory = path.parent.as_posix() in directories and (
            "/" in name or re.fullmatch(CONVENTIONAL_ROOT, name)
            or (re.fullmatch(r"\.[A-Za-z][\w.-]*", name) and name not in suffixes))
        dotted = "/" not in name and name.count(".") > 1 and (
            PurePosixPath(name.replace(".", "/")).parent.as_posix() in directories)
        # A path with a directory is no identifier, so any alphabetic
        # extension marks it as a file even in a new directory.
        spelled = "/" in name and re.fullmatch(r"\.[A-Za-z]\w*", path.suffix)
        if name.startswith("-") or dotted or not (path.suffix in suffixes or in_directory or spelled):
            continue
        # Restrict creation language to this clause; another sentence saying
        # 'create' cannot authorize a typo elsewhere in Scope.
        left = re.split(clause_end, scope[:match.start()])[-1]
        end = match.end() - (len(match.group(2)) - len(raw) if match.group(2) else 0)
        right = re.split(clause_end, scope[end:])[0]
        if directory.search(right):
            continue
        verb = before.search(left)
        if not verb and (intro := introduced.search(scope[:match.start()])):
            left = re.split(clause_end, intro.group(1))[-1]
            verb = before.search(left)
        if verb and negative.search(left[:verb.start()]):
            continue
        if verb or after.search(right) or after_ja.search(right):
            try:
                paths.add(normal_path(name))
            except V3Error:
                continue  # Not a repository-relative path, so not a file to create.
    return paths


def imported_modules(text: str, path: str) -> set[str]:
    modules = set()
    text = re.sub(r"\\\r?\n", " ", text)  # Join backslash-continued lines.
    # A statement starts a line or follows ';' or a one-line compound header.
    imports = r"(?:^|[;:])[ \t]*(?:from\s+([\w.]+)\s+)?import\s+(\([^)]*\)|[^\n;]+)"
    for match in re.finditer(imports, text, re.M):
        prefix = match.group(1) or ""
        if prefix.startswith("."):
            level = len(prefix) - len(prefix.lstrip("."))
            package = PurePosixPath(path).parent.parts
            prefix = ".".join((*package[:len(package) - level + 1], prefix.lstrip("."))).rstrip(".")
        if prefix:
            modules.add(prefix)
        names = re.sub(r"#[^\n]*", "", match.group(2)).strip("() \n\t")
        for item in names.split(","):
            name = item.strip().split()
            if name:
                modules.add(f"{prefix}.{name[0]}" if prefix else name[0])
    return {".".join(module.split(".")[:end]) for module in modules
            for end in range(1, len(module.split(".")) + 1)}


MIGRATED_SCOPE = "Implement the requirements and observable completion conditions in Source text."


def ownership_scope(text: str) -> str:
    """Scope that ownership derives from; a migrated Scope delegates to its Source text."""
    scope = sections(text).get("Scope", "")
    if scope == MIGRATED_SCOPE:
        source = [body for name, _, body in header_positions(text) if name == "Source text"]
        if source:
            scope += "\n\n" + text[source[0]:]
    return scope


def derived_owned_paths(root: Path, text: str) -> list[str]:
    scope = ownership_scope(text)
    if not scope:
        raise V3Error("ownership derivation requires a nonempty ## Scope naming repository files")
    tracked = tracked_files(root)
    files = [name for name in tracked if not ownership_excluded(name)
             and ((root / name).is_file() or (root / name).is_symlink())]
    checkouts = checkout_names(root)
    created = {name for name in created_paths(scope, tracked, checkouts) if not ownership_excluded(name)}
    # A bare filename identifies a file only when no other file, present or
    # to be created, shares it; README.md or __init__.py alone names no
    # particular file.
    basenames = Counter(PurePosixPath(name).name for name in {*files, *created})
    unique = {name for name, count in basenames.items() if count == 1}

    def spellings(name):
        bare = PurePosixPath(name).name
        return [name, "./" + name] + ([bare] if bare in unique else [])

    def referring(spelling):
        # A spelling without a directory is a bare filename wherever it is
        # read, a root path or a same-directory relative name included.
        path = PurePosixPath(spelling)
        return len(path.parts) > 1 or path.name in unique

    # Scope names files by repository path, so a root path such as README.md
    # names the root file there even though, read elsewhere, it is ambiguous.
    seeds = {name for name in files
             if named_file_pattern(spellings(name), checkouts, [name]).search(scope)}
    seeds |= created
    if not seeds:
        raise V3Error("Scope names no repository files or explicit files to create")
    names, modules = set(), set()
    for name in seeds:
        path = PurePosixPath(name)
        names.update(filter(referring, spellings(name)))
        if path.suffix == ".py":
            qualified = path.with_suffix("").as_posix().replace("/", ".")
            if "." in qualified:  # A root module's name alone is a prose word.
                names.add(qualified)
                modules.add(qualified)
            if path.name in unique:
                modules.add(path.stem)
            if path.name == "__init__.py":
                modules.add(path.parent.as_posix().replace("/", "."))
    owned = set(seeds)
    for name in files:
        path = root / name
        try:
            content = os.readlink(path) if path.is_symlink() else read_utf8(path)
        except UnicodeError:
            continue  # Binary tracked files contain no textual references.
        # A sibling's bare name is relative to this file's own directory, as
        # a script's own directory heads sys.path, so it names that seed even
        # when the filename recurs elsewhere.
        here = PurePosixPath(name).parent
        siblings = {seed for seed in seeds if PurePosixPath(seed).parent == here}
        relative_names = {relative for seed in seeds
                          if referring(relative := os.path.relpath(seed, here.as_posix())) or seed in siblings}
        local = {PurePosixPath(seed).stem for seed in siblings if seed.endswith(".py")}
        # An extensionless executable with a Python shebang imports as a .py file does.
        python = name.endswith(".py") or re.match(r"#![^\n]*\bpython", content)
        if (named_file_pattern(names, checkouts, seeds).search(content)
                or (python and (modules | local).intersection(imported_modules(content, name)))
                or (relative_names and named_file_pattern(relative_names).search(content))
                or anchored_pattern(anchored_prefixes(content, name, checkouts), seeds).search(content)):
            owned.add(name)
    return sorted(owned)


@dataclass(frozen=True)
class Spec:
    path: str
    text: str
    owned_paths: list[str]
    command: list[str]


def next_step_of(text: str) -> str | None:
    body = sections(text).get("Next step of")
    if body is None:
        return None
    if not re.fullmatch(r"`t-ah-\d{8}-\d{6}`", body):
        raise V3Error("## Next step of needs exactly one row id in backticks")
    return body[1:-1]


def parent_of(row, specs) -> str | None:
    """The row whose next step `row` is. A reconciliation that relinks a
    next step records the new parent (or None) as the `next_step_of` field of
    the row's state record, which wins over the Spec's `## Next step of`, so
    a lane's record commit never edits another row's Spec (local-main-pr-only
    item 4)."""
    if "next_step_of" in row:
        return row["next_step_of"]
    return next_step_of(specs[row["spec"]].text) if row["spec"] else None


def check_next_step(parent, rows, identity=None):
    if parent is None:
        return
    if not any(r["id"] == parent for r in rows):
        raise V3Error(f"unknown next-step row {parent}; an earlier TODO not yet admitted "
                      "takes the later work from the writer of its Spec")
    if parent == identity:
        raise V3Error(f"{identity}: a Spec cannot be its own next step")


def replaces(text: str) -> tuple[str, str] | None:
    if "Replaces" not in sections(text):
        return None
    # Section boundaries are Markdown layout; preserve spaces in the actual
    # words, including trailing spaces, instead of sections()' stripped copy.
    headers = header_positions(text)
    index = next(i for i, (name, _, _) in enumerate(headers) if name == "Replaces")
    end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
    body = text[headers[index][2]:end].strip("\r\n")
    first, _, words = body.partition("\n")
    if not re.fullmatch(r"`t-ah-\d{8}-\d{6}`", first):
        raise V3Error("## Replaces needs exactly one row id in backticks on its first line")
    words = words.strip("\r\n")
    if not words.strip():
        raise V3Error("## Replaces needs nonempty owner words after the row id")
    return first[1:-1], words


def check_replaces(replacement, rows, identity=None):
    if replacement is None:
        return
    target, _ = replacement
    if not any(r["id"] == target for r in rows):
        raise V3Error(f"unknown replaced row {target}")
    if target == identity:
        raise V3Error(f"{identity}: a Spec cannot replace its own row")


def replacements(rows, specs):
    """Follow recorded reconciliation survivors, retaining the original words."""
    by_id = {r["id"]: r for r in rows}
    for source in rows:
        section = replaces(specs[source["spec"]].text) if source["spec"] else None
        if section is None:
            continue
        target, words = section
        current, seen = source, set()
        while current["status"] == "dropped" and current["id"] != target:
            if current["id"] in seen:
                raise V3Error(f"replacement survivor cycle at {current['id']}")
            seen.add(current["id"])
            # REMAINDER and CONSOLIDATE are no longer outcomes
            # (d-ah-20261112-144903); rows they dropped before keep their
            # recorded survivor, so it is still followed here.
            prefix = rf"Reconciliation \S+ {re.escape(current['id'])} "
            match = re.match(prefix + r"(?:REMAINDER: Partial landing; remainder |"
                             r"CONSOLIDATE: Consolidated into )(t-ah-\d{8}-\d{6})\b",
                             current["reason"])
            if match is None:
                break
            survivor = match.group(1)
            if survivor not in by_id:
                raise V3Error(f"unknown replacement survivor {survivor}")
            current = by_id[survivor]
        yield dict(source=source, target=by_id[target], current=current, words=words,
                   pair=[target, source["id"]])


def replacement_inputs(records, replacement):
    return [item for item in records if item.get("type") == "ESCALATION"
            and item.get("evidence", {}).get("replacement_pair") == replacement["pair"]]


def replacement_answer(items):
    """`drop` drops and `戻す` restores. Once both items are closed without
    `drop`, answered or not, no further question can be asked, so the row
    returns to normal rather than staying silently stopped (round-2 answer 2;
    owner's answer 元に戻す to withdrawn-reask-hold, round 12)."""
    if not items or any(i.get("status") == "pending" for i in items):
        return None
    last = items[-1]
    answer = last.get("answer", "").strip() if last.get("status") == "answered" else None
    if answer == "drop":
        return "drop"
    if answer == "戻す" or len(items) >= 2:
        return "restore"
    return None


def replacement_holds(root, rows, specs):
    records = input_records(root)
    held = set()
    for replacement in replacements(rows, specs):
        current = replacement["current"]
        if current["id"] == replacement["target"]["id"]:
            continue
        if current["status"] in {"open", "waiting_owner", "blocked"} or (
                current["status"] == "dropped" and
                replacement_answer(replacement_inputs(records, replacement)) != "restore"):
            held.add(replacement["target"]["id"])
    return held


def read_spec(root: Path, path: str, texts: dict[str, str] | None = None) -> Spec:
    normal_path(path, spec=True)
    if not (root / path).resolve().is_relative_to(root.resolve()):
        raise V3Error(f"spec path escapes repository: {path}")
    try:
        text = texts[path] if texts is not None and path in texts else file_text(root, path)
    except (OSError, UnicodeError) as error:
        raise V3Error(f"{path}: cannot read spec: {error}") from error
    parts = sections(text)
    next_step_of(text)
    replaces(text)
    if not parts.get("Scope", "").strip():
        raise V3Error(f"{path}: missing or empty ## Scope")
    # An empty Owned paths (an investigation's Spec before /adopt) refuses nothing.
    return Spec(path, text, owned_globs(parts.get("Owned paths", "")), shlex.split(COMMON_CHECK))


def validate_rows(root: Path, rows: list[dict], texts=None) -> dict[str, Spec]:
    seen, specs = {}, {}
    for row in rows:
        if not FIELDS <= set(row) or set(row) - FIELDS - OPTIONAL_FIELDS:
            raise V3Error(f"{row.get('id', '?')}: expected six required v3 fields and optional session/hold; "
                          f"missing={sorted(FIELDS - set(row))}, "
                          f"extra={sorted(set(row) - FIELDS - OPTIONAL_FIELDS)}")
        identity = row["id"]
        match = ID_RE.fullmatch(identity) if isinstance(identity, str) else None
        try:
            if match is None:
                raise ValueError()
            datetime.strptime(match.group(1), "%Y%m%d-%H%M%S")
        except ValueError:
            raise V3Error(f"invalid row id {identity!r}") from None
        if identity in seen:
            raise V3Error(f"duplicate row id {identity}")
        seen[identity] = row
        if "session" in row and (not isinstance(row["session"], str) or not row["session"].strip()):
            raise V3Error(f"{identity}: session must be a nonempty string")
        if "runtime" in row and (row["runtime"] not in {"claude", "codex"} or not row.get("session")):
            raise V3Error(f"{identity}: runtime needs a supported runtime and session")
        if "hold" in row and type(row["hold"]) is not bool:
            raise V3Error(f"{identity}: hold must be a boolean")
        if "yolo" in row and row["yolo"] is not True:
            raise V3Error(f"{identity}: yolo is true or absent")
        if not isinstance(row["status"], str) or row["status"] not in STATUSES:
            raise V3Error(f"{identity}: invalid status")
        if "owner_words" in row and (not isinstance(row["owner_words"], str)
                                     or not row["owner_words"].strip()):
            raise V3Error(f"{identity}: owner_words must be a nonempty string")
        if "owner_date" in row and not valid_day(row["owner_date"]):
            raise V3Error(f"{identity}: owner_date must be a YYYY-MM-DD date")
        if "landed" in row and (row["status"] != "done" or row["spec"] is not None
                                or not isinstance(row["landed"], str) or not row["landed"].strip()):
            raise V3Error(f"{identity}: landed names the PR that finished a spec-less idea row")
        if row["status"] == IDEA or row["spec"] is None:
            # An idea row has no Spec; dropping it, or landing it by a PR, keeps none (section 3.7).
            if row["status"] not in {IDEA, "dropped"} and "landed" not in row:
                raise V3Error(f"{identity}: only an idea row, a dropped one or a landed one has no Spec")
            if row["spec"] is not None:
                raise V3Error(f"{identity}: an idea row has no Spec; adoption makes it open")
            if "owner_words" not in row or "owner_date" not in row:
                raise V3Error(f"{identity}: an idea row carries owner_words and owner_date")
            if row.get("hold"):
                raise V3Error(f"{identity}: an idea row is never ready, so it takes no hold")
        if type(row["p"]) is not int or row["p"] not in (1, 2, 3):
            raise V3Error(f"{identity}: p must be 1, 2 or 3")
        if not isinstance(row["reason"], str):
            raise V3Error(f"{identity}: reason must be a string")
        if row["status"] in {"waiting_owner", "blocked", "dropped"} and not row["reason"].strip():
            raise V3Error(f"{identity}: {row['status']} needs a reason")
        if row["status"] == "waiting_owner" and not any(
                row["reason"].startswith(kind + ":") for kind in INPUT_TYPES):
            raise V3Error(f"{identity}: waiting_owner is only LANDING, IRREVERSIBLE or RECURRENCE")
        deps = row["depends_on"]
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            raise V3Error(f"{identity}: depends_on must be a list of row ids")
        if len(set(deps)) != len(deps):
            raise V3Error(f"{identity}: duplicate dependency")
        if row["spec"] is None:
            continue
        path = normal_path(row["spec"], spec=True)
        if path in specs:
            raise V3Error(f"multiple rows point to {path}")
        specs[path] = read_spec(root, path, texts)
    failure_ids = None
    for row in rows:
        if "failures" in row:
            named = row["failures"]
            if (not isinstance(named, list) or not named or not all(isinstance(f, str) for f in named)
                    or len(set(named)) != len(named)):
                raise V3Error(f"{row['id']}: failures must be a nonempty list of distinct failure ids")
            if failure_ids is None:
                failure_ids = known_failure_ids(root)
            absent = [f for f in named if f not in failure_ids]
            if absent:
                raise V3Error(f"{row['id']}: failures names {', '.join(absent)}, "
                              "not a failure record of this repository")
        if "merged_from" in row:
            merged = row["merged_from"]
            if (not isinstance(merged, list) or not merged
                    or not all(isinstance(m, str) and m in seen for m in merged)):
                raise V3Error(f"{row['id']}: merged_from must be a nonempty list of existing row ids")
            if row["id"] in merged:
                raise V3Error(f"{row['id']}: merged_from names the row itself")
        if row["spec"] is not None:
            if not isinstance(row.get("next_step_of", ""), (str, type(None))):
                raise V3Error(f"{row['id']}: next_step_of must be a row id or null")
            check_next_step(parent_of(row, specs), rows, row["id"])
            check_replaces(replaces(specs[row["spec"]].text), rows, row["id"])
    visiting, visited = set(), set()

    def visit(identity):
        if identity in visiting:
            raise V3Error(f"dependency cycle at {identity}")
        if identity in visited:
            return
        visiting.add(identity)
        for dep in seen[identity]["depends_on"]:
            if dep not in seen:
                raise V3Error(f"{identity}: unknown dependency {dep}")
            visit(dep)
        visiting.remove(identity)
        visited.add(identity)

    for identity in seen:
        visit(identity)
    return specs


def failure_checker():
    import check_failure_records
    return check_failure_records


def main_failures(root: Path) -> list[dict]:
    """The repository's failure records committed on its main, as
    `scripts/check_failure_records.py` reads them there (six fields each)."""
    reference = main_ref(root)
    if git(root, "rev-parse", "--verify", "--quiet", reference + "^{commit}", check=False).returncode:
        raise V3Error(f"{reference} does not resolve; failures are read from main")
    return failure_checker().committed_failures(root, reference)


def known_failure_ids(root: Path) -> set[str]:
    """Ids a row's `failures` may name: the failure records on main, and
    those of this checkout's HEAD, which a row reaching main lands beside."""
    checker = failure_checker()
    found = set()
    for reference in ("HEAD", None):
        try:
            if reference is None:
                found |= {r["id"] for r in main_failures(root)}
            elif not git(root, "rev-parse", "--verify", "--quiet", "HEAD", check=False).returncode:
                found |= {r["id"] for r in checker.committed_failures(root, reference)}
        except (V3Error, OSError, subprocess.CalledProcessError):
            continue
    return found


def unmerged_failures(root: Path) -> list[dict]:
    """Each failure on main that no row but a dropped one names in `failures`,
    oldest observed first: id, observed, premise and broke."""
    rows, _ = load(root)
    held = {f for r in rows if r["status"] != "dropped" for f in r.get("failures", [])}
    checker = failure_checker()
    found = [dict(id=r["id"], observed=checker.observed_day(r), premise=r["premise"], broke=r["broke"])
             for r in main_failures(root) if r["id"] not in held]
    return sorted(found, key=lambda r: (r["observed"], r["id"]))


def valid_day(value) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def spec_of(row: dict) -> str:
    """The row's Spec path; an idea row has none to implement, brief or accept."""
    if row["spec"] is None:
        raise V3Error(f"{row['id']} is an idea row with no Spec; it is never handed to a lane")
    return row["spec"]


def dump_rows(rows: list[dict]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False) + "\n"
                   for row in sorted(rows, key=lambda r: (r["p"], r["id"])))


def new_row(identity, path, priority=2, status="open", reason="") -> dict:
    return dict(id=identity, spec=path, status=status, p=priority, depends_on=[], reason=reason)


def allocate_id(rows: list[dict], now=None, root: Path | None = None) -> str:
    """A row id free in `rows`; with `root`, also free in every row of the
    state records (swept v2 rows included), the v2 archive and new_todo's
    cross-worktree claims, so a live id is never reused."""
    taken = {r["id"] for r in rows}
    stamp = now or datetime.now()
    if root is None:
        while f"t-ah-{stamp:%Y%m%d-%H%M%S}" in taken:
            stamp += timedelta(seconds=1)
        return f"t-ah-{stamp:%Y%m%d-%H%M%S}"
    import new_todo
    taken |= {r["id"] for r in record_rows(root)}
    if (root / ARCHIVE).exists():
        taken |= new_todo.queue_ids(read_utf8(root / ARCHIVE))
    try:
        return new_todo.claim(new_todo.claim_dir(root), taken, stamp)
    except SystemExit as error:
        raise V3Error(str(error)) from error




def input_records(root: Path, read=None) -> list[dict]:
    """Human-input items with their derived status, from the main checkout.

    Items, answers and withdrawals are written as new files in the main
    checkout's working tree, so an item and its answer are seen before the PR
    that carries them merges (local-main-pr-only item 2).
    """
    try:
        return records.input_items(records.main_checkout(root))
    except records.RecordError as error:
        raise V3Error(str(error)) from error


def write_input(root: Path, directory: str, record: dict) -> Path:
    home = records.main_checkout(root)
    try:
        path = records.write(home, directory, record)
    except records.RecordError as error:
        raise V3Error(str(error)) from error
    commit_local(home, [path.relative_to(home).as_posix()],
                 f"Record human input {record.get('id') or record.get('input')}")
    return path


def commit_local(root: Path, paths: list[str], message: str):
    """Commit record files on main in a repository with no `.agent-harness.json`.

    Such a repository lands locally and keeps its direct commits on main
    (local-main-pr-only); a configured one carries its records in PRs, so
    nothing is committed here for it, nor on any branch but main.
    """
    try:
        import repo_policy
    except ImportError:
        return
    if not paths or git(root, "rev-parse", "--is-inside-work-tree", check=False).returncode:
        return
    if repo_policy.settings(root):
        return
    head = git(root, "symbolic-ref", "-q", "HEAD", check=False).stdout.decode().strip()
    if head == main_ref(root):
        commit_paths(root, paths, message)


def owner_inputs(root: Path) -> list[dict]:
    """Pending owner requests and controller escalations for either recipient."""
    return [item for item in input_records(root) if item.get("status") == "pending"
            and (item.get("type") == "ESCALATION" or
                 item.get("type") in INPUT_TYPES and item.get("recipient", "owner") == "owner")]


def stale_inputs(root: Path) -> list[dict]:
    """Report terminal-row requests and overlapping pending requests, read-only."""
    states = {row["id"]: row.get("status") for row in record_rows(root)}
    pending, stale = [], []
    # Controller escalations are not owner-closed requests; a changed
    # condition legitimately leaves its predecessor pending on the same row.
    for item in (i for i in owner_inputs(root) if i.get("type") != "ESCALATION"):
        identities = set(item.get("rows", []))
        reasons = []
        if identities and all(states.get(identity) in TERMINAL for identity in identities):
            reasons.append("all rows are done or dropped")
        duplicates = [other["id"] for other in pending
                      if other.get("type") == item.get("type")
                      and identities.intersection(other.get("rows", []))]
        if duplicates:
            reasons.append("overlaps pending input(s): " + ", ".join(duplicates))
        if reasons:
            stale.append(dict(id=item["id"], rows=item.get("rows", []),
                              type=item.get("type"), reason="; ".join(reasons)))
        pending.append(item)
    return stale


def close_landing_inputs(root: Path, identity: str, commit: str, *, here=False) -> list[str]:
    """Withdraw every pending LANDING request for a reconciled row.

    No LANDING request is written any more (the lane's PR is the landing
    report); one left pending from before is withdrawn by a new withdrawal
    record, never by rewriting the item.
    """
    with queue_lock(root):
        records_ = input_records(root)
        closed = [item for item in records_
                  if item.get("status") == "pending" and item.get("type") == "LANDING"
                  and identity in item.get("rows", [])]
        if not closed:
            return []
        rows, _ = load(root)
        before = snapshot(rows)
        for item in closed:
            # `here`: the farm's checkout building a lane's record commit,
            # whose withdrawal goes into that commit, not the main checkout.
            (records.write if here else write_input)(root, records.INPUT_WITHDRAWALS, dict(
                input=item["id"], closed_at=datetime.now().astimezone().isoformat(),
                withdrawn=f"{identity} reconciled at {commit}"))
            item.update(status="withdrawn")
        if reopen_unwaited(rows, records_, closed, skip=identity):
            publish(root, before, rows)
        return [item["id"] for item in closed]


def reopen_unwaited(rows: list[dict], records: list[dict], withdrawn: list[dict], skip=None) -> bool:
    """Reopen rows that waited only on withdrawn requests, so no silent owner wait remains."""
    # Only an owner input type can hold a row in waiting_owner; a pending
    # controller ESCALATION names rows but is not a wait on their behalf.
    waited = {i for r in records if r.get("status") == "pending" and r.get("type") in INPUT_TYPES
              for i in r.get("rows", [])}
    touched = {i for item in withdrawn for i in item.get("rows", [])}
    # Any withdrawn request may be the one a row's reason names: withdrawing
    # duplicates in either order must still release the row.
    released = {(i, f"{r.get('type')}: {r.get('decision')}") for r in records
                if r.get("status") == "withdrawn" for i in r.get("rows", [])}
    reopened = False
    for row in rows:
        if (row["id"] in touched and row["id"] != skip and row["id"] not in waited
                and row["status"] == "waiting_owner" and (row["id"], row["reason"]) in released):
            row.update(status="open", reason="")
            reopened = True
    return reopened


def main_ref(root: Path) -> str:
    """Main's ref as `.agent-harness.json` configures it."""
    try:
        import repo_policy
    except ImportError:
        # A copy of this tool outside agent-harness (as the notification hook's
        # acceptance makes) reads plain `main`, unless the repository holds the
        # setting that only repo_policy.py can interpret: then fail closed.
        if ((root / ".agent-harness.json").exists()
                or git(root, "ls-files", "--", ".agent-harness.json", check=False).stdout.strip()
                or not git(root, "cat-file", "-e", "HEAD:.agent-harness.json", check=False).returncode
                or not git(root, "cat-file", "-e", "refs/heads/main:.agent-harness.json", check=False).returncode):
            raise V3Error("repository setting needs scripts/repo_policy.py, which is missing")
        return "refs/heads/main"
    try:
        return repo_policy.main_ref(root)
    except repo_policy.PolicyError as error:
        # A missing or invalid setting fails closed as this tool's refusal.
        raise V3Error(str(error)) from error


def lane_records(root: Path, issues: list[str] | None = None) -> list[dict]:
    """Every lane's open record, closed ones with their close fields.

    Read from the main checkout's working tree, where open_lane.py writes the
    open record and contract and they stay uncommitted until the lane's PR
    merges, and where a lane closed without a merge gets its close record
    (local-main-pr-only item 5). A close record carried only by an unmerged
    lane branch is not there, so it does not close the lane.
    """
    # The setting names main; an invalid one is refused here as its own error.
    main_ref(root)
    try:
        found = records.lanes(records.main_checkout(root))
    except records.RecordError as error:
        if issues is not None:
            issues.append(str(error))
        return []
    out = []
    for record in found:
        if not isinstance(record.get("lane"), str):
            if issues is not None:
                issues.append(f"{records.LANES_OPENED}: a record names no lane")
            continue
        out.append(record)
    return out


def admission_lane(root: Path, identity: str | None = None, spec: str | None = None) -> dict | None:
    """The unclosed lane record of a row admitted on its investigation's
    branch, which carries its admission commit (`admitted`), or None.

    Until that lane lands, main holds the row as the idea row it was, and the
    row, its Spec and its admission are the lane branch's
    (docs/specs/branch-lanes.md items 4 and 5)."""
    try:
        found = lane_records(root)
    except V3Error:
        return None
    for record in found:
        if (record.get("admitted") and not record.get("closed_at")
                and (identity is None or record.get("row_id") == identity)
                and (spec is None or record.get("spec") == spec)):
            return record
    return None


def row_tree(root: Path, identity: str | None) -> Path:
    """The tree the farm reads `identity`'s row and Spec from.

    For a read made from the main checkout, that is the worktree of the row's
    branch lane while it has not landed (docs/specs/branch-lanes.md item 5);
    every other read, and a read made in any other tree, keeps `root`."""
    root = Path(root)
    if not identity:
        return root
    try:
        if records.main_checkout(root).resolve() != root.resolve():
            return root
    except OSError:
        return root
    record = admission_lane(root, identity)
    if record is None or not isinstance(record.get("worktree"), str):
        return root
    tree = Path(os.path.expanduser(record["worktree"]))
    return tree if tree.is_dir() else root


def owner_operations(root: Path, identity: str, read=None):
    """(pending, reason) for each owner input or lane operation on a row."""
    for item in [*input_records(root, read), *lane_records(root)]:
        related = item.get("rows", [item.get("row_id", item.get("row"))])
        kind = item.get("type", item.get("waiting_for"))
        if identity in related and kind in INPUT_TYPES:
            pending = not item.get("closed_at") and item.get("status", "pending") == "pending"
            yield pending, f"{kind}: {item.get('decision', item.get('reason', 'pending owner operation'))}"


def owner_wait(root: Path, identity: str, read=None) -> str:
    # Actual pending operations, not prose in an old row, preserve owner waits.
    return next((reason for pending, reason in owner_operations(root, identity, read) if pending), "")


def tree_reader(root: Path):
    """Read a repository file from the working tree; None when absent."""
    def read(name: str) -> str | None:
        normal_path(name)
        path = root / name
        return file_text(root, name) if path.is_file() else None
    return read


def index_reader(root: Path):
    """Read a repository file from the index; None when absent."""
    def read(name: str) -> str | None:
        blob = git(root, "show", f":{normal_path(name)}", check=False)
        return blob.stdout.decode() if blob.returncode == 0 else None
    return read




def record_rows(root: Path) -> list[dict]:
    """Every row, swept v2 rows included, as its latest state record holds it."""
    try:
        return [{k: v for k, v in row.items() if k not in RECORD_ONLY}
                for row in records.current_rows(root)]
    except records.RecordError as error:
        raise V3Error(str(error)) from error


def load(root: Path, queue: Path | None = None):
    """The v3 rows of this tree's state records, validated.

    A swept v2 row (migrated from TODO.done.jsonl) has no `spec` and is kept
    only so its id is never reused.
    """
    rows = [row for row in record_rows(root) if "spec" in row]
    return rows, validate_rows(root, rows, {})


def atomic_write(path: Path, text: str | bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(text.encode("utf-8") if isinstance(text, str) else text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        # Only the temporary file this invocation created is ours to remove.
        if temporary.exists():
            temporary.unlink()


@contextmanager
def queue_lock(root: Path):
    """Serialize controller writes using the existing worktree git directory.

    Copied non-git rehearsals use the docs directory's descriptor instead.
    This is a queue transaction lock, not another lane/ownership manager.
    """
    result = git(root, "rev-parse", "--absolute-git-dir", check=False)
    if result.returncode == 0:
        path = Path(result.stdout.decode().strip()) / "todo-v3.lock"
        with path.open("a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield
    else:
        descriptor = os.open(root / "docs", os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX)
            yield
        finally:
            os.close(descriptor)




def snapshot(rows: list[dict]) -> dict[str, str]:
    """What each row held when an operation read it, to find what it changed."""
    return {row["id"]: json.dumps(row, sort_keys=True) for row in rows}


def publish(root: Path, before: dict[str, str], rows: list[dict], texts=None,
            notes: dict[str, str] | None = None) -> list[str]:
    """Write one new state record for each row the operation added or changed.

    No record is rewritten: a changed row is a new record, and the newest
    record by the clock is the row's current state. `notes` are fields of the
    state records written here, never Spec edits. Returns the paths written.
    """
    validate_rows(root, rows, texts)
    for name, text in (texts or {}).items():
        normal_path(name, spec=True)
        path = root / name
        if path.exists() and read_utf8(path) != text:
            raise V3Error(f"refusing to overwrite existing spec {name}")
    for name, text in (texts or {}).items():
        path = root / name
        if not path.exists():
            atomic_write(path, text)
    written = []
    for row in rows:
        if before.get(row["id"]) == json.dumps(row, sort_keys=True) and row["id"] not in (notes or {}):
            continue
        record = dict(row)
        if notes and row["id"] in notes:
            record["note"] = notes[row["id"]]
        try:
            path = records.write(root, records.ROWS, record)
        except records.RecordError as error:
            raise V3Error(str(error)) from error
        written.append(path.relative_to(root).as_posix())
    commit_local(root, written, "Record row state " + ", ".join(
        sorted({r["id"] for r in rows if before.get(r["id"]) != json.dumps(r, sort_keys=True)
                or r["id"] in (notes or {})})))
    ended = [r["id"] for r in rows if r["status"] in TERMINAL and r["id"] in before
             and json.loads(before[r["id"]]).get("status") not in TERMINAL]
    if ended:
        remove_ended(root, ended)
    return written


def remove_ended(root: Path, rows: list[str]):
    """Remove the material of rows this process just ended, once the main
    checkout holds their ending records (docs/specs/work-placement.md item 3).

    A record written anywhere else (the farm's temporary checkout of a
    record commit, a session's worktree) reaches the main checkout later,
    by a fast-forward whose `integrate.follow_remote` does the removal.
    """
    if os.environ.get("AGENT_HARNESS_DEFER_ROW_MATERIAL"):
        return  # a local landing removes them once it closed its lane
    try:
        if records.main_checkout(root).resolve() != Path(root).resolve():
            return
    except OSError:
        return
    source = Path(__file__).resolve().parents[1] / "harness" / "farm" / "row_material.py"
    if not source.is_file():
        return  # a copy of this tool outside agent-harness
    try:
        spec = importlib.util.spec_from_file_location("todo_v3_row_material", source)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        module.remove_rows(Path(root), rows)
    except Exception as error:  # The ending is recorded; a failed removal is reported.
        print(f"row-material: removal not run for {', '.join(rows)}: {error}", file=sys.stderr)


def migrate(root: Path, queue: Path | None = None):
    """Turn the old shared files into record files (records.py migrate)."""
    with queue_lock(root):
        try:
            records.migrate(root)
        except records.RecordError as error:
            raise V3Error(str(error)) from error
        load(root)
        return True


def update(root: Path, identity: str, changes: dict):
    if not isinstance(changes, dict) or not changes or set(changes) - {"status", "reason", "depends_on", "p"}:
        raise V3Error("v3 update accepts status, reason, depends_on and p")
    if changes.get("status") == "done":
        raise V3Error("done is written only by post-landing reconciliation")
    with queue_lock(root):
        rows, _ = load(root)
        before = snapshot(rows)
        row = next((r for r in rows if r["id"] == identity), None)
        if row is None:
            raise V3Error(f"no row {identity}")
        if row["status"] in TERMINAL:
            raise V3Error(f"{identity} is terminal; returning work needs another spec")
        row.update(changes)
        publish(root, before, rows)


def active_contracts(root: Path) -> list[dict]:
    """Unclosed lanes with their ownership. A lane whose contract cannot be
    read carries `error` and no ownership; it is reported on stderr and only
    validation of that lane fails on it.

    The lane's open record and contract are read from the main checkout's
    working tree, where open_lane.py wrote them, committed or not."""
    refs = git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads/lane/", check=False)
    names = {r.removeprefix("lane/") for r in refs.stdout.decode().splitlines()}
    issues = []
    records_ = {r["lane"]: r for r in lane_records(root, issues)}
    checkout = records.main_checkout(root)
    contracts = []
    for name in sorted(names):
        entry = records_.get(name, {})
        if entry.get("closed_at"):
            continue
        path = entry.get("contract", f"contracts/{name}.toml")
        try:
            if not isinstance(path, str):
                raise V3Error("contract path is not a string")
            normal_path(path)
            located = checkout / path
            text = read_utf8(located) if located.is_file() else file_text(root, path)
            data = tomllib.loads(text)
            paths = data.get("owned_paths")
            if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
                raise V3Error("invalid owned_paths")
        except (OSError, ValueError) as error:
            message = f"active lane {name}: cannot read its contract: {error}"
            issues.append(message)
            contracts.append(dict(lane=name, row_id=None, owned_paths=[], base_commit=entry.get("base_commit"),
                                  contract={}, error=message))
            continue
        identity = data.get("row_id", data.get("row"))
        if identity is None:
            mentioned = re.findall(r"\bt-ah-\d{8}-\d{6}\b", text)
            identity = mentioned[0] if len(set(mentioned)) == 1 else None
        # A v3 contract lists its Spec so the farm admits its notes; that
        # implicit, notes-only grant (section 5.4) is not ownership another
        # lane contends with, so ownership is the rest.
        paths = [p for p in paths if p != data.get("spec")]
        contracts.append(dict(lane=name, row_id=identity, owned_paths=paths, **{
            "base_commit": entry.get("base_commit"), "contract": data}))
    for issue in issues:
        print(f"WARNING: {issue}", file=sys.stderr)
    return contracts


def readmitted_rows(root: Path) -> set[str]:
    """Rows whose lane `--readmit` closed while local main still lacks that close.

    Local main holds the row's old Spec until the records PR carrying the
    readmission merges, so the row waits for the fast-forward that brings
    the close record in with the rewritten Spec (local-main-pr-only item 6).
    """
    checkout = records.main_checkout(root)
    held = set()
    for identity, record in records.listing(checkout, records.LANES_CLOSED):
        if not record.get("readmit"):
            continue
        name = f"{records.LANES_CLOSED}/{identity}.json"
        if git(checkout, "cat-file", "-e", f"{main_ref(checkout)}:{name}", check=False).returncode == 0:
            continue
        lane = next((r for r in lane_records(root) if r.get("lane") == record.get("lane")), {})
        if lane.get("row_id"):
            held.add(lane["row_id"])
    return held


def ready_rows(root: Path):
    rows, specs = load(root)
    by_id = {r["id"]: r for r in rows}
    lanes = active_contracts(root)
    holds = replacement_holds(root, rows, specs)
    busy = held_rows(rows, specs, lanes, holds) | holds | readmitted_rows(root)
    # Only open rows are ready: an idea row has no Spec and never is.
    return [r for r in sorted(rows, key=lambda r: (r["p"], r["id"]))
            if r["status"] == "open" and not r.get("hold") and r["id"] not in busy
            and all(by_id[d]["status"] == "done" for d in r["depends_on"])]


def contract_for(root: Path, identity: str, lane: str, *, committed=True) -> str:
    if not re.fullmatch(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", lane):
        raise V3Error("invalid lane name")
    rows, specs = load(root)
    row = next((r for r in rows if r["id"] == identity), None)
    if row is None or row not in ready_rows(root):
        raise V3Error(f"{identity} is not executable (state, dependency or active lane)")
    spec = specs[row["spec"]]
    carried = [specs[r["spec"]] for r in next_steps(rows, specs, identity,
                                                    replacement_holds(root, rows, specs))]
    if committed:
        for item in [spec, *carried]:
            result = git(root, "show", f"HEAD:{item.path}", check=False)
            if result.returncode or result.stdout != item.text.encode():
                raise V3Error(f"dispatch requires the committed Markdown spec: {item.path}")
    owned = list(dict.fromkeys(p for item in [spec, *carried]
                              for p in [*item.owned_paths, item.path]))
    # Every worker is told to file a contradicted premise in the same turn; a
    # new record must be within its lane (f-ah-20261026-190134).
    if not farm_modules()[0].matches(FAILURE_RECORDS, owned):
        owned.append(FAILURE_RECORDS)
    if not farm_modules()[0].matches(f"{records.FAILURE_RECORDS}/**", owned):
        owned.append(f"{records.FAILURE_RECORDS}/**")
    forbidden = ["contracts/**"]
    if not farm_modules()[0].matches("registry.toml", owned):
        forbidden.append("registry.toml")
    quote = lambda x: json.dumps(x, ensure_ascii=False)
    return (f"lane = {quote(lane)}\nrow_id = {quote(identity)}\nspec = {quote(spec.path)}\n"
            f"owned_paths = {quote(owned)}\n"
            f"forbidden_paths = {quote(forbidden)}\n"
            "on_deviation = \"stop_and_report\"\n\n[[acceptance]]\n"
            "name = \"spec-acceptance\"\n"
            # Farm runs argv without a shell. The adapter resolves the spec's
            # single invocation (including legacy glob arguments) at run time.
            f"command = {quote(['python3', 'scripts/todo_v3.py', 'acceptance', '--row', identity])}\n"
            "red_at_base = \"This lane implements the Spec; its outcome check may fail before implementation.\"\n")


def worker_brief(root: Path, identity: str) -> str:
    rows, specs = load(root)
    row = next((r for r in rows if r["id"] == identity), None)
    if row is None:
        raise V3Error(f"no row {identity}")
    spec = specs[spec_of(row)]
    brief = (f"Implement row {identity}. Its implementation instruction is {spec.path}, reproduced below.\n"
            "Read relevant code, decide unspecified technical details, implement, run Acceptance, and report "
            "results with concise Execution notes. Do not create Design, Phase, review-plan or questionnaire "
            "deliverables. Only the owner decides landing, irreversible acts and recurrence. "
            "Report a need for a file outside Owned paths with needs-decision: "
            "[key=outside-owned-<slug>] <question>, and continue independent work. "
            "The controller writes TODO and decisions; acceptance success does not authorize landing.\n\n" + spec.text)
    for child in next_steps(rows, specs, identity, replacement_holds(root, rows, specs)):
        brief += (f"\n\nImplement next-step row {child['id']} in this same lane after its earlier row. "
                  f"Its Spec is {child['spec']}, reproduced below.\n\n" + specs[child["spec"]].text)
    return brief


def direct_next_steps(rows, specs, identity, replaced=frozenset()):
    # A held row, one another session admitted, or one a replacement still
    # withholds (`replacement_holds`) is not carried: it waits for its parent
    # to finish and then starts on its own once nothing withholds it.
    session = next((r.get("session") for r in rows if r["id"] == identity), None)
    return sorted((r for r in rows if r["status"] == "open" and not r.get("hold")
                   and r["id"] not in replaced
                   and r.get("session", session) == session
                   and identity in r["depends_on"]
                   and parent_of(r, specs) == identity), key=lambda r: r["id"])


def next_steps(rows, specs, identity, replaced=frozenset()):
    """Breadth first, with each parent's direct steps ordered by row id."""
    result, pending, seen = [], [identity], {identity}
    for parent in pending:
        for row in direct_next_steps(rows, specs, parent, replaced):
            if row["id"] not in seen:
                seen.add(row["id"])
                result.append(row)
                pending.append(row["id"])
    return result


def carried_rows(rows, specs, identity, owned_paths, replaced):
    return [r for r in next_steps(rows, specs, identity, replaced) if r["spec"] in owned_paths]


def held_rows(rows, specs, lanes, replaced):
    """Rows an open lane implements: its own row and the next steps it carries."""
    held = {c["row_id"] for c in lanes if c["row_id"] is not None}
    for lane in lanes:
        held.update(r["id"] for r in carried_rows(rows, specs, lane["row_id"],
                                                  lane.get("contract", {}).get("owned_paths", []),
                                                  replaced))
    return held


def holding_lanes(rows, specs, lanes, replaced, identity):
    """The open lanes that hold a row, as held_rows counts them."""
    return [lane for lane in lanes
            if lane["row_id"] == identity
            or identity in {r["id"] for r in carried_rows(
                rows, specs, lane["row_id"], lane.get("contract", {}).get("owned_paths", []),
                replaced)}]


def close_for_readmission(root: Path, lane: str, *, check: bool):
    """Close a lane the owner's /adopt readmits a Spec over, or only check it can be.

    close_lane.py --readmit abandons unlanded commits and discards uncommitted
    changes; every other refusal it makes, a working worker tab among them,
    refuses the readmission before anything is written."""
    command = [sys.executable, str(INSTALL_ROOT / "harness/farm/close_lane.py"), lane,
               "--repo", str(root), "--target", main_ref(root), "--readmit",
               *(["--check-only"] if check else [])]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if "CLOSE-LANE-OK" not in result.stdout:
        reason = " ".join(result.stderr.split()) or f"close_lane.py exited {result.returncode}"
        raise V3Error(f"lane {lane} cannot be closed for readmission; "
                      + ("nothing written" if check else
                         "the readmission is not written, and the lane's close may be "
                         "partly done (see close-lane above)") + f": {reason}")
    print(result.stdout, end="", file=sys.stderr)


def lane_next_steps(root: Path, rows, specs, identity):
    """The next steps the row's open lane carries, or the whole chain without one.

    A late next step on main is not the running lane's work, so its
    Acceptance is not that lane's either (section 3.8)."""
    lane = next((c for c in active_contracts(root) if c["row_id"] == identity), None)
    replaced = replacement_holds(root, rows, specs)
    if lane is None:
        return next_steps(rows, specs, identity, replaced)
    return carried_rows(rows, specs, identity, lane["contract"].get("owned_paths", []), replaced)


def late_next_steps(root: Path, identity: str, owned_paths):
    rows, specs = load(root)
    return [r for r in sorted(next_steps(rows, specs, identity, replacement_holds(root, rows, specs)),
                              key=lambda r: r["id"])
            if r["spec"] not in owned_paths]


def unfinished_dependencies(rows, chain):
    by_id = {r["id"]: r for r in rows}
    inside = {r["id"] for r in chain}
    return [(r["id"], dep) for r in chain for dep in r["depends_on"]
            if dep not in inside and by_id[dep]["status"] != "done"]


def next_step_issues(root: Path, identity: str, owned_paths):
    rows, specs = load(root)
    chain = next_steps(rows, specs, identity, replacement_holds(root, rows, specs))
    blocked = {r for r, dep in unfinished_dependencies(rows, [
        next(r for r in rows if r["id"] == identity), *chain])}
    return [r for r in sorted(chain, key=lambda r: r["id"])
            if r["spec"] not in owned_paths or r["id"] in blocked]


def without_notes(text: str) -> str:
    headers = header_positions(text)
    for index, (name, start, body) in enumerate(headers):
        if name == "Execution notes":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return (text[:start] + text[end:]).rstrip()
    return text.rstrip()


def admission_files(root: Path, commit: str) -> list[str]:
    """The paths an admission commit added or changed."""
    listed = git(root, "diff-tree", "--no-commit-id", "--no-renames", "--name-only", "-r", "-z",
                 "--root", commit, check=False)
    return [p for p in listed.stdout.decode().split("\0") if p] if not listed.returncode else []


def validate_lane(root: Path, lane: str, rows, specs):
    entries = {r["lane"]: r for r in lane_records(root)}
    entry = entries.get(lane)
    if entry is None:
        raise V3Error(f"no lane {lane}")
    active = active_contracts(root)
    current = next((c for c in active if c["lane"] == lane), None)
    if current is None:
        raise V3Error(f"lane {lane} is not active")
    if current.get("error"):
        raise V3Error(current["error"])
    row = next((r for r in rows if r["id"] == current["row_id"]), None)
    if row is None:
        raise V3Error(f"lane {lane} has no bound row and spec")
    spec = specs[row["spec"]]
    carried = [specs[r["spec"]] for r in carried_rows(rows, specs, row["id"],
                                                     current["contract"]["owned_paths"],
                                                     replacement_holds(root, rows, specs))]
    lane_specs = [spec, *carried]
    # The contract is the lane's ownership, as the farm grants it; a contract
    # opened before derivation may be narrower than the Spec's Owned paths, so
    # changed paths below must fall within both (sections 2.6, 5.4).
    if any(c["lane"] != lane and c["row_id"] == row["id"] for c in active):
        raise V3Error(f"row {row['id']} has more than one active lane")
    base, head = entry.get("base_commit"), f"refs/heads/lane/{lane}"
    if not isinstance(base, str) or not base:
        raise V3Error(f"lane {lane} records no base_commit")
    # Main merged into the lane is main's change, not the lane's: judge from
    # where the lane last joined main, when that is at or after its base.
    joined = git(root, "merge-base", head, main_ref(root), check=False)
    if not joined.returncode:
        joined = joined.stdout.decode().strip()
        if not git(root, "merge-base", "--is-ancestor", base, joined, check=False).returncode:
            base = joined
    # --no-renames yields both sides of a rename, even with odd path bytes.
    paths = git(root, "diff", "--no-renames", "--name-only", "-z", f"{base}..{head}").stdout
    # The lane's own contract and open record, which open_lane.py committed on
    # the lane branch, are the farm's, not the worker's change; integrate.py
    # judges them against the open commit (local-main-pr-only item 4).
    # A lane opened before they were committed there has none of its own.
    home = records.main_checkout(root)
    own = set()
    opened = records.lane_open_record(home, lane)
    if opened is not None:
        record = opened.relative_to(home).as_posix()
        if git(root, "log", "--format=%H", "--diff-filter=A", f"{base}..{head}", "--", record).stdout.strip():
            own = {entry.get("contract"), record}
    # A branch lane's admission commit is the admission's, not the worker's
    # change: its row state record and decision unit are judged as the open
    # record is, and its Spec against the admission's content
    # (docs/specs/branch-lanes.md item 4).
    admitted = entry.get("admitted") if isinstance(entry.get("admitted"), str) else ""
    if admitted:
        own |= set(admission_files(root, admitted)) - {spec.path}
    scope = farm_modules()[0]
    for name in [p.decode() for p in paths.split(b"\0") if p and p.decode() not in own]:
        if name in {item.path for item in lane_specs}:
            old = git(root, "show", f"{admitted if admitted and name == spec.path else base}:{name}",
                      check=False)
            new = git(root, "show", f"{head}:{name}", check=False)
            if not old.returncode and not new.returncode and without_notes(old.stdout.decode()) == without_notes(new.stdout.decode()):
                continue
            raise V3Error(f"{name}: only Execution notes are implicitly owned")
        issues = scope.check_scope([name], current["contract"]["owned_paths"],
                                   current["contract"].get("forbidden_paths", []))
        if issues:
            raise V3Error("; ".join(issues))
        issues = scope.check_scope([name], [p for item in lane_specs for p in item.owned_paths],
                                   current["contract"].get("forbidden_paths", []))
        if issues:
            raise V3Error("; ".join(issues))


def acceptance_command(root: Path, row: dict) -> str:
    # Every row has the same check; an Acceptance left in an older Spec is
    # not run (d-ah-20261108-054540).
    read_spec(root, spec_of(row))
    return COMMON_CHECK


def notes_only_issue(root: Path, spec: Spec) -> str | None:
    """A lane edit of its own Spec outside Execution notes (sections 2.6, 5.4).

    The Spec's owned glob does not delegate changes to its own requirements.
    This check also applies when the glob includes docs/specs/**. Reviewers
    judge the meaning of Scope and Non-goals; the structural gate only grants
    workers Execution notes (sections 2.6 and 5.4).
    """
    # A branch lane's Spec is judged against its admission commit, which
    # added it (docs/specs/branch-lanes.md item 4).
    admitted = (admission_lane(root, spec=spec.path) or {}).get("admitted")
    if isinstance(admitted, str) and admitted:
        reference = admitted
    else:
        base = git(root, "merge-base", "HEAD", main_ref(root), check=False)
        if base.returncode:
            return None
        reference = base.stdout.decode().strip()
    old = git(root, "show", f"{reference}:{spec.path}", check=False)
    if old.returncode:
        return None
    if without_notes(old.stdout.decode()) != without_notes(spec.text):
        return f"{spec.path}: only Execution notes are implicitly owned"
    return None


def run_acceptance(root: Path, row: dict, *, timeout=600):
    rows, specs = load(root)
    # The existing runner owns process-group deadlines and child cleanup.
    import run_todo_done
    details, ran = [], set()
    for item in [row, *lane_next_steps(root, rows, specs, row["id"])]:
        if (command := acceptance_command(root, item)) in ran:
            continue
        ran.add(command)
        try:
            completed = run_todo_done.run_in_group(command, cwd=root, timeout=timeout)
        except subprocess.TimeoutExpired:
            return 124, f"{item['id']}: acceptance exceeded {timeout}s"
        detail = (completed.stdout + completed.stderr).strip()
        if completed.returncode:
            return completed.returncode, f"{item['id']}: acceptance failed\n{detail}"
        if detail:
            details.append(f"{item['id']}: {detail}")
    return 0, "\n".join(details)


def landed(root: Path, commit: str) -> str:
    """The commit a reconciliation names.

    Reconciliation runs before the merge, in the farm's temporary detached
    checkout of the judged head, whose HEAD must be that head, and its records
    go into the lane's PR (local-main-pr-only item 4); the merge commit does
    not exist yet. A repository with no `.agent-harness.json` lands locally
    and reconciles on main an integration commit main already holds, so a
    retry after its own record commits still finds it.
    """
    revision = git(root, "rev-parse", "--verify", f"{commit}^{{commit}}").stdout.decode().strip()
    branch = git(root, "symbolic-ref", "-q", "HEAD", check=False).stdout.decode().strip()
    if branch:
        import repo_policy
        if (repo_policy.settings(root) or branch != main_ref(root)
                or git(root, "merge-base", "--is-ancestor", revision, "HEAD", check=False).returncode):
            raise V3Error("reconciliation requires an integration commit already landed on main "
                          "of a repository that lands locally")
        return revision
    head = git(root, "rev-parse", "--verify", "HEAD").stdout.decode().strip()
    if head != revision:
        raise V3Error("reconciliation runs in a checkout whose HEAD is the judged head it names")
    return revision


def close_replaced_rows(root, rows, marker, notes):
    specs = {r["spec"]: read_spec(root, r["spec"]) for r in rows if r["spec"]}
    for replacement in replacements(rows, specs):
        old, done = replacement["target"], replacement["current"]
        if old["status"] not in {"open", "waiting_owner", "blocked"} or done["status"] != "done":
            continue
        match = re.match(rf"Reconciliation (\S+) {re.escape(done['id'])} DONE:", done["reason"])
        if match is None:
            raise V3Error(f"{done['id']}: done replacement has no judged head")
        in_lane = re.search(r" \(lane ([^\s)]+)\)$", done["reason"])
        takeover = (f", taking over from {replacement['source']['id']}"
                    if done is not replacement["source"] else "")
        old.update(status="dropped", reason=(
            f"Replaced by {done['id']} ({done['spec']}), done at {match.group(1)}"
            f"{f' in lane {in_lane.group(1)}' if in_lane else ''}"
            f"{takeover}: {replacement['words']}"))
        for other in rows:
            if other is old or other["status"] in TERMINAL:
                continue
            other["depends_on"] = list(dict.fromkeys(
                done["id"] if dep == old["id"] else dep for dep in other["depends_on"]))
            if other["spec"] is None:
                continue
            if parent_of(other, specs) == old["id"]:
                other["next_step_of"] = None
                # The origin is a field of the row's state record, not a
                # note in its Spec (local-main-pr-only item 4).
                notes[other["id"]] = (f"{marker} Was a next step of {old['id']}; now depends on {done['id']} "
                                      "after replacement completed; continues as an ordinary row.")


def reconcile(root: Path, identity: str, outcome: str, commit: str, *, note: str,
              lane: str | None = None):
    """Apply one controller judgement at the judged head; never perform a merge.

    Writes only new state records: the reconciliation note is a field of
    the state records, so two lane PRs never conflict over it. With `lane`,
    each reason names the lane beside the judged head, since the merge commit
    does not exist yet (local-main-pr-only item 4)."""
    revision = landed(root, commit)
    if outcome not in {"DONE", "CONTINUE"} or not note.strip():
        raise V3Error("reconciliation needs a named outcome and evidence/reason in note")
    named = f" (lane {lane})" if lane else ""
    note = note + named
    with queue_lock(root):
        rows, specs = load(root)
        before = snapshot(rows)
        row = next((r for r in rows if r["id"] == identity), None)
        if row is None:
            raise V3Error(f"no row {identity}")
        marker = f"Reconciliation {revision} {identity} {outcome}:"
        # The retry check is the row's state record, never a Spec note.
        if row["reason"].startswith(marker):
            return row
        if row["status"] in TERMINAL:
            raise V3Error(f"{identity} is terminal")
        spec_of(row)
        holds = replacement_holds(root, rows, specs)
        chain = next_steps(rows, specs, identity, holds)
        notes: dict[str, str] = {}
        if outcome == "DONE":
            unmet = unfinished_dependencies(rows, [row, *chain])
            if unmet:
                raise V3Error(f"unfinished dependencies: {unmet}")
            # Only rows whose Acceptance runs below become done (section 3.8).
            carried = lane_next_steps(root, rows, specs, identity)
            late = [r["id"] for r in chain if r not in carried]
            if late:
                raise V3Error(f"DONE cannot finish next steps {late} its lane does not carry; land CONTINUE")
            code, detail = run_acceptance(root, row)
            if code != 0:
                raise V3Error(f"acceptance failed: {detail}")
            row.update(status="done", reason=f"{marker} {note}")
            for child in chain:
                child.update(status="done", reason=(f"Reconciliation {revision} {child['id']} DONE: "
                             f"Next step of {identity}; {note}"))
        elif outcome == "CONTINUE":
            row.update(status="open", reason=f"{marker} {note}")
        # Notes are fields of the state records, not Spec edits (item 4).
        notes[identity] = f"{marker} {note}"
        close_replaced_rows(root, rows, marker, notes)
        publish(root, before, rows, notes=notes)
        return row


def add_note(text: str, note: str) -> str:
    headers = header_positions(text)
    for index, (name, start, body) in enumerate(headers):
        if name == "Execution notes":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[:end].rstrip("\r\n") + "\n\n" + note + "\n\n" + text[end:]
    source = next((start for name, start, body in headers if name == "Source text"), len(text))
    return text[:source].rstrip("\r\n") + "\n\n## Execution notes\n\n" + note + "\n\n" + text[source:]


def reply_scope(text: str) -> str:
    """Scope of a reply; a reply without one supplies its own words, with its
    level-two headings demoted so they cannot collide with execution headings."""
    parts = sections(text)
    if parts.get("Scope"):
        return parts["Scope"]
    # Only a reply without Scope is headerless; an empty Scope, or exclusions
    # and a hand-written list beside no Scope, cannot become ownership seeds.
    if {"Scope", "Non-goals", "Owned paths"} & parts.keys():
        raise V3Error("reply has execution headings but no nonempty ## Scope naming repository files")
    # header_positions stops after a Source text heading; demoting it exposes
    # the headings that follow.
    while headers := header_positions(text):
        for _, start, _ in reversed(headers):
            text = text[:start] + "#" + text[start:]
    return text.strip()


def ownership_text(text: str) -> str:
    """Spec text that ownership derives from. It comes from Scope, never a
    caller's list or the old Owned paths; a headerless reply's own words
    serve as that Scope."""
    if sections(text).get("Scope"):
        return text  # Keeps a migrated Scope's Source text.
    return "## Scope\n\n" + reply_scope(text)


def execution_header(text: str, *, paths: list[str]) -> str:
    """Supply execution metadata while preserving the entire original reply."""
    parts = sections(text)
    paths_text = "\n".join(f"- `{literal_glob(p)}`" for p in paths)
    if parts.get("Scope", "").strip():
        headers = header_positions(text)
        # A reply with Scope needs only the derived section, placed after
        # Scope; the rest of the reply stays as written.
        if "Owned paths" not in parts:
            index = next(i for i, (name, _, _) in enumerate(headers) if name == "Scope")
            start = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            gap = "" if text[:start].endswith("\n\n") else "\n" if text[:start].endswith("\n") else "\n\n"
            return text[:start] + gap + "## Owned paths\n\n" + paths_text + "\n\n" + text[start:]
        # An empty Owned paths heading is still present; only its path bullets,
        # annotated ones included, are replaced, so other prose stays.
        for index, (name, start, body) in enumerate(headers):
            if name == "Owned paths":
                end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
                # A bullet's wrapped or indented continuation lines are its
                # annotation and go with it.
                kept, at, item, blank = [], None, False, []
                for line in text[body:end].splitlines(keepends=True):
                    if re.match(r"\s*[-*]\s+`[^`]+`", line):
                        at = len(kept) if at is None else at
                        item, blank = True, []
                    elif item and line.strip() and not re.match(r"\s*([-*+]\s|\d+[.)]\s|#)", line) \
                            and (not blank or re.match(r"\s{2,}\S", line)):
                        blank = []
                    elif item and not line.strip():
                        blank.append(line)
                    else:
                        kept.extend(blank)
                        kept.append(line)
                        item, blank = False, []
                kept.extend(blank)
                if at is None:
                    return text[:body] + "\n" + paths_text + "\n\n" + "".join(kept).lstrip("\n") + text[end:]
                kept.insert(at, paths_text + "\n")
                return text[:body] + "".join(kept) + text[end:]
    values = {"Scope": reply_scope(text), "Owned paths": paths_text}
    return "".join(f"## {h}\n\n{values[h]}\n\n" for h in HEADINGS) + "## Source text\n\n" + text


def placeholder(identity: str) -> str:
    """The failing Acceptance a row carries until it has a real check."""
    return f"python3 scripts/todo_v3.py acceptance-missing --row {identity}"


def bind_acceptance_placeholder(text: str, identity: str) -> str:
    """Bind only the placeholder invocation, never a program quoting it."""
    if "Acceptance" not in sections(text):
        return text
    command = command_line(sections(text)["Acceptance"])
    argv = shlex.split(command)
    if len(argv) != 5 or argv[:4] != shlex.split(placeholder(identity))[:4]:
        return text
    replacement = placeholder(identity)
    headers = header_positions(text)
    for index, (name, start, body) in enumerate(headers):
        if name == "Acceptance":
            end = headers[index + 1][1] if index + 1 < len(headers) else len(text)
            return text[:body] + text[body:end].replace(command, replacement) + text[end:]
    return text


def register_input(root: Path, identities: list[str], kind: str, decision: str,
                   recommendation: str, evidence: list[str]):
    if kind not in INPUT_TYPES:
        raise V3Error("human input is only LANDING, IRREVERSIBLE or RECURRENCE")
    if not identities or not decision.strip() or not recommendation.strip() or not evidence:
        raise V3Error("input needs rows, decision, controller recommendation and evidence")
    with queue_lock(root):
        rows, _ = load(root)
        before = snapshot(rows)
        if not set(identities) <= {r["id"] for r in rows if r["status"] not in TERMINAL}:
            raise V3Error("human input must concern existing unfinished rows")
        if ideas := sorted(r["id"] for r in rows if r["id"] in identities and r["status"] == IDEA):
            raise V3Error(f"{', '.join(ideas)}: an idea row waits on no owner input; "
                          "it becomes open only through admit --investigation NAME --row ID")
        records_ = input_records(root)
        item = dict(rows=sorted(set(identities)), type=kind, recipient="owner", decision=decision,
                    recommendation=recommendation, evidence=evidence, status="pending")
        # The id hashes the request alone, as before origins were copied, so a
        # request registered before the upgrade is still found on a retry.
        item["id"] = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()[:20]
        # Marks a record this origin-copying writer wrote, so the Supervisor's
        # legacy set holds only records that existed at install, even when it
        # first reads the queue later (agent-supervisor2 item 6).
        item["origin_writer"] = True
        # Copied from the row, like an ESCALATION.
        # A row admitted before runtimes were recorded got its session only
        # from CLAUDE_CODE_SESSION_ID, so its runtime is Claude Code (item 6).
        # A legacy row with no session names no origin, so it never conflicts
        # with the one origin its fellow rows carry.
        origins = {(r.get("runtime") or "claude", r["session"])
                   for r in rows if r["id"] in identities and r.get("session")}
        # Rows of different origins name no one origin. Landing is unchanged
        # (agent-supervisor2 item 14), so the request is still written, without
        # an origin: the Supervisor lists it as an invalid origin and never
        # broadcasts it (item 6).
        if len(origins) == 1:
            runtime, session = next(iter(origins))
            item.update(session=session, runtime=runtime)
        existing = next((r for r in records_ if r.get("id") == item["id"]), None)
        if existing and existing.get("status") == "answered":
            return existing
        if existing is not None and existing.get("status") != "pending":
            raise V3Error(f"input {existing['id']} is retained as {existing.get('status')}; create a new request")
        if existing is not None:
            item = existing
        # Re-registering this same pending request is a retry, not a duplicate.
        duplicates = [r["id"] for r in records_
                      if r.get("status") == "pending" and r.get("type") == kind and r is not existing
                      and set(identities).intersection(r.get("rows", []))]
        if duplicates:
            remedy = ("withdraw-input a superseded request before registering its replacement" if kind == "LANDING"
                      else "only the owner closes it, through resolve-input")
            raise V3Error(f"pending {kind} input already exists for these rows: {', '.join(duplicates)}; {remedy}")
        written = None
        if existing is None:
            item["created_at"] = datetime.now().astimezone().isoformat()
            # Pending follows from no answer or withdrawal existing.
            written = write_input(root, records.INPUT_ITEMS, {k: v for k, v in item.items() if k != "status"})
        for row in rows:
            if row["id"] in identities:
                row.update(status="waiting_owner", reason=f"{kind}: {decision}")
        try:
            publish(root, before, rows)
        except BaseException:
            # A refused publish leaves no pending owner input whose rows the
            # rows never moved to waiting_owner; the file is this call's own.
            if written is not None:
                written.unlink(missing_ok=True)
            raise
        return item


# Another session's commit can hold index.lock for minutes (f-ah-20261024-193840).
INDEX_LOCK_WAIT_S = 600


def commit_paths(root: Path, paths: list[str], message: str):
    """Commit just these paths; the caller holds the queue lock when needed.

    A copied non-git rehearsal has nothing to commit into, as in queue_lock.
    """
    if git(root, "rev-parse", "--is-inside-work-tree", check=False).returncode:
        return
    dirty = git(root, "status", "--porcelain", "--", *paths).stdout
    if not dirty:
        return
    # --only includes worktree contents, so unrelated staged paths stay staged.
    tracked = set(git(root, "ls-files", "-z", "--", *paths).stdout.decode().split("\0"))
    new = [p for p in paths if p not in tracked and (root / p).exists()]
    if new:
        git(root, "add", "--", *new)
    try:
        deadline = time.monotonic() + INDEX_LOCK_WAIT_S
        while True:
            result = git(root, "commit", "--only", "-m", message, "--", *paths, check=False)
            if not result.returncode:
                break
            error = result.stderr.decode(errors="replace").strip() or "git failed"
            if "index.lock" not in error or time.monotonic() >= deadline:
                raise V3Error(error)
            time.sleep(1)
    except BaseException:
        if new:
            git(root, "rm", "-q", "--cached", "--", *new, check=False)
        raise


def trigger_controller(root: Path):
    # Import lazily: controller uses this module for queue operations too.
    farm = INSTALL_ROOT / "harness/farm"
    if str(farm) not in sys.path:
        sys.path.insert(0, str(farm))
    try:
        import controller
    except Exception as exc:  # An install without the controller still admits.
        print(f"todo_v3: controller run not triggered: {exc}", file=sys.stderr)
        return
    controller.trigger(root)


def resolve_input(root: Path, identity: str, owner_words: str):
    """Record the owner's answer as a new answer file naming the item.

    The item's file is not changed; the item is answered because the answer
    file exists. Nothing is committed: the file is written in the main
    checkout and reaches main in the PR that carries it.
    """
    if not owner_words.strip():
        raise V3Error("record the owner's actual answer, not a delegated technical choice")
    with queue_lock(root):
        records_ = input_records(root)
        item = next((r for r in records_ if r.get("id") == identity), None)
        if item is None:
            raise V3Error(f"no human input {identity}")
        if item.get("status") == "answered":
            if item.get("answer") != owner_words:
                raise V3Error("answered input is retained; a changed request is a new item")
            return item
        write_input(root, records.INPUT_ANSWERS, dict(
            input=identity, answer=owner_words, closed_at=datetime.now().astimezone().isoformat()))
        item.update(status="answered", answer=owner_words)
        # Recording an answer is not a merge or permission to mark done. The
        # controller carries out the approved operation and reconciles it.
        return item


def withdraw_input(root: Path, identity: str, why: str):
    """Withdraw one superseded pending LANDING request by a new withdrawal file."""
    if not why.strip():
        raise V3Error("withdrawing an input requires a reason")
    with queue_lock(root):
        records_ = input_records(root)
        item = next((r for r in records_ if r.get("id") == identity), None)
        if item is None:
            raise V3Error(f"no human input {identity}")
        if item.get("status") == "withdrawn":
            return item
        if item.get("status") != "pending":
            raise V3Error(f"input {identity} is retained as {item.get('status')}; only a pending request is withdrawn")
        if item.get("type") != "LANDING":
            raise V3Error(f"input {identity} is {item.get('type')}; only the owner closes it")
        rows, _ = load(root)
        before = snapshot(rows)
        written = write_input(root, records.INPUT_WITHDRAWALS, dict(
            input=identity, closed_at=datetime.now().astimezone().isoformat(), withdrawn=why))
        item.update(status="withdrawn", withdrawn=why)
        try:
            # A row waiting only on this request goes back to open, so a withdrawal
            # without a replacement cannot leave a silent owner wait behind.
            if reopen_unwaited(rows, records_, [item]):
                publish(root, before, rows)
        except BaseException:
            written.unlink(missing_ok=True)
            raise
        return item


def release(root: Path, identity: str):
    """Clear an admission hold by one new state record of the row.

    Nothing is committed: run in the main checkout, the record takes effect
    for the controller at once and the session's records PR carries it.
    """
    with queue_lock(root):
        rows, _ = load(root)
        before = snapshot(rows)
        row = next((r for r in rows if r["id"] == identity), None)
        if row is None:
            raise V3Error(f"no row {identity}")
        if row["status"] in TERMINAL:
            raise V3Error(f"{identity} is terminal; returning work needs another spec")
        if "hold" in row:
            row.pop("hold")
            publish(root, before, rows)
        return row


def after(root: Path, identity: str, dependency: str):
    """Add an implementation dependency by one new state record of the row.

    No refusal for a row whose lane is open: the state record written last
    by the clock wins (local-main-pr-only item 2)."""
    with queue_lock(root):
        rows, _ = load(root)
        before = snapshot(rows)
        row = next((r for r in rows if r["id"] == identity), None)
        if row is None:
            raise V3Error(f"no row {identity}")
        if row["status"] in TERMINAL:
            raise V3Error(f"{identity} is terminal; returning work needs another spec")
        if dependency not in row["depends_on"]:
            row["depends_on"].append(dependency)
            # publish validates unknown rows, self references and cycles
            # before writing any record.
            publish(root, before, rows)
        return row


def drop(root: Path, identity: str, owner_words: str):
    """Drop one unfinished row on the owner's word by one new state record."""
    if not owner_words.strip():
        raise V3Error("dropping a row requires the owner's words")
    with queue_lock(root):
        rows, _ = load(root)
        before = snapshot(rows)
        row = next((r for r in rows if r["id"] == identity), None)
        if row is None:
            raise V3Error(f"no row {identity}")
        if row["status"] in TERMINAL:
            raise V3Error(f"{identity} is terminal; returning work needs another spec")
        row.update(status="dropped", reason=f"Owner approved dropping this row: {owner_words}")
        publish(root, before, rows)
        return row


def land(root: Path, identity: str, pr: str):
    """Mark an idea row done by the merged PR that carried it by one new state record."""
    if not pr.strip():
        raise V3Error("landing a row requires its merged PR")
    with queue_lock(root):
        rows, _ = load(root)
        before = snapshot(rows)
        row = next((r for r in rows if r["id"] == identity), None)
        if row is None or row["status"] != IDEA:
            raise V3Error(f"{identity} is not an idea row")
        row.update(status="done", landed=pr, reason=f"Landed by {pr}")
        publish(root, before, rows)
        return row


def human_messages(transcript) -> list[tuple[str, str]]:
    """(text, local YYYY-MM-DD) of each human-typed user message, in order.

    The same records investigate.check_owner_words reads /adopt from: a user
    entry of human origin that is not a compact summary. Tool results, the
    compact summary and agent-written turns never count.
    """
    found = []
    # JSON Lines records end at "\n" only; a record may hold U+2028 (f-ah-20261025-181815).
    for line in Path(transcript).read_text(encoding="utf-8").split("\n"):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError as error:
            raise V3Error(f"{transcript}: unreadable transcript record: {error}") from error
        if not isinstance(entry, dict):
            continue
        origin, message = entry.get("origin"), entry.get("message")
        if (entry.get("type") != "user" or entry.get("isCompactSummary")
                or not isinstance(origin, dict) or origin.get("kind") != "human"
                or not isinstance(message, dict)):
            continue
        content = message.get("content")
        if isinstance(content, list):
            content = "\n".join(part.get("text", "") for part in content
                                if isinstance(part, dict) and part.get("type") == "text")
        if not isinstance(content, str) or not content.strip():
            continue
        try:
            stamp = datetime.fromisoformat(str(entry.get("timestamp")).replace("Z", "+00:00"))
        except ValueError:
            raise V3Error(f"{transcript}: a human message carries no readable timestamp") from None
        day = (stamp.astimezone() if stamp.tzinfo else stamp).strftime("%Y-%m-%d")
        found.append((content, day))
    return found


def idea_words(transcript, words: str | None) -> tuple[str, str]:
    """The owner's words and their date, only as a human message holds them.

    WORDS must stand verbatim inside one human message, which dates them;
    without WORDS the latest human message is taken whole."""
    messages = human_messages(transcript)
    if not messages:
        raise V3Error("no human message in this transcript; an idea row takes only the owner's typed words")
    if words is None:
        return messages[-1]
    if not words.strip():
        raise V3Error("an idea row requires the owner's words")
    held = [day for text, day in messages if words in text]
    if not held:
        raise V3Error("--owner-words must be the owner's verbatim words from one human message "
                      "in this transcript; none holds them")
    return words, held[-1]


def idea(root: Path, transcript, *, words: str | None = None, priority: int = 2):
    """Record an idea row from the owner's own typed words; no Spec, never ready.

    Like an admission, it is committed on the branch the checkout names (the
    session's own branch), never on main."""
    owner_words, day = idea_words(transcript, words)
    with queue_lock(root):
        rows, _ = load(root)
        before = snapshot(rows)
        same = next((r for r in rows if r["status"] == IDEA and r.get("owner_words") == owner_words), None)
        if same is not None:
            return same
        identity = allocate_id(rows, root=root)
        row = dict(id=identity, spec=None, status=IDEA, p=priority, depends_on=[], reason="",
                   owner_words=owner_words, owner_date=day)
        written = publish(root, before, [*rows, row])
        try:
            commit_paths(root, written, f"Record idea row {identity} in the owner's words")
        except BaseException:
            for name in written:
                (root / name).unlink(missing_ok=True)
            raise
        return row


def merge(root: Path, identities: list[str], transcript=None, *, words: str | None = None,
          failures: list[str] = ()):
    """Gather idea rows, optionally failure records on main and the owner's
    further words, into one new idea row; each merged row becomes dropped
    (docs/specs/idea-merge.md, docs/specs/failure-merge.md).

    No owner_words text is parsed: each merged row gives one piece, the new
    words one more, each placed by one date; a failure gives no piece."""
    order = list(dict.fromkeys(identities))
    given = list(dict.fromkeys(failures))
    if not order:
        raise V3Error("merge needs at least one --row; failures are gathered into idea rows")
    if words is not None and transcript is None:
        raise V3Error("--owner-words needs --transcript")
    if len(order) == 1 and transcript is None and not given:
        raise V3Error("merging one row needs new words through --transcript or a --failure")
    if given:
        on_main = {r["id"] for r in main_failures(root)}
        absent = [f for f in given if f not in on_main]
        if absent:
            raise V3Error(f"{', '.join(absent)}: not a failure record committed on main")
    added = idea_words(transcript, words) if transcript is not None else None
    with queue_lock(root):
        rows, _ = load(root)
        before = snapshot(rows)
        by_id = {r["id"]: r for r in rows}
        for identity in order:
            if identity not in by_id:
                raise V3Error(f"no row {identity}")
            if by_id[identity]["status"] != IDEA:
                raise V3Error(f"{identity} is not an idea row; a row holding a Spec is not merged")
        merged = [by_id[i] for i in order]
        pieces = [(r["owner_date"], r["owner_words"] if "merged_from" in r
                   else f"{r['owner_date']}: {r['owner_words']}") for r in merged]
        if added is not None:
            pieces.append((added[1], f"{added[1]}: {added[0]}"))
        # sorted() is stable: equal dates keep --row order, new words last.
        pieces = sorted(pieces, key=lambda piece: piece[0])
        identity = allocate_id(rows, root=root)
        row = dict(id=identity, spec=None, status=IDEA, p=min(r["p"] for r in merged),
                   depends_on=list(dict.fromkeys(d for r in merged for d in r["depends_on"]
                                                 if d not in order)),
                   reason="", owner_words="\n\n".join(text for _, text in pieces),
                   owner_date=pieces[0][0], merged_from=order)
        named = list(dict.fromkeys([*given, *(f for r in merged for f in r.get("failures", []))]))
        if named:
            row["failures"] = named
        for old in merged:
            old.update(status="dropped", reason=f"Merged into {identity}")
        for other in rows:
            if other["status"] not in TERMINAL and any(d in order for d in other["depends_on"]):
                other["depends_on"] = list(dict.fromkeys(
                    identity if d in order else d for d in other["depends_on"]))
        written = publish(root, before, [*rows, row])
        try:
            commit_paths(root, written, f"Merge idea rows {', '.join(order)}"
                                        + (f" and failures {', '.join(given)}" if given else "")
                                        + f" into {identity}")
        except BaseException:
            for name in written:
                (root / name).unlink(missing_ok=True)
            raise
        return row


def completed_investigation(root: Path, name: str | None):
    from investigate import run_path
    if not name:
        raise V3Error("a new Spec requires --investigation NAME")
    try:
        # An investigation runs in the main checkout, whichever checkout admits it.
        status = json.loads((run_path(records.main_checkout(root), name) / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError) as exc:
        raise V3Error(f"investigation {name!r} is unavailable: {exc}") from exc
    if not isinstance(status, dict) or status.get("state") != "completed":
        raise V3Error(f"investigation {name!r} must be completed")
    bare = status.get("bare", {})
    if not isinstance(bare, dict):
        raise V3Error(f"investigation {name!r} has a malformed bare check")
    if bare.get("state") == "failed":
        raise V3Error(f"investigation {name!r} has a failed bare check")


def adoption_words(transcript, name: str) -> str:
    """The owner's latest human `/adopt NAME ...` command, as typed."""
    from investigate import check_owner_words
    try:
        found = check_owner_words(transcript, [], command="adopt",
                                  until=lambda found: any(w.split()[:1] == [name] for w in found))
    except ValueError as error:  # a refusal or an unreadable record
        raise V3Error(str(error)) from error
    named = [words for words in found if words.split()[:1] == [name]]
    if not named:
        raise V3Error(f"no human /adopt command names {name!r}; the owner types: /adopt {name}")
    return f"/adopt {named[-1]}"


def investigated_spec(root: Path, name: str) -> str:
    """The Spec the investigation recorded, else docs/specs/NAME.md."""
    from investigate import run_path
    try:
        # An investigation runs in the main checkout, whichever checkout admits it.
        status = json.loads((run_path(records.main_checkout(root), name) / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        status = {}
    spec = status.get("spec") if isinstance(status, dict) else None
    return spec if isinstance(spec, str) and spec else f"docs/specs/{name}.md"


def spec_title(root: Path, path: str) -> str:
    title = re.search(r"(?m)^# (.+)$", file_text(root, path))
    return title[1].strip() if title else ""


def admit(root: Path, path: str, *, owner_words: str, why: str, model="UNKNOWN",
          after=(), investigation=None, hold=False, idea_row=None, actor="owner", yolo=False):
    """Register an owner-adopted spec; no review or Design prerequisite.

    With idea_row, the adopted Spec goes to that idea row, which becomes open
    in place, so adopting an idea makes no second row (section 3.7)."""
    if not why.strip():
        raise V3Error("admission requires a reason")
    normal_path(path, spec=True)
    # Refuse before even creating the queue lock. Recheck under the lock in
    # case another controller changed which Specs are registered meanwhile.
    registered = next((r for r in record_rows(root) if r.get("spec") == path), None)
    if idea_row is not None:
        if registered:
            raise V3Error(f"{path} is already {registered['id']}'s Spec; --row adopts a new Spec only")
        if not investigation:
            raise V3Error("an idea row becomes open only with --investigation NAME")
        target = next((r for r in record_rows(root) if r["id"] == idea_row), None)
        if target is None or target.get("status") != IDEA:
            raise V3Error(f"{idea_row} is not an idea row")
    # A held new row may wait without an investigation; it starts nothing.
    if not registered and (investigation or not hold):
        completed_investigation(root, investigation)
    original = file_text(root, path)
    try:
        paths, underived = derived_owned_paths(root, ownership_text(original)), None
    except V3Error as error:
        paths, underived = [], error
    # Inspect the original bullets, including annotated ones, before replacing
    # them. Refuse before the queue lock or any admission writes are created.
    # A listed spelling such as ./name still names its file; the old list is
    # replaced anyway, so it is compared, not validated as a glob.
    def listed(text):
        bullets = re.findall(r"(?m)^\s*[-*]\s+`([^`]+)`", sections(text).get("Owned paths", ""))
        return {PurePosixPath(name).as_posix() for name in bullets}
    # Readmission may narrow the list the last admission wrote, or a migrated
    # one (sections 2.3, 2.6); any other bullet, committed by hand included,
    # is kept as written (d-ah-20261109-190250).
    derived_before = set()
    if registered:
        last = git(root, "log", "-1", "--format=%H", "-F", f"--grep=Admit {path} as ",
                   f"--grep=Readmit {registered['id']}: ", "HEAD", "--", path, check=False)
        commit = last.stdout.decode().strip() if not last.returncode else ""
        committed = git(root, "show", f"{commit or 'HEAD'}:{path}", check=False)
        before = committed.stdout.decode() if not committed.returncode else ""
        if commit or sections(before).get("Scope") == MIGRATED_SCOPE:
            derived_before = listed(before)
    if hand_written := listed(original) - derived_before:
        paths = [*paths, *sorted(hand_written - {*paths, *map(literal_glob, paths)})]
    if underived and not paths:
        raise underived
    # The default is prepared in memory; only the allocated id is published.
    prepared = execution_header(original, paths=paths)
    spec = read_spec(root, path, {path: prepared})
    with queue_lock(root):
        rows, specs = load(root)
        before = snapshot(rows)
        existing = next((r for r in rows if r["spec"] == path), None)
        parent = next_step_of(prepared)
        check_next_step(parent, rows, existing["id"] if existing else None)
        if parent and next(r for r in rows if r["id"] == parent)["status"] in TERMINAL:
            raise V3Error(f"next-step row {parent} is done or dropped")
        replacement = replaces(prepared)
        check_replaces(replacement, rows, existing["id"] if existing else None)
        if replacement:
            replaced = next(r for r in rows if r["id"] == replacement[0])
            if replaced["status"] in TERMINAL:
                raise V3Error(f"replaced row {replaced['id']} is done or dropped")
            # Structural carry: a lane owning its Spec counts even when an
            # earlier replacement already stops that lane carrying it.
            if replaced["id"] in held_rows(rows, specs, active_contracts(root), replaced=set()):
                raise V3Error(f"replaced row {replaced['id']} has an open lane or is carried by one")
        if existing:
            if hold:
                raise V3Error(f"{existing['id']} is already admitted; --hold is for new admissions only")
            if after:
                raise V3Error(f"{existing['id']} is already admitted; use after --row to add a dependency")
            # Readmission re-derives ownership for a corrected hand-off; an
            # open lane's Spec/contract pair is not extended (section 5.4).
            # A done or dropped row is terminal (section 3.7); its Spec stays.
            if (parent or prepared != original) and existing["status"] in TERMINAL:
                raise V3Error(f"{existing['id']} is terminal; returning work needs another spec")
            # The owner's /adopt is the word for closing the lane that holds
            # the row: the readmission closes it, then a fresh lane opens from
            # main on the readmitted Spec. The lane is closed, not extended.
            holding = holding_lanes(rows, specs, active_contracts(root),
                                    replacement_holds(root, rows, specs), existing["id"])
            closing = holding if parent or prepared != original else []
            for lane in closing:
                close_for_readmission(root, lane["lane"], check=True)
            inputs, withdrawn, reopened = input_records(root), [], False
            if closing:
                # Only the readmission that closes a lane withdraws a LANDING request.
                names = ", ".join(lane["lane"] for lane in closing)
                for item in inputs:
                    if (item.get("status") == "pending" and item.get("type") == "LANDING"
                            and existing["id"] in item.get("rows", [])):
                        item.update(status="withdrawn", closed_at=datetime.now().astimezone().isoformat(),
                                    withdrawn=f"readmission of {path} as {existing['id']} closed lane "
                                              f"{names}: " + " ".join(why.split()))
                        withdrawn.append(item)
                # Each withdrawal is a new file in the main checkout, written
                # below with the readmission; the item's file is unchanged.
                # withdraw-input's rule, unchanged, for every row the requests name.
                reopened = reopen_unwaited(rows, inputs, withdrawn)
                # An IRREVERSIBLE or RECURRENCE request only the owner closes still holds it.
                waited = {i for r in inputs if r.get("status") == "pending"
                          and r.get("type") in INPUT_TYPES for i in r.get("rows", [])}
                if existing["id"] not in waited and (existing["status"] != "open" or "hold" in existing):
                    existing.update(status="open", reason="")
                    existing.pop("hold", None)
                    reopened = True
            committed = git(root, "show", f"HEAD:{path}", check=False)
            previous_parent = (existing["next_step_of"] if "next_step_of" in existing
                               else next_step_of(committed.stdout.decode())
                               if not committed.returncode else None)
            linking = parent is not None and (parent not in existing["depends_on"]
                                              or parent != previous_parent)
            if prepared != original or linking or reopened or closing:
                # Section 2.6: the reason for the re-derivation is recorded.
                note = (f"Linked as Next step of {parent} on readmission: " if linking
                        else "Owned paths re-derived on readmission: ") + " ".join(why.split())
                text = add_note(prepared, note) if prepared != original or linking else original
                if linking and parent not in existing["depends_on"]:
                    existing["depends_on"].append(parent)
                if linking:
                    # The readmitted Spec names the parent again.
                    existing.pop("next_step_of", None)
                validate_rows(root, rows, {path: text})
                paths = [path]
                closed, written = [], []
                try:
                    # The lane is closed, then the readmission written (the
                    # Spec's order): a close refused here writes nothing else.
                    for lane in closing:
                        close_for_readmission(root, lane["lane"], check=False)
                        closed.append(lane["lane"])
                    atomic_write(root / path, text)
                    for item in withdrawn:
                        written.append(write_input(root, records.INPUT_WITHDRAWALS, dict(
                            input=item["id"], closed_at=item["closed_at"], withdrawn=item["withdrawn"])))
                    if linking or reopened:
                        paths += publish(root, before, rows)
                    # Committed on the branch this checkout names: the
                    # session's own, never main (local-main-pr-only item 7).
                    commit_paths(root, paths, f"Readmit {existing['id']}: {why}")
                except BaseException:
                    atomic_write(root / path, original)
                    for name in [*written, *(root / p for p in paths[1:])]:
                        Path(name).unlink(missing_ok=True)
                    if closed:
                        print(f"todo_v3: lane {', '.join(closed)} is closed "
                              "but the readmission is not written; rerun the same admit to write the Spec, "
                              "and withdraw-input withdraws a LANDING request still pending",
                              file=sys.stderr)
                    raise
            return existing
        # Readmission only re-derives and writes no origin; a new row needs
        # the owner's adoption and its admitting session. The resident checks
        # the live peer's ancestry; inherited session variables cannot
        # attribute a new row to another conversation.
        try:
            from harness.supervisor.supervisor import caller_identity
            admitting = caller_identity()
        except (OSError, ValueError) as error:
            raise V3Error(f"cannot establish admitting session: {error}") from error
        if investigation or not hold:
            completed_investigation(root, investigation)
        if not owner_words.strip():
            raise V3Error("a new row requires the owner's adoption words")
        idea = None
        if idea_row is not None:
            idea = next((r for r in rows if r["id"] == idea_row), None)
            if idea is None or idea["status"] != IDEA:
                raise V3Error(f"{idea_row} is not an idea row")
        dependencies = list(dict.fromkeys([*(idea["depends_on"] if idea else []),
                                           *after, *([parent] if parent else [])]))
        known = {r["id"] for r in rows}
        for dependency in dependencies:
            if dependency not in known:
                raise V3Error(f"unknown dependency {dependency}")
        if idea is None:
            # All dependencies already exist in the validated graph, so none
            # can reach this new row. Check before claiming an id or writing files.
            identity = allocate_id(rows, root=root)
            row = new_row(identity, path)
        else:
            # The idea row itself becomes open; validate_rows below refuses a
            # dependency that would now reach it.
            identity = idea["id"]
            row = dict(idea, spec=path, status="open", reason="")
        prepared = bind_acceptance_placeholder(prepared, identity)
        spec = read_spec(root, path, {path: prepared})
        row["depends_on"] = dependencies
        # The adopting session, as for a new row: the controller starts an
        # assigned row only in its own session (section 3.2).
        row.pop("session", None)
        row.update(session=admitting["session"], runtime=admitting["runtime"])
        if hold:
            row["hold"] = True
        if yolo:
            row["yolo"] = True
        rows = [r for r in rows if r is not idea]
        validate_rows(root, [*rows, row], {path: prepared})
        import new_decision
        directory = root / "docs/decisions/units"
        directory.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(spec.text.encode()).hexdigest()
        clean = lambda s: " ".join(s.splitlines())
        # actor is who reached the adoption (governance-decisions.md); a
        # controller-generated Spec is adopted under the owner's standing words.
        body = (f"- question: Which implementation specification did the {actor} adopt?\n"
                f"- choice: Adopt {path} as the implementation authority; SHA-256 {digest}.\n"
                f"- rejected:\n  - UNKNOWN: no rejected alternative was supplied.\n"
                f"- unknown-then: UNKNOWN: no further uncertainty was supplied with the {actor}'s adoption.\n"
                f"- retrigger: The owner changes the adopted purpose or requirements.\n"
                f"- confirmation: `python3 scripts/todo_v3.py validate`\n"
                f"- provenance: date={datetime.now():%Y-%m-%d}; actor={actor}; model={clean(model)}; "
                f"basis={clean(owner_words)}; note={clean(why)}; kind=spec\n")
        # The ledger's own namespace, as new_decision reads it, never a fixed one.
        prefix = new_decision.infer_prefix(directory, "d")
        if prefix is None:
            raise V3Error("empty decision ledger: record its first unit with new_decision.py --prefix")
        unit = new_decision.allocate(directory, prefix, body, "unit", datetime.now())
        raw = (root / path).read_bytes()
        written = []
        try:
            if prepared != original:
                atomic_write(root / path, prepared)
            written = publish(root, before, [*rows, row])
            # Committed on the branch this checkout names, the session's own:
            # the row is ready only after its records PR merges and local
            # main fast-forwards to it (local-main-pr-only item 7).
            commit_paths(root, [*written, path, unit.relative_to(root).as_posix()],
                         f"Admit {path} as {identity}" + (" (idea row adopted)" if idea else ""))
        except BaseException:
            # The unit and state record are append-only once committed;
            # uncommitted, they are this call's own files. A refused publish
            # leaves no record without its row, so a retry writes exactly one.
            unit.unlink(missing_ok=True)
            for name in written:
                (root / name).unlink(missing_ok=True)
            if prepared != original:
                atomic_write(root / path, raw)
            raise
        return row






def main(argv=None):
    parser = argparse.ArgumentParser(add_help=False)
    subs = parser.add_subparsers(dest="mode", required=True)
    for name in ("validate", "owned", "migrate", "ready", "contract", "brief", "admit", "release", "after", "drop", "land", "idea", "merge", "failures", "reconcile", "input", "inputs", "stale-inputs", "resolve-input", "withdraw-input", "acceptance",
                 "acceptance-missing"):
        sub = subs.add_parser(name, add_help=False)
        sub.add_argument("--root", type=Path, default=Path.cwd())
        if name in {"validate", "migrate"}:
            sub.add_argument("--queue", type=Path)
        if name == "validate":
            sub.add_argument("--lane")
            sub.add_argument("--spec")
        if name == "owned":
            sub.add_argument("--spec", required=True)
        if name in {"contract", "brief", "reconcile", "acceptance-missing", "acceptance", "after", "drop", "land", "release"}:
            sub.add_argument("--row", required=True)
        if name == "drop":
            sub.add_argument("--owner-words", required=True)
        if name == "land":
            sub.add_argument("--pr", required=True)
        if name == "after":
            sub.add_argument("--on", required=True)
        if name == "contract":
            sub.add_argument("--lane", required=True)
        if name == "admit":
            sub.add_argument("--spec")
            sub.add_argument("--investigation", metavar="NAME")
            sub.add_argument("--hold", action="store_true")
            # Required for a new row; readmission re-derives without it.
            sub.add_argument("--owner-words", default="")
            sub.add_argument("--transcript", type=Path)
            sub.add_argument("--why", default="")
            sub.add_argument("--model", default="UNKNOWN")
            sub.add_argument("--after", action="append", default=[], metavar="ROW")
            sub.add_argument("--row", dest="idea_row", metavar="ID")
            # investigate.py adopt starts the one controller pass itself
            # (docs/specs/branch-lanes.md item 3).
            sub.add_argument("--no-trigger", action="store_true")
        if name == "idea":
            sub.add_argument("--transcript", type=Path, required=True)
            sub.add_argument("--owner-words")
            sub.add_argument("--p", type=int, choices=(1, 2, 3), default=2)
        if name == "merge":
            sub.add_argument("--row", action="append", required=True, metavar="ID")
            sub.add_argument("--failure", action="append", default=[], metavar="ID")
            sub.add_argument("--transcript", type=Path)
            sub.add_argument("--owner-words")
        if name == "reconcile":
            sub.add_argument("--outcome", choices=("DONE", "CONTINUE"), required=True)
            sub.add_argument("--commit", required=True)
            sub.add_argument("--note", required=True)
        if name == "input":
            sub.add_argument("--row", action="append", required=True)
            sub.add_argument("--type", choices=sorted(INPUT_TYPES), required=True)
            sub.add_argument("--decision", required=True)
            sub.add_argument("--recommendation", required=True)
            sub.add_argument("--evidence", action="append", required=True)
        if name == "resolve-input":
            sub.add_argument("--id", required=True)
            sub.add_argument("--owner-words", required=True)
        if name == "withdraw-input":
            sub.add_argument("--id", required=True)
            sub.add_argument("--why", "--reason", dest="why", required=True)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.mode == "validate":
            if args.spec:
                spec = read_spec(root, args.spec)
                parent, replacement = next_step_of(spec.text), replaces(spec.text)
                if parent or replacement:
                    rows, _ = load(root)
                    row = next((r for r in rows if r["spec"] == args.spec), None)
                    check_next_step(parent, rows, row["id"] if row else None)
                    check_replaces(replacement, rows, row["id"] if row else None)
                print(f"SPEC-OK {args.spec}")
            else:
                rows, specs = load(root)
                if args.lane:
                    validate_lane(root, args.lane, rows, specs)
                print(f"TODO-V3-OK {len(rows)} rows (v3)")
        elif args.mode == "owned":
            normal_path(args.spec, spec=True)
            print("\n".join(literal_glob(p) for p in derived_owned_paths(root, ownership_text(file_text(root, args.spec)))))
        elif args.mode == "migrate":
            migrate(root)
            print("TODO-V3-MIGRATED")
        elif args.mode == "ready":
            print(dump_rows(ready_rows(root)), end="")
        elif args.mode == "contract":
            print(contract_for(root, args.row, args.lane), end="")
        elif args.mode == "brief":
            print(worker_brief(root, args.row))
        elif args.mode == "admit":
            if not args.spec and not args.investigation:
                raise V3Error("admit needs --spec or --investigation NAME")
            spec = args.spec or investigated_spec(root, args.investigation)
            if args.investigation and args.spec and args.spec != investigated_spec(root, args.investigation):
                raise V3Error(f"--spec {args.spec} is not investigation {args.investigation}'s Spec")
            owner_words = args.owner_words
            if args.transcript:
                if owner_words or not args.investigation:
                    raise V3Error("--transcript takes the place of --owner-words and needs --investigation")
                owner_words = adoption_words(args.transcript, args.investigation)
            why = args.why or spec_title(root, spec)
            # Only the owner's typed `/adopt NAME yolo` makes a yolo row.
            yolo = bool(args.transcript) and YOLO_WORD in owner_words.split()[2:]
            print(json.dumps(admit(root, spec, owner_words=owner_words, why=why, model=args.model,
                                   after=args.after, investigation=args.investigation, hold=args.hold,
                                   yolo=yolo, **({"idea_row": args.idea_row} if args.idea_row else {}))))
            if not args.hold and not args.no_trigger:
                trigger_controller(root)
        elif args.mode == "release":
            print(json.dumps(release(root, args.row)))
            trigger_controller(root)
        elif args.mode == "after":
            print(json.dumps(after(root, args.row, args.on)))
        elif args.mode == "idea":
            print(json.dumps(idea(root, args.transcript, words=args.owner_words, priority=args.p),
                             ensure_ascii=False))
            # The row holds the owner's own words, so it lands without the
            # owner's merge; `investigate.py start` reads it from main.
            import land_records
            print(json.dumps(land_records.land_quietly(root), ensure_ascii=False), file=sys.stderr)
        elif args.mode == "merge":
            print(json.dumps(merge(root, args.row, args.transcript, words=args.owner_words,
                                   failures=args.failure), ensure_ascii=False))
            # Like `idea`, the row holds only the owner's own words.
            import land_records
            print(json.dumps(land_records.land_quietly(root), ensure_ascii=False), file=sys.stderr)
        elif args.mode == "failures":
            for failure in unmerged_failures(root):
                print(json.dumps(failure, ensure_ascii=False))
        elif args.mode == "land":
            print(json.dumps(land(root, args.row, args.pr), ensure_ascii=False))
        elif args.mode == "drop":
            print(json.dumps(drop(root, args.row, args.owner_words), ensure_ascii=False))
        elif args.mode == "reconcile":
            print(json.dumps(reconcile(root, args.row, args.outcome, args.commit, note=args.note)))
        elif args.mode == "input":
            print(json.dumps(register_input(root, args.row, args.type, args.decision, args.recommendation, args.evidence)))
        elif args.mode == "inputs":
            print(json.dumps(owner_inputs(root), ensure_ascii=False))
        elif args.mode == "stale-inputs":
            print(json.dumps(stale_inputs(root), ensure_ascii=False))
        elif args.mode == "resolve-input":
            print(json.dumps(resolve_input(root, args.id, args.owner_words)))
        elif args.mode == "withdraw-input":
            print(json.dumps(withdraw_input(root, args.id, args.why), ensure_ascii=False))
        elif args.mode == "acceptance":
            rows, specs = load(root)
            row = next((r for r in rows if r["id"] == args.row), None)
            if row is None:
                raise V3Error(f"no row {args.row}")
            spec_of(row)
            for item in [row, *lane_next_steps(root, rows, specs, row["id"])]:
                issue = notes_only_issue(root, specs[item["spec"]])
                if issue:
                    raise V3Error(f"{item['id']}: {issue}")
            code, detail = run_acceptance(root, row)
            if detail:
                print(detail)
            return code
        elif args.mode == "acceptance-missing":
            raise V3Error(f"{args.row}: v2 had no acceptance; controller must select an implementation check in its spec")
        return 0
    except (V3Error, OSError, UnicodeError, re.error) as error:
        print(f"ERROR: {error}\nNEXT: correct the named data or execution condition and rerun; no Design is required.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
