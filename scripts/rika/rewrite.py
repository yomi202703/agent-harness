"""Rewrites with one correct form: a renamed path or identifier in prose.

Both maps come from git history alone. A path rename is git's own rename
status. An identifier rename is a hunk that changes one definition line and
nothing else, where putting the new name in place of the old one gives the
new line exactly: the body did not move, so the definition was renamed.

A rename is followed only when its outcome is certain now: the old name is
gone from the tracked tree (for an identifier, from every code file), the
chain of renames ends in one name that exists, and no step forks. Prose is
edited only in current-role Markdown (candidates.doc_role) outside history
headings, and a line that already names the new form is left alone, because
it is likely narrating the rename itself.
"""
from __future__ import annotations

import re
from pathlib import Path

import candidates as cand

CODE_GLOBS = tuple(f"*{e}" for e in cand.CODE_EXT)


def _resolve(direct: dict[str, set[str]], start: str, exists) -> str | None:
    """Follow single-target renames from `start` to a name that exists."""
    seen, cur = {start}, start
    while True:
        nxt = direct.get(cur)
        if not nxt or len(nxt) != 1:
            return None
        cur = next(iter(nxt))
        if exists(cur):
            return cur
        if cur in seen:
            return None
        seen.add(cur)


def path_renames(repo: Path, tracked: set[str]) -> dict[str, str]:
    out = cand._run(repo, "log", "-M", "--diff-filter=R", "--name-status", "--format=",
                    "--reverse", "--no-merges")
    direct: dict[str, set[str]] = {}
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0].startswith("R"):
            direct.setdefault(parts[1], set()).add(parts[2])
    got = {}
    for old in direct:
        if old in tracked:
            continue
        new = _resolve(direct, old, tracked.__contains__)
        if new:
            got[old] = new
    return got


def _def_name(line: str) -> str | None:
    return cand._defined(line)


def identifier_renames(repo: Path, code: dict[str, str]) -> dict[str, str]:
    out = cand._run(repo, "log", "-p", "-U0", "--no-merges", "--no-color", "--no-ext-diff",
                    "--format=", "--reverse", "--", *CODE_GLOBS)
    direct: dict[str, set[str]] = {}
    # One file's hunks in one commit. -U0 puts a body edit in a hunk of its
    # own, so the definition line alone proves nothing: every hunk of the
    # file must be the same name substitution, line for line.
    hunks: list[tuple[list[str], list[str]]] = []

    def close_file() -> None:
        renames = set()
        for minus, plus in hunks:
            if len(minus) == 1 and len(plus) == 1:
                na, nb = _def_name(minus[0]), _def_name(plus[0])
                if na and nb and na != nb:
                    renames.add((na, nb))
        if len(renames) == 1:
            na, nb = renames.pop()
            word = re.compile(rf"(?<!\w){re.escape(na)}(?!\w)")
            if all(len(m) == len(p) and all(word.sub(nb, a) == b for a, b in zip(m, p))
                   for m, p in hunks):
                direct.setdefault(na, set()).add(nb)
        hunks.clear()

    for line in out.splitlines():
        if line.startswith("diff --git"):
            close_file()
        elif line.startswith("@@"):
            hunks.append(([], []))
        elif hunks and line.startswith("-"):
            hunks[-1][0].append(line[1:])
        elif hunks and line.startswith("+"):
            hunks[-1][1].append(line[1:])
    close_file()
    tokens: set[str] = set()
    defined: set[str] = set()
    for text in code.values():
        tokens.update(cand.WORD_RE.findall(text))
        for ln in text.splitlines():
            n = _def_name(ln)
            if n:
                defined.add(n)
    got = {}
    for old in direct:
        if old in tokens:
            continue
        new = _resolve(direct, old, defined.__contains__)
        if new:
            got[old] = new
    return got


BACKTICK_RE = re.compile(r"`([^`\n]*)`")


def _rewrite_line(line: str, paths: dict[str, str], idents: dict[str, str]) -> tuple[str, list]:
    changes = []
    for old, new in paths.items():
        if old not in line or new in line:
            continue
        pat = re.compile(rf"(?<![\w./-]){re.escape(old)}(?![\w/-]|\.\w)")
        line, n = pat.subn(new, line)
        if n:
            changes.append(("path", old, new))
    if "`" in line:
        for old, new in idents.items():
            if old not in line or re.search(rf"(?<!\w){re.escape(new)}(?!\w)", line):
                continue
            shaped = re.compile(rf"(?:[\w./]*[./])?{re.escape(old)}(?:\(.*\))?")
            word = re.compile(rf"(?<!\w){re.escape(old)}(?!\w)")
            hit = False

            def sub(m: re.Match) -> str:
                nonlocal hit
                span = m.group(1)
                if shaped.fullmatch(span.strip()):
                    hit = True
                    return "`" + word.sub(new, span) + "`"
                return m.group(0)

            line = BACKTICK_RE.sub(sub, line)
            if hit:
                changes.append(("identifier", old, new))
    return line, changes


def apply(repo: Path, center: Path, write: bool = True) -> list[dict]:
    """Rewrite current-role Markdown under the center; return the edits."""
    tracked = set(cand._run(repo, "ls-files", "-z").split("\0")) - {""}
    rel = "" if center == repo else center.relative_to(repo).as_posix()
    code = {}
    for f in tracked:
        if f.endswith(cand.CODE_EXT) and cand.doc_role(f) != "history":
            try:
                code[f] = (repo / f).read_text(errors="replace")
            except OSError:
                pass
    paths = path_renames(repo, tracked)
    idents = identifier_renames(repo, code)
    if not paths and not idents:
        return []
    docs = cand._Docs(repo)
    edits = []
    for f in sorted(tracked):
        if not f.endswith(".md") or cand.doc_role(f) != "current":
            continue
        if rel and not (f == rel or f.startswith(rel + "/")):
            continue
        raw = (repo / f).read_text(errors="replace")
        if "\r" in raw:
            continue  # a CRLF file would be rewritten whole by splitlines
        lines = docs.lines(f)
        out, changed = [], False
        for n, line in enumerate(lines, 1):
            if docs.in_history_section(f, n):
                out.append(line)
                continue
            new, changes = _rewrite_line(line, paths, idents)
            for kind, old, to in changes:
                edits.append({"file": f, "line": n, "kind": kind, "old": old, "new": to})
            changed |= new != line
            out.append(new)
        if changed and write:
            (repo / f).write_text("\n".join(out) + ("\n" if raw.endswith("\n") else ""))
    return edits
