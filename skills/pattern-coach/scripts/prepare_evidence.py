#!/usr/bin/env python3
"""Build a bounded, source-addressable evidence pack from personal-ops data."""

from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any


SECRET_PATTERNS = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\b(?:ghp|github_pat)_[A-Za-z0-9_]{16,}\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*[^\s,;]{8,}"), r"\1=[REDACTED]"),
)
REVIEW_FILES = ("SUMMARY.md", "HARVEST.md", "HANDOFF.md")


def redact(text: str) -> str:
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def dates_for(args: argparse.Namespace) -> list[date]:
    if args.date:
        return [date.fromisoformat(args.date)]
    end = date.fromisoformat(args.end) if args.end else datetime.now().astimezone().date() - timedelta(days=1)
    return [end - timedelta(days=offset) for offset in reversed(range(args.days))]


def review_dir(root: Path, day: date) -> Path:
    return root / "30-reviews" / "daily" / day.strftime("%Y/%m/%d")


def meaningful_markdown(text: str) -> bool:
    content = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped in {"_None yet._", "_No evidence._"}:
            continue
        content.append(stripped)
    return bool(content)


def even_sample(values: list[Any], limit: int) -> list[Any]:
    if len(values) <= limit:
        return values
    if limit <= 1:
        return values[-1:]
    indexes = [round(index * (len(values) - 1) / (limit - 1)) for index in range(limit)]
    return [values[index] for index in indexes]


def load_review(root: Path, day: date, max_chars: int) -> dict[str, Any] | None:
    folder = review_dir(root, day)
    documents = []
    for name in REVIEW_FILES:
        path = folder / name
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            if meaningful_markdown(text):
                documents.append({"id": f"review:{day}:{name}", "path": str(path), "text": redact(text)[:max_chars]})
    if not documents:
        return None
    return {"date": day.isoformat(), "mode": "review", "documents": documents}


def pending_paths(root: Path, day: date) -> list[Path]:
    base = root / "00-inbox" / "pending"
    return sorted(base.rglob(f"{day.isoformat()}.*.jsonl")) if base.exists() else []


def load_lifecycle(root: Path, day: date, limit: int) -> tuple[list[dict[str, Any]], int]:
    base = root / "00-inbox" / "routed"
    paths = sorted(base.glob(f"{day.isoformat()}.*.jsonl")) if base.exists() else []
    events = []
    for path in paths:
        with path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = json.loads(redact(json.dumps(value.get("payload") or {}, ensure_ascii=False)))
                events.append(
                    {
                        "id": f"lifecycle:{day}:{len(events) + 1}",
                        "at": value.get("at"),
                        "device": value.get("device"),
                        "kind": value.get("kind"),
                        "entity": value.get("entity"),
                        "payload": payload,
                        "source_ref": {"shard": str(path), "line": line_number},
                    }
                )
    sampled = even_sample(events, limit)
    for index, event in enumerate(sampled, 1):
        event["id"] = f"lifecycle:{day}:{index}"
    return sampled, len(events)


def load_pending(root: Path, day: date, max_events: int, max_chars: int) -> dict[str, Any]:
    events = []
    for path in pending_paths(root, day):
        with path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                text = redact(str(value.get("text") or ""))[:max_chars]
                events.append(
                    {
                        "id": f"event:{day}:{len(events) + 1}",
                        "at": value.get("at"),
                        "device": value.get("device"),
                        "surface": value.get("surface"),
                        "session": value.get("session"),
                        "cwd": value.get("cwd"),
                        "text": text,
                        "text_sha256": value.get("text_sha256"),
                        "source_ref": {"shard": str(path), "line": line_number, "upstream": value.get("source"), "byte_offset": value.get("byte_offset")},
                    }
                )
    sampled = even_sample(events, max_events)
    for index, event in enumerate(sampled, 1):
        event["id"] = f"event:{day}:{index}"
    lifecycle, available_lifecycle = load_lifecycle(root, day, max_events)
    return {
        "date": day.isoformat(),
        "mode": "event-fallback",
        "events": sampled,
        "available_events": len(events),
        "lifecycle_events": lifecycle,
        "available_lifecycle_events": available_lifecycle,
    }


def build_pack(args: argparse.Namespace) -> dict[str, Any]:
    root = Path(args.home).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"personal-ops home not found: {root}")
    days = dates_for(args)
    coverage = []
    for day in days:
        review = load_review(root, day, args.max_review_chars)
        coverage.append(review or load_pending(root, day, args.max_events_per_day, args.max_event_chars))
    surfaces = sorted({event.get("surface") for item in coverage for event in item.get("events", []) if event.get("surface")})
    devices = sorted({event.get("device") for item in coverage for event in item.get("events", []) if event.get("device")})
    return {
        "schema": "pattern-coach-evidence/v1",
        "window": {"start": days[0].isoformat(), "end": days[-1].isoformat(), "days": len(days)},
        "devices_seen_in_fallback": devices,
        "surfaces_seen_in_fallback": surfaces,
        "coverage": coverage,
        "constraints": {"raw_transcripts_read": False, "history_read": False, "max_events_per_day": args.max_events_per_day},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", default="~/personal-ops")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--date")
    group.add_argument("--days", type=int, default=7)
    parser.add_argument("--end", help="last day for --days; defaults to yesterday")
    parser.add_argument("--max-events-per-day", type=int, default=40)
    parser.add_argument("--max-event-chars", type=int, default=1000)
    parser.add_argument("--max-review-chars", type=int, default=8000)
    args = parser.parse_args()
    if args.days < 1 or args.max_events_per_day < 1:
        parser.error("days and event limit must be positive")
    print(json.dumps(build_pack(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
