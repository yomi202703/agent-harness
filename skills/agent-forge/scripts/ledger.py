"""The committed build ledger.

Six columns, one row per build, no utterances and no transcripts — per-run
records belong in the protected `_dev/` tree. This file exists so the design's
falsification condition has an auditable denominator: `falsified` is that
condition, in code, so it cannot be quietly forgotten.

Because that denominator decides whether the dictionary survives, this module
refuses to guess. `append` rejects any value the table cannot carry, and `read`
raises on a row it cannot parse rather than skipping it -- a silently dropped
row changes the count, and the count is the whole point.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path

COLUMNS = ("date", "artifact", "form", "trigger", "completion", "dict_used")

COLUMN_ROW = "| " + " | ".join(COLUMNS) + " |"

HEADER = (
    "# Build ledger\n"
    "\n"
    "One row per build. No utterances, no transcripts.\n"
    "\n"
    "| " + " | ".join(COLUMNS) + " |\n"
    "|" + "---|" * len(COLUMNS) + "\n"
)

MIN_BUILDS_BEFORE_FALSIFIED = 5

# Characters a markdown table row cannot carry: a pipe ends the cell and a
# newline ends the row, so either one silently rewrites the ledger's shape.
UNWRITABLE = {"|": "pipe", "\n": "newline", "\r": "carriage return"}


@dataclass(frozen=True)
class Build:
    date: str
    artifact: str
    form: str
    trigger: str
    completion: str
    dict_used: int


def _is_separator(line: str) -> bool:
    """The `|---|---|` row, including markdown's `:` alignment marks.

    A dash is required, so a row of empty cells is not mistaken for it.
    """
    return line.startswith("|") and set(line) <= set("|-: ") and "-" in line


def _parse_row(line: str, where: str) -> Build:
    cells = [cell.strip() for cell in line.strip("|").split("|")]
    if len(cells) != len(COLUMNS):
        raise ValueError(f"{where}: expected {len(COLUMNS)} cells, found {len(cells)}")
    try:
        dict_used = int(cells[-1])
    except ValueError:
        raise ValueError(f"{where}: dict_used is not a whole number: {cells[-1]!r}") from None
    return Build(*cells[:-1], dict_used=dict_used)


def read(path: Path) -> list[Build]:
    """Every row of the table, or ValueError naming the line that is wrong.

    The table is the canonical column row followed immediately by a separator.
    Above it nothing may look like a table row, and below it every non-blank
    line must be a build row. Both halves of that exist for one reason: this
    file is the denominator of `falsified`, and a reader that quietly skips a
    line answers on a count it made up. A blank line does not end the table.
    Notes belong above it, where they are skipped.
    """
    if not path.is_file():
        return []
    builds: list[Build] = []
    in_table = False
    previous = ""
    for number, raw in enumerate(path.read_text().splitlines(), start=1):
        line = raw.strip()
        if not in_table:
            if _is_separator(line):
                if previous != COLUMN_ROW:
                    raise ValueError(
                        f"{path}:{number}: the separator must follow {COLUMN_ROW!r}"
                    )
                in_table = True
            elif line.startswith("|") and line != COLUMN_ROW:
                raise ValueError(f"{path}:{number}: table row above the separator")
            previous = line
            continue
        if not line:
            continue
        builds.append(_parse_row(line, f"{path}:{number}"))
    if not in_table:
        raise ValueError(f"{path}: no separator row, so the ledger has no table")
    return builds


def append(path: Path, build: Build) -> None:
    for spec in fields(Build):
        value = getattr(build, spec.name)
        if not isinstance(value, str):
            continue
        for char, name in UNWRITABLE.items():
            if char in value:
                raise ValueError(f"{spec.name} contains a {name}: {value!r}")
        if value != value.strip():
            raise ValueError(f"{spec.name} has surrounding whitespace: {value!r}")
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HEADER)
    row = "| " + " | ".join(str(getattr(build, name)) for name in COLUMNS) + " |\n"
    with path.open("a") as handle:
        handle.write(row)


def falsified(builds: list[Build]) -> bool:
    """The design's own falsification condition, in code.

    Past five builds, if the dictionary never changed a decision, it is
    overhead and the design says to fold it.
    An empty ledger is not falsification: with no builds there is no evidence
    either way.
    """
    return len(builds) > MIN_BUILDS_BEFORE_FALSIFIED and all(
        b.dict_used == 0 for b in builds
    )
