"""The committed build ledger.

Six columns, one row per build, no utterances and no transcripts — per-run
records belong in the protected `_dev/` tree. This file exists so the design's
falsification condition has an auditable denominator: `falsified` is that
condition, in code, so it cannot be quietly forgotten.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path

COLUMNS = ("date", "artifact", "form", "trigger", "completion", "dict_used")

HEADER = (
    "# Build ledger\n"
    "\n"
    "One row per build. No utterances, no transcripts.\n"
    "\n"
    "| " + " | ".join(COLUMNS) + " |\n"
    "|" + "---|" * len(COLUMNS) + "\n"
)

MIN_BUILDS_BEFORE_FALSIFIED = 5


@dataclass(frozen=True)
class Build:
    date: str
    artifact: str
    form: str
    trigger: str
    completion: str
    dict_used: int


def read(path: Path) -> list[Build]:
    if not path.is_file():
        return []
    builds: list[Build] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line.startswith("|") or set(line) <= set("|- "):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != len(COLUMNS) or cells[0] == COLUMNS[0]:
            continue
        builds.append(
            Build(*cells[:-1], dict_used=int(cells[-1]))
        )
    return builds


def append(path: Path, build: Build) -> None:
    for spec in fields(Build):
        value = getattr(build, spec.name)
        if isinstance(value, str) and "|" in value:
            raise ValueError(f"{spec.name} contains a pipe: {value!r}")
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
    """
    return len(builds) > MIN_BUILDS_BEFORE_FALSIFIED and all(
        b.dict_used == 0 for b in builds
    )
