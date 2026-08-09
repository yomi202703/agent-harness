"""Health checks over the dictionary.

The checks are `schema`, `expired`, `contradiction`, `backlink`, `wide-range`,
`shared-range`, `source-window`, `orphan-raw`, `stale-exemption`, `invalidated`,
and `unverified-local`. Each one exists to catch a way the dictionary can
mislead a form decision; none of them judge whether an entry is useful. `today`
is always a parameter, never `date.today()` read inside a check, so a run is
reproducible.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

import dictionary

SOURCE_RE = re.compile(r"^(?P<path>[^#]+)#L(?P<start>\d+)-L(?P<end>\d+)$")
LOCAL_MAX_AGE = dt.timedelta(days=7)
SOURCES_REGISTER = "sources.md"
EXEMPTION_HEADING = "read, nothing distilled"

# A backlink proves its range exists, never that the range says what the fact
# says. Nothing here reads the text either -- these are the shapes that
# unsupported citations took when the dictionary was seeded, and all are cheap.
# A range wide enough to hold a whole section is a range nobody checked line by
# line; one range standing behind two different claims is a range that was
# picked for its file, not its content.
#
# The cap is twenty because that is roughly the largest range a reader can
# still check line by line in one screenful. It is a judgement, not a
# measurement. It was 40 first, which is worth recording: 40 passed every test
# because the eight seeded defects ran 41 to 81 lines, so the number was only
# ever loose enough not to fail, and everything from 10 to 40 went by in
# silence.
MAX_RANGE_LINES = 20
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
        # A file whose frontmatter is missing or unterminated raises out of the
        # parser. Letting that escape kills the whole gate over one bad file,
        # so the run reports nothing about the other eleven entries -- the
        # opposite of what a health check is for. It is a schema finding like
        # any other, and load_shelf reads a directory at a time, so the
        # recovery has to be per file.
        directory = reference_root / shelf
        for path in sorted(directory.glob("*.md")) if directory.is_dir() else []:
            try:
                entry = dictionary.load_entry(path, shelf)
            except (ValueError, yaml.YAMLError) as exc:
                # Two ways a file refuses to parse: the frontmatter fence is
                # missing or unterminated (ValueError, raised here), or the
                # block between the fences is not YAML (YAMLError, raised by
                # the parser). The first version of this recovery caught only
                # the first, so a stray bracket still killed the whole run.
                findings.append(Finding("schema", str(path), str(exc).strip()))
                continue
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
    claims = []
    for entry in runtimes:
        for fact in entry.facts:
            match = SOURCE_RE.match(fact.source)
            if not match:
                continue
            claims.append(
                (
                    match.group("path"),
                    int(match.group("start")),
                    int(match.group("end")),
                    f"{entry.path.name}#{fact.anchor}",
                    fact.value,
                    fact.source,
                )
            )
    claims.sort()
    findings = []
    for index, left in enumerate(claims):
        left_path, left_start, left_end, left_where, left_value, left_source = left
        for right in claims[index + 1 :]:
            right_path, right_start, right_end, right_where, right_value, right_source = right
            if right_path != left_path:
                break
            left_span = left_end - left_start + 1
            right_span = right_end - right_start + 1
            if left_value == right_value:
                continue
            if left_span <= SHARED_RANGE_LINES and right_span <= SHARED_RANGE_LINES:
                continue
            if max(left_start, right_start) > min(left_end, right_end):
                continue
            findings.append(
                Finding(
                    "shared-range",
                    f"{left_where} <> {right_where}",
                    f"{left_where} cites {left_source}; "
                    f"{right_where} cites {right_source}; values differ",
                )
            )
    return findings


def _check_source_window(runtimes, reference_root: Path) -> list[Finding]:
    """An entry's declared window must contain the ranges its facts cite.

    The frontmatter `sources:` window is the widest range in an entry and the
    only one no other check reads, so it is the one that drifts. It drifted
    here: narrowing a fact's `source:` line left three entries declaring a
    window that provably excluded their own only fact, one of them pointing a
    reader at a repository-metadata table 115 lines from the claim.

    Containment alone would be vacuous: an entry that declares the whole lane
    file can never fail it, and the pass would then read as verification. So a
    window spanning its entire file is itself a finding -- a window that names
    everything names nothing. Within those two bounds this still does not
    compare text to claim, and nothing cheap does.
    """
    findings = []
    for entry in runtimes:
        declared = entry.meta.get("sources") or []
        for fact in entry.facts:
            match = SOURCE_RE.match(fact.source)
            if not match:
                continue
            where = f"{entry.path}#{fact.anchor}"
            fact_path = match.group("path")
            start, end = int(match.group("start")), int(match.group("end"))
            matching = []
            for source in declared:
                if not isinstance(source, dict):
                    continue
                declared_path = str(source.get("path", ""))
                if declared_path.startswith("reference/"):
                    declared_path = declared_path[len("reference/") :]
                if declared_path == fact_path:
                    matching.append(str(source.get("lines", "")))
            if not matching:
                findings.append(
                    Finding(
                        "source-window",
                        where,
                        f"cites {fact.source}; path {fact_path} is not declared in sources",
                    )
                )
                continue
            inside = False
            for window in matching:
                window_match = re.fullmatch(r"(?P<start>\d+)-(?P<end>\d+)", window)
                if not window_match:
                    continue
                window_start = int(window_match.group("start"))
                window_end = int(window_match.group("end"))
                if window_start <= start and end <= window_end:
                    inside = True
                    break
            if not inside:
                findings.append(
                    Finding(
                        "source-window",
                        where,
                        f"cites {fact_path} lines {start}-{end}; outside declared window(s) "
                        + ", ".join(matching),
                    )
                )
    findings.extend(_check_window_width(runtimes, reference_root))
    return findings


def _check_window_width(runtimes, reference_root: Path) -> list[Finding]:
    """The windows declared for a path must be narrow enough to be a pointer.

    Containment alone is vacuous, and so is any test for the whole file: a
    window of 1-531 over 552 lines omits 21 and names everything 1-552 names,
    and two windows of 1-276 and 277-552 each look modest while covering the
    file between them. So the measure is the union of an entry's windows for a
    path, and the allowance is MAX_RANGE_LINES for each fact that actually
    cites that path -- one screenful of context per fact. No new constant, and
    it scales with the entry instead of with the file.

    A path declared and never cited gets an allowance of zero, which is the
    right answer: an entry should not name a source it does not use.
    """
    findings = []
    for entry in runtimes:
        cited: dict[str, int] = {}
        for fact in entry.facts:
            match = SOURCE_RE.match(fact.source)
            if match:
                cited[match.group("path")] = cited.get(match.group("path"), 0) + 1
        spans: dict[str, list[tuple[int, int]]] = {}
        for source in entry.meta.get("sources") or []:
            if not isinstance(source, dict):
                continue
            declared_path = str(source.get("path", ""))
            if declared_path.startswith("reference/"):
                declared_path = declared_path[len("reference/") :]
            window = re.fullmatch(r"(?P<start>\d+)-(?P<end>\d+)", str(source.get("lines", "")))
            if not window:
                continue
            spans.setdefault(declared_path, []).append(
                (int(window.group("start")), int(window.group("end")))
            )
        for declared_path, windows in sorted(spans.items()):
            target = reference_root / declared_path
            if not target.is_file():
                continue
            length = len(target.read_text(encoding="utf-8").splitlines())
            over = [w for w in windows if w[1] > length]
            if over:
                findings.append(
                    Finding(
                        "source-window",
                        str(entry.path),
                        f"declares {declared_path} "
                        + ", ".join(f"{a}-{b}" for a, b in sorted(over))
                        + f"; the file has {length} lines",
                    )
                )
                continue
            covered = len({line for a, b in windows for line in range(a, b + 1)})
            allowance = MAX_RANGE_LINES * cited.get(declared_path, 0)
            if covered > allowance:
                findings.append(
                    Finding(
                        "source-window",
                        str(entry.path),
                        f"declares {covered} lines of {declared_path} for "
                        f"{cited.get(declared_path, 0)} fact(s); the allowance is "
                        f"{allowance}",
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
    findings.extend(_check_source_window(runtimes, reference_root))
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
