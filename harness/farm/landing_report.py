#!/usr/bin/env python3
from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
import warnings

sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
from check_test_evidence import is_test_file

LIMIT = 30000
TITLES = ("Changed text", "Changed tests", "Screen structure")
NOTHING = ("No text changed outside `docs/`.",
           "No `assert` line was removed or changed and no skip was added in a test file.",
           "No `*.aria.yml` file changed.")
TEXT, TESTS, SCREEN = range(3)
FILL_ORDER = (TESTS, SCREEN, TEXT)
AGENT_FILES = ("SKILL.md", "AGENTS.md", "CLAUDE.md")
SKIP_ADDED = re.compile(r"\bpytest\.skip\(|\bskipif\b|\bxfail\b|\bunittest\.skip")
SYMLINK, SUBMODULE = "120000", "160000"


@dataclass(frozen=True)
class Change:
    path: str
    entries: tuple[str, ...]
    note: str = ""


def git(repo: Path, *args: str) -> bytes:
    done = subprocess.run(("git", "-C", str(repo), *args), capture_output=True)
    if done.returncode:
        raise ValueError(f"landing report: git {' '.join(args)}: "
                         f"{done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def decoded(content: bytes) -> str:
    return content.decode("utf-8", errors="replace")


def printable(text: str) -> str:
    return text.encode("utf-8", errors="backslashreplace").decode("utf-8")


def string_literals(source: bytes) -> list[str]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(source)
    found = [node for node in ast.walk(tree)
             if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    return [node.value for node in sorted(found, key=lambda node: (node.lineno, node.col_offset))]


def only_in(values: list[str], other: list[str]) -> list[str]:
    left = Counter(values) - Counter(other)
    kept = []
    for value in values:
        if left[value]:
            left[value] -= 1
            kept.append(value)
    return kept


def literal_entry(sign: str, value: str) -> str:
    shown = json.dumps(value, ensure_ascii=False).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return f"{sign} {printable(shown)}"


def literal_entries(old: bytes, new: bytes) -> tuple[str, ...]:
    before, after = string_literals(old), string_literals(new)
    return (*(literal_entry("-", value) for value in only_in(before, after)),
            *(literal_entry("+", value) for value in only_in(after, before)))


def line_entries(repo: Path, base: str, head: str, path: str) -> tuple[str, ...]:
    shown = decoded(git(repo, "--literal-pathspecs", "diff", "--no-color", "--no-ext-diff", "--no-textconv",
                        "--no-renames", "--text", "-U0", base, head, "--", path))
    entries, in_hunk = [], False
    for line in shown.split("\n"):
        if line.startswith("diff --git "):
            in_hunk = False
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line[:1] in ("+", "-"):
            entries.append(f"{line[0]} {line[1:]}".replace("\r", ""))
    return tuple(entries)


def is_python(path: str, mode: str, content: bytes) -> bool:
    if mode == SYMLINK:
        return False
    first = content.split(b"\n", 1)[0]
    return path.endswith((".py", ".pyi")) or (first.startswith(b"#!") and b"python" in first)


def test_lines(content: bytes) -> list[str]:
    return [line.strip() for line in decoded(content).split("\n")]


def test_entries(old: bytes, new: bytes) -> tuple[str, ...]:
    before, after = test_lines(old), test_lines(new)

    def asserts(lines):
        return [line for line in lines if line.startswith("assert")]

    def skips(lines):
        return [line for line in lines if SKIP_ADDED.search(line)]

    return (*(f"- {line}" for line in only_in(asserts(before), asserts(after))),
            *(f"+ {line}" for line in only_in(skips(after), skips(before))))


def changed_files(repo: Path, base: str, head: str):
    fields = git(repo, "diff", "--raw", "-z", "--no-renames", "--no-abbrev", base, head).split(b"\0")
    for meta, name in zip(fields[0::2], fields[1::2]):
        old_mode, new_mode, old_id, new_id, status = meta.decode().lstrip(":").split()
        path = decoded(name)
        if path.startswith("docs/") or SUBMODULE in (old_mode, new_mode):
            continue
        old = b"" if status == "A" else git(repo, "cat-file", "blob", old_id)
        new = b"" if status == "D" else git(repo, "cat-file", "blob", new_id)
        yield path, status, (new_mode if status != "D" else old_mode), old_id != new_id, old, new


def changes(repo: Path, main: str, head: str) -> tuple[list[Change], list[Change], list[Change]]:
    base = decoded(git(repo, "merge-base", head, main)).strip()
    text, tests, screens = [], [], []
    for path, status, mode, rewritten, old, new in changed_files(repo, base, head):
        if b"\0" in old or b"\0" in new:
            continue
        name = Path(path).name
        entries, note = None, ""
        if is_python(path, mode, new or old):
            try:
                entries = literal_entries(old, new)
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                note = " (does not parse as Python, so its lines are listed)"
        if entries is None:
            entries = line_entries(repo, base, head, path)
        if entries:
            text.append(Change(path, entries, note))
        if name == "conftest.py" or is_test_file(name):
            weakened = test_entries(old, new)
            if weakened:
                tests.append(Change(path, weakened))
        if name.endswith(".aria.yml") and (rewritten or status != "M"):
            kind = {"A": "added", "D": "removed"}.get(status, "changed")
            screens.append(Change(path, line_entries(repo, base, head, path), f" ({kind})"))
    text.sort(key=lambda change: (Path(change.path).name not in AGENT_FILES, change.path))
    return text, tests, screens


def named(path: str) -> str:
    return "`" + printable(path).replace("\n", "\\n").replace("\r", "\\r").replace("`", "'") + "`"


def full_block(change: Change) -> str:
    head = named(change.path) + change.note
    if not change.entries:
        return head
    return head + "\n\n```diff\n" + "\n".join(change.entries) + "\n```"


def count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


def short_block(change: Change, why: str = "") -> str:
    return f"{named(change.path)}{change.note}: {count(len(change.entries), 'entry', 'entries')} left out{why}."


def fit(found, withheld: set, limit: int) -> list[str]:
    blocks = [[short_block(change, ", whose text the leak scan refuses" if (kind, index) in withheld else "")
               for index, change in enumerate(group)] for kind, group in enumerate(found)]
    unnamed = [[0, 0] for _ in found]

    def section(kind: int) -> str:
        body = list(blocks[kind])
        files, entries = unnamed[kind]
        if files:
            body.append(f"{count(files, 'more file', 'more files')}, with "
                        f"{count(entries, 'entry', 'entries')} left out, "
                        f"{'is' if files == 1 else 'are'} not named: no room is left.")
        return f"## {TITLES[kind]}\n\n" + ("\n\n".join(body) or NOTHING[kind])

    def size() -> int:
        return len("\n\n".join(section(kind) for kind in range(len(found))))

    total = size()
    for kind in reversed(FILL_ORDER):
        while total > limit and blocks[kind]:
            blocks[kind].pop()
            change = found[kind][len(blocks[kind])]
            unnamed[kind][0] += 1
            unnamed[kind][1] += len(change.entries)
            total = size()
    for kind in FILL_ORDER:
        for index, short in enumerate(blocks[kind]):
            full = full_block(found[kind][index])
            if (kind, index) not in withheld and total + len(full) - len(short) <= limit:
                blocks[kind][index] = full
                total += len(full) - len(short)
    return [section(kind) for kind in range(len(found))]


def sections(repo: Path, main: str, head: str, *, refused=None, limit: int = LIMIT) -> list[str]:
    found = changes(repo, main, head)
    withheld: set = set()
    result = fit(found, withheld, limit)
    if refused is None or not any(found) or not refused("\n\n".join(result)):
        return result
    keys = [(kind, index) for kind, group in enumerate(found) for index in range(len(group))]
    withheld = {(kind, index) for kind, index in keys if refused(full_block(found[kind][index]))}
    result = fit(found, withheld, limit)
    if refused("\n\n".join(result)):
        result = fit(found, set(keys), limit)
    return result
