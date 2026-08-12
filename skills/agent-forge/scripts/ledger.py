"""The committed build ledger.

Six columns, one row per build, no utterances and no transcripts — per-run
records belong in the protected `_dev/` tree. This file exists so the design's
falsification condition has an auditable denominator: `falsified` is that
condition, in code, so it cannot be quietly forgotten.

Because that denominator decides whether the dictionary survives, this module
refuses to guess. `append` rejects any value the table cannot carry, and `read`
raises on a row it cannot parse rather than skipping it -- a silently dropped
row changes the count, and the count is the whole point.

The file is UTF-8 on every machine, stated rather than inherited from
whoever happened to write it. A ledger written here and read where the locale
is not UTF-8 raised `UnicodeDecodeError` before that was pinned, which is this
module's own failure in another costume: a write that reported success leaving
a file no later `read` can parse.

One rule decides what a table row is, and `read` applies it to every line of
the file: a row is a line whose cells number `len(COLUMNS)`, with the outer
pipes optional. Stating that rule twice, once for the rows the reader keeps and
once for the guard above the separator, is what let a hand-moved row slip
through the guard and vanish from the count.
"""

from __future__ import annotations

import argparse
import sys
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


@dataclass(frozen=True)
class Build:
    date: str
    artifact: str
    form: str
    trigger: str
    completion: str
    dict_used: int


def _cells(line: str) -> list[str]:
    """The line's cells, outer pipes optional.

    Optional because `_parse_row` has always accepted a row without them, and
    a shape the reader accepts but the guard does not recognise is a hole.
    """
    return [cell.strip() for cell in line.strip("|").split("|")]


def _is_row(line: str) -> bool:
    """Anything `read` would have to treat as a build row if it were below the
    separator: the right number of cells, or the leading pipe of a table."""
    return len(_cells(line)) == len(COLUMNS) or line.startswith("|")


def _is_column_row(line: str) -> bool:
    """The header row, compared by cells so padding and alignment survive."""
    return _cells(line) == list(COLUMNS)


def _is_separator(line: str) -> bool:
    """The `|---|---|` row, including markdown's `:` alignment marks.

    A dash is required, so a row of empty cells is not mistaken for it.
    """
    return line.startswith("|") and set(line) <= set("|-: ") and "-" in line


def _parse_row(line: str, where: str) -> Build:
    cells = _cells(line)
    if len(cells) != len(COLUMNS):
        raise ValueError(f"{where}: expected {len(COLUMNS)} cells, found {len(cells)}")
    try:
        dict_used = int(cells[-1])
    except ValueError:
        raise ValueError(f"{where}: dict_used is not a whole number: {cells[-1]!r}") from None
    return Build(*cells[:-1], dict_used=dict_used)


def read(path: Path) -> list[Build]:
    """Every row of the table, or ValueError naming the line that is wrong.

    The table is the column row followed immediately by a separator. Above it
    nothing may look like a row, and below it every non-blank line must be one.
    Both halves of that exist for one reason: this file is the denominator of
    `falsified`, and a reader that quietly skips a line answers on a count it
    made up. A blank line does not end the table. Notes belong above it, where
    they are skipped -- a note that is itself shaped like a build row is an
    error rather than a note, because nothing else can tell the two apart.

    A missing file raises for the same reason, and it took a wrong working
    directory to notice: returning `[]` there reported `0 build(s)` and exit 0,
    which is what a real ledger with no rows reports. The two are not the same
    answer -- one says the dictionary has no evidence yet, the other says the
    question was never asked -- and a caller cannot tell them apart after the
    fact. `append` is unaffected: it only reads a file it has already found.
    """
    if not path.is_file():
        raise FileNotFoundError(f"{path}: no ledger here, so there is no count to report")
    builds: list[Build] = []
    in_table = False
    previous = ""
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not in_table:
            if _is_separator(line):
                if not _is_column_row(previous):
                    raise ValueError(
                        f"{path}:{number}: the separator must follow {COLUMN_ROW!r}"
                    )
                in_table = True
            elif _is_row(line) and not _is_column_row(line):
                raise ValueError(f"{path}:{number}: table row above the separator")
            previous = line
            continue
        if not line:
            continue
        builds.append(_parse_row(line, f"{path}:{number}"))
    if not in_table:
        raise ValueError(f"{path}: no separator row, so the ledger has no table")
    return builds


