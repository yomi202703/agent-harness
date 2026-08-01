#!/usr/bin/env python3
"""Run the mechanically-checkable lines of the house style over a visual surface.

Written after a session that discussed design all day, never opened
harness/global/reference/visual-design.md, and handed the owner a revision that
broke its lines. Most of those breaks were arithmetic. A rule nobody remembers
to read is not enforced by writing it down again.

Two checks, and the omission is deliberate. Equal sibling frames and
numbering-that-is-not-a-sequence need a built DOM to judge; guessing at them
from source produces false positives, and a guard that cries wolf gets ignored,
which costs more than the checks are worth.

    from visual_guard import scan
    scan(source_text, "page.html") -> ["...", ...]
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from check_contrast import ratio  # noqa: E402

VISUAL_SUFFIXES = {".html", ".htm", ".css"}
CJK = re.compile(r"[぀-ヿ一-鿿]")

# Six digits only. check_contrast raises on anything else, and a three-digit or
# eight-digit value is better skipped than crashed on: the guard runs after
# every write and must never be the reason a session stops.
HEX6 = re.compile(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*[;}]")

# Roles, not names. The same role wears a different name in the house register
# and in the open-design contract, and a guard keyed to one vocabulary silently
# passes everything written in the other. Order is preference order.
#
# --line is deliberately absent from the identification role. registers.css and
# d-ah-20260731-012 split it out on 2026-07-31: --line is the quiet grouping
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
    """Return one message per violation. An empty list means nothing was found."""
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
                problems.append(
                    f"gate 59: {surface_name} {surface} sits on {ground_name} {ground} "
                    f"at {fill:.2f}:1, below the {GATE_59_FLOOR}:1 floor, and no "
                    f"identification colour is declared under any of "
                    f"{', '.join(ROLES['identification'])}. Neither channel carries "
                    f"the edge, so the reader cannot find where the surface begins"
                )
            else:
                problems.append(
                    f"gate 59: {surface_name} {surface} on {ground_name} {ground} is "
                    f"{fill:.2f}:1 by fill and {edge:.2f}:1 by {ident_name} {ident}. "
                    f"Both are below the {GATE_59_FLOOR}:1 floor, and either channel "
                    f"alone would have been enough"
                )

    if muted and surface:
        text = ratio(muted, surface)
        if text < BODY_TEXT_FLOOR:
            problems.append(
                f"{muted_name} {muted} on {surface_name} {surface} is {text:.2f}:1, "
                f"below the {BODY_TEXT_FLOOR}:1 floor for body text"
            )

    if CJK.search(source) and "auto-phrase" not in source:
        problems.append(
            "a Japanese reading surface ships on default line breaking. "
            "Set word-break: auto-phrase on the body: measured on one real view "
            "it took mid-word breaks from 20 of 73 to 3 of 73, and it costs "
            "nothing where it is unsupported"
        )

    return problems


def main(argv):
    if len(argv) != 2:
        print("usage: visual_guard.py <file>", file=sys.stderr)
        return 2
    path = pathlib.Path(argv[1])
    problems = scan(path.read_text(encoding="utf-8", errors="replace"), str(path))
    if not problems:
        print(f"[PASS] {path.name}")
        return 0
    print(f"[FAIL] {path.name}: {len(problems)} house-style violations")
    for p in problems:
        print(f"  {p}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
