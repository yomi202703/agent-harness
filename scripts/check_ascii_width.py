#!/usr/bin/env python3
"""Fail when a structure block exceeds the display-width cap.

The cap exists because a structure block is read in a terminal or a chat pane,
where 80 to 100 columns is the practical ceiling. Prose wraps and survives; a
drawing does not. Only blocks opened with the `structure` info string are
checked, so prose, quoted markdown, and code stay unbounded.
"""

from __future__ import annotations

import argparse
import sys
import unicodedata
from pathlib import Path

LIMIT = 100
MARKER = "structure"


def display_width(text: str) -> int:
    """Columns the text occupies in a monospace cell grid."""
    return sum(
        2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in text
    )


def violations(path: Path) -> list[tuple[int, int]]:
    """Return (line number, width) for over-wide lines in structure blocks.

    Only a fence carrying the `structure` info string opens a checked block, so
    a doc that quotes a reference doc inside four backticks still has the
    structure block within it checked, while its surrounding quote is not.
    """
    found: list[tuple[int, int]] = []
    fence = 0
    for number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            marker = len(stripped) - len(stripped.lstrip("`"))
            info = stripped[marker:].strip()
            if fence == 0:
                if info == MARKER:
                    fence = marker
                continue
            if marker >= fence and not info:
                fence = 0
                continue
        if fence == 0:
            continue
        width = display_width(line)
        if width > LIMIT:
            found.append((number, width))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    args = parser.parse_args(argv)
    failed = False
    for path in args.paths:
        for number, width in violations(path):
            print(f"{path}:{number} width={width}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
