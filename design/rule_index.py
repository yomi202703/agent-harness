#!/usr/bin/env python3
"""One source of truth for the id of every house rule.

Three files hold rules and each names them differently, so each is read its
own way. Slop-test ids are derived from the numbers because the numbering is
append-only and is never renumbered: a decision record citing "gate 59" stays
true. Anti-pattern and house ids are read from written markers instead,
because a heading or a bullet can be reworded, and a derived id would rename
the rule silently and break every absorption-ledger target pointing at it.

    from rule_index import gate_ids, tell_ids, house_ids, all_ids
"""
import pathlib
import re
import sys

NUMBERED = re.compile(r"^(\d+[a-z]?)\.\s")
RETIRED = re.compile(r"^\d+[a-z]?\.\s+Retired\.")
MARKER = re.compile(r"<!--\s*rule:([a-z0-9-]+)\s*-->")

ROOT = pathlib.Path(__file__).resolve().parents[1]
SLOP_TEST = ROOT / "design" / "slop-test.md"
ANTI_PATTERNS = ROOT / "design" / "anti-patterns.md"
VISUAL_DESIGN = ROOT / "harness" / "global" / "reference" / "visual-design.md"


def gate_ids(text: str) -> dict:
    """gate-<n> for every numbered line that is not retired."""
    out = {}
    for lineno, line in enumerate(text.split("\n"), 1):
        m = NUMBERED.match(line)
        if not m or RETIRED.match(line):
            continue
        out[f"gate-{m.group(1)}"] = lineno
    return out


def marker_ids(text: str, prefix: str) -> dict:
    """<!-- rule:<prefix>-... --> markers, mapped to their line number."""
    out = {}
    for lineno, line in enumerate(text.split("\n"), 1):
        for m in MARKER.finditer(line):
            rule = m.group(1)
            if rule.startswith(prefix + "-"):
                out[rule] = lineno
    return out


def tell_ids(text: str) -> dict:
    return marker_ids(text, "tell")


def house_ids(text: str) -> dict:
    return marker_ids(text, "house")


def all_ids() -> dict:
    """Every house rule id, mapped to "<repo-relative path>:<line>"."""
    out = {}
    for path, fn in (
        (SLOP_TEST, gate_ids),
        (ANTI_PATTERNS, tell_ids),
        (VISUAL_DESIGN, house_ids),
    ):
        rel = path.relative_to(ROOT)
        for rule, lineno in fn(path.read_text(encoding="utf-8")).items():
            if rule in out:
                raise ValueError(f"duplicate rule id {rule}: {out[rule]} and {rel}:{lineno}")
            out[rule] = f"{rel}:{lineno}"
    return out


def main(argv):
    try:
        ids = all_ids()
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    gates = sum(1 for r in ids if r.startswith("gate-"))
    tells = sum(1 for r in ids if r.startswith("tell-"))
    houses = sum(1 for r in ids if r.startswith("house-"))
    print(f"[OK] {len(ids)} rule ids: {gates} gate, {tells} tell, {houses} house")
    if "--list" in argv:
        for rule in sorted(ids):
            print(f"  {rule}  {ids[rule]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
