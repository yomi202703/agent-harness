"""On-disk shape of a dictionary entry.

Two shelves live under `reference/`: `runtimes/` holds facts fetched from
outside, `patterns/` holds observations made here. This module is the only
place that knows how either is written down. It parses and validates; it
judges nothing and writes nothing.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import yaml

PROVENANCE = ("local-primary", "vendor-doc", "third-party")
RUNTIME_STATUS = ("current", "stale", "superseded")
PATTERN_STATUS = ("observed", "established")

RUNTIME_FIELDS = (
    "last_verified",
    "stale_after",
    "status",
    "provenance",
    "verify_locally",
    "sources",
)
PATTERN_FIELDS = ("status", "n", "provenance")


@dataclass(frozen=True)
class Fact:
    anchor: str
    value: str
    since: str
    source: str
    status: str = "current"


@dataclass(frozen=True)
class Entry:
    path: Path
    shelf: str
    meta: dict
    body: str
    facts: list[Fact] = field(default_factory=list)


def split_frontmatter(text: str) -> tuple[dict, str]:
    """Return (frontmatter mapping, body). Raise ValueError if absent."""
    if not text.startswith("---\n"):
        raise ValueError("no frontmatter")
    end = text.find("\n---\n", 3)
    if end == -1:
        raise ValueError("no frontmatter terminator")
    meta = yaml.safe_load(text[4:end]) or {}
    if not isinstance(meta, dict):
        raise ValueError("frontmatter is not a mapping")
    return meta, text[end + 5 :]


def parse_facts(body: str) -> list[Fact]:
    """Read `## anchor` blocks with value/since/source/status lines."""
    facts: list[Fact] = []
    anchor: str | None = None
    fields: dict[str, str] = {}

    def flush() -> None:
        if anchor is None:
            return
        facts.append(
            Fact(
                anchor=anchor,
                value=fields.get("value", ""),
                since=fields.get("since", ""),
                source=fields.get("source", ""),
                status=fields.get("status", "current"),
            )
        )

    for line in body.splitlines():
        if line.startswith("## "):
            flush()
            anchor = line[3:].strip()
            fields = {}
        elif anchor is not None and ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            if key in ("value", "since", "source", "status"):
                fields[key] = value.strip()
    flush()
    return facts


def load_entry(path: Path, shelf: str) -> Entry:
    meta, body = split_frontmatter(path.read_text(encoding="utf-8"))
    facts = parse_facts(body) if shelf == "runtimes" else []
    return Entry(path=path, shelf=shelf, meta=meta, body=body, facts=facts)


def load_shelf(reference_root: Path, shelf: str) -> list[Entry]:
    directory = reference_root / shelf
    if not directory.is_dir():
        return []
    return [load_entry(p, shelf) for p in sorted(directory.glob("*.md"))]


def validate_entry(entry: Entry) -> list[str]:
    """Return field-level complaints. An empty list means the entry is well formed."""
    errors: list[str] = []
    meta = entry.meta
    required = RUNTIME_FIELDS if entry.shelf == "runtimes" else PATTERN_FIELDS
    for name in required:
        if name not in meta:
            errors.append(f"missing field: {name}")
    if errors:
        return errors

    provenance = meta["provenance"]
    if provenance not in PROVENANCE:
        errors.append(
            "provenance must be one of "
            + ", ".join(PROVENANCE)
            + f": {provenance!r}"
        )

    if entry.shelf == "runtimes":
        if meta["status"] not in RUNTIME_STATUS:
            errors.append(
                "status must be one of " + ", ".join(RUNTIME_STATUS) + f": {meta['status']!r}"
            )
        for name in ("last_verified", "stale_after"):
            if not isinstance(meta[name], dt.date):
                errors.append(f"{name} must be an absolute date")
        if not isinstance(meta["verify_locally"], bool):
            errors.append("verify_locally must be a boolean")
    else:
        status, n = meta["status"], meta["n"]
        if status not in PATTERN_STATUS:
            errors.append(
                "status must be one of " + ", ".join(PATTERN_STATUS) + f": {status!r}"
            )
        elif not isinstance(n, int) or n < 1:
            errors.append(f"n must be a positive integer: {n!r}")
        elif (status == "observed") != (1 <= n <= 2):
            errors.append(f"status {status!r} disagrees with n={n}")
    return errors


def render_index(entries: list[Entry]) -> str:
    """One table, oldest verification first, so the weakest row is read first."""
    rows = sorted(
        entries,
        key=lambda e: (str(e.meta.get("last_verified", "")), e.path.name),
    )
    lines = [
        "# Dictionary index",
        "",
        "Oldest verification first. Read the entry before proposing a form.",
        "",
        "| entry | shelf | last_verified | status | provenance |",
        "|---|---|---|---|---|",
    ]
    for entry in rows:
        meta = entry.meta
        lines.append(
            f"| [{entry.path.name}]({entry.shelf}/{entry.path.name}) "
            f"| {entry.shelf} "
            f"| {meta.get('last_verified', '-')} "
            f"| {meta.get('status', '-')} "
            f"| {meta.get('provenance', '-')} |"
        )
    return "\n".join(lines) + "\n"


def write_index(reference_root: Path) -> None:
    """Regenerate reference/INDEX.md from both shelves."""
    entries = load_shelf(reference_root, "runtimes") + load_shelf(reference_root, "patterns")
    (reference_root / "INDEX.md").write_text(render_index(entries), encoding="utf-8")
