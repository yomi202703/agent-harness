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
   discussion`` counts, ``## Open itemsXYZ`` does not.  A character that ends
   no line here (a form feed and the others listed below) is no such boundary
   either: ``## What`` FF ``## Done criteria`` names neither section.  A
   missing one is reported as ``missing section: Open items``.  A heading's
   name is its raw content stripped of spaces and tabs only, after the
   optional closing sequence of ``#``s (CommonMark 4.2): ``## What ##`` and
   ``## What`` followed by spaces and a tab name ``What``, where ``## What``
   FF names ``What`` FF, which is not the What section.
2. At least one phase heading is present inside the Phases section: the
   lines from the first ``## Phases`` heading to the next level-2 heading or
   the end of the plan.  A plan whose Phases section holds none is reported
   as ``no phase headings``, whatever ``### Phase`` headings lie under other
   sections: such a heading is that section's text, neither counted nor asked
   for a Validation line.  A level-3 heading is a phase heading when the text
   after ``### `` is ``Phase`` followed by the end of the line or by a
   character that is not a letter or digit: ``### Phase 1: a``, ``### Phase: a``
   and ``### Phase`` count, ``### Phasebook`` and ``### Phases`` do not, nor
   does ``### Phase`` FF ``1: a`` (the same boundary rule as for a section).
3. Every phase heading is followed, before the next heading of level 1 to 3,
   by at least one Validation line: a line matching
   ``^Validation(\\s*\\([^)]*\\))?:`` with something other than spaces or tabs
   after the colon.  ``Validation: seen red`` counts; ``Validation:``,
   ``Validation:   `` and ``Validation (manual):`` do not.  A phase without one
   is reported as ``<heading text>: no Validation line``.

