#!/usr/bin/env python3
"""Parse and validate the seat catalogue in reference/seats.md.

The catalogue is one markdown file read two ways. A reading agent picks seats
from the prose; this module reads the ```seat fence beside each heading. One
source, so the prose and the machine view cannot drift apart.

`withhold` is required and may not be empty. A seat with nothing withheld is
the org-chart-cosplay failure the design names: a title with no scope. The
check is here rather than in a reviewer's head because a catalogue grows by
copy-paste and the empty field is exactly what copy-paste produces.
"""

import argparse
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass

import runtimes

GROUPS = ("independence", "breadth", "evidence", "gap", "corroboration", "build")
# A seat's runtime is what its catalogue entry names, and what the names are
# is the runtime table's to say ── including why each row exists, which used
# to be a paragraph here. Reading it costs nothing: runtimes.py names its
# launchers rather than importing them, so validating a catalogue does not
# pull four CLI adapters into the process.
#
# An entry names a role (`default`, `contrast`) rather than a runtime, and
# omitting the key means `default`. A role is resolved per run, before
# dispatch; this module only accepts it as a spelling, because which runtime
# it comes out as depends on the environment and the catalogue must read the
# same everywhere.
RUNTIMES = runtimes.NAMES
PERMISSIONS = ("read", "write")
# Abstract capability vocabulary. Each launcher maps these to its own CLI
# tool names; the catalogue never names a CLI's tools directly. Deliberately
# not one product's vocabulary: no two of the CLIs spell a tool alike.
TOOLS = ("read", "grep", "list", "shell", "edit", "web")
REQUIRED = ("id", "group", "permission", "tools", "withhold")

# Which of those tools let a seat open a file in the audited tree. A seat with
# none of them cannot read the plan, so nothing that assumes it can -- a plan
# diff, "re-read what the diff touches", "read the CURRENT plan file" -- is a
# coherent thing to send it. `outside` and `external` are the rows this names.
TREE_REACHING_TOOLS = frozenset({"read", "grep", "shell"})


def reaches_tree(seat) -> bool:
    """True if this seat's catalogue tools can open a file in the tree."""
    return bool(set(seat.tools) & TREE_REACHING_TOOLS)

# Seat ids are filenames, CLI tokens, and JSON keys. Conservative safe set:
# lowercase ASCII letters, digits, and hyphen; not starting with a hyphen;
# length 1..64. Sanitising at one write site would leave the other uses open.
_SEAT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_SEAT_ID_MAX = 64

DEFAULT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "reference", "seats.md",
)

# Exact column-0 opener and the body up to a line that begins with ```.
# Near-miss openers (indent, format prefix, trailing text) are rejected by
# _reject_near_miss_openers rather than by counting.
_FENCE = re.compile(r"^```seat[ \t]*\n(.*?)^```", re.M | re.S)

# Unicode categories treated as empty in a token or as ignorable prefix on an
# opener line: space separators, line/paragraph separators, format, control.
_EMPTY_CATS = frozenset(("Zs", "Zl", "Zp", "Cf", "Cc"))


@dataclass(frozen=True)
class Seat:
    id: str
    group: str
    runtime: str
    permission: str
    tools: tuple
    withhold: tuple
    # What the seat is handed (findings, scar-dict, domain-pack, scratchpad).
    # Optional; absent means nothing extra. Never enforced by a launcher --
    # read by whoever writes the brief. No sentinel for "none": an absent key
    # is the honest representation (same reason withhold lost its "none").
    material: tuple = ()


def _normalize(text):
    # Strip every leading BOM. Normalise CRLF to LF only; do not rewrite bare CR.
    # A bare CR inside a value must stay inside the value. CR-only (classic Mac)
    # files then fail loudly, which is preferred over silently breaking a value:
    # CRLF is the case that actually occurs, and nothing in this repo produces
    # CR-only line endings. Do not "fix" bare-CR rewriting back in.
    while text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n")


def _is_empty_chars(s):
    """True if s is empty or every character is whitespace/format/control."""
    if not s:
        return True
    return all(unicodedata.category(ch) in _EMPTY_CATS for ch in s)


def _lstrip_opener_prefix(line):
    """Drop leading whitespace and format/control chars for opener detection."""
    i = 0
    while i < len(line) and unicodedata.category(line[i]) in _EMPTY_CATS:
        i += 1
    return line[i:]


def _looks_like_seat_opener(line):
    """True if the line starts with ```seat after ignorable leading characters."""
    return _lstrip_opener_prefix(line).startswith("```seat")


def _fields(block, index):
    """Return the key/value pairs in one seat fence, values unsplit.

    Split on LF only. str.splitlines() also breaks on bare CR, which would
    treat a CR inside a value as a line boundary (see _normalize).
    """
    out = {}
    for line in block.split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"seat fence line is not key: value -- {line!r}")
        key, _, value = line.partition(":")
        key = key.strip()
        if key in out:
            where = out.get("id") or f"fence #{index + 1}"
            raise ValueError(f"seat {where}: repeated key {key!r}")
        out[key] = value.strip()
    return out


def _split(value):
    parts = []
    for p in value.split(","):
        token = p.strip()
        if _is_empty_chars(token):
            continue
        parts.append(token)
    return tuple(parts)


def _check_seat_id(seat_id, where):
    """Raise if seat_id is not safe as a filename / CLI token / JSON key."""
    if not isinstance(seat_id, str) or not _SEAT_ID.fullmatch(seat_id):
        raise ValueError(
            f"seat {where}: id {seat_id!r} is not a safe seat id "
            f"(lowercase ASCII letters, digits, hyphen; not starting with "
            f"hyphen; length 1..{_SEAT_ID_MAX})"
        )


