#!/usr/bin/env python3
"""Check the skeleton of a grill plan: four sections and a Validation line per phase.

Usage:
    python3 scripts/check_plan.py PLAN

Exit 0 only when all three hold, otherwise exit 1 with one line per missing
piece on stderr:

1. Four level-2 sections are present.  A section is a line starting with
   ``## `` after an indent of at most three spaces; its name is the heading
   text after an optional leading number of the form ``N.``.  A heading
   satisfies a required name (``What``, ``Done criteria``, ``Open items``,
   ``Phases``) when, case folded, it is that name exactly or continues it with
   a character that is not a letter or digit: ``## 5. Open items for this
   discussion`` counts, ``## Open itemsXYZ`` does not.  A missing one is
   reported as ``missing section: Open items``.
2. At least one phase heading is present; a plan without any is reported as
   ``no phase headings``.  A level-3 heading is a phase heading when the text
   after ``### `` is ``Phase`` followed by the end of the line or by a
   character that is not a letter or digit: ``### Phase 1: a``, ``### Phase: a``
   and ``### Phase`` count, ``### Phasebook`` and ``### Phases`` do not.
3. Every phase heading is followed, before the next heading of level 1 to 3,
   by at least one Validation line: a line matching
   ``^Validation(\\s*\\([^)]*\\))?:`` with something other than spaces or tabs
   after the colon.  ``Validation: seen red`` counts; ``Validation:``,
   ``Validation:   `` and ``Validation (manual):`` do not.  A phase without one
   is reported as ``<heading text>: no Validation line``.

An ATX heading may be indented one to three spaces (CommonMark 4.2): `` ## What``
satisfies the What section and ``   ### Phase 2: b`` is a phase heading, reported
without its indent.  Four or more spaces make an indented code line, which is
neither a heading nor a Validation line.  A Validation line itself stays at
column 0.

Lines inside a fenced code block are neither headings nor Validation lines.  A
fence is a line whose first non-space characters, at most three spaces in, are
three or more backticks or tildes (CommonMark 4.5).  An opening fence may carry
an info string.  The block ends only at a closing fence: a fence of the same
character, at least as long as the opener, with nothing but spaces or tabs after
the fence characters.  Any other line inside the block, including a fence of the
other character, a shorter fence or a fence carrying an info string, is content.
A block left open runs to the end of the file.

Lines of an HTML comment block are dropped the same way (CommonMark 4.6, HTML
block type 2).  Outside any block, a line whose first non-space characters, at
most three spaces in, are ``<!--`` opens a comment block, which ends at the
first line, the opening line included, that contains ``-->``.  Every line of
the block, the opening and closing lines included, is dropped; a fence line
inside it is content.  Inside an open fenced code block ``<!--`` is content and
opens nothing.  A comment block left open runs to the end of the file.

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
# Applied to the line with its heading indent removed, see ``heading_line``.
HEADING_1_TO_3_RE = re.compile(r"^#{1,3} ")
# An ATX heading may sit one to three spaces in (CommonMark 4.2); four or more
# spaces make an indented code line.
HEADING_INDENT_RE = re.compile(r"^ {1,3}(?=\S)")
# A Validation line: the marker, an optional parenthesised label, a colon, and
# something other than spaces or tabs after the colon.
VALIDATION_RE = re.compile(r"^Validation(\s*\([^)]*\))?:[ \t]*[^ \t]")
# A fence opens a code block: up to three spaces, then three or more backticks
# or tildes, optionally followed by an info string.
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
# A fence closes a block only when nothing but spaces or tabs follows the fence
# characters; the character and length are checked against the opener.
CLOSING_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
# An HTML comment block opens on ``<!--`` at most three spaces in (CommonMark
# 4.6, type 2) and ends at the first line containing ``-->``.
COMMENT_OPEN_RE = re.compile(r"^ {0,3}<!--")
COMMENT_CLOSE = "-->"

NO_PHASES_MESSAGE = "no phase headings"


def unfenced_lines(lines: list[str]) -> list[str]:
    """The lines outside fenced code blocks and HTML comment blocks.

    The fence lines and the comment's opening and closing lines are dropped
    with the block.  CommonMark 4.5: an open code block closes only on a fence
    of the same character, at least as long as the opener, carrying nothing but
    spaces or tabs after it.  CommonMark 4.6, type 2: a comment block opens on
    ``<!--`` at most three spaces in and closes at the first line containing
    ``-->``, the opening line included.  Any other line inside either block is
    content; a block left open runs to the end.
    """
    kept: list[str] = []
    opener: str | None = None
    in_comment = False
    for line in lines:
        if in_comment:
            if COMMENT_CLOSE in line:
                in_comment = False
            continue
        if opener is not None:
            match = CLOSING_FENCE_RE.match(line)
            if match and match.group(1)[0] == opener[0] and len(match.group(1)) >= len(opener):
                opener = None
            continue
        match = FENCE_RE.match(line)
        if match:
            opener = match.group(1)
            continue
        if COMMENT_OPEN_RE.match(line):
            in_comment = COMMENT_CLOSE not in line
            continue
        kept.append(line)
    return kept


def heading_line(line: str) -> str:
    """The line with a heading indent of one to three spaces removed.

    A line indented four or more spaces is returned unchanged, so it still
    matches no heading pattern (CommonMark 4.2: it is indented code).
    """
    return HEADING_INDENT_RE.sub("", line, count=1)


def is_phase_heading(line: str) -> bool:
    """Whether a line is ``### Phase`` followed by the end or a non-alphanumeric character."""
    line = heading_line(line)
    if not line.startswith(PHASE_PREFIX):
        return False
    rest = line[len(PHASE_PREFIX):]
    return rest == "" or not rest[0].isalnum()


def is_section_heading(line: str) -> bool:
    """Whether a line is a ``## `` heading, indented at most three spaces."""
    return heading_line(line).startswith(SECTION_PREFIX)


def section_name(line: str) -> str:
    """The name of a ``## `` heading line, without indent, marker or leading number."""
    return SECTION_NAME_RE.sub("", heading_line(line), count=1).strip()


def satisfies(name: str, required: str) -> bool:
    """Whether a heading name is ``required`` or continues it past a word boundary."""
    folded = name.casefold()
    wanted = required.casefold()
    if not folded.startswith(wanted):
        return False
    rest = folded[len(wanted):]
    return rest == "" or not rest[0].isalnum()


def missing_sections(lines: list[str]) -> list[str]:
    names = [section_name(line) for line in lines if is_section_heading(line)]
    return [
        required
        for required in REQUIRED_SECTIONS
        if not any(satisfies(name, required) for name in names)
    ]


def has_phase_heading(lines: list[str]) -> bool:
    return any(is_phase_heading(line) for line in lines)


def phases_without_validation(lines: list[str]) -> list[str]:
    """Heading texts of ``### Phase`` blocks that carry no Validation line."""
    missing: list[str] = []
    heading: str | None = None
    validated = False

    def close() -> None:
        if heading is not None and not validated:
            missing.append(heading)

    for line in lines:
        if HEADING_1_TO_3_RE.match(heading_line(line)):
            close()
            if is_phase_heading(line):
                heading = heading_line(line)[len("### "):].strip()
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
    lines = unfenced_lines(text.splitlines())
    messages = [f"missing section: {name}" for name in missing_sections(lines)]
    if not has_phase_heading(lines):
        messages.append(NO_PHASES_MESSAGE)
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