A line ends at a newline (LF, U+000A), a carriage return not followed by a
newline (CR, U+000D) or a carriage return and a following newline (CRLF), and
a line is a sequence of characters other than those (CommonMark 2.1).  Plans
with LF, CR or CRLF endings are read alike.  Every other character is text
inside its line: a form feed (U+000C), a vertical tab (U+000B), the file,
group and record separators (U+001C to U+001E), next line (U+0085), U+2028 and
U+2029 end no line, though Python's ``str.splitlines()`` breaks on each.  So
``note`` FF ``Validation: x`` is one line of text and no Validation line,
``intro`` VT ``## What`` is one line and no heading, and a skeleton whose
newlines are all form feeds is one line that satisfies no section: it is a
level-2 heading, but its name ``What`` FF ``## Done criteria`` ... continues
``What`` without a word boundary, since a character that ends no line is no
boundary either (above).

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
an info string, but a backtick fence's info string may not contain a backtick:
a line such as ```` ```bad`info ```` is ordinary text, not a fence, and a
heading after it is visible; a tilde fence (``~~~bad`info``) may carry one.
The block ends only at a closing fence: a fence of the same character, at least
as long as the opener, with nothing but spaces or tabs after the fence
characters.  Any other line inside the block, including a fence of the other
character, a shorter fence or a fence carrying an info string, is content.  A
block left open runs to the end of the file.

A list item's lines are the item's, not the plan's (CommonMark 5.2).  A list
item starts at its marker line: at most three spaces past the enclosing item's
content indent (none at the top level), a list marker (``-``, ``+``, ``*``, or
one to nine digits followed by ``.`` or ``)``), then either spaces or tabs and
text, or nothing but spaces or tabs (a bare marker: an item that begins with a
blank line); a thematic break such as ``- - -`` is not a marker line.  Indent
is measured in columns, a tab reaching the next multiple of four (CommonMark
2.2), so ``-`` TAB ``note`` is an item as ``- note`` is.  The item's content
indent is the marker's indent plus its width plus the columns of the spacing
that follows it when that spacing is one to four columns wide; five or more
columns make the text indented code and the content indent falls back to the
marker's indent plus its width plus one, as it is for a bare marker.  A line
indented at least the content indent continues the item, blank lines between
such lines included; the first non-blank line indented less ends it (and every
enclosing item it is also indented less than) and is read normally, unless it
is lazy continuation of the item's paragraph, as below.  An item opened by a
bare marker may begin with at most one blank line: when the line after the
marker is blank the item is empty and ends there, and the lines below are read
normally whatever their indent (``-``, a blank line, then a plan indented two
spaces is a plan).  The marker line and every line inside the item are the
item's content: none is a section heading, a phase heading, a Validation line
or a setext underline for the plan, so ``- note`` followed by ``  Validation:
x`` leaves the phase without a Validation line, as does a bare ``-`` directly
followed by ``  Validation: x``, and a plan indented two spaces under ``-
example`` is no plan, with or without a blank line between.  Such lines are
still read for fences, as below, and for nested marker lines.  A line indented
one to three spaces with no list item open is top-level, as a heading or a
Validation line indented that way is.  A marker line whose text is an ATX
heading (``- ## What``, ``1. ## What``), a thematic break or an HTML block
start holds that block and leaves no paragraph open, so the line after it is
no lazy continuation: ``- ## note`` then ``text`` closes the list, and a
following ``  ### Phase 2: b`` at the item's content indent is a top-level
phase heading; ``- ## What`` then ``<a>`` opens a kind-7 HTML block (below)
that hides the sections written inside it.

A link reference definition (CommonMark 4.7: ``[label]: destination`` with an
optional title, the label spanning lines without a blank line, the ``]:`` and
destination allowed on a later line) is parsed off the front of the plan's
paragraph that holds it, once that paragraph closes, and its lines are not the
plan's text: ``[note``, ``Validation: seen red]: /nowhere`` after a phase
heading is one definition and the phase has no Validation line.  A definition
begins only where a paragraph could begin, never inside one, and its lines
behave as the paragraph's until it closes (``<a>`` after one is text).  A
one-line definition followed by ``Validation: x`` keeps the Validation line;
``[note``, ``Validation: x`` with no destination anywhere is a paragraph whose
second line is a Validation line, as is a definition whose destination or
title is invalid.  A paragraph of definitions alone makes no setext heading:
its ``---`` is a thematic break and its ``===`` paragraph text.

Only some markers interrupt a paragraph (CommonMark 5.2): a marker line that
directly follows a paragraph line, of the plan, of a list item or of a block
quote, opens an item only when it is a bullet (``-``, ``+``, ``*``) with text,
or an ordered marker whose number is 1 (``1.``, ``1)``; ``01.`` too, its
number being 1) with text.  An ordered marker with any other number (``2.
note``, ``5) item``) is paragraph text there and the paragraph goes on, so
``Validation: x``, ``2. note``, ``---`` is one setext heading (below) and the
phase has no Validation line, where ``Validation: x``, ``1. note``, ``---`` or
``Validation: x``, ``- note``, ``---`` leaves the Validation line standing and
the ``---`` a thematic break; ``2. note`` with no underline after it leaves the
paragraph, Validation line included, as it is.  What the item would hold
changes nothing: ``2. ```` directly after a paragraph line is paragraph text
too and opens no fence, so ``Validation: x``, ``2. ````, ``---`` is one setext
heading, where ``1. ```` opens an item and its fence and the Validation line
stands.  A bare marker (no text)
directly after a paragraph line is paragraph text too (an empty item cannot
interrupt a paragraph), except that a lone ``-`` there is a setext underline,
as below.  After a blank line, a heading, a fence, a thematic break or an HTML
block no paragraph is open and every marker opens an item, as does a marker
less indented than an open item's content that follows that item's paragraph
(a sibling item: ``- note`` then ``2. x`` is two items).  The same rule decides
a marker line at a list item's content indent after the item's paragraph line
and a marker line inside a block quote after the quote's paragraph line.

A fence may open inside a list item.  A fence opener of the shape above sitting
at the content indent, plus at most three spaces, opens a fenced block inside
the item, whether it is the text of the marker line (``- ````) or stands on a
continuation line of the item.  Lines inside are hidden as in a top-level
block, blank lines included.  The block closes on a closing fence (as above)
indented by the content indent plus at most three spaces; it also ends at the
first non-blank line indented less than the content indent, which ended the
list item and is read normally; or at the end of the file.

A setext heading (CommonMark 4.3) is a paragraph followed by an underline: a
line of one or more ``=`` (level 1) or one or more ``-`` (level 2), indented at
most three spaces and followed only by spaces or tabs.  A paragraph line is a
line that is not blank, not a heading, not a fence line, not inside a fenced or
HTML block, not a thematic break and not an indented code line (four or more
spaces after a line that is not a paragraph line); a paragraph is every
consecutive paragraph line above the underline, back to the previous blank
line, heading, fence line, HTML block, list-item fence or the start of the
file.  The heading's text is the whole paragraph, its lines stripped and joined
by a single space, so a Validation line anywhere in that paragraph is heading
text and not a Validation line, and a two-line paragraph is judged as one
heading, never line by line; the heading ends a phase block like an ATX heading
of level 1 to 3, and a level-2 one satisfies a section as a ``##`` heading does.
A line of ``-`` after a blank line, with no paragraph before it, is a thematic
break and ends nothing.  A block-quote line (``>`` at most three spaces in,
CommonMark 5.1) or a list item's marker line (CommonMark 5.2) starts a container
and ends the paragraph above it, so a ``---`` or ``===`` after one is not a
setext underline of the lines above: ``Validation: x``, ``> note``, ``---``
leaves the Validation line standing and the ``---`` is a thematic break.

The container's own paragraph is open for the lines that follow (CommonMark
5.1, 5.2, lazy continuation): a non-blank line that is not a heading, a fence
line, a thematic break, a block-quote line, a list-marker line or an HTML
block start, and that directly follows a paragraph line of an open list item
or a block quote (the marker line's text, ``> note``, an indented continuation
line of the item, or such a lazy line), continues that paragraph whatever its
indent and is the container's, not the plan's: it is not a Validation line,
not a heading and not a setext underline target, so ``- note`` or ``> note``
followed by ``Validation: x`` leaves the phase without a Validation line, and
a kind-7 HTML tag there is text.  The container's paragraph ends at a blank
line, a heading, a fence, a thematic break or an HTML block start; after that,
unindented lines are the plan's again (``- note``, a blank line, ``Validation:
x`` serves the phase), and a ``---`` after a lazy line is a thematic break.  A
lazy line that is itself a block-quote line, or a list-marker line that may
interrupt a paragraph (a bullet or a ``1.`` marker with text, as above), starts
a new container instead; a marker line that may not (``2. x``, a bare marker)
is lazy text after a block quote's paragraph line, and after a list item's
paragraph line it is a sibling item, since the item's indent, not its
paragraph, is what the line fails to continue.  A block quote's paragraph is
open only after a quote line
whose content is a paragraph line or a list item with text, so ``> ## What``
followed by ``Validation: x`` leaves the Validation line to the plan.  Nothing
else changes for a block quote: ``> ### Phase 9: x`` is not a phase heading and
ends no block.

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
   line, as kind 6.  This kind cannot interrupt a paragraph: when the previous
   line is a paragraph line (as defined for setext headings above), the tag
   line is paragraph text and starts no block.  After a blank line, a heading,
   a thematic break, the start of the file or the end of a fenced or HTML block
   it starts the block.  Kinds 1 to 6 may interrupt a paragraph.

For kinds 1 to 5 the end condition is checked on the opening line too.  Every
line of a block, the opening and closing lines included, is dropped, so it is
neither a heading nor a Validation line; a fence line inside it is content.
Inside an open fenced code block no HTML block starts.  A block left open runs
to the end of the file.

Exit 2, with the reason on stderr, when PLAN cannot be read.  Once symlinks
are followed PLAN must be a regular file or a directory: a FIFO, a socket or a
device is refused before it is opened (exit 2, ``<plan>: not a regular file``),
since opening a FIFO with no writer would block forever; a directory, an
absent path or a dangling symlink fails on reading (``could not read UTF-8
file``).  This is a check of presence only: nothing here judges what the
sections say.  Nothing is printed when the exit code is 0.
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import sys
from pathlib import Path


REQUIRED_SECTIONS = ("What", "Done criteria", "Open items", "Phases")

# A line ending (CommonMark 2.1): CRLF, a bare CR or a bare LF.  Nothing else
# ends a line; ``split_lines`` applies it where ``str.splitlines()`` would also
# break on form feed, vertical tab, U+001C to U+001E, U+0085, U+2028 and U+2029.
LINE_ENDING_RE = re.compile(r"\r\n|\r|\n")
# The characters ``str.splitlines()`` breaks on that end no line here.  Each is
# text inside its line, and none is a word boundary after a required name or
# after ``Phase`` (``continues_word``).
NON_LINE_ENDINGS = frozenset("\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")
# An ATX heading marker is followed by a space, a tab or the end of the line
# (CommonMark 4.2); ``##What`` is not a heading.
HEADING_END = r"(?:[ \t]|$)"
# A level-2 heading, applied to the line with its heading indent removed.
SECTION_RE = re.compile(r"^##" + HEADING_END)
# ``## 5. Open items ...`` -> ``Open items ...``: strip the marker and an
# optional ``N.`` number.  Spaces and tabs only: a form feed after the number
# is text of the name (``heading_name``).
SECTION_NAME_RE = re.compile(r"^##[ \t]*(?:\d+\.[ \t]*)?")
# The optional closing sequence of an ATX heading (CommonMark 4.2): ``#``s
# preceded by a space or a tab, or making up the whole content, at the end.
CLOSING_SEQUENCE_RE = re.compile(r"(?:^|[ \t]+)#+$")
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
# or tildes, followed by the info string.  ``fence_opener`` refuses a backtick
# fence whose info string contains a backtick (CommonMark 4.5).
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# A fence closes a block only when nothing but spaces or tabs follows the fence
# characters; the character and length are checked against the opener.
CLOSING_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
# A fence opener inside a list item (CommonMark 5.2): the marker's indent, the
# marker, spaces or tabs (one to four columns, ``list_fence_opener`` refuses
# more), then the fence and its info string.
LIST_FENCE_RE = re.compile(r"^( {0,3})([-+*]|\d{1,9}[.)])([ \t]+)(`{3,}|~{3,})(.*)$")
# A list item's marker line (CommonMark 5.2): the marker's indent, the marker,
# spaces or tabs, then text.  Matched relative to the enclosing item's content
# indent; ``list_item_indent`` refuses a thematic break, measures the spacing
# in columns and, after a paragraph line, admits only a marker that may
# interrupt a paragraph (``marker_interrupts_paragraph``).
LIST_ITEM_RE = re.compile(r"^( {0,3})([-+*]|\d{1,9}[.)])([ \t]+)\S")
# The start number of an ordered marker that may interrupt a paragraph
# (CommonMark 5.2); a bullet always may, when it carries text.
INTERRUPTING_START = 1
# A marker alone on its line (CommonMark 5.2: an item that begins with a blank
# line); its content indent is the marker's indent plus its width plus one.
BARE_LIST_MARKER_RE = re.compile(r"^( {0,3})([-+*]|\d{1,9}[.)])[ \t]*$")
# Tabs in indentation reach the next tab stop of this width (CommonMark 2.2).
TAB_WIDTH = 4
# A marker's spacing wider than this many columns makes the text indented code.
MAX_MARKER_SPACING = 4
# A setext heading underline (CommonMark 4.3): ``=`` for level 1, ``-`` for
# level 2, at most three spaces in, followed only by spaces or tabs.
SETEXT_UNDERLINE_RE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
# A block-quote line (CommonMark 5.1): ``>`` at most three spaces in.  It
# starts a container and ends the paragraph above it for the setext rule.
BLOCK_QUOTE_RE = re.compile(r"^ {0,3}>")
# A thematic break (CommonMark 4.1): three or more ``*``, ``-`` or ``_``,
# spaces or tabs between them allowed.  A ``-`` line after a paragraph line is
# a setext underline instead.
THEMATIC_BREAK_RE = re.compile(r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
# Any ATX heading, level 1 to 6, at most three spaces in; never a paragraph line.
ATX_HEADING_RE = re.compile(r"^ {0,3}#{1,6}" + HEADING_END)
# An indented code line (CommonMark 4.4) unless it continues a paragraph.
INDENTED_CODE_RE = re.compile(r"^(?: {4}|\t)")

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

# A link reference definition (CommonMark 4.7) at the start of a paragraph's
# content: a link label (``[`` ... ``]``, at most 999 characters between, no
# unescaped bracket, at least one character other than a space, a tab or a
# line ending), a colon, optional spaces or tabs with up to one line ending, a
# link destination (``<...>`` without a line ending, or a nonempty run of
# characters other than ASCII control characters or spaces with balanced
# parentheses), an optional title (``"..."``, ``'...'`` or ``(...)``) after
# such spacing, and nothing but spaces or tabs to the end of its line.  The
# functions below follow commonmark.js's ``parseReference``.
LINK_LABEL_RE = re.compile(r"\[((?:[^\\\[\]]|\\.){0,999})\]", re.DOTALL)
LINK_DESTINATION_BRACES_RE = re.compile(r"<(?:[^<>\n\\]|\\.)*>")
LINK_TITLE_RE = re.compile(
    r"\"(?:\\.|[^\"\\])*\"" r"|'(?:\\.|[^'\\])*'" r"|\((?:\\.|[^()\\])*\)", re.DOTALL
)
# Spaces or tabs including up to one line ending (``spnl``), and the spaces or
# tabs that may follow a definition before the end of its line.
SPNL_RE = re.compile(r"[ \t]*(?:\n[ \t]*)?")
LINE_END_RE = re.compile(r"[ \t]*(?:\n|$)")
# The ASCII punctuation a backslash may escape (CommonMark 2.4).
ESCAPABLE = frozenset("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")

NO_PHASES_MESSAGE = "no phase headings"


def split_lines(text: str) -> list[str]:
    """The lines of ``text``, split at LF, CR and CRLF only (CommonMark 2.1).

    A final line ending produces no empty trailing line, as with
    ``str.splitlines()``; every other character, form feed and U+2028 included,
    stays inside its line.
    """
    lines = LINE_ENDING_RE.split(text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def html_block_end(line: str, in_paragraph: bool = False) -> tuple[str, ...] | None:
    """The end condition of the HTML block ``line`` opens, or None.

    The result is the tuple of strings one of which the closing line contains
    (kinds 1 to 5), or the empty tuple for a block that ends at the next blank
    line (kinds 6 and 7).  Checked only outside any open block.  With
    ``in_paragraph`` (the previous line is a paragraph line) a kind-7 tag line
    is paragraph text and opens nothing (CommonMark 4.6); kinds 1 to 6 may
    interrupt a paragraph.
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
    if in_paragraph:
        return None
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


def fence_opener(line: str) -> str | None:
    """The fence characters of a fence opener, or None.

    CommonMark 4.5: a backtick fence's info string may not contain a backtick;
    such a line is text.  A tilde fence's info string may.
    """
    match = FENCE_RE.match(line)
    if not match:
        return None
    fence, info = match.group(1), match.group(2)
    if fence[0] == "`" and "`" in info:
        return None
    return fence


def columns(spacing: str, column: int = 0) -> int:
    """The width in columns of ``spacing`` (spaces and tabs) starting at ``column``.

    CommonMark 2.2: a tab advances to the next multiple of ``TAB_WIDTH``, a
    space by one.
    """
    width = 0
    for char in spacing:
        if char == "\t":
            width += TAB_WIDTH - (column + width) % TAB_WIDTH
        else:
            width += 1
    return width


def marker_spacing(indent: str, marker: str, spacing: str) -> int:
    """The columns of the spacing after a list marker, measured from the marker's end."""
    return columns(spacing, len(indent) + len(marker))


def list_fence_opener(line: str, in_paragraph: bool = False) -> tuple[str, int] | None:
    """The fence characters and content indent of a fence opened inside a list item, or None.

    The content indent is the marker's indent plus its width plus the one to
    four columns of spaces or tabs that follow it (CommonMark 5.2); five or more
    columns make the fence indented code, not a fence.  The fence itself is
    checked as ``fence_opener`` checks a top-level one.  With ``in_paragraph``
    (the previous line is a paragraph line) only a marker that may interrupt a
    paragraph opens the item (``marker_interrupts_paragraph``): holding a fence
    does not let ``2. ```` interrupt where ``2. note`` may not, so the line is
    paragraph text and no fence opens.
    """
    match = LIST_FENCE_RE.match(line)
    if not match:
        return None
    indent, marker, spacing, fence, info = match.groups()
    if fence[0] == "`" and "`" in info:
        return None
    if in_paragraph and not marker_interrupts_paragraph(marker):
        return None
    width = marker_spacing(indent, marker, spacing)
    if width > MAX_MARKER_SPACING:
        return None
    return fence, len(indent) + len(marker) + width


def marker_interrupts_paragraph(marker: str) -> bool:
    """Whether a list marker carrying text may interrupt a paragraph (CommonMark 5.2).

    A bullet (``-``, ``+``, ``*``) may; an ordered marker (``1.``, ``1)``) may
    only when its number is 1, so ``2.`` and ``5)`` continue the paragraph
    they follow.  ``01.`` has the number 1 and may.  A bare marker never may,
    whatever its shape; ``list_item_indent`` judges that case itself.
    """
    if not marker[0].isdigit():
        return True
    return int(marker[:-1]) == INTERRUPTING_START


def list_item_indent(line: str, in_paragraph: bool = False) -> int | None:
    """The content indent of the list item ``line`` starts, or None.

    ``line`` is read relative to the enclosing item's content indent.  The
    content indent is the marker's indent plus its width plus the columns of
    the spaces or tabs that follow it (CommonMark 5.2, tabs as in ``columns``)
    when that spacing is one to four columns wide; for five or more columns
    (the text is indented code) and for a marker alone on its line (an item
    that begins with a blank line) it is the marker's indent plus its width
    plus one.  A thematic break (``- - -``) is not a marker line.  With
    ``in_paragraph`` (the previous line is a paragraph line of the plan, of a
    list item or of a block quote) only a marker that may interrupt a
    paragraph opens an item (``marker_interrupts_paragraph``: a bullet or a
    ``1.`` marker, with text); an ordered marker with another number and a
    bare marker are paragraph text, since neither can interrupt a paragraph.
    """
    if THEMATIC_BREAK_RE.match(line):
        return None
    match = LIST_ITEM_RE.match(line)
    if match:
        indent, marker, spacing = match.groups()
        if in_paragraph and not marker_interrupts_paragraph(marker):
            return None
        width = marker_spacing(indent, marker, spacing)
        if width > MAX_MARKER_SPACING:
            width = 1
        return len(indent) + len(marker) + width
    if in_paragraph:
        return None
    match = BARE_LIST_MARKER_RE.match(line)
    if not match:
        return None
    indent, marker = match.groups()
    return len(indent) + len(marker) + 1


def list_item_paragraph(line: str) -> bool:
    """Whether the marker line ``line`` opens the item's paragraph.

    It does when the marker carries text one to four columns after it and that
    text is a paragraph line; a bare marker (the item begins with a blank
    line) and a marker whose text sits five or more columns past it (indented
    code) leave no paragraph open, and so does a marker whose text is an ATX
    heading (``- ## What``), a thematic break or an HTML block start: the item
    holds that block, no paragraph is open after it (CommonMark 5.2), so a
    following line is no lazy continuation and a kind-7 tag there opens a block.
    """
    match = LIST_ITEM_RE.match(line)
    if not match:
        return False
    indent, marker, spacing = match.groups()
    if marker_spacing(indent, marker, spacing) > MAX_MARKER_SPACING:
        return False
    text = line[match.end() - 1:]
    return is_paragraph_line(text, after_paragraph=False) and html_block_end(text) is None


def is_lazy_continuation(line: str, container: str) -> bool:
    """Whether ``line`` continues the open paragraph of ``container`` lazily.

    CommonMark 5.1 and 5.2: a line that would be paragraph continuation text
    continues the paragraph of the innermost open block quote (``"quote"``) or
    list item (``"item"``) even without the quote marker or the item's indent,
    and belongs to that container.  Nothing that starts a block is such text:
    not a blank line, an ATX heading, a thematic break, a fence opener, a
    block-quote line, a list item's marker line that may interrupt a paragraph
    or an HTML block start (a kind-7 tag cannot interrupt a paragraph and so
    is text, CommonMark 4.6).  A marker line that may not interrupt a
    paragraph (a bare marker, an empty item; an ordered marker whose number is
    not 1, ``2. x``; see ``marker_interrupts_paragraph``) is text after a block
    quote's line; after a list item's line it is a sibling item and starts a
    new container, since it fails the item's indent, not its paragraph.
    """
    if BLANK_LINE_RE.match(line) or ATX_HEADING_RE.match(line) or THEMATIC_BREAK_RE.match(line):
        return False
    if fence_opener(line) is not None or BLOCK_QUOTE_RE.match(line):
        return False
    if html_block_end(line, in_paragraph=True) is not None:
        return False
    if list_item_indent(line) is not None:
        return container == "quote" and list_item_indent(line, in_paragraph=True) is None
    return True


def block_quote_paragraph(line: str, after_paragraph: bool) -> bool:
    """Whether the block-quote line ``line`` leaves the quote's paragraph open.

    The quote's content is the line past its ``>`` markers, each with one
    optional following space.  The paragraph is open after a paragraph line
    there or a list item's marker line with text; it is not open after a blank
    remainder, an ATX heading, a thematic break, a fence opener, an HTML block
    start, a bare list marker or, with ``after_paragraph`` (the previous line
    left this quote's paragraph open), a setext underline.  With
    ``after_paragraph`` a marker line that may not interrupt a paragraph
    (``2. x``, a bare marker) is paragraph text and leaves the paragraph open.
    Lines without a ``>`` that follow an open paragraph continue it lazily
    (CommonMark 5.1).
    """
    inner = line
    while (match := BLOCK_QUOTE_RE.match(inner)) is not None:
        inner = inner[match.end():]
        if inner.startswith(" "):
            inner = inner[1:]
    if BLANK_LINE_RE.match(inner) or fence_opener(inner) is not None:
        return False
    if html_block_end(inner, in_paragraph=after_paragraph) is not None:
        return False
    if after_paragraph and SETEXT_UNDERLINE_RE.match(inner):
        return False
    if list_item_indent(inner, in_paragraph=after_paragraph) is not None:
        return list_item_paragraph(inner)
    return is_paragraph_line(inner, after_paragraph)


def leading_columns(line: str) -> int:
    """The columns of indentation ``line`` starts with (spaces and tabs, as ``columns``)."""
    end = 0
    while end < len(line) and line[end] in " \t":
        end += 1
    return columns(line[:end])


def strip_columns(line: str, count: int) -> str:
    """``line`` with ``count`` columns of its indentation removed.

    A tab that reaches past ``count`` is replaced by the spaces left over (its
    partial expansion, CommonMark 2.2); a line indented less than ``count``
    columns loses all of its indentation.
    """
    column = 0
    end = 0
    while column < count and end < len(line) and line[end] in " \t":
        column += TAB_WIDTH - column % TAB_WIDTH if line[end] == "\t" else 1
        end += 1
    return " " * max(column - count, 0) + line[end:]


def closes_fence(line: str, opener: str) -> bool:
    """Whether ``line`` is a closing fence for a block opened by ``opener``."""
    match = CLOSING_FENCE_RE.match(line)
    return bool(match and match.group(1)[0] == opener[0] and len(match.group(1)) >= len(opener))


def is_paragraph_line(line: str, after_paragraph: bool) -> bool:
    """Whether a kept line outside any block is a paragraph line.

    Not blank, not an ATX heading, not a thematic break, and not an indented
    code line, which is a line indented four or more spaces that does not
    continue a paragraph (``after_paragraph``).  Fence lines, setext underlines
    and HTML block lines never reach this test.
    """
    if BLANK_LINE_RE.match(line) or ATX_HEADING_RE.match(line) or THEMATIC_BREAK_RE.match(line):
        return False
    if INDENTED_CODE_RE.match(line) and not after_paragraph:
        return False
    return True


def link_destination_end(text: str, pos: int) -> int | None:
    """Where the link destination starting at ``text[pos]`` ends, or None (CommonMark 4.7).

    ``<...>`` holds no line ending or unescaped ``<`` or ``>``; a bare
    destination is nonempty, holds no ASCII control character or space and its
    parentheses balance, a backslash escaping the punctuation after it.
    """
    if text.startswith("<", pos):
        match = LINK_DESTINATION_BRACES_RE.match(text, pos)
        return match.end() if match else None
    start = pos
    depth = 0
    while pos < len(text):
        char = text[pos]
        if char == "\\" and pos + 1 < len(text) and text[pos + 1] in ESCAPABLE:
            pos += 2
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            if depth == 0:
                break
            depth -= 1
        elif ord(char) <= 0x20 or ord(char) == 0x7F:
            break
        pos += 1
    if pos == start or depth != 0:
        return None
    return pos


def link_reference_definition_end(text: str) -> int | None:
    """The length of the link reference definition ``text`` begins with, or None.

    ``text`` is a paragraph's content, its lines joined by LF.  The definition
    is label, colon, destination, an optional title and the end of its line;
    a title that is not followed by the end of its line is discarded and the
    definition ends at the destination's line instead (commonmark.js).  The
    length always ends at a line boundary: after a LF or at the end of ``text``.
    """
    match = LINK_LABEL_RE.match(text)
    if not match or not match.group(1).strip(" \t\n"):
        return None
    pos = match.end()
    if not text.startswith(":", pos):
        return None
    pos = SPNL_RE.match(text, pos + 1).end()
    before_title = link_destination_end(text, pos)
    if before_title is None:
        return None
    pos = SPNL_RE.match(text, before_title).end()
    if pos != before_title:
        title = LINK_TITLE_RE.match(text, pos)
        if title is not None:
            end = LINE_END_RE.match(text, title.end())
            if end is not None:
                return end.end()
    end = LINE_END_RE.match(text, before_title)
    return end.end() if end is not None else None


def link_definition_lines(lines: list[str]) -> int:
    """How many leading lines of the paragraph ``lines`` are link reference definitions.

    CommonMark 4.7: definitions are parsed off the front of a paragraph's
    content (its lines with their leading spaces and tabs removed, joined by
    LF) once the paragraph closes, one after another; they cannot interrupt a
    paragraph, so none begins past the first line that is not one.  A
    definition consumes whole lines (``link_reference_definition_end``), so
    the count is in lines.
    """
    content = "\n".join(line.lstrip(" \t") for line in lines)
    consumed = 0
    while content.startswith("["):
        end = link_reference_definition_end(content)
        if end is None:
            break
        if end >= len(content):
            return len(lines)
        consumed += content[:end].count("\n")
        content = content[end:]
    return consumed


def unfenced_lines(lines: list[str]) -> list[str]:
    """The lines outside fenced code blocks and HTML blocks, setext headings made ATX.

    The fence lines and an HTML block's opening and closing lines are dropped
    with the block.  CommonMark 4.5: an open code block closes only on a fence
    of the same character, at least as long as the opener, carrying nothing but
    spaces or tabs after it.  CommonMark 5.2: a list item is open from its
    marker line until the first non-blank line indented less than its content
    indent; a fence opener at that indent (plus at most three spaces), on the
    marker line or a continuation line, opens a block inside the item that
    closes on such a fence indented the same way, or ends at the first non-blank
    line indented less, which is read normally.  CommonMark 4.6: an HTML block
    of kinds 1 to 5 closes at the first line, the opening line included, that
    contains its end marker; one of kinds 6 and 7 closes at the next blank line,
    which is kept; a kind-7 block does not start after a paragraph line.
    CommonMark 4.3: a paragraph (every consecutive paragraph line) followed by a
    setext underline is replaced by one ATX heading of the same level whose text
    is the paragraph's lines stripped and joined by a single space, and the
    underline is dropped.  Any other line inside a block is content; a block
    left open runs to the end.

    CommonMark 5.1 and 5.2: a list item's marker line (with text, or a bare
    marker) and every line inside the item (blank, or indented at least its
    content indent, indent measured in columns) are the item's content and are
    dropped; they are read only for fences, nested marker lines and the
    paragraph they leave open.  An item opened by a bare marker ends at a blank
    line directly after the marker (it may begin with at most one blank line),
    and the lines below are read normally.  A marker
    line or a block-quote line ends the paragraph above it.  While the
    container's own paragraph is open, a line that is paragraph continuation
    text continues it lazily, whatever its indent, and is the container's: it
    is dropped too, and no setext underline closes that paragraph.  The
    container's paragraph ends at a blank line, a heading, a fence, a thematic
    break or an HTML block start; a less-indented line after that ends the item
    and is read normally.
    """
    kept: list[str] = []
    opener: str | None = None
    list_fence: tuple[str, int] | None = None
    html_end: tuple[str, ...] | None = None
    # Content indents of the open list items, the innermost last.
    items: list[int] = []
    # Whether the innermost open item was opened by a bare marker and has had no
    # content line yet: a blank line then ends it (CommonMark 5.2, an item may
    # begin with at most one blank line).
    empty_item = False
    # Index in ``kept`` of the first line of the plan's open paragraph, which a
    # setext underline may close; None when no paragraph of the plan is open.
    paragraph_start: int | None = None
    # The container whose paragraph the previous line left open: "item" for the
    # innermost open list item, "quote" for a block quote; None when no
    # container's paragraph is open.  A lazy continuation line belongs to it.
    container: str | None = None

    def end_paragraph() -> None:
        """Close the plan's open paragraph, dropping the link reference definitions it begins with.

        CommonMark 4.7: definitions are parsed off the front of the paragraph
        once it closes; their lines are not the plan's text, so a
        ``Validation:`` line inside a multi-line label is no Validation line.
        """
        nonlocal paragraph_start
        if paragraph_start is not None:
            del kept[paragraph_start:paragraph_start + link_definition_lines(kept[paragraph_start:])]
            paragraph_start = None

    for line in lines:
        if html_end is not None:
            if html_block_closes(line, html_end):
                if html_end == ():
                    kept.append(line)  # the blank line is not part of the block
                html_end = None
            continue
        if opener is not None:
            if closes_fence(line, opener):
                opener = None
            continue
        if list_fence is not None:
            fence, indent = list_fence
            if BLANK_LINE_RE.match(line):
                continue
            if leading_columns(line) < indent:
                list_fence = None  # the list item ended; this line is read normally
            else:
                if closes_fence(strip_columns(line, indent), fence):
                    list_fence = None
                continue
        blank = BLANK_LINE_RE.match(line) is not None
        if not blank:
            # Any non-blank line gives an open item content or ends it; a
            # marker line below sets the flag again for the item it opens.
            empty_item = False
        if items and not blank and leading_columns(line) < items[-1]:
            # A non-blank line indented less than an item's content indent ends
            # it, unless it continues the open container paragraph lazily: then
            # it is the item's content and the item stays open.
            if container is not None and is_lazy_continuation(line, container):
                continue
            lead = leading_columns(line)
            while items and lead < items[-1]:
                items.pop()
        # The line relative to the innermost open item's content indent; at the
        # top level it is the line itself.
        base = items[-1] if items else 0
        relative = strip_columns(line, base) if base else line
        fence = fence_opener(relative)
        if fence is not None:
            if base:
                list_fence = (fence, base)  # a fence on a continuation line of the item
            else:
                opener = fence
            end_paragraph()
            container = None
            continue
        # A marker line holding a fence interrupts a paragraph only as the same
        # marker with text would (CommonMark 5.2): after a paragraph line of an
        # open item or quote, or of the plan, ``2. ```` is paragraph text, as the
        # marker tests below judge ``2. note``; after a list item's line at the
        # top level it is a sibling item.
        if items:
            marker_in_paragraph = container is not None
        else:
            marker_in_paragraph = paragraph_start is not None or container == "quote"
        marker_fence = list_fence_opener(relative, in_paragraph=marker_in_paragraph)
        if marker_fence is not None:
            fence, indent = marker_fence
            list_fence = (fence, base + indent)
            items.append(base + indent)
            end_paragraph()
            container = None
            continue
        if items:
            # Inside an open list item: the line is the item's content, read
            # only for a nested marker line and for the paragraph it leaves open.
            if blank:
                container = None
                if empty_item:
                    # The item began with this blank line and holds nothing
                    # else: it ends here (CommonMark 5.2).
                    items.pop()
                    empty_item = False
            else:
                # After the container's paragraph line only a marker that may
                # interrupt a paragraph opens a nested item; ``2. x`` and a
                # bare marker are the paragraph's text.
                indent = list_item_indent(relative, in_paragraph=container is not None)
                if indent is not None:
                    items.append(base + indent)
                    empty_item = BARE_LIST_MARKER_RE.match(relative) is not None
                    container = "item" if list_item_paragraph(relative) else None
                elif BLOCK_QUOTE_RE.match(relative):
                    open_ = block_quote_paragraph(relative, after_paragraph=container == "quote")
                    container = "quote" if open_ else None
                elif is_paragraph_line(relative, after_paragraph=container is not None):
                    container = "item"
                else:
                    container = None
            continue
        in_paragraph = paragraph_start is not None or container is not None
        if container is not None and is_lazy_continuation(line, container):
            continue  # the block quote's paragraph goes on; the line is not the plan's
        if paragraph_start is not None and SETEXT_UNDERLINE_RE.match(line):
            # The paragraph's leading link reference definitions are no heading
            # text (CommonMark 4.7); a paragraph of definitions alone makes no
            # heading, and its underline is then a thematic break (``---``) or
            # the paragraph's text (``===``, ``-``), which stays open.
            del kept[paragraph_start:paragraph_start + link_definition_lines(kept[paragraph_start:])]
            if len(kept) == paragraph_start:
                if THEMATIC_BREAK_RE.match(line):
                    paragraph_start = None
                kept.append(line)
                container = None
                continue
            level = 1 if line.lstrip(" ").startswith("=") else 2
            text = " ".join(kept_line.strip() for kept_line in kept[paragraph_start:])
            del kept[paragraph_start:]
            kept.append("#" * level + " " + text)
            paragraph_start, container = None, None
            continue
        end = html_block_end(line, in_paragraph=in_paragraph)
        if end is not None:
            if end == () or not html_block_closes(line, end):
                html_end = end
            end_paragraph()
            container = None
            continue
        # After a paragraph line of the plan or of a block quote only a bullet
        # or a ``1.`` marker with text opens an item; a bare marker or ``2. x``
        # is text (neither can interrupt a paragraph).  After a list item's
        # line every marker is a sibling item.
        indent = list_item_indent(line, in_paragraph=paragraph_start is not None or container == "quote")
        if indent is not None:
            # A marker line opens an item and ends the paragraph above it; the
            # item's own paragraph, if the marker carries text, is open but no
            # underline in the plan closes it.
            items.append(indent)
            end_paragraph()
            empty_item = BARE_LIST_MARKER_RE.match(line) is not None
            container = "item" if list_item_paragraph(line) else None
            continue
        if BLOCK_QUOTE_RE.match(line):
            end_paragraph()
            kept.append(line)
            open_ = block_quote_paragraph(line, after_paragraph=container == "quote")
            container = "quote" if open_ else None
        elif is_paragraph_line(line, after_paragraph=in_paragraph):
            kept.append(line)
            if paragraph_start is None:
                paragraph_start = len(kept) - 1
            container = None
        else:
            end_paragraph()
            kept.append(line)
            container = None
    end_paragraph()
    return kept


def continues_word(rest: str) -> bool:
    """Whether ``rest`` continues the word before it, with no boundary at its start.

    Empty text ends the word.  A letter or digit continues it (``## Open
    itemsXYZ``), and so does a character that ends no line here (a form feed,
    ``NON_LINE_ENDINGS``): ``## What`` FF ``## Done criteria`` is one heading
    whose name continues ``What``, not a What heading.  Any other character is
    a boundary.
    """
    return rest != "" and (rest[0].isalnum() or rest[0] in NON_LINE_ENDINGS)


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
    return not continues_word(rest)


def heading_name(content: str) -> str:
    """The name an ATX heading's raw ``content`` gives (CommonMark 4.2).

    The content is stripped of spaces and tabs only, and of the optional
    closing sequence of ``#``s before them.  Every other character is text of
    the name: ``## What`` FF names ``What`` FF, which is not ``What``, where
    ``str.strip()`` would have cut the form feed away.
    """
    name = content.strip(" \t")
    return CLOSING_SEQUENCE_RE.sub("", name, count=1).strip(" \t")


def phase_heading_text(line: str) -> str:
    """The text of a phase heading line, without indent or marker."""
    return heading_name(PHASE_MARKER_RE.sub("", heading_line(line), count=1))


def is_section_heading(line: str) -> bool:
    """Whether a line is a level-2 heading, indented at most three spaces."""
    return SECTION_RE.match(heading_line(line)) is not None


def section_name(line: str) -> str:
    """The name of a ``## `` heading line, without indent, marker or leading number."""
    return heading_name(SECTION_NAME_RE.sub("", heading_line(line), count=1))


def satisfies(name: str, required: str) -> bool:
    """Whether a heading name is ``required`` or continues it past a word boundary."""
    folded = name.casefold()
    wanted = required.casefold()
    if not folded.startswith(wanted):
        return False
    rest = folded[len(wanted):]
    return not continues_word(rest)


def missing_sections(lines: list[str]) -> list[str]:
    names = [section_name(line) for line in lines if is_section_heading(line)]
    return [
        required
        for required in REQUIRED_SECTIONS
        if not any(satisfies(name, required) for name in names)
    ]


def phases_section(lines: list[str]) -> list[str]:
    """The lines of the Phases section, where alone a phase heading counts.

    The section runs from the first level-2 heading that satisfies ``Phases``
    to the next level-2 heading (ATX, or a setext heading already made ATX) or
    the end of the plan; when the plan holds two ``## Phases`` headings the
    first one's section is the Phases section.  A plan without the heading has
    an empty Phases section.
    """
    start: int | None = None
    for index, line in enumerate(lines):
        if not is_section_heading(line):
            continue
        if start is not None:
            return lines[start:index]
        if satisfies(section_name(line), "Phases"):
            start = index + 1
    return [] if start is None else lines[start:]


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
    lines = unfenced_lines(split_lines(text))
    messages = [f"missing section: {name}" for name in missing_sections(lines)]
    # A ``### Phase`` heading counts, and is asked for its Validation line,
    # only inside the Phases section; elsewhere it is that section's text.
    phases = phases_section(lines)
    if not has_phase_heading(phases):
        messages.append(NO_PHASES_MESSAGE)
    messages.extend(
        f"{heading}: no Validation line" for heading in phases_without_validation(phases)
    )
    return messages


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, metavar="PLAN")
    return parser


def is_special_file(path: Path) -> bool:
    """Whether ``path``, symlinks followed, exists and is neither a regular file nor a directory.

    Checked before PLAN is opened: a FIFO with no writer would block the open
    forever.  A path that cannot be stat'ed (absent, a dangling symlink, a
    symlink loop) is not special; reading it fails with the could-not-read
    message.  A directory is not special either and fails the same way.
    """
    try:
        mode = os.stat(path).st_mode
    except OSError:
        return False
    return not (stat.S_ISREG(mode) or stat.S_ISDIR(mode))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if is_special_file(args.plan):
        print(f"{args.plan}: not a regular file", file=sys.stderr)
        return 2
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
