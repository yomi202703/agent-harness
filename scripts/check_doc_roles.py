#!/usr/bin/env python3
"""Validate the two documents that define repository documentation roles.

Usage:
    python3 scripts/check_doc_roles.py

Exit 0 means both documents passed, exit 1 means a role rule fired, and
exit 2 means either document could not be read or the command was misused.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path


GLOBAL_DOC = Path("harness/global/CLAUDE.md")
DETAIL_DOC = Path("harness/global/reference/doc-governance-detail.md")

EXPECTED_ROLE_FILES = (
    "AGENTS.md",
    "docs/TODO.jsonl",
    "docs/decisions/units",
)
RETIRED_ROLE_LINE_RE = re.compile(
    r"-\s+\S*(?:STATUS|archive|owner-rulings|reference)\S*\s*(?:=|──|--|:)"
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
    if len(rows) == 3 and all(count == 1 for count in counts.values()):
        return []
    line = section[0][0] if section else 1
    measured = ", ".join(f"{name}={counts[name]}" for name in EXPECTED_ROLE_FILES)
    return [
        f"{path}:{line}: rule 2: documentation governance must contain exactly "
        f"three role rows ({measured}; rows={len(rows)})"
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


def check_files(global_doc: Path, detail_doc: Path) -> Result:
    """Check the fixed document pair without printing."""
    contents: dict[Path, list[str]] = {}
    errors: list[str] = []
    for path in (global_doc, detail_doc):
        try:
            contents[path] = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as error:
            errors.append(f"{path}: could not read file: {error}")
    if errors:
        return Result(errors=tuple(errors))

    global_lines = contents[global_doc]
    detail_lines = contents[detail_doc]
    governance = _section(global_lines, "## Documentation governance")
    violations = []
    violations.extend(_rule_one(global_doc, global_lines))
    violations.extend(_rule_one(detail_doc, detail_lines))
    violations.extend(_rule_two(global_doc, governance))
    violations.extend(_rule_three(global_doc, governance))
    violations.extend(_rule_four(global_doc, global_lines))
    return Result(tuple(violations))


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments:
        print("check_doc_roles.py: this command takes no arguments", file=sys.stderr)
        return 2

    result = check_files(GLOBAL_DOC, DETAIL_DOC)
    for message in (*result.violations, *result.errors):
        print(message, file=sys.stderr)
    if result.returncode == 0:
        print("ROLES-OK")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
