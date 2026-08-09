"""Health checks over the dictionary.

Six checks, numbered as in the design spec section 2.6. Each one exists to
catch a way the dictionary can mislead a form decision; none of them judge
whether an entry is useful. `today` is always a parameter, never `date.today()`
read inside a check, so a run is reproducible.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import dictionary

SOURCE_RE = re.compile(r"^(?P<path>[^#]+)#L(?P<start>\d+)-L(?P<end>\d+)$")
LOCAL_MAX_AGE = dt.timedelta(days=7)


@dataclass(frozen=True)
class Finding:
    check: str
    where: str
    detail: str


def _entries(reference_root: Path) -> tuple[list, list, list, list[Finding]]:
    """Split the shelves into well-formed entries, malformed ones, and schema findings.

    A malformed entry is kept rather than discarded. It cannot be checked --
    `expired` needs a parsed `stale_after` -- but it is still a real entry on
    disk, and the checks that build an index over the whole dictionary must see
    it or they report things that are not true: a raw file it cites would read
    as orphaned, and a fact it defines would read as an unknown ref.
    """
    runtimes, patterns, malformed, findings = [], [], [], []
    for shelf, bucket in (("runtimes", runtimes), ("patterns", patterns)):
        for entry in dictionary.load_shelf(reference_root, shelf):
            errors = dictionary.validate_entry(entry)
            if errors:
                findings.extend(
                    Finding("schema", str(entry.path), message) for message in errors
                )
                malformed.append(entry)
                continue
            bucket.append(entry)
    return runtimes, patterns, malformed, findings


def _check_expired(runtimes, today: dt.date) -> list[Finding]:
    return [
        Finding("expired", str(e.path), f"stale_after {e.meta['stale_after']} < {today}")
        for e in runtimes
        if today > e.meta["stale_after"]
    ]


def _check_contradiction(runtimes) -> list[Finding]:
    findings = []
    for entry in runtimes:
        by_anchor: dict[str, set[str]] = {}
        for fact in entry.facts:
            if fact.status == "superseded":
                continue
            by_anchor.setdefault(fact.anchor, set()).add(fact.value)
        for anchor, values in sorted(by_anchor.items()):
            if len(values) > 1:
                findings.append(
                    Finding(
                        "contradiction",
                        f"{entry.path}#{anchor}",
                        "current values disagree: " + ", ".join(sorted(values)),
                    )
                )
    return findings


def _check_backlinks(runtimes, reference_root: Path) -> list[Finding]:
    findings = []
    for entry in runtimes:
        for fact in entry.facts:
            where = f"{entry.path}#{fact.anchor}"
            match = SOURCE_RE.match(fact.source)
            if not match:
                findings.append(Finding("backlink", where, f"unparsable source {fact.source!r}"))
                continue
            target = reference_root / match.group("path")
            if not target.is_file():
                findings.append(Finding("backlink", where, f"missing {match.group('path')}"))
                continue
            length = len(target.read_text().splitlines())
            start, end = int(match.group("start")), int(match.group("end"))
            if start < 1:
                findings.append(Finding("backlink", where, f"line {start} is before the file"))
            elif start > end:
                findings.append(Finding("backlink", where, f"range {start}-{end} runs backwards"))
            elif end > length:
                findings.append(
                    Finding("backlink", where, f"line {end} past end of file ({length} lines)")
                )
    return findings


def _cited_raw(known, reference_root: Path) -> set[Path]:
    cited = set()
    for entry in known:
        for fact in entry.facts:
            match = SOURCE_RE.match(fact.source)
            if match:
                cited.add((reference_root / match.group("path")).resolve())
    return cited


def _check_orphan_raw(known, reference_root: Path) -> list[Finding]:
    raw_root = reference_root / "raw"
    if not raw_root.is_dir():
        return []
    cited = _cited_raw(known, reference_root)
    return [
        Finding("orphan-raw", str(path), "no distilled entry cites this file")
        for path in sorted(raw_root.rglob("*.md"))
        if path.resolve() not in cited
    ]


def _fact_index(known) -> dict[str, str]:
    index = {}
    for entry in known:
        for fact in entry.facts:
            if fact.status != "superseded":
                index[f"runtimes/{entry.path.name}#{fact.anchor}"] = fact.value
    return index


def _check_invalidated(patterns, known) -> list[Finding]:
    index = _fact_index(known)
    findings = []
    for entry in patterns:
        for link in entry.meta.get("invalidated_by") or []:
            ref, was = str(link.get("ref", "")), str(link.get("value_was", ""))
            now = index.get(ref)
            if now is None:
                findings.append(Finding("invalidated", str(entry.path), f"unknown ref {ref}"))
            elif now != was:
                findings.append(
                    Finding("invalidated", str(entry.path), f"{ref}: {was!r} -> {now!r}")
                )
    return findings


def _check_unverified_local(runtimes, today: dt.date) -> list[Finding]:
    return [
        Finding(
            "unverified-local",
            str(e.path),
            f"verify_locally and last_verified {e.meta['last_verified']} is over 7 days old",
        )
        for e in runtimes
        if e.meta["verify_locally"] and today - e.meta["last_verified"] > LOCAL_MAX_AGE
    ]


def run(reference_root: Path, today: dt.date) -> list[Finding]:
    runtimes, patterns, malformed, findings = _entries(reference_root)
    known = runtimes + [e for e in malformed if e.shelf == "runtimes"]
    findings.extend(_check_expired(runtimes, today))
    findings.extend(_check_contradiction(runtimes))
    findings.extend(_check_backlinks(runtimes, reference_root))
    findings.extend(_check_orphan_raw(known, reference_root))
    findings.extend(_check_invalidated(patterns, known))
    findings.extend(_check_unverified_local(runtimes, today))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Health-check the agent-forge dictionary.")
    parser.add_argument("reference_root", type=Path)
    parser.add_argument("--today", default=None, help="ISO date; defaults to the system date")
    args = parser.parse_args(argv)
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()

    findings = run(args.reference_root, today)
    for finding in findings:
        print(f"{finding.check}\t{finding.where}\t{finding.detail}")
    print(f"{len(findings)} finding(s)", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