def _check(build: Build) -> None:
    r"""Every field, by the type the column needs.

    `dict_used` is checked first because it is the one the table cannot
    round-trip: a non-integer there writes a row that no later `read` can
    parse, so a write that reported success leaves the ledger unreadable.
    `bool` is excluded on purpose -- it is an `int`, and it writes `True`.

    A line break is whatever `str.splitlines` breaks on, asked rather than
    listed. Listing them is how the first version of this check named `\n` and
    `\r` and missed the six others, each of which `append` accepted and no
    later `read` could parse.

    Text the file's encoding cannot carry is asked about the same way, by
    encoding it. A lone surrogate passes every other check here and then fails
    at the write, leaving a ledger created and empty; refusing it names the
    field instead.
    """
    for spec in fields(Build):
        value = getattr(build, spec.name)
        if spec.name == "dict_used":
            if type(value) is not int:
                raise ValueError(f"dict_used is not a whole number: {value!r}")
            continue
        if not isinstance(value, str):
            raise ValueError(f"{spec.name} is not text: {value!r}")
        if "|" in value:
            raise ValueError(f"{spec.name} contains a pipe: {value!r}")
        if value and value.splitlines() != [value]:
            raise ValueError(f"{spec.name} contains a line break: {value!r}")
        if value != value.strip():
            raise ValueError(f"{spec.name} has surrounding whitespace: {value!r}")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError(f"{spec.name} is not encodable as UTF-8: {value!r}") from None


def append(path: Path, build: Build, *, allow_repeat: bool = False) -> None:
    """Record one build, or ValueError saying why it cannot be recorded.

    A build already in the ledger is refused unless `allow_repeat` says it
    genuinely happened twice. Six columns cannot distinguish a real repeat from
    a recording step that ran twice, and the difference is not decorative:
    duplicating three zero-use builds is enough to carry the ledger past
    `MIN_BUILDS_BEFORE_FALSIFIED` and fold the dictionary on evidence counted
    twice. The flag puts that judgement on the caller, who is the only one who
    knows -- de-duplicating silently would drop a row that was asked for, which
    is the same sin as a reader that silently skips one.
    """
    _check(build)
    if path.is_file():
        if not allow_repeat and build in read(path):
            raise ValueError(
                f"already recorded, and a repeat is indistinguishable: {build}. "
                "Pass allow_repeat=True if this build genuinely happened twice."
            )
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HEADER, encoding="utf-8")
    row = "| " + " | ".join(str(getattr(build, name)) for name in COLUMNS) + " |\n"
    with path.open("a", encoding="utf-8") as handle:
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


def main(argv: list[str] | None = None) -> int:
    """A CLI, because none of the above was reachable from the shipped skill.

    `SKILL.md` told a session to append a row and named the markdown file, so
    every function here -- including the falsification condition the whole
    package is a bet on -- could only be used by importing the module, which
    nothing does. A predicate nobody can run is not a predicate.
    """
    parser = argparse.ArgumentParser(description="Read and extend the build ledger.")
    parser.add_argument("action", choices=("read", "append", "falsified"))
    parser.add_argument("path", type=Path, nargs="?", default=Path("reference/builds.md"))
    for column in COLUMNS:
        parser.add_argument(f"--{column.replace('_', '-')}", default=None)
    parser.add_argument("--allow-repeat", action="store_true")
    args = parser.parse_args(argv)

    if args.action == "append":
        missing = [c for c in COLUMNS if getattr(args, c) is None]
        if missing:
            parser.error("append needs " + ", ".join(f"--{c.replace('_', '-')}" for c in missing))
        try:
            build = Build(
                *(getattr(args, c) for c in COLUMNS[:-1]), dict_used=int(args.dict_used)
            )
            append(args.path, build, allow_repeat=args.allow_repeat)
        except ValueError as exc:
            # int() is inside the try on purpose: a non-numeric --dict-used is
            # exactly the kind of bad input this command should name, not
            # traceback over.
            print(str(exc), file=sys.stderr)
            return 1
        return 0

    try:
        builds = read(args.path)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.action == "read":
        for build in builds:
            print(" | ".join(str(getattr(build, c)) for c in COLUMNS))
        return 0

    # 0 not falsified, 1 falsified, 2 could not tell. A ledger that will not
    # parse must not read as a verdict.
    verdict = falsified(builds)
    used = sum(1 for b in builds if b.dict_used)
    print(
        f"falsified: {verdict} ({len(builds)} build(s), {used} that the dictionary changed)"
    )
    return 1 if verdict else 0


if __name__ == "__main__":
    raise SystemExit(main())
