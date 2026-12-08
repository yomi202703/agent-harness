#!/usr/bin/env python3
"""Keep the governance layer's conditional-read pointers followable.

Usage:
    python3 scripts/check_doc_pointers.py

Exit 0 means every role document is reachable by one pointer that resolves,
exit 1 means a pointer rule fired, and exit 2 means a document in scope could
not be read or the command was misused.

The layer is an index plus a set of documents read only when the job named
beside each pointer is in hand.  That only works if a pointer can be followed,
and nothing checked that before this file existed.  Measured 2026-10-01: the one
pointer in the always-loaded document was written repository-relative
(`harness/global/reference/governance-decisions.md`), and the always-loaded
document is installed as `~/.claude/CLAUDE.md` and read by every session
whatever its working directory -- so from `~/Projects` and from `~/Projects/TDF`
the path resolved to nothing.  Elsewhere in the tree the same file is cited in
its `~`-absolute form, so the convention existed and the index was the one place
not following it.

A pointer is a top-level bullet beginning `- Read `.  That form is the rule, not
a convention: it is how the checker tells a sentence that routes a reader from a
sentence that merely mentions a file.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import governance_docs
from one_line_parser import OneLineParser  # noqa: E402

READ_BULLET_RE = re.compile(r"^- Read ")
BACKTICKED_RE = re.compile(r"`([^`]+)`")
# A pointer says when to read the thing it points at.  The word is checked, not
# the condition: no command can decide whether a stated condition is the right
# one, and a pointer with no condition at all is the defect this catches.
TRIGGER_WORDS = ("when ", "before ", "after ", "whenever ")
HOME_PREFIX = "~/harness/agent-harness/"


@dataclass(frozen=True)
class Pointer:
    doc: Path
    line: int
    target: str


@dataclass(frozen=True)
class Result:
    violations: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()

    @property
    def returncode(self) -> int:
        if self.errors:
            return 2
        if self.violations:
            return 1
        return 0


def _looks_like_a_path(text: str) -> bool:
    return "/" in text and not text.endswith("/") and " " not in text


def resolve_target(target: str, root: Path) -> Path:
    """The file a pointer names, read against the tree being checked.

    A pointer is written `~/harness/agent-harness/...` because its reader has
    no working directory; the checker, though, is run over one tree, and that
    tree is not always the one installed at that path.  Until 2026-10-05 the
    `~` form was expanded against the real home, so in a git worktree of this
    repository every role document was "pointed at by 0 Read pointers": the
    pointer resolved to the canonical checkout and the role document to the
    worktree, and the two paths never compared equal (f-ah-20261005-120320,
    observed as the whole suite red inside a farm lane whose contract named
    it).  A pointer into this repository is therefore read against `root`;
    any other `~/` or `/` target is still the file it names.
    """
    if target.startswith(HOME_PREFIX):
        return root / target[len(HOME_PREFIX):]
    return Path(target).expanduser()


def check_docs(
    docs: tuple[Path, ...],
    role_docs: tuple[Path, ...],
    root: Path,
) -> Result:
    """Validate the pointers in `docs` against the set of `role_docs`."""
    contents: dict[Path, list[str]] = {}
    errors: list[str] = []
    for relative in docs:
        path = root / relative
        try:
            contents[relative] = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as error:
            errors.append(f"{relative}: could not read file: {error}")
    if errors:
        return Result(errors=tuple(errors))

    violations: list[str] = []
    pointers: list[Pointer] = []
    for relative, lines in contents.items():
        for number, line in enumerate(lines, 1):
            if not READ_BULLET_RE.match(line):
                continue
            targets = [
                span for span in BACKTICKED_RE.findall(line)
                if _looks_like_a_path(span)
            ]
            if len(targets) != 1:
                violations.append(
                    f"{relative}:{number}: a Read pointer names "
                    f"{len(targets)} backticked paths (exactly 1); a pointer "
                    "routes a reader to one document"
                )
                continue
            target = targets[0]
            # The requirement is that the path resolves with no working
            # directory. `~/` and a leading slash both do; the `~` form is what
            # the rest of the tree uses, so it is the one the message asks for.
            if not (target.startswith("~/") or target.startswith("/")):
                violations.append(
                    f"{relative}:{number}: pointer {target!r} is relative, so "
                    "it resolves only from the repository root; write "
                    f"{HOME_PREFIX}{target} so it resolves for a reader whose "
                    "working directory is another repository"
                )
                continue
            resolved = resolve_target(target, root)
            if not resolved.is_file():
                violations.append(
                    f"{relative}:{number}: pointer {target!r} has 0 target "
                    f"files at {resolved}"
                )
                continue
            if not any(word in line for word in TRIGGER_WORDS):
                violations.append(
                    f"{relative}:{number}: pointer {target!r} says no "
                    "condition; name the job that sends a reader there with "
                    f"one of {', '.join(repr(w.strip()) for w in TRIGGER_WORDS)}"
                )
            pointers.append(Pointer(relative, number, target))

    for role in role_docs:
        absolute = (root / role).resolve()
        naming = [
            pointer for pointer in pointers
            if resolve_target(pointer.target, root).resolve() == absolute
        ]
        if len(naming) == 1:
            continue
        where = ", ".join(f"{p.doc}:{p.line}" for p in naming) or "nowhere"
        violations.append(
            f"{governance_docs.ALWAYS_LOADED}:0: {role} is pointed at by "
            f"{len(naming)} Read pointers (exactly 1), at {where}"
        )

    return Result(violations=tuple(violations))


def _parser() -> argparse.ArgumentParser:
    return OneLineParser(description=__doc__)


def main(argv: list[str] | None = None) -> int:
    _parser().parse_args(argv)
    result = check_docs(
        governance_docs.GOVERNANCE_DOCS,
        governance_docs.ROLE_DOCS,
        governance_docs.ROOT,
    )
    for message in (*result.violations, *result.errors):
        print(message, file=sys.stderr)
    if result.returncode == 0:
        print("DOC-POINTERS-OK")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
