#!/usr/bin/env python3
"""Local-first attention telemetry and evidence reports for personal-ops."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import date as date_type
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse

import personal_ops


SCHEMA_VERSION = 1
SAFE_DATA_KEYS = {
    "notification_type",
    "agent_type",
    "status",
    "app",
    "window",
    "url_host",
    "afk",
    "duration_s",
}


def telemetry_home(raw: str | None = None) -> Path:
    value = raw or os.environ.get("PERSONAL_OPS_TELEMETRY_HOME") or "~/.local/share/personal-ops-telemetry"
    return Path(value).expanduser().resolve()


def ops_home(raw: str | None = None) -> Path:
    value = raw or os.environ.get("PERSONAL_OPS_HOME") or "~/personal-ops"
    return Path(value).expanduser().resolve()


def parse_at(raw: str | None) -> datetime:
    if not raw:
        return personal_ops.now()
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone()


def sanitize_data(value: dict[str, Any] | None) -> dict[str, Any]:
    if not value:
        return {}
    clean: dict[str, Any] = {}
    for key in SAFE_DATA_KEYS:
        item = value.get(key)
        if isinstance(item, (str, int, float, bool)) or item is None:
            clean[key] = personal_ops.redact(item) if isinstance(item, str) else item
    return clean


def make_event(
    *,
    kind: str,
    source: str,
    device: str | None = None,
    at: str | None = None,
    session: str = "",
    project: str = "",
    cwd: str = "",
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stamp = parse_at(at)
    return {
        "schema_version": SCHEMA_VERSION,
        "id": personal_ops.new_id("E"),
        "at": stamp.isoformat(timespec="microseconds"),
        "device": personal_ops.safe_device(device),
        "source": personal_ops.safe_slug(source, "unknown", 48),
        "kind": kind,
        "session": session[:200],
        "project": project[:500],
        "cwd": cwd[:1000],
        "data": sanitize_data(data),
    }


def write_event(
    event: dict[str, Any],
    *,
    raw_root: Path,
    personal_root: Path | None = None,
) -> tuple[Path, Path | None]:
    stamp = parse_at(str(event["at"]))
    day = stamp.date().isoformat()
    device = personal_ops.safe_device(str(event.get("device") or ""))
    raw_path = raw_root / "raw" / f"{day}.{device}.jsonl"
    personal_ops.append_jsonl(raw_path, event)
    normalized_path = None
    if personal_root is not None:
        personal_ops.init_home(personal_root)
        normalized_path = personal_root / "00-inbox" / "pending" / "telemetry" / f"{day}.{device}.jsonl"
        personal_ops.append_jsonl(normalized_path, event)
    return raw_path, normalized_path


def deterministic_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha256("\0".join(parts).encode("utf-8", errors="replace")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def existing_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    found = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and isinstance(value.get("id"), str):
            found.add(value["id"])
    return found


def record(args: argparse.Namespace) -> None:
    extra = json.loads(args.data_json) if args.data_json else {}
    if not isinstance(extra, dict):
        raise SystemExit("--data-json must contain an object")
    event = make_event(
        kind=args.kind,
        source=args.source,
        device=args.device,
        at=args.at,
        session=args.session or "",
        project=args.project or "",
        cwd=args.cwd or "",
        data=extra,
    )
    raw, normalized = write_event(
        event,
        raw_root=telemetry_home(args.telemetry_home),
        personal_root=ops_home(args.ops_home) if args.ops_home else None,
    )
    print(json.dumps({"event": event["id"], "raw": str(raw), "normalized": str(normalized) if normalized else None}))


def activitywatch_buckets(value: Any) -> Iterable[tuple[str, dict[str, Any]]]:
    if isinstance(value, dict) and isinstance(value.get("buckets"), dict):
        value = value["buckets"]
    if isinstance(value, dict):
        for bucket_id, bucket in value.items():
            if isinstance(bucket, dict):
                yield str(bucket_id), bucket


def import_activitywatch(args: argparse.Namespace) -> None:
    source = Path(args.path).expanduser().resolve()
    value = json.loads(source.read_text(encoding="utf-8"))
    raw_root = telemetry_home(args.telemetry_home)
    personal_root = ops_home(args.ops_home) if args.ops_home else None
    device = personal_ops.safe_device(args.device)
    imported = skipped = 0
    known_by_path: dict[Path, set[str]] = {}
    for bucket_id, bucket in activitywatch_buckets(value):
        events = bucket.get("events") or []
        bucket_type = str(bucket.get("type") or bucket.get("event_type") or bucket_id)
        for item in events:
            if not isinstance(item, dict) or not item.get("timestamp"):
                continue
            stamp = parse_at(str(item["timestamp"]))
            details = item.get("data") if isinstance(item.get("data"), dict) else {}
            duration = item.get("duration")
            if "afk" in bucket_type.lower():
                status = str(details.get("status") or "")
                kind = "system.afk"
                data = {"afk": status == "afk", "status": status, "duration_s": duration}
            elif "window" in bucket_type.lower():
                raw_url = str(details.get("url") or "")
                kind = "system.active_window"
                data = {
                    "app": str(details.get("app") or "")[:200],
                    "window": personal_ops.redact(str(details.get("title") or details.get("window") or ""))[:500],
                    "url_host": urlparse(raw_url).hostname or "",
                    "duration_s": duration,
                }
            else:
                continue
            event = make_event(
                kind=kind,
                source="activitywatch",
                device=device,
                at=stamp.isoformat(),
                data=data,
            )
            event["id"] = deterministic_id("AW", bucket_id, str(item.get("id") or ""), event["at"], json.dumps(data, sort_keys=True))
            raw_path = raw_root / "raw" / f"{stamp.date().isoformat()}.{device}.jsonl"
            known = known_by_path.setdefault(raw_path, existing_ids(raw_path))
            if event["id"] in known:
                skipped += 1
                continue
            write_event(event, raw_root=raw_root, personal_root=personal_root)
            known.add(event["id"])
            imported += 1
    print(json.dumps({"source": str(source), "imported": imported, "skipped": skipped}))


def iter_events(root: Path, day: str) -> Iterable[dict[str, Any]]:
    pending = root / "00-inbox" / "pending" / "telemetry"
    if not pending.exists():
        return
    for path in sorted(pending.glob(f"{day}.*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                yield value


def event_time(value: dict[str, Any]) -> datetime:
    return parse_at(str(value["at"]))


def paired_intervals(events: list[dict[str, Any]]) -> list[tuple[datetime, datetime, str]]:
    starts: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    intervals: list[tuple[datetime, datetime, str]] = []
    for value in sorted(events, key=event_time):
        key = (str(value.get("device") or ""), str(value.get("session") or ""))
        kind = value.get("kind")
        if kind == "ai.user_prompted":
            starts[key].append(event_time(value))
        elif kind == "ai.turn_completed" and starts[key]:
            start = starts[key].pop(0)
            end = event_time(value)
            if end >= start:
                intervals.append((start, end, key[1]))
    return intervals


def peak_concurrency(intervals: list[tuple[datetime, datetime, str]]) -> int:
    edges: list[tuple[datetime, int]] = []
    for start, end, _ in intervals:
        edges.extend(((start, 1), (end, -1)))
    current = peak = 0
    for _, delta in sorted(edges, key=lambda item: (item[0], item[1])):
        current += delta
        peak = max(peak, current)
    return peak


def completion_delays(events: list[dict[str, Any]]) -> list[float]:
    last_completed: dict[tuple[str, str], datetime] = {}
    delays: list[float] = []
    for value in sorted(events, key=event_time):
        key = (str(value.get("device") or ""), str(value.get("session") or ""))
        if value.get("kind") == "ai.turn_completed":
            last_completed[key] = event_time(value)
        elif value.get("kind") == "ai.user_prompted" and key in last_completed:
            delay = (event_time(value) - last_completed.pop(key)).total_seconds()
            if delay >= 0:
                delays.append(delay)
    return delays


def format_duration(seconds: float) -> str:
    minutes = int(round(seconds / 60))
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m" if hours else f"{minutes}m"


def report(args: argparse.Namespace) -> None:
    root = ops_home(args.ops_home)
    personal_ops.init_home(root)
    day = args.date or personal_ops.now().date().isoformat()
    date_type.fromisoformat(day)
    events = list(iter_events(root, day))
    kinds = Counter(str(value.get("kind") or "unknown") for value in events)
    sessions = {str(value.get("session")) for value in events if value.get("session")}
    devices = {str(value.get("device")) for value in events if value.get("device")}
    intervals = paired_intervals(events)
    delays = completion_delays(events)
    duration = sum((end - start).total_seconds() for start, end, _ in intervals)
    evidence = {
        "schema_version": SCHEMA_VERSION,
        "date": day,
        "event_count": len(events),
        "devices": sorted(devices),
        "sessions": len(sessions),
        "counts": dict(sorted(kinds.items())),
        "paired_agent_turns": len(intervals),
        "observed_agent_run_seconds": duration,
        "peak_observed_concurrency": peak_concurrency(intervals),
        "completion_to_next_prompt_seconds": delays,
        "limitations": [
            "Only paired user-prompt to turn-completed intervals are counted as observed agent runtime.",
            "Foreground, AFK, human review time, and work purpose are unavailable unless separate adapters provide them.",
            "Completion-to-next-prompt delay does not prove review time or distraction.",
        ],
    }
    review = root / "30-reviews" / "daily" / day[:4] / day[5:7] / day[8:10]
    review.mkdir(parents=True, exist_ok=True)
    personal_ops.atomic_json(review / "EVIDENCE.json", evidence)
    lines = [
        f"# Evidence for {day}",
        "",
        "## Observed",
        "",
        f"- Devices: {len(devices)} ({', '.join(sorted(devices)) or 'none'})",
        f"- AI sessions seen: {len(sessions)}",
        f"- User prompts: {kinds.get('ai.user_prompted', 0)}",
        f"- Completed AI turns: {kinds.get('ai.turn_completed', 0)}",
        f"- Permission waits: {kinds.get('ai.permission_waiting', 0)}",
        f"- Paired agent turns: {len(intervals)}",
        f"- Observed paired agent runtime: {format_duration(duration)}",
        f"- Peak observed concurrent turns: {peak_concurrency(intervals)}",
        f"- Median completion-to-next-prompt delay: {format_duration(sorted(delays)[len(delays)//2]) if delays else 'unknown'}",
        "",
        "## Event counts",
        "",
    ]
    lines.extend(f"- `{kind}`: {count}" for kind, count in sorted(kinds.items()))
    lines.extend([
        "",
        "## Unknown",
        "",
        "- Foreground and AFK are unknown until a system activity adapter is enabled.",
        "- Human review time and the purpose of each interval cannot be inferred from lifecycle events alone.",
        "- This report records observations; it does not infer productivity, cognitive load, or causality.",
        "",
        "## Questions for reconstruction",
        "",
        "_Add at most one or two questions only when an interval is decision-relevant and ambiguous._",
        "",
    ])
    personal_ops.atomic_text(review / "EVIDENCE.md", "\n".join(lines))
    print(json.dumps({"report": str(review / "EVIDENCE.md"), "events": len(events), "paired_turns": len(intervals)}))


def short_cwd(cwd: str | None) -> str:
    return (cwd or "").replace(str(Path.home()), "~") or "(no cwd)"


def feed_events(root: Path, day: str) -> list[dict[str, Any]]:
    """Lifecycle events for the day from pending/telemetry (live) plus any
    already-reviewed shards under routed/reviewed/<day>/, de-duplicated by id."""
    events: list[dict[str, Any]] = list(iter_events(root, day))
    reviewed = root / "00-inbox" / "routed" / "reviewed" / day
    if reviewed.exists():
        for path in sorted(reviewed.rglob(f"{day}.*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    value = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(value, dict):
                    events.append(value)
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for value in events:
        if not (value.get("kind") and value.get("at")):
            continue
        ident = str(value.get("id") or id(value))
        if ident in seen:
            continue
        seen.add(ident)
        unique.append(value)
    return unique


def build_feed(
    events: list[dict[str, Any]],
    min_work_seconds: float,
    idle_gap_seconds: float,
    finished_window_seconds: float | None = None,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """Deterministic per-session attention feed (no LLM). Emits two lists:

    blocked  ── a permission_waiting with no later resolving event
                (user_prompted / turn_completed / session_ended) by as_of.
    finished ── a turn_completed after continuous work >= min_work_seconds with
                no user_prompted within idle_gap_seconds after it (session went
                quiet). Stale finishes (older than finished_window_seconds) are
                dropped so the feed stays a live surface, not a day log.
    """
    ordered = sorted(events, key=event_time)
    if not ordered:
        return {"as_of": as_of, "blocked": [], "finished": []}
    if as_of is None:
        as_of = event_time(ordered[-1])

    by_session: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for value in ordered:
        by_session[str(value.get("session") or "(none)")].append(value)

    blocked: list[dict[str, Any]] = []
    finished: list[dict[str, Any]] = []
    for sid, evs in by_session.items():
        prompts = [event_time(v) for v in evs if v.get("kind") == "ai.user_prompted"]
        work_start: datetime | None = None
        last_block: tuple[datetime, str] | None = None
        last_cwd = ""
        for value in evs:
            moment = event_time(value)
            kind = value.get("kind")
            last_cwd = value.get("cwd") or last_cwd
            if kind == "ai.user_prompted":
                work_start = work_start or moment
                last_block = None
            elif kind == "ai.session_started":
                work_start = work_start or moment
            elif kind == "ai.permission_waiting":
                last_block = (moment, value.get("cwd") or last_cwd)
            elif kind == "ai.turn_completed":
                last_block = None
                if work_start is not None:
                    span = (moment - work_start).total_seconds()
                    nxt = next((p for p in prompts if p > moment), None)
                    quiet = nxt is None or (nxt - moment).total_seconds() > idle_gap_seconds
                    if span >= min_work_seconds and quiet:
                        finished.append({
                            "session": sid,
                            "cwd": short_cwd(last_cwd),
                            "at": moment,
                            "work_seconds": span,
                            "age_seconds": (as_of - moment).total_seconds(),
                        })
                    if quiet:
                        work_start = None
            elif kind == "ai.session_ended":
                last_block = None
                work_start = None
        if last_block is not None:
            moment, cwd = last_block
            blocked.append({
                "session": sid,
                "cwd": short_cwd(cwd),
                "at": moment,
                "waiting_seconds": (as_of - moment).total_seconds(),
            })
    blocked.sort(key=lambda row: -row["waiting_seconds"])
    finished.sort(key=lambda row: row["age_seconds"])
    if finished_window_seconds is not None:
        finished = [row for row in finished if row["age_seconds"] <= finished_window_seconds]
    return {"as_of": as_of, "blocked": blocked, "finished": finished}


def feed(args: argparse.Namespace) -> None:
    root = ops_home(args.ops_home)
    personal_ops.init_home(root)
    day = args.date or personal_ops.now().date().isoformat()
    date_type.fromisoformat(day)
    window = None if args.finished_window_min == 0 else args.finished_window_min * 60
    result = build_feed(
        feed_events(root, day),
        min_work_seconds=args.min_work_min * 60,
        idle_gap_seconds=args.idle_gap_min * 60,
        finished_window_seconds=window,
    )
    if args.json:
        payload = {
            "date": day,
            "as_of": result["as_of"].isoformat() if result["as_of"] else None,
            "blocked": [{**row, "at": row["at"].isoformat()} for row in result["blocked"]],
            "finished": [{**row, "at": row["at"].isoformat()} for row in result["finished"]],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return
    as_of = result["as_of"]
    header = as_of.strftime("%H:%M") if as_of else "-"
    print(f"# attention feed {day} (as of {header}, min-work {args.min_work_min:g}m)\n")
    print(f"## BLOCKED ({len(result['blocked'])}) - waiting on you")
    for row in result["blocked"][:20]:
        print(f"  - {format_duration(row['waiting_seconds']):>7}  {row['session'][:8]}  "
              f"{row['cwd']}  (since {row['at'].strftime('%H:%M')})")
    if not result["blocked"]:
        print("  (none)")
    print(f"\n## FINISHED ({len(result['finished'])}) - long unattended run went quiet")
    for row in result["finished"][:20]:
        print(f"  - {format_duration(row['work_seconds']):>7} work  {row['session'][:8]}  "
              f"{row['cwd']}  (done {row['at'].strftime('%H:%M')}, {format_duration(row['age_seconds'])} ago)")
    if not result["finished"]:
        print("  (none)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--telemetry-home")
    parser.add_argument("--ops-home")
    parser.add_argument("--device")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("record")
    add.add_argument("--kind", required=True)
    add.add_argument("--source", required=True)
    add.add_argument("--at")
    add.add_argument("--session")
    add.add_argument("--project")
    add.add_argument("--cwd")
    add.add_argument("--data-json")
    add.set_defaults(func=record)

    aw = sub.add_parser("import-activitywatch")
    aw.add_argument("path", help="ActivityWatch JSON export containing buckets and events")
    aw.set_defaults(func=import_activitywatch)

    make_report = sub.add_parser("report")
    make_report.add_argument("date", nargs="?")
    make_report.set_defaults(func=report)

    make_feed = sub.add_parser("feed")
    make_feed.add_argument("date", nargs="?")
    make_feed.add_argument("--min-work-min", type=float, default=10.0)
    make_feed.add_argument("--idle-gap-min", type=float, default=15.0)
    make_feed.add_argument("--finished-window-min", type=float, default=120.0,
                           help="drop finished items older than this many minutes (0 keeps all)")
    make_feed.add_argument("--json", action="store_true")
    make_feed.set_defaults(func=feed)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
