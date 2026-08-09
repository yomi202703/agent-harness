#!/usr/bin/env python3

# Annotations become strings, so `X | None` in a signature is never evaluated
# at import time. Without this the module dies on macOS's bundled Python 3.9,
# which is what `sh -lc` resolves for the cron job even though an interactive
# shell here finds a newer one. The first scheduled run failed exactly this
# way, and a check that only ever runs under the developer's shell is not a
# check of the thing that will actually run.
from __future__ import annotations

import argparse
import datetime
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


@dataclass(frozen=True)
class Item:
    title: str
    due: datetime.date
    days_left: int
    source: str


class UnparseableLine(Exception):
    """Carries file name, 1-based line number, and the offending text."""

    def __init__(self, filename: str, line_number: int, text: str) -> None:
        self.filename = filename
        self.line_number = line_number
        self.text = text
        super().__init__(f"{filename}:{line_number}: unparseable line: {text}")


_SOURCES = {
    "tasks.md": ("Due", ("Task", "Bucket", "Due")),
    "recurring.md": ("Next show", ("Task", "Next show")),
    "waiting.md": ("Chase on", ("Task", "Chase on")),
}
_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
_SEPARATOR_CELL = re.compile(r":?-+:?\Z")


def _split_row(line: str) -> list[str]:
    body = line[1:]
    if body.endswith("|"):
        body = body[:-1]
    return [cell.strip() for cell in body.split("|")]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(_SEPARATOR_CELL.fullmatch(cell) for cell in cells)


def _items_from_file(
    filename: str,
    text: str,
    today: datetime.date,
    offsets: set[int],
) -> list[Item]:
    date_column, required_columns = _SOURCES[filename]
    header: list[str] | None = None
    indexes: dict[str, int] = {}
    items: list[Item] = []

    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.startswith("|"):
            continue

        cells = _split_row(line)
        if _is_separator(cells):
            continue

        if header is None:
            missing = [column for column in required_columns if column not in cells]
            if missing:
                raise UnparseableLine(filename, line_number, line)
            header = cells
            indexes = {column: cells.index(column) for column in required_columns}
            continue

        if cells == header:
            continue

        date_index = indexes[date_column]
        if date_index >= len(cells):
            raise UnparseableLine(filename, line_number, line)
        date_text = cells[date_index]
        if date_text == "-":
            continue
        if not _DATE_PATTERN.fullmatch(date_text):
            raise UnparseableLine(filename, line_number, line)
        try:
            due = datetime.date.fromisoformat(date_text)
        except ValueError as error:
            raise UnparseableLine(filename, line_number, line) from error

        if filename == "tasks.md":
            bucket_index = indexes["Bucket"]
            if bucket_index >= len(cells):
                raise UnparseableLine(filename, line_number, line)
            if cells[bucket_index] == "Done":
                continue

        title_index = indexes["Task"]
        if title_index >= len(cells):
            raise UnparseableLine(filename, line_number, line)
        days_left = (due - today).days
        if days_left in offsets or days_left < 0:
            items.append(
                Item(
                    title=cells[title_index],
                    due=due,
                    days_left=days_left,
                    source=f"{filename}#{date_column}",
                )
            )

    return items


def select(
    files: dict[str, str],
    today: datetime.date,
    offsets: list[int],
) -> list[Item]:
    items: list[Item] = []
    selected_offsets = set(offsets)

    for filename in _SOURCES:
        if filename in files:
            items.extend(
                _items_from_file(filename, files[filename], today, selected_offsets)
            )

    return sorted(
        items,
        key=lambda item: (item.days_left, item.due, item.source, item.title),
    )


def _date_argument(value: str) -> datetime.date:
    if not _DATE_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD")
    try:
        return datetime.date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _offsets_argument(value: str) -> list[int]:
    try:
        offsets = [int(part) for part in value.split(",")]
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected comma-separated integers") from error
    if not offsets:
        raise argparse.ArgumentTypeError("expected at least one offset")
    return offsets


class MissingSource(Exception):
    """A source file that should be on disk is not."""


def _read_sources(root: Path) -> dict[str, str]:
    """A missing file is a failure here, even though `select` tolerates one.

    `select` takes contents and treats an absent key as absent, which is right
    for a caller that knows what it is holding. This caller does not: it is a
    cron job pointed at a directory by configuration. Skipping a file that is
    not on disk would make a wrong `--root`, a renamed store and a deleted
    file all produce an empty result -- indistinguishable from the one case
    that is allowed to be silent, which is that nothing is due. One typo would
    then buy a permanently quiet agent.

    All three files are created together by the skill's own setup, so
    requiring all three costs nothing on a healthy store and is loud on a
    broken one.
    """
    files: dict[str, str] = {}
    for filename in _SOURCES:
        path = root / filename
        try:
            files[filename] = path.read_text(encoding="utf-8")
        except FileNotFoundError as error:
            raise MissingSource(f"{path}: source file not found") from error
    return files


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--today", type=_date_argument, default=datetime.date.today())
    parser.add_argument("--offsets", type=_offsets_argument, default=[3, 1, 0])
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        items = select(_read_sources(args.root), args.today, args.offsets)
    except (UnparseableLine, MissingSource) as error:
        # Both mean the same thing to the caller: we cannot say what is due.
        # Exit 2 rather than 0, so the cron run fails loudly instead of
        # looking like a quiet morning.
        print(error, file=sys.stderr)
        return 2

    for item in items:
        print(
            f"{item.due.isoformat()}\t{item.days_left}\t{item.title}\t{item.source}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
