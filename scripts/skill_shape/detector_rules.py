#!/usr/bin/env python3

from __future__ import annotations

import os
import re
import sys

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

READING_ONLY = frozenset({"negative-no-positive"})

MARKER = re.compile(r"detect-ok:(.*)$")

CODE_SPAN = re.compile(r"`[^`]*`")


def suppression_reason(line: str) -> str | None:
    m = MARKER.search(CODE_SPAN.sub("", line))
    if not m:
        return None
    reason = m.group(1)
    if "-->" in reason:
        reason = reason.split("-->", 1)[0]
    return reason.strip() or None


def audit_lines(lines, path: str = "", start: int = 1,
                exclude: frozenset[str] = frozenset()) -> dict:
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


def report(hits, limit: int = 15, audit: dict | None = None) -> list[str]:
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
        print("detector_rules.py: give exactly one file that lists the paths to check", file=sys.stderr)
        return 2
    with open(sys.argv[1], encoding="utf-8") as fh:
        paths = [l for l in fh.read().splitlines() if l.strip()]
    audit = audit_files(paths)
    lines = report(audit["hits"], audit=audit)
    print("\n".join(lines) if lines else "detect: existence 系 detector に一致なし")
    return 0


if __name__ == "__main__":
    sys.exit(main())
