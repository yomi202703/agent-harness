#!/usr/bin/env python3
"""Validate the documents that define repository documentation roles.

Usage:
    python3 scripts/check_doc_roles.py

Exit 0 means every document passed, exit 1 means a role rule fired, and
exit 2 means a document could not be read or the command was misused.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))

import governance_docs

# Which documents are in scope is governance_docs' single answer. Rule 1 applies
# to all of them; rules 2 to 4 are about the index's own shape and apply to it
# alone.
GOVERNANCE_DOCS = governance_docs.GOVERNANCE_DOCS
INDEX_DOC = governance_docs.ALWAYS_LOADED

# Four rows since 2026-10-05, when `docs/failures/` joined as the fourth role
# (d-ah-20261005-013713); three before that (d-ah-20260807-003).
EXPECTED_ROLE_FILES = (
    "AGENTS.md",
    "docs/TODO.jsonl",
    "docs/decisions/units",
    "docs/failures",
)
# Four role names this repository retired.  Two of them are also live directory
# names now, so each is excluded where it is part of the live path and nowhere
# else: `harness/global/reference/` holds the conditional-read role documents
# (d-ah-20261001-214241, superseded by d-ah-20261001-222844, d-ah-20261001-223631) and `_dev/archive/` is in the repository shape this
# index prints.  Bare `reference` and bare `archive` stay refused, because those
# are the retired roles -- what is excluded is the path, not the word
# (d-ah-20261001-230352).
RETIRED_ROLE_LINE_RE = re.compile(
    r"-\s+\S*(?:STATUS|(?<!_dev/)archive|owner-rulings|(?<!global/)reference)\S*\s*(?:=|──|--|:)"
)
TOP_LEVEL_TREE_RE = re.compile(r"^[│├└]── ")
DOCS_TREE_RE = re.compile(r"^[├└]── docs/\s")
RETIRED_DOCS_ENTRY_RE = re.compile(
    r"(?:├|└)──\s+(?:STATUS\.md|owner-rulings\.md|knowledge\.md|archive/|reference/)(?:\s|$)"
)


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


def _section(lines: list[str], heading: str) -> list[tuple[int, str]]:
    """Return numbered lines below one level-two heading."""
    for index, line in enumerate(lines):
        if line == heading:
            end = len(lines)
            for candidate in range(index + 1, len(lines)):
                if lines[candidate].startswith("## "):
                    end = candidate
                    break
            return [(number + 1, lines[number]) for number in range(index + 1, end)]
    return []


def _role_rows(section: list[tuple[int, str]]) -> list[tuple[int, str]]:
    rows = []
    for number, line in section:
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if not cells or cells[0] == "role" or all(set(cell) <= {"-", ":"} for cell in cells):
            continue
        rows.append((number, line))
    return rows


def _rule_one(path: Path, lines: list[str]) -> list[str]:
    return [
        f"{path}:{number}: rule 1: retired role named on a role line"
        for number, line in enumerate(lines, start=1)
        if RETIRED_ROLE_LINE_RE.search(line)
    ]


def _rule_two(path: Path, section: list[tuple[int, str]]) -> list[str]:
    rows = _role_rows(section)
    counts = {
        name: sum(name in line for _, line in rows) for name in EXPECTED_ROLE_FILES
    }
    if len(rows) == len(EXPECTED_ROLE_FILES) and all(count == 1 for count in counts.values()):
        return []
    line = section[0][0] if section else 1
    measured = ", ".join(f"{name}={counts[name]}" for name in EXPECTED_ROLE_FILES)
    return [
        f"{path}:{line}: rule 2: documentation governance must contain exactly "
        f"{len(EXPECTED_ROLE_FILES)} role rows ({measured}; rows={len(rows)})"
    ]


def _rule_three(path: Path, section: list[tuple[int, str]]) -> list[str]:
    return [
        f"{path}:{number}: rule 3: cap number belongs in scripts/check_always_loaded.py"
        for number, line in section
        if "32768" in line or "1200" in line
    ]


def _rule_four(path: Path, lines: list[str]) -> list[str]:
    start = next((index for index, line in enumerate(lines) if DOCS_TREE_RE.match(line)), None)
    if start is None:
        return []
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if TOP_LEVEL_TREE_RE.match(lines[index]):
            end = index
            break
    return [
        f"{path}:{index + 1}: rule 4: retired entry remains in the docs tree"
        for index in range(start + 1, end)
        if RETIRED_DOCS_ENTRY_RE.search(lines[index])
    ]


def check_files(index_doc: Path, *other_docs: Path) -> Result:
    """Check the index and every other governance document without printing."""
    contents: dict[Path, list[str]] = {}
    errors: list[str] = []
    for path in (index_doc, *other_docs):
        try:
            contents[path] = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as error:
            errors.append(f"{path}: could not read file: {error}")
    if errors:
        return Result(errors=tuple(errors))

    index_lines = contents[index_doc]
    governance = _section(index_lines, "## Documentation governance")
    violations = []
    for path, lines in contents.items():
        violations.extend(_rule_one(path, lines))
    violations.extend(_rule_two(index_doc, governance))
    violations.extend(_rule_three(index_doc, governance))
    violations.extend(_rule_four(index_doc, index_lines))
    return Result(tuple(violations))


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments:
        print("check_doc_roles.py: this command takes no arguments", file=sys.stderr)
        return 2

    result = check_files(*(governance_docs.ROOT / r for r in GOVERNANCE_DOCS))
    for message in (*result.violations, *result.errors):
        print(message, file=sys.stderr)
    if result.returncode == 0:
        print("ROLES-OK")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
