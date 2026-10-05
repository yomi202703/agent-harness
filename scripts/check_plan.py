#!/usr/bin/env python3
"""Check the skeleton of a grill plan: four sections and a Validation line per phase.

Usage:
    python3 scripts/check_plan.py PLAN

Exit 0 only when both hold, otherwise exit 1 with one line per missing piece on
stderr:

1. Four level-2 sections are present.  A section is a line starting with
   ``## ``; its name is the heading text after an optional leading number of
   the form ``N.``.  The required names begin, case-insensitively, with
   ``What``, ``Done criteria``, ``Open items`` and ``Phases``.  A missing one is
   reported as ``missing section: Open items``.
2. Every ``### Phase`` heading is followed, before the next heading of level 1
   to 3, by at least one line matching ``^Validation(\\s*\\([^)]*\\))?:``.  A
   phase without one is reported as ``<heading text>: no Validation line``.

Exit 2, with the reason on stderr, when PLAN cannot be read.  This is a check
of presence only: nothing here judges what the sections say.  Nothing is
printed when the exit code is 0.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


REQUIRED_SECTIONS = ("What", "Done criteria", "Open items", "Phases")

SECTION_PREFIX = "## "
PHASE_PREFIX = "### Phase"
# ``## 5. Open items ...`` -> ``Open items ...``: strip the marker and an
# optional ``N.`` number.
SECTION_NAME_RE = re.compile(r"^##\s+(?:\d+\.\s*)?")
# A heading of level 1 to 3 ends a phase's block; level 4 and deeper do not.
HEADING_1_TO_3_RE = re.compile(r"^#{1,3} ")
VALIDATION_RE = re.compile(r"^Validation(\s*\([^)]*\))?:")


def section_name(line: str) -> str:
    """The name of a ``## `` heading line, without marker or leading number."""
    return SECTION_NAME_RE.sub("", line, count=1).strip()


def missing_sections(lines: list[str]) -> list[str]:
    names = [section_name(line) for line in lines if line.startswith(SECTION_PREFIX)]
    lowered = [name.lower() for name in names]
    return [
        required
        for required in REQUIRED_SECTIONS
        if not any(name.startswith(required.lower()) for name in lowered)
    ]


def phases_without_validation(lines: list[str]) -> list[str]:
    """Heading texts of ``### Phase`` blocks that carry no Validation line."""
    missing: list[str] = []
    heading: str | None = None
    validated = False

    def close() -> None:
        if heading is not None and not validated:
            missing.append(heading)

    for line in lines:
        if HEADING_1_TO_3_RE.match(line):
            close()
            if line.startswith(PHASE_PREFIX):
                heading = line[len("### "):].strip()
                validated = False
            else:
                heading = None
            continue
        if heading is not None and VALIDATION_RE.match(line):
            validated = True
    close()
    return missing


def check_text(text: str) -> list[str]:
    """Every message the plan text earns; empty when the plan passes."""
    lines = text.splitlines()
    messages = [f"missing section: {name}" for name in missing_sections(lines)]
    messages.extend(
        f"{heading}: no Validation line" for heading in phases_without_validation(lines)
    )
    return messages


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, metavar="PLAN")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        text = args.plan.read_text(encoding="utf-8")
    except (OSError, UnicodeError, ValueError) as error:
        print(f"{args.plan}: could not read UTF-8 file: {error}", file=sys.stderr)
        return 2

    messages = check_text(text)
    for message in messages:
        print(message, file=sys.stderr)
    return 1 if messages else 0


if __name__ == "__main__":
    raise SystemExit(main())
