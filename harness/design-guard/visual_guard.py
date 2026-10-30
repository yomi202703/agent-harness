#!/usr/bin/env python3
"""Run the mechanically-checkable lines of the house style over a visual surface.

Written after a session that discussed design all day, never opened
the house style at all, and handed the owner a revision that
broke its lines. Most of those breaks were arithmetic. A rule nobody remembers
to read is not enforced by writing it down again.

Two checks, and the omission is deliberate. Equal sibling frames and
10→numbering-that-is-not-a-sequence need a built DOM to judge; guessing at them
from source produces false positives, and a guard that cries wolf gets ignored,
which costs more than the checks are worth.

This unit is what outlived the design skill. That skill and the `design/` unit it drew
from were retired on 2026-08-06 (d-ah-20260806-009); the guard stayed because it
is the only part of that layer that ran without anyone remembering it. Its rule
ids now come from `harness/design-guard/house-rules.md`, which sits beside this
guard because the guard is the only thing that reads them.
The raised-surface finding used to be named `gate-59` after `design/slop-test.md`;
that file is gone and the same statement lives on as a house-ledger line, so the
finding carries the house id and says "gate 59" in its message, which is how a
decision record citing the old number stays followable.

    from visual_guard import scan
    scan(source_text, "page.html") -> [("rule-id", "..."), ...]
"""
import os
import pathlib
import re
import sys
import tomllib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from check_contrast import ratio  # noqa: E402

VISUAL_SUFFIXES = {".html", ".htm", ".css"}

# Kana, not Han. The rule is about Japanese line breaking, and `word-break:
# auto-phrase` is a Japanese phrase segmenter; a Chinese page has Han without
# kana and used to trip this line for a defect it cannot have. A Japanese page
# with no kana at all is caught by the lang attribute instead.
KANA = re.compile(r"[぀-ヿ]")
LANG_JA = re.compile(r"""lang\s*=\s*["']?ja\b""", re.IGNORECASE)

# The declaration, not the string. `"auto-phrase" not in source` passed a page
# whose only mention of it was an HTML comment, which is the exact shape of a
# gate that reads as satisfied while the defect ships.
AUTO_PHRASE = re.compile(r"word-break\s*:\s*[^;}]*auto-phrase", re.IGNORECASE)
COMMENT = re.compile(r"<!--.*?-->|/\*.*?\*/", re.DOTALL)
STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style\s*>", re.DOTALL | re.IGNORECASE)
STYLE_ATTR = re.compile(r"""style\s*=\s*["']([^"']*)["']""", re.IGNORECASE)


def style_text(source: str, path: str) -> str:
    """The parts of a document that can carry a CSS declaration. A .css file is
    all of it; a page is its style blocks and style attributes, and nothing
    else. Searching the whole page instead let body prose that merely names a
    property stand in for setting it."""
    if path.lower().endswith(".css"):
        return COMMENT.sub("", source)
    body = COMMENT.sub("", source)
    return "\n".join(STYLE_BLOCK.findall(body) + STYLE_ATTR.findall(body))

# Six digits only. check_contrast raises on anything else, and a three-digit or
# eight-digit value is better skipped than crashed on: the guard runs after
# every write and must never be the reason a session stops.
HEX6 = re.compile(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*[;}]")

# Roles, not names. The same role wears a different name in the house register
# and in the open-design contract, and a guard keyed to one vocabulary silently
# passes everything written in the other. Order is preference order.
#
# --line is deliberately absent from the identification role. registers.css and
# d-ah-20260731-012 (superseded by d-ah-20260731-013) split it out on 2026-07-31: --line is the quiet grouping
# hairline and is NOT required to clear 3:1. --edge, or --border in the
# open-design contract, is what identifies an edge.
ROLES = {
    "ground": ("--bg",),
    "surface": ("--surface", "--card"),
    "identification": ("--border", "--edge"),
    "muted": ("--muted", "--mut"),
}

GATE_59_FLOOR = 3.0
BODY_TEXT_FLOOR = 4.5

SUPPRESS_FILE = pathlib.Path(__file__).resolve().parent / "rule-suppress.toml"

REPO = pathlib.Path(__file__).resolve().parents[2]
VISUAL_DESIGN = REPO / "harness" / "design-guard" / "house-rules.md"
MARKER = re.compile(r"<!--\s*rule:(house-[a-z0-9-]+)\s*-->")

# Every id this guard emits is a house-ledger line, read from a written marker
# rather than derived from a heading, so rewording the line does not silently
# rename the rule. The raised-surface id was `gate-59` until 2026-08-06; the
# slop test that numbered it is retired and the same statement is now the
# house line these markers name.
RAISED_SURFACE_RULE = "house-do-not-put-a-raised-surface"
BODY_TEXT_RULE = "house-verify-contrast-by-computing-it"
CJK_RULE = "house-do-not-ship-a-japanese-reading"


def is_visual_surface(path: str, source: str) -> bool:
    if pathlib.Path(path).suffix.lower() in VISUAL_SUFFIXES:
        return True
    return "<style" in source.lower()


def declared(source: str) -> dict:
    return {m.group(1): m.group(2) for m in HEX6.finditer(source)}


