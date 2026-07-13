#!/usr/bin/env python3
"""Build a bounded, redacted inventory of Claude Code user prompts."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path


SECRET_PATTERNS = [
    re.compile(r"(?i)\b(api[_-]?key|token|secret|password)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"\b(?:sk|ghp|github_pat)_[A-Za-z0-9_-]{10,}\b"),
]


def redact(value: str) -> str:
    for pattern in SECRET_PATTERNS:
        value = pattern.sub(lambda match: f"{match.group(1)}=[REDACTED]" if match.lastindex else "[REDACTED]", value)
    return value


def iso_time(timestamp_ms: int | float | None) -> str | None:
    if timestamp_ms is None:
        return None
    return datetime.fromtimestamp(float(timestamp_ms) / 1000, tz=timezone.utc).isoformat()


def even_sample(rows: list[dict], limit: int) -> list[dict]:
    if limit <= 0 or len(rows) <= limit:
        return rows
    if limit == 1:
        return [rows[-1]]
    indexes = [round(index * (len(rows) - 1) / (limit - 1)) for index in range(limit)]
    return [rows[index] for index in dict.fromkeys(indexes)]


def parse_date(value: str, end: bool = False) -> datetime:
    parsed = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return parsed + timedelta(days=1) if end else parsed


def load_rows(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            session_id = row.get("sessionId") or row.get("session_id")
            display = row.get("display")
            timestamp = row.get("timestamp")
            if not session_id or not isinstance(display, str) or timestamp is None:
                continue
            rows.append(
                {
                    "session_id": session_id,
                    "project": row.get("project"),
                    "timestamp_ms": timestamp,
                    "at": iso_time(timestamp),
                    "line": line_number,
                    "text": display,
                    "kind": "control" if display.lstrip().startswith("/") else "prompt",
                }
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path, default=Path.home() / ".claude" / "history.jsonl")
    parser.add_argument("--session", action="append", default=[])
    parser.add_argument("--query", action="append", default=[], help="case-insensitive literal; repeat for OR")
    parser.add_argument("--since")
    parser.add_argument("--until")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--max-sessions", type=int, default=20)
    parser.add_argument("--max-messages", type=int, default=12)
    parser.add_argument("--max-chars", type=int, default=1200)
    parser.add_argument("--include-controls", action="store_true")
    args = parser.parse_args()

    rows = load_rows(args.history)
    if not args.include_controls:
        rows = [row for row in rows if row["kind"] != "control"]

    if args.session:
        selected = set(args.session)
        rows = [row for row in rows if row["session_id"] in selected]
    else:
        now = datetime.now(timezone.utc)
        lower = parse_date(args.since) if args.since else now - timedelta(days=args.days)
        upper = parse_date(args.until, end=True) if args.until else now
        rows = [row for row in rows if lower.timestamp() * 1000 <= row["timestamp_ms"] < upper.timestamp() * 1000]

    if args.query:
        needles = [query.casefold() for query in args.query]
        rows = [row for row in rows if any(needle in row["text"].casefold() for needle in needles)]

    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["session_id"]].append(row)

    ordered = sorted(grouped.items(), key=lambda item: max(row["timestamp_ms"] for row in item[1]), reverse=True)
    ordered = ordered[: max(args.max_sessions, 0)]
    sessions = []
    for session_id, items in ordered:
        items.sort(key=lambda row: (row["timestamp_ms"], row["line"]))
        sampled = even_sample(items, args.max_messages)
        sessions.append(
            {
                "session_id": session_id,
                "project": next((row["project"] for row in reversed(items) if row["project"]), None),
                "start": items[0]["at"],
                "end": items[-1]["at"],
                "available_messages": len(items),
                "sampled_messages": [
                    {
                        "at": row["at"],
                        "source": f"{args.history}:{row['line']}",
                        "text": redact(row["text"][: args.max_chars]),
                    }
                    for row in sampled
                ],
            }
        )

    print(
        json.dumps(
            {
                "schema": "self-model-claude-evidence/v1",
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "source": str(args.history),
                "coverage": {
                    "selected_session_ids": args.session,
                    "queries": args.query,
                    "matched_sessions": len(grouped),
                    "returned_sessions": len(sessions),
                },
                "constraints": {
                    "user_prompts_only": True,
                    "raw_transcripts_read": False,
                    "assistant_messages_included": False,
                    "bounded": True,
                },
                "sessions": sessions,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