def _seat_from_fields(rec, index):
    where = rec.get("id") or f"fence #{index + 1}"
    for key in REQUIRED:
        if key not in rec:
            raise ValueError(f"seat {where}: missing required key {key!r}")
        if _is_empty_chars(rec[key]):
            raise ValueError(f"seat {where}: key {key!r} is empty")
    _check_seat_id(rec["id"], where)
    if rec["group"] not in GROUPS:
        raise ValueError(
            f"seat {where}: unknown group {rec['group']!r} "
            f"(one of {', '.join(GROUPS)})"
        )
    runtime = rec.get("runtime", runtimes.DEFAULT_ROLE)
    if _is_empty_chars(runtime):
        raise ValueError(f"seat {where}: key 'runtime' is empty")
    if runtime not in RUNTIMES + runtimes.ROLES:
        raise ValueError(
            f"seat {where}: unknown runtime {runtime!r} "
            f"(one of {', '.join(RUNTIMES + runtimes.ROLES)})"
        )
    if rec["permission"] not in PERMISSIONS:
        raise ValueError(
            f"seat {where}: unknown permission {rec['permission']!r} "
            f"(one of {', '.join(PERMISSIONS)})"
        )
    tools = _split(rec["tools"])
    withhold = _split(rec["withhold"])
    for key, tokens in (("tools", tools), ("withhold", withhold)):
        if not tokens:
            raise ValueError(
                f"seat {where}: key {key!r} produced no tokens after splitting"
            )
    for token in tools:
        if token not in TOOLS:
            raise ValueError(
                f"seat {where}: unknown tools token {token!r} "
                f"(one of {', '.join(TOOLS)})"
            )
    material = ()
    if "material" in rec:
        if _is_empty_chars(rec["material"]):
            raise ValueError(f"seat {where}: key 'material' is empty")
        material = _split(rec["material"])
        if not material:
            raise ValueError(
                f"seat {where}: key 'material' produced no tokens after splitting"
            )
    return Seat(
        id=rec["id"],
        group=rec["group"],
        runtime=runtime,
        permission=rec["permission"],
        tools=tools,
        withhold=withhold,
        material=material,
    )


def _opener_line_numbers(text, matches):
    """Line numbers (1-based) of the exact openers that produced each match."""
    lines = set()
    for m in matches:
        lines.add(text.count("\n", 0, m.start()) + 1)
    return lines


def _reject_near_miss_openers(text, matched_opener_lines):
    """Raise if any line looks like a seat opener but did not open a block.

    Counting exact openers against matched fences cannot see a near-miss:
    trailing text, a format-character prefix, or indentation make the line
    invisible to both counters, so a seat vanishes with no error. This walk
    names the offending line so the author can find it.
    """
    # Split on LF only so a bare CR inside a value is not a line boundary.
    for lineno, line in enumerate(text.split("\n"), 1):
        if not _looks_like_seat_opener(line):
            continue
        if lineno not in matched_opener_lines:
            raise ValueError(
                f"line {lineno}: seat opener did not open a well-formed seat block"
            )


def parse(text):
    """Return the seats in catalogue text, in file order.

    Normalises every leading UTF-8 BOM and CRLF to LF before matching. Bare CR
    is not rewritten (it stays inside values). Raises ValueError naming the
    offending seat, or naming the line of a fence problem: an unclosed fence,
    a ```seat line used as a closer, or any near-miss opener (trailing text,
    format-character prefix, indentation). Never returns a partial list: a
    catalogue that half-parses would silently drop a seat the caller asked for,
    which reads as "that seat found nothing". An empty or prose-only text
    returns an empty list; load() rejects a file with no seats.
    """
    text = _normalize(text)
    matches = list(_FENCE.finditer(text))
    matched_openers = _opener_line_numbers(text, matches)
    _reject_near_miss_openers(text, matched_openers)
    seats = []
    seen = {}
    for index, match in enumerate(matches):
        seat = _seat_from_fields(_fields(match.group(1), index), index)
        if seat.id in seen:
            raise ValueError(
                f"seat {seat.id}: duplicate id (first at fence #{seen[seat.id] + 1})"
            )
        seen[seat.id] = index
        seats.append(seat)
    return seats


def load(path=DEFAULT_PATH):
    """Read a catalogue file and return its seats.

    A file is a catalogue; a catalogue with no seats is malformed, so this
    raises ValueError rather than returning []. parse() stays pure over
    arbitrary text and may return an empty list.
    """
    with open(path, encoding="utf-8") as handle:
        seats = parse(handle.read())
    if not seats:
        raise ValueError("no seats found")
    return seats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_list = sub.add_parser("list", help="print the catalogue as JSON")
    p_list.add_argument("--path", default=DEFAULT_PATH)
    p_check = sub.add_parser("check", help="validate the catalogue, exit non-zero on error")
    p_check.add_argument("--path", default=DEFAULT_PATH)
    args = ap.parse_args(argv)
    try:
        seats = load(args.path)
    except (OSError, ValueError) as exc:
        print(f"catalogue error: {exc}", file=sys.stderr)
        return 1
    if args.cmd == "list":
        print(json.dumps([s.__dict__ for s in seats], ensure_ascii=False, indent=1))
    else:
        print(f"ok: {len(seats)} seats")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
