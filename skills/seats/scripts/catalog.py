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
from dataclasses import dataclass

GROUPS = ("independence", "breadth", "evidence", "gap", "corroboration", "build")
RUNTIMES = ("grok", "opus")
PERMISSIONS = ("read", "write")
REQUIRED = ("id", "group", "runtime", "permission", "tools", "withhold")

DEFAULT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "reference", "seats.md",
)

_FENCE = re.compile(r"^```seat[ \t]*\n(.*?)^```", re.M | re.S)
_OPENER = re.compile(r"^```seat[ \t]*$", re.M)


@dataclass(frozen=True)
class Seat:
    id: str
    group: str
    runtime: str
    permission: str
    tools: tuple
    withhold: tuple


def _normalize(text):
    """Drop a leading BOM and treat CRLF/CR as LF so the fence regex is stable."""
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _fields(block):
    """Return the key/value pairs in one seat fence, values unsplit."""
    out = {}
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"seat fence line is not key: value -- {line!r}")
        key, _, value = line.partition(":")
        key = key.strip()
        if key in out:
            raise ValueError(f"seat fence has repeated key {key!r}")
        out[key] = value.strip()
    return out


def _split(value):
    return tuple(p.strip() for p in value.split(",") if p.strip())


def _seat_from_fields(rec, index):
    where = rec.get("id") or f"fence #{index + 1}"
    for key in REQUIRED:
        if key not in rec:
            raise ValueError(f"seat {where}: missing required key {key!r}")
        if not rec[key].strip():
            raise ValueError(f"seat {where}: key {key!r} is empty")
    if rec["group"] not in GROUPS:
        raise ValueError(
            f"seat {where}: unknown group {rec['group']!r} "
            f"(one of {', '.join(GROUPS)})"
        )
    if rec["runtime"] not in RUNTIMES:
        raise ValueError(
            f"seat {where}: unknown runtime {rec['runtime']!r} "
            f"(one of {', '.join(RUNTIMES)})"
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
    return Seat(
        id=rec["id"],
        group=rec["group"],
        runtime=rec["runtime"],
        permission=rec["permission"],
        tools=tools,
        withhold=withhold,
    )


def parse(text):
    """Return the seats in catalogue text, in file order.

    Normalises a leading UTF-8 BOM and CRLF/CR line endings before matching.
    Raises ValueError naming the offending seat, or describing a fence
    problem (unclosed fence, or a ```seat line consumed as a closer). Never
    returns a partial list: a catalogue that half-parses would silently drop
    a seat the caller asked for, which reads as "that seat found nothing".
    An empty or prose-only text returns an empty list; a minimum seat count
    is enforced by the check CLI, not here.
    """
    text = _normalize(text)
    blocks = _FENCE.findall(text)
    openers = _OPENER.findall(text)
    if len(openers) != len(blocks):
        raise ValueError(
            "catalogue has an unclosed seat fence or a ```seat line used as a closer"
        )
    seats = []
    seen = {}
    for index, block in enumerate(blocks):
        seat = _seat_from_fields(_fields(block), index)
        if seat.id in seen:
            raise ValueError(
                f"seat {seat.id}: duplicate id (first at fence #{seen[seat.id] + 1})"
            )
        seen[seat.id] = index
        seats.append(seat)
    return seats


def load(path=DEFAULT_PATH):
    with open(path, encoding="utf-8") as handle:
        return parse(handle.read())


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
        if not seats:
            print("catalogue error: no seats found", file=sys.stderr)
            return 1
        print(f"ok: {len(seats)} seats")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
