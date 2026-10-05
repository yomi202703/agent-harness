#!/usr/bin/env python3
"""Check the skeleton of a grill plan: four sections and a Validation line per phase.

Usage:
    python3 scripts/check_plan.py PLAN

Exit 0 only when all three hold, otherwise exit 1 with one line per missing
piece on stderr:

1. Four level-2 sections are present.  A section is a line starting with
   ``##`` followed by a space, a tab or the end of the line, after an indent
   of at most three spaces; its name is the heading text after an optional
   leading number of the form ``N.``.  A heading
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

An ATX heading is one to six ``#`` followed by a space, a tab or the end of the
line (CommonMark 4.2); ``##What`` is not a heading.  A bare ``##`` is a level-2
heading with empty text: it satisfies no section and ends the preceding phase
block.  ``##\\tWhat`` satisfies the What section.  An ATX heading may be
indented one to three spaces: `` ## What`` satisfies the What section and
``   ### Phase 2: b`` is a phase heading, reported without its indent.  A
Validation line may be indented one to three spaces the same way.  Four or
more spaces make an indented code line, which is neither a heading nor a
Validation line; a list item (``- Validation: x``) is not a Validation line.

Lines inside a fenced code block are neither headings nor Validation lines.  A
fence is a line whose first non-space characters, at most three spaces in, are
three or more backticks or tildes (CommonMark 4.5).  An opening fence may carry
an info string.  The block ends only at a closing fence: a fence of the same
character, at least as long as the opener, with nothing but spaces or tabs after
the fence characters.  Any other line inside the block, including a fence of the
other character, a shorter fence or a fence carrying an info string, is content.
A block left open runs to the end of the file.

Lines of an HTML block are dropped the same way (CommonMark 4.6, all seven
kinds).  Outside any block, a line whose first non-space characters, at most
three spaces in, satisfy a kind's start condition opens a block of that kind;
tag names are case-insensitive:

1. ``<pre``, ``<script``, ``<style`` or ``<textarea`` followed by a space, a
   tab, ``>`` or the end of the line; ends at a line containing ``</pre>``,
   ``</script>``, ``</style>`` or ``</textarea>``.
2. ``<!--``; ends at a line containing ``-->``.
3. ``<?``; ends at a line containing ``?>``.
4. ``<!`` followed by an ASCII letter; ends at a line containing ``>``.
5. ``<![CDATA[``; ends at a line containing ``]]>``.
6. ``<`` or ``</`` followed by one of the CommonMark block tag names (``div``,
   ``table``, ``p``, ...) and a space, a tab, ``>``, ``/>`` or the end of the
   line; ends at the next blank line, which is not part of the block.
7. A complete open or closing tag (any name other than the kind-1 names,
   attributes allowed) followed only by spaces or tabs; ends at the next blank
   line, as kind 6.  CommonMark forbids this kind to interrupt a paragraph;
   here it may start on any line, the stricter reading.

For kinds 1 to 5 the end condition is checked on the opening line too.  Every
line of a block, the opening and closing lines included, is dropped, so it is
neither a heading nor a Validation line; a fence line inside it is content.
Inside an open fenced code block no HTML block starts.  A block left open runs
to the end of the file.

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

# An ATX heading marker is followed by a space, a tab or the end of the line
# (CommonMark 4.2); ``##What`` is not a heading.
HEADING_END = r"(?:[ \t]|$)"
# A level-2 heading, applied to the line with its heading indent removed.
SECTION_RE = re.compile(r"^##" + HEADING_END)
# ``## 5. Open items ...`` -> ``Open items ...``: strip the marker and an
# optional ``N.`` number.
SECTION_NAME_RE = re.compile(r"^##[ \t]*(?:\d+\.\s*)?")
# A level-3 heading whose text begins with ``Phase``; what follows is checked
# by ``is_phase_heading``.
PHASE_HEADING_RE = re.compile(r"^###[ \t]+Phase")
# The marker of a level-3 heading, before its text.
PHASE_MARKER_RE = re.compile(r"^###[ \t]*")
# A heading of level 1 to 3 ends a phase's block; level 4 and deeper do not.
# Applied to the line with its heading indent removed, see ``heading_line``.
HEADING_1_TO_3_RE = re.compile(r"^#{1,3}" + HEADING_END)
# An ATX heading may sit one to three spaces in (CommonMark 4.2); four or more
# spaces make an indented code line.
HEADING_INDENT_RE = re.compile(r"^ {1,3}(?=\S)")
# A Validation line: up to three spaces, the marker, an optional parenthesised
# label, a colon, and something other than spaces or tabs after the colon.
VALIDATION_RE = re.compile(r"^ {0,3}Validation(\s*\([^)]*\))?:[ \t]*[^ \t]")
# A fence opens a code block: up to three spaces, then three or more backticks
# or tildes, optionally followed by an info string.
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
# A fence closes a block only when nothing but spaces or tabs follows the fence
# characters; the character and length are checked against the opener.
CLOSING_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")

# HTML blocks (CommonMark 4.6).  Each kind has a start pattern, matched at most
# three spaces in, and an end condition: a set of strings one of which the
# closing line contains (kinds 1 to 5, the opening line included), or the next
# blank line (kinds 6 and 7, the blank line excluded).
RAW_TEXT_TAGS = ("pre", "script", "style", "textarea")
BLOCK_TAGS = (
    "address", "article", "aside", "base", "basefont", "blockquote", "body",
    "caption", "center", "col", "colgroup", "dd", "details", "dialog", "dir",
    "div", "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form",
    "frame", "frameset", "h1", "h2", "h3", "h4", "h5", "h6", "head", "header",
    "hr", "html", "iframe", "legend", "li", "link", "main", "menu", "menuitem",
    "nav", "noframes", "ol", "optgroup", "option", "p", "param", "search",
    "section", "summary", "table", "tbody", "td", "tfoot", "th", "thead",
    "title", "tr", "track", "ul",
)
HTML_1_START_RE = re.compile(
    r"^ {0,3}<(?:" + "|".join(RAW_TEXT_TAGS) + r")(?:[ \t>]|$)", re.IGNORECASE
)
HTML_1_END = tuple(f"</{tag}>" for tag in RAW_TEXT_TAGS)
HTML_2_START_RE = re.compile(r"^ {0,3}<!--")
HTML_2_END = ("-->",)
HTML_3_START_RE = re.compile(r"^ {0,3}<\?")
HTML_3_END = ("?>",)
HTML_4_START_RE = re.compile(r"^ {0,3}<![A-Za-z]")
HTML_4_END = (">",)
HTML_5_START_RE = re.compile(r"^ {0,3}<!\[CDATA\[")
HTML_5_END = ("]]>",)
HTML_6_START_RE = re.compile(
    r"^ {0,3}</?(?:" + "|".join(BLOCK_TAGS) + r")(?:[ \t>]|/>|$)", re.IGNORECASE
)
# Kind 7: a complete open tag or closing tag alone on its line (CommonMark 6.6
# shapes, restricted to one line).  The tag name is captured so the kind-1
# names can be refused.
_TAG_NAME = r"[A-Za-z][A-Za-z0-9-]*"
_ATTRIBUTE = (
    r"[ \t]+[A-Za-z_:][A-Za-z0-9_.:-]*"
    r"(?:[ \t]*=[ \t]*(?:[^ \t\"'=<>`]+|'[^']*'|\"[^\"]*\"))?"
)
HTML_7_START_RE = re.compile(
    r"^ {0,3}<(?:(" + _TAG_NAME + r")(?:" + _ATTRIBUTE + r")*[ \t]*/?>"
    r"|/(" + _TAG_NAME + r")[ \t]*>)[ \t]*$"
)
BLANK_LINE_RE = re.compile(r"^[ \t]*$")

NO_PHASES_MESSAGE = "no phase headings"


def html_block_end(line: str) -> tuple[str, ...] | None:
    """The end condition of the HTML block ``line`` opens, or None.

    The result is the tuple of strings one of which the closing line contains
    (kinds 1 to 5), or the empty tuple for a block that ends at the next blank
    line (kinds 6 and 7).  Checked only outside any open block.
    """
    if HTML_1_START_RE.match(line):
        return HTML_1_END
    if HTML_2_START_RE.match(line):
        return HTML_2_END
    if HTML_3_START_RE.match(line):
        return HTML_3_END
    if HTML_5_START_RE.match(line):
        return HTML_5_END
    if HTML_4_START_RE.match(line):
        return HTML_4_END
    if HTML_6_START_RE.match(line):
        return ()
    match = HTML_7_START_RE.match(line)
    if match:
        name = (match.group(1) or match.group(2)).lower()
        if name not in RAW_TEXT_TAGS:
            return ()
    return None


def html_block_closes(line: str, end: tuple[str, ...]) -> bool:
    """Whether ``line`` satisfies the end condition ``end`` of an open HTML block."""
    if end == ():
        return BLANK_LINE_RE.match(line) is not None
    folded = line.lower()
    return any(marker in folded for marker in end)


def unfenced_lines(lines: list[str]) -> list[str]:
    """The lines outside fenced code blocks and HTML blocks.

    The fence lines and an HTML block's opening and closing lines are dropped
    with the block.  CommonMark 4.5: an open code block closes only on a fence
    of the same character, at least as long as the opener, carrying nothing but
    spaces or tabs after it.  CommonMark 4.6: an HTML block of kinds 1 to 5
    closes at the first line, the opening line included, that contains its end
    marker; one of kinds 6 and 7 closes at the next blank line, which is kept.
    Any other line inside either block is content; a block left open runs to
    the end.
    """
    kept: list[str] = []
    opener: str | None = None
    html_end: tuple[str, ...] | None = None
    for line in lines:
        if html_end is not None:
            if html_block_closes(line, html_end):
                if html_end == ():
                    kept.append(line)  # the blank line is not part of the block
                html_end = None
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
        end = html_block_end(line)
        if end is not None:
            if end == () or not html_block_closes(line, end):
                html_end = end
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
    match = PHASE_HEADING_RE.match(heading_line(line))
    if not match:
        return False
    rest = heading_line(line)[match.end():]
    return rest == "" or not rest[0].isalnum()


def phase_heading_text(line: str) -> str:
    """The text of a phase heading line, without indent or marker."""
    return PHASE_MARKER_RE.sub("", heading_line(line), count=1).strip()


def is_section_heading(line: str) -> bool:
    """Whether a line is a level-2 heading, indented at most three spaces."""
    return SECTION_RE.match(heading_line(line)) is not None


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
                heading = phase_heading_text(line)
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
