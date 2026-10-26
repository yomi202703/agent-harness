#!/usr/bin/env python3
"""Refuse a numeric claim that carries no freeze point and no n.

Placed at the paragraph level on purpose: a freeze stated three paragraphs above
does not travel with a number a reader will quote on its own. The exclusion list
is what keeps this usable ── dates, line references, decision ids, hashes and
versions are numerals that are not measurements, and a gate that flags them gets
switched off within a day.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

UNIT = r"(?:%|倍|tokens?|件|点|回|ms|\$)"
MEASURED = re.compile(rf"\d[\d,\.]*\s*{UNIT}")
BIG_SEPARATED = re.compile(r"\b\d{1,3}(?:,\d{3})+\b")

EXCLUDE = (
    re.compile(r"\b\d{4}-\d{2}-\d{2}(?:T[\d:]+Z?)?"),      # ISO date
    re.compile(r"[\w./-]+\.\w+:\d+(?:-\d+)?"),              # file.py:123
    re.compile(r":\d+(?:-\d+)?\b"),                         # :330-334
    re.compile(r"\bd-[a-z]+-\d{8}-\d{3}\b"),                # decision id
    re.compile(r"\b[0-9a-f]{7,}\b"),                        # commit hash
    re.compile(r"https?://\S+"),                            # url
    re.compile(r"\bv?\d+\.\d+\.\d+\b"),                     # version
    re.compile(r"\bn\s*=\s*\d+\b"),                         # the n itself
    # Someone's exact words, quoted, are not this text's claim; records must
    # quote the owner verbatim (f-ah-20261024-192320).
    re.compile(r"「[^」]*」"),
    re.compile(r"『[^』]*』"),
)

FREEZE = re.compile(r"(?:\d{4}-\d{2}-\d{2}|凍結|frozen)")
SAMPLE = re.compile(r"(?:\bn\s*=\s*\d+\b|\(n\s+\d+\))")
SUPPRESS = re.compile(r"metrics-ok\s*$")


def _blank(text: str, pattern: re.Pattern[str]) -> str:
    return pattern.sub(lambda m: " " * len(m.group(0)), text)


def _scrub(text: str) -> str:
    for pattern in EXCLUDE:
        text = _blank(text, pattern)
    return text


def _spans_once(scrubbed: str) -> list[str]:
    """Report each character span once; on overlap keep the longer match."""
    candidates: list[tuple[int, int, str]] = []
    for pattern in (MEASURED, BIG_SEPARATED):
        for m in pattern.finditer(scrubbed):
            candidates.append((m.start(), m.end(), m.group(0)))
    # Longer first so an overlapping shorter match is dropped.
    candidates.sort(key=lambda t: (-(t[1] - t[0]), t[0]))
    kept: list[tuple[int, int, str]] = []
    for start, end, text in candidates:
        if any(not (end <= ks or start >= ke) for ks, ke, _ in kept):
            continue
        kept.append((start, end, text))
    kept.sort(key=lambda t: t[0])
    return [text for _, _, text in kept]


def find_unqualified_claims(text: str) -> list[tuple[int, str, str]]:
    hits: list[tuple[int, str, str]] = []
    line_no = 1
    for para in text.split("\n\n"):
        qualified = bool(FREEZE.search(para)) and bool(SAMPLE.search(para))
        for offset, raw in enumerate(para.split("\n")):
            if not SUPPRESS.search(raw) and not qualified:
                scrubbed = _scrub(raw)
                for span in _spans_once(scrubbed):
                    reason = ("no freeze point in this paragraph"
                              if not FREEZE.search(para) else "no n in this paragraph")
                    hits.append((line_no + offset, span.strip(), reason))
        line_no += para.count("\n") + 2
    return hits


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("gate_metrics: usage: gate_metrics.py <file> [<file> ...]",
              file=sys.stderr)
        return 2
    violations = 0
    for name in args:
        path = Path(name)
        if not path.is_file():
            print(f"gate_metrics: not a file: {name}", file=sys.stderr)
            return 2
        for line_no, span, reason in find_unqualified_claims(
                path.read_text(encoding="utf-8")):
            print(f"{path}:{line_no}: {span} ── {reason}")
            violations += 1
    if violations:
        print(f"gate_metrics: {violations} unqualified numeric claim(s). "
              "Add the freeze point and n, or mark a known false positive with "
              "a trailing metrics-ok.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
