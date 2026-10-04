#!/usr/bin/env python3
"""The executable form of the existence rules in `detectors.md`. stdlib only.

`detectors.md` states each detector once and forbids restating its patterns
elsewhere. This module is the one executable copy: `detect.sh` runs it over a
file list, and the `shape-guard` hook runs it over the lines a write just
introduced. Adding a pattern here and not to the table, or the reverse, is the
drift both callers exist to catch.

Only the existence rules live here. `weak-in-critical` and `show-dont-tell` need
a reading of section structure, so they stay in the table for a model to apply.

What this cannot decide, and therefore never claims: whether a hit is a USE or a
MENTION. A detector's own pattern, and a line quoting a violation as an example,
both match. That is the `leak-ok` situation and the judgement stays with the
reader, which is why every caller prints candidates rather than a verdict.

A judged false positive is suppressed one line at a time, never by loosening a
pattern, which is the anti-bloat rule in `detectors.md`. Put `detect-ok: <reason>`
on the line (inside an HTML comment in markdown). The reason is required: a bare
marker is refused and reported, because a suppression with no argument is
indistinguishable from giving up on the rule. A marker on a line that no longer
matches anything is reported as stale, so the suppressions do not outlive what
they excused ── the same shape as leak-check's STALE-SUPPRESSION.

    detector_rules.py FILELIST   ── one path per line; prints grouped candidates
"""

from __future__ import annotations

import os
import re
import sys

# The em-dash rule is U+2014 only. The house separator is `──` (U+2500), which
# is why the pattern cannot simply be "a long dash".
RULES = [
    ("bold-emphasis", re.compile(r"\*\*")),
    ("em-dash", re.compile("—")),
    ("history-voice",
     re.compile(r"gen=[0-9]|20[0-9][0-9]-[0-9][0-9]|かつて|時代|退役")),
    ("hedging", re.compile(r"(?i)try to|where appropriate|as needed|ideally")),
    ("negative-no-positive",
     re.compile(r"(?i)\b(don't|do not|never|avoid)\b")),
]

ORDER = [rid for rid, _ in RULES]

NOTES = {"negative-no-positive": "(対の positive があるか読む)"}

# A rule that asks the reader a question rather than naming a defect. Correct
# instruction prose pairs a negative with a positive constantly, so surfacing
# this at every write would report the normal form and be tuned out. The
# deliberate audit (`detect.sh`, the skill-shape pass) still runs it.
READING_ONLY = frozenset({"negative-no-positive"})

# `detect-ok:` plus a reason. The reason is what makes the suppression reviewable;
# a marker without one is not honoured.
MARKER = re.compile(r"detect-ok:(.*)$")

# A marker named inside a code span is the syntax being documented, not a
# suppression. `shape_gate.py` strips spans for the same reason: this is the
# use-vs-mention rule applied to the mechanism's own spelling, and without it
# the paragraph explaining the marker reads as a stale one.
CODE_SPAN = re.compile(r"`[^`]*`")


def suppression_reason(line: str) -> str | None:
    """The reason on a `detect-ok:` marker, or None when there is none.

    The comment terminator is stripped before the reason is judged non-empty,
    because `<!-- detect-ok: -->` otherwise reads as the reason "-" and a bare
    marker would silently work.
    """
    m = MARKER.search(CODE_SPAN.sub("", line))
    if not m:
        return None
    reason = m.group(1)
    # The reason ends at the comment terminator, wherever it sits. A marker
    # placed mid-line still suppresses the whole line, but the reason recorded
    # for it must not swallow the prose that follows the comment.
    if "-->" in reason:
        reason = reason.split("-->", 1)[0]
    return reason.strip() or None


def audit_lines(lines, path: str = "", start: int = 1,
                exclude: frozenset[str] = frozenset()) -> dict:
    """Full accounting of one text: hits, suppressions, and suppressions that
    have outlived their cause.

    Kept separate from `scan_lines` so a caller that wants only the candidates
    is not obliged to handle the bookkeeping, while nothing can suppress a line
    without the bookkeeping existing somewhere.
    """
    hits, suppressed, stale, unreasoned = [], [], [], []
    for i, line in enumerate(lines, start):
        matched = [rid for rid, rx in RULES
                   if rid not in exclude and rx.search(line)]
        marked = bool(MARKER.search(CODE_SPAN.sub("", line)))
        reason = suppression_reason(line)
        text = line.strip()[:100]
        if marked and reason is None:
            unreasoned.append((path, i, text))
        elif reason is not None:
            if matched:
                suppressed.append((path, i, text, reason))
            else:
                stale.append((path, i, text, reason))
            continue
        hits.extend((rid, path, i, text) for rid in matched)
    return {"hits": hits, "suppressed": suppressed, "stale": stale,
            "unreasoned": unreasoned}


def scan_lines(lines, path: str = "", start: int = 1,
               exclude: frozenset[str] = frozenset()) -> list[tuple]:
    """(rule_id, path, line_no, text) for every rule a line matches, minus the
    lines carrying a reasoned `detect-ok:` marker."""
    return audit_lines(lines, path, start, exclude)["hits"]


def audit_files(paths) -> dict:
    out = {"hits": [], "suppressed": [], "stale": [], "unreasoned": []}
    for f in paths:
        if not os.path.exists(f):
            continue
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
        except OSError:
            continue
        for k, v in audit_lines(lines, f).items():
            out[k].extend(v)
    return out


def scan_files(paths) -> list[tuple]:
    return audit_files(paths)["hits"]


def report(hits, limit: int = 15, audit: dict | None = None) -> list[str]:
    """Grouped candidate lines, plus any suppression that needs attention.

    A stale or unreasoned marker is reported even when nothing else matched:
    that is the whole point of tracking them.
    """
    out = []
    for kind, rows, why in (
        ("stale", (audit or {}).get("stale") or [],
         "suppresses nothing; remove the marker"),
        ("unreasoned", (audit or {}).get("unreasoned") or [],
         "carries no reason, so it is not honoured"),
    ):
        if rows:
            out.append(f"detect: {kind} な detect-ok {len(rows)} 件 ── {why}")
            for row in rows[:limit]:
                f, i, text = row[0], row[1], row[2]
                out.append(f"    {f}:{i}  {text}" if f else f"    line {i}  {text}")
    if not hits:
        return out
    out.append(f"detect: existence 系 detector 候補 {len(hits)} 件"
           "(use-vs-mention・自己参照 FP・自分が足した行かはモデルが判断)")
    for rid in ORDER:
        rows = [h for h in hits if h[0] == rid]
        if not rows:
            continue
        out.append(f"  [{rid}] {len(rows)}件 {NOTES.get(rid, '')}".rstrip())
        for _, f, i, txt in rows[:limit]:
            out.append(f"    {f}:{i}  {txt}" if f else f"    line {i}  {txt}")
        if len(rows) > limit:
            out.append(f"    … 他 {len(rows) - limit} 件")
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    with open(sys.argv[1], encoding="utf-8") as fh:
        paths = [l for l in fh.read().splitlines() if l.strip()]
    audit = audit_files(paths)
    lines = report(audit["hits"], audit=audit)
    print("\n".join(lines) if lines else "detect: existence 系 detector に一致なし")
    return 0


if __name__ == "__main__":
    sys.exit(main())
