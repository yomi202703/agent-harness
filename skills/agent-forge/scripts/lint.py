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
SOURCES_REGISTER = "sources.md"
EXEMPTION_HEADING = "read, nothing distilled"

# A backlink proves its range exists, never that the range says what the fact
# says. Nothing here reads the text either -- these two are the shapes that
# unsupported citations took when the dictionary was seeded, and both are
# cheap. A range wide enough to hold a whole section is a range nobody
# checked line by line; one range standing behind two different claims is a
# range that was picked for its file, not its content.
MAX_RANGE_LINES = 40
SHARED_RANGE_LINES = 5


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
            length = len(target.read_text(encoding="utf-8").splitlines())
            start, end = int(match.group("start")), int(match.group("end"))
            if start < 1:
                findings.append(Finding("backlink", where, f"line {start} is before the file"))
            elif start > end:
                findings.append(Finding("backlink", where, f"range {start}-{end} runs backwards"))
            elif end > length:
                findings.append(
                    Finding("backlink", where, f"line {end} past end of file ({length} lines)")
                )
            elif end - start + 1 > MAX_RANGE_LINES:
                findings.append(
                    Finding(
                        "wide-range",
                        where,
                        f"cites {end - start + 1} lines; over {MAX_RANGE_LINES} nobody checked it",
                    )
                )
    return findings


def _check_shared_range(runtimes) -> list[Finding]:
    """One range standing behind two different values supports neither.

    Two exemptions, both earned. Entries may share a range when they say the
    same thing: several runtimes citing one scope-exclusion line is a real
    shared fact. And a range short enough to read at a glance can honestly
    carry two facts -- one line listing "No MCP / No sub-agents / No permission
    popups" is the source of three. What is left is the tell: a range too wide
    to have been read, standing behind claims that differ.
    """
    claims: dict[str, dict[str, str]] = {}
    for entry in runtimes:
        for fact in entry.facts:
            claims.setdefault(fact.source, {})[f"{entry.path.name}#{fact.anchor}"] = fact.value
    findings = []
    for source, by_where in sorted(claims.items()):
        match = SOURCE_RE.match(source)
        if not match:
            continue
        span = int(match.group("end")) - int(match.group("start")) + 1
        if span > SHARED_RANGE_LINES and len(set(by_where.values())) > 1:
            findings.append(
                Finding(
                    "shared-range",
                    source,
                    "cited for differing values: " + ", ".join(sorted(by_where)),
                )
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


def _is_separator(line: str) -> bool:
    """The `|---|---|` row of a markdown table, alignment marks included."""
    return line.startswith("|") and set(line) <= set("|-: ") and "-" in line


def _declared_exempt(reference_root: Path) -> tuple[set[Path], list[Finding]]:
    """The raw files `sources.md` declares as read but not distilled.

    An uncited raw file is either an oversight or a decision, and nothing in
    the file itself distinguishes them. Declaring it in the register makes it
    a decision somebody wrote down and signed; anything undeclared stays a
    finding. Silence is authored here rather than inherited.

    Only rows below the separator of the table under the exemption heading
    count. The register's other tables name every lane it checked in, so a
    rule that read any mention would exempt the whole shelf and leave this
    check reporting nothing while appearing to work.

    A declaration naming a file that is not there is its own finding: an
    exemption list that may rot in silence is the hole it was added to close.
    """
    register = reference_root / "raw" / SOURCES_REGISTER
    if not register.is_file():
        return set(), []
    declared: set[Path] = set()
    findings: list[Finding] = []
    in_section = False
    in_table = False
    for raw_line in register.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            in_section = line.lstrip("#").strip().lower() == EXEMPTION_HEADING
            in_table = False
            continue
        if not in_section or not line.startswith("|"):
            continue
        if _is_separator(line):
            in_table = True
            continue
        if not in_table:
            continue
        named = line.strip("|").split("|")[0].strip().strip("`").strip()
        if not named:
            continue
        target = reference_root / "raw" / named
        if not target.is_file():
            findings.append(
                Finding("stale-exemption", str(register), f"declares {named}, which is not there")
            )
            continue
        declared.add(target.resolve())
    return declared, findings


def _check_orphan_raw(known, reference_root: Path) -> list[Finding]:
    raw_root = reference_root / "raw"
    if not raw_root.is_dir():
        return []
    cited = _cited_raw(known, reference_root)
    declared, findings = _declared_exempt(reference_root)
    register = (raw_root / SOURCES_REGISTER).resolve()
    findings.extend(
        Finding(
            "orphan-raw",
            str(path),
            "no distilled entry cites this file and sources.md does not declare it",
        )
        for path in sorted(raw_root.rglob("*.md"))
        if path.resolve() not in cited
        and path.resolve() not in declared
        and path.resolve() != register
    )
    return findings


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
    findings.extend(_check_shared_range(runtimes))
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
