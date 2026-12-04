"""The one form a prompt has (docs/specs/chatgpt-images.md item 10).

ask.py checks the trimmed prompt with form_refusal() before any instance is
touched, and agent.py with the same call before it starts a background send.
No option turns the check off.
"""
import re

HEADINGS = ("## Request", "## Background", "## Current state",
            "## Constraints", "## Options", "## Unknowns", "## Questions")

_ATX = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
_UNDERLINE = re.compile(r" {0,3}(?:=+|-+)[ \t]*$")
_FENCE = re.compile(r"(`{3,}(?=[^`]*$)|~{3,})")
_LIST_ITEM = re.compile(r"( {0,3})(?:[-+*]|\d{1,9}[.)])(?:[ \t]+|$)")
_MARKER = re.compile(r"(?:[-+*]|\d{1,9}[.)]) +")
_BREAK = re.compile(r" {0,3}([*_-])[ \t]*(?:\1[ \t]*){2,}$")
# Lines that start another block, so an underline below them heads nothing.
_OTHER_BLOCK = re.compile(r" {0,3}[>|]")


def lines_of(text):
    """(line, fenced, nested) for each line of Markdown `text`.

    `fenced` is True for a fenced code block's lines, its fences among them;
    `nested` for a line inside a list item, which is no top-level block.
    """
    fence = None
    item = None          # the open list item's content indent
    blank = False
    for line in re.split(r"\r\n|\r|\n", text):
        shape = line.expandtabs(4)
        stripped = shape.strip()
        indent = len(shape) - len(shape.lstrip(" "))
        if fence:
            mark, length, column = fence
            if column is None or not stripped or indent >= column:
                if ((column is not None or indent <= 3)
                        and len(stripped) >= length and set(stripped) == {mark}):
                    fence, blank = None, True
                yield line, True, column is not None
                continue
            # The list item that holds the block ended, and the block with it.
            fence, blank = None, True
        if not stripped:
            blank = True
            yield line, False, False
            continue
        match = None if _BREAK.match(shape) else _LIST_ITEM.match(shape)
        if item is not None and indent >= item:
            nested = True
        elif match:
            item = len(match.group(0))
            nested = True
        else:
            # A line left of the item's content ends the list after a blank
            # line or when it opens a block of its own; otherwise it is the
            # item's lazy continuation.
            if item is not None and (blank or _ATX.match(shape) or _BREAK.match(shape)
                                     or _FENCE.match(stripped)
                                     or stripped.startswith(">")):
                item = None
            nested = item is not None
        blank = False
        column = indent
        if nested:
            # A fence may stand right after the markers that open its items.
            column = item
            while marker := _MARKER.match(shape, indent):
                indent = column = marker.end()
        opening = _FENCE.match(shape[indent:]) if indent <= 3 or nested else None
        if opening:
            fence = (opening.group(1)[0], len(opening.group(1)),
                     column if nested else None)
        yield line, bool(opening), nested


def _headings(prompt):
    """[(line index, heading as written)] of the top-level headings, and the
    lines."""
    lines = list(lines_of(prompt))
    found = []
    paragraph = None     # first line index of the open top-level paragraph
    quoted = False       # a block quote's paragraph may go on without its mark
    for index, (line, fenced, nested) in enumerate(lines):
        if fenced or nested or not line.strip():
            paragraph, quoted = None, False
            continue
        if quoted and not (_ATX.match(line) or _OTHER_BLOCK.match(line)
                           or _BREAK.match(line)):
            continue
        quoted = line.lstrip(" ").startswith(">")
        if _ATX.match(line):
            found.append((index, line.strip()))
            paragraph = None
        elif _UNDERLINE.match(line) and paragraph is not None:
            title = " ".join(text.strip() for text, _f, _n in lines[paragraph:index])
            found.append((paragraph, f"{title} (underlined)"))
            paragraph = None
        elif _OTHER_BLOCK.match(line) or _BREAK.match(line) or (
                paragraph is None and line.expandtabs(4).startswith("    ")):
            paragraph = None
        elif paragraph is None:
            paragraph = index
    return sorted(found), lines


def _in_order(names):
    """The headings of `names` outside a longest run already in HEADINGS'
    order."""
    best = []
    for name in names:
        rank = HEADINGS.index(name)
        longest = max((run for run in best if HEADINGS.index(run[-1]) < rank),
                      key=len, default=[])
        best.append(longest + [name])
    kept = max(best, key=len, default=[])
    return [name for name in names if name not in kept]


def form_refusal(prompt):
    """Why `prompt` is not in the one form, naming each heading that is
    missing, added, repeated, out of order or empty; or None."""
    found, lines = _headings(prompt)
    named = [(index, title) for index, title in found if title in HEADINGS]
    first = []
    for _index, title in named:
        if title not in first:
            first.append(title)
    problems = {
        "missing": [name for name in HEADINGS if name not in first],
        "added": [title[:80] for _index, title in found if title not in HEADINGS],
        "repeated": [name for name in first
                     if sum(title == name for _i, title in named) > 1],
        "out of order": _in_order(first),
        "empty": [],
    }
    if "## Request" in first and (named[0][1] != "## Request" or named[0][0] != 0):
        if "## Request" not in problems["out of order"]:
            problems["out of order"].append("## Request")
    ends = [index for index, _title in found] + [len(lines)]
    for index, title in named:
        end = min(e for e in ends if e > index)
        if not any(line.strip() for line, _f, _n in lines[index + 1:end]):
            if title not in problems["empty"]:
                problems["empty"].append(title)
    said = [f"{kind}: {', '.join(names)}" for kind, names in problems.items() if names]
    if not said:
        return None
    return ("the prompt is not in the seven-heading form ("
            + "; ".join(said) + "); the headings are, in order, "
            + ", ".join(HEADINGS) + ", `## Request` first")