def resolve(colours: dict, role: str):
    """(token name, value) for the first name of this role that is declared."""
    for name in ROLES[role]:
        if name in colours:
            return name, colours[name]
    return None, None


def scan(source: str, path: str) -> list:
    """Return one (rule_id, message) per violation. An empty list means nothing was found."""
    if not is_visual_surface(path, source):
        return []

    problems = []
    colours = declared(source)

    ground_name, ground = resolve(colours, "ground")
    surface_name, surface = resolve(colours, "surface")
    ident_name, ident = resolve(colours, "identification")
    muted_name, muted = resolve(colours, "muted")

    # gate 59, narrowed to identification: either channel clears 3:1 and the
    # surface is fine. Both below, and the reader cannot find the edge.
    if ground and surface:
        fill = ratio(ground, surface)
        edge = ratio(surface, ident) if ident else None
        if fill < GATE_59_FLOOR and (edge is None or edge < GATE_59_FLOOR):
            if edge is None:
                problems.append((
                    RAISED_SURFACE_RULE,
                    f"gate 59: {surface_name} {surface} sits on {ground_name} {ground} "
                    f"at {fill:.2f}:1, below the {GATE_59_FLOOR}:1 floor, and no "
                    f"identification colour is declared under any of "
                    f"{', '.join(ROLES['identification'])}. Neither channel carries "
                    f"the edge, so the reader cannot find where the surface begins",
                ))
            else:
                problems.append((
                    RAISED_SURFACE_RULE,
                    f"gate 59: {surface_name} {surface} on {ground_name} {ground} is "
                    f"{fill:.2f}:1 by fill and {edge:.2f}:1 by {ident_name} {ident}. "
                    f"Both are below the {GATE_59_FLOOR}:1 floor, and either channel "
                    f"alone would have been enough",
                ))

    if muted and surface:
        text = ratio(muted, surface)
        if text < BODY_TEXT_FLOOR:
            problems.append((
                BODY_TEXT_RULE,
                f"{muted_name} {muted} on {surface_name} {surface} is {text:.2f}:1, "
                f"below the {BODY_TEXT_FLOOR}:1 floor for body text",
            ))

    japanese = KANA.search(source) or LANG_JA.search(source)
    if japanese and not AUTO_PHRASE.search(style_text(source, path)):
        problems.append((
            CJK_RULE,
            "a Japanese reading surface ships on default line breaking. "
            "Set word-break: auto-phrase on the body: measured on one real view "
            "it took mid-word breaks from 20 of 73 to 3 of 73, and it costs "
            "nothing where it is unsupported",
        ))

    return problems


def house_ids(path: pathlib.Path = VISUAL_DESIGN) -> dict:
    """`house-...` id -> "<file>:<line>", read from the written markers in the
    house ledger. Markers rather than derived slugs, so rewording a ledger line
    does not rename its rule and orphan every record pointing at it."""
    out = {}
    if not path.exists():
        return out
    for lineno, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        for m in MARKER.finditer(line):
            out[m.group(1)] = f"{path.name}:{lineno}"
    return out


def load_suppressions(path: pathlib.Path = SUPPRESS_FILE) -> list:
    """Read the suppression records. Refuse the two shapes that make a
    suppression indistinguishable from an undocumented deletion: no reason,
    and a rule id that does not exist."""
    if not path.exists():
        return []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    entries = data.get("suppress", [])
    known = None
    for entry in entries:
        rule = entry.get("rule", "")
        if not entry.get("reason", "").strip():
            raise ValueError(
                f"suppression of {rule!r} has an empty reason. A suppression with no "
                f"reason removes a rule and leaves no record of the removal"
            )
        if known is None:
            known = house_ids()
        if rule not in known:
            raise ValueError(f"suppression names {rule!r}, which is not a rule id")
    return entries


def apply_suppressions(problems: list, path: str, entries: list):
    """(kept, dropped). A record matches when both its rule and one of its
    paths match; a rule alone is not enough. A path may start with `~`,
    which stands for the home directory."""
    kept, dropped = [], []
    for rule, message in problems:
        hit = any(e["rule"] == rule
                  and path in [os.path.expanduser(p) for p in e.get("paths", [])]
                  for e in entries)
        (dropped if hit else kept).append((rule, message))
    return kept, dropped


def main(argv):
    if len(argv) != 2:
        print("usage: visual_guard.py <file>", file=sys.stderr)
        return 2
    path = pathlib.Path(argv[1])
    found = scan(path.read_text(encoding="utf-8", errors="replace"), str(path))
    try:
        entries = load_suppressions()
    except ValueError as exc:
        print(f"[FAIL] rule-suppress.toml: {exc}", file=sys.stderr)
        return 2
    kept, dropped = apply_suppressions(found, str(path), entries)
    if kept:
        print(f"[FAIL] {path.name}: {len(kept)} house-style violations")
        for rule, message in kept:
            print(f"  [{rule}] {message}")
    else:
        print(f"[PASS] {path.name}")
    if dropped:
        ids = ", ".join(sorted({rule for rule, _ in dropped}))
        print(f"suppressed {len(dropped)}: {ids}", file=sys.stderr)
    return 1 if kept else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
