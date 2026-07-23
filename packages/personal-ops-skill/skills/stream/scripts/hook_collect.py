#!/usr/bin/env python3
"""Non-blocking Claude Code hook adapter for personal-ops ingestion."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

import personal_ops
import attention_events


def hook_input() -> dict[str, Any]:
    try:
        value = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid hook JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("hook input must be an object")
    return value


def log_error(root: Path, event_name: str, exc: Exception) -> None:
    try:
        personal_ops.append_jsonl(
            root / "90-system" / "hook-errors" / f"{personal_ops.now().date().isoformat()}.jsonl",
            {
                "at": personal_ops.iso_now(),
                "hook_event": event_name,
                "error_type": type(exc).__name__,
                "error": personal_ops.redact(str(exc))[:2000],
            },
        )
    except Exception:
        pass


def collect_transcript(root: Path, payload: dict[str, Any], device: str | None, surface: str) -> None:
    raw_path = payload.get("transcript_path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return
    path = Path(raw_path).expanduser()
    if not path.is_file():
        return
    args = argparse.Namespace(
        home=str(root), path=str(path), surface=surface, device=device,
        text_mode="excerpt", max_chars=4000, start_at="beginning",
    )
    saved_stdout = sys.stdout
    try:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
        personal_ops.scan_jsonl(args)
    finally:
        if sys.stdout is not saved_stdout:
            sys.stdout.close()
        sys.stdout = saved_stdout


def collect_lifecycle(root: Path, payload: dict[str, Any], event_name: str, device: str | None, telemetry_root: Path, surface: str) -> None:
    kind_by_event = {
        "SessionStart": "ai.session_started",
        "UserPromptSubmit": "ai.user_prompted",
        "Stop": "ai.turn_completed",
        "SessionEnd": "ai.session_ended",
        "Notification": "ai.notification",
        "SubagentStart": "ai.subagent_started",
        "SubagentStop": "ai.subagent_completed",
    }
    kind = kind_by_event[event_name]
    notification_type = str(payload.get("notification_type") or "")
    if event_name == "Notification" and notification_type == "permission_prompt":
        kind = "ai.permission_waiting"
    event = attention_events.make_event(
        kind=kind,
        source=surface,
        device=device,
        session=str(payload.get("session_id") or payload.get("sessionId") or ""),
        project=str(payload.get("project") or ""),
        cwd=str(payload.get("cwd") or ""),
        data={
            "notification_type": notification_type,
            "agent_type": str(payload.get("agent_type") or ""),
        },
    )
    attention_events.write_event(event, raw_root=telemetry_root, personal_root=root)


def reads_reviews_here(root: Path, cwd: str) -> bool:
    """Whether this session is a place the owner would actually read a review.

    The ready-announcement is once-only: writing its marker consumes it. Any
    session used to consume it, so it landed in whichever session happened to
    start first after a compile and vanished there. Restricting the marker to
    sessions under the personal-ops home means an unrelated session no longer
    burns it, and the announcement waits instead.
    """
    if not cwd:
        return False
    try:
        Path(cwd).expanduser().resolve().relative_to(root)
    except (ValueError, OSError):
        return False
    return True


def review_notifications(root: Path, cwd: str = "") -> list[str]:
    yesterday = personal_ops.now().date() - timedelta(days=1)
    date = yesterday.isoformat()
    shards = list((root / "00-inbox" / "pending").rglob(f"{date}.*.jsonl"))
    review = root / "30-reviews" / "daily" / date[:4] / date[5:7] / date[8:10]
    messages = []
    manifest = review / "COMPLETION.json"
    if manifest.is_file() and reads_reviews_here(root, cwd):
        raw = manifest.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        marker = review / ".completion-announced"
        if not marker.is_file() or marker.read_text(encoding="utf-8").strip() != digest:
            value = json.loads(raw)
            counts = value.get("counts", {}) if isinstance(value, dict) else {}
            ready = sum(int(count) for count in counts.values()) if isinstance(counts, dict) else 0
            messages.append(f"personal-ops: {date} daily review is ready ({ready} source event(s)): {review}")
            personal_ops.atomic_text(marker, digest + "\n")
    if shards:
        messages.append(f"personal-ops: {date} still has {len(shards)} pending source shard(s); the next daily review will include them.")
    return messages


def review_reminder(root: Path, cwd: str = "") -> str | None:
    """Compatibility wrapper for callers expecting one message."""
    messages = review_notifications(root, cwd)
    return "\n".join(messages) if messages else None


def prepare_yesterday_evidence(root: Path) -> None:
    """Build yesterday's deterministic telemetry report once, when data exists."""
    yesterday = personal_ops.now().date() - timedelta(days=1)
    date = yesterday.isoformat()
    telemetry = root / "00-inbox" / "pending" / "telemetry"
    shards = list(telemetry.glob(f"{date}.*.jsonl"))
    report = root / "30-reviews" / "daily" / date[:4] / date[5:7] / date[8:10] / "EVIDENCE.md"
    if not shards or report.exists():
        return
    args = argparse.Namespace(ops_home=str(root), date=date)
    saved_stdout = sys.stdout
    try:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
        attention_events.report(args)
    finally:
        if sys.stdout is not saved_stdout:
            sys.stdout.close()
        sys.stdout = saved_stdout


def self_model_update_notice(root: Path) -> str | None:
    base = root / "30-reviews" / "self-model" / "weekly"
    summary = base / "latest-summary.txt"
    if not summary.exists():
        return None
    text = summary.read_text(encoding="utf-8").strip()
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    marker = base / "latest-summary.seen"
    if marker.exists() and marker.read_text(encoding="utf-8").strip() == digest:
        return None
    personal_ops.atomic_text(marker, digest + "\n")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--event",
        choices=("SessionStart", "UserPromptSubmit", "Stop", "SessionEnd", "Notification", "SubagentStart", "SubagentStop"),
        required=True,
    )
    parser.add_argument("--home", default=os.environ.get("PERSONAL_OPS_HOME", "~/personal-ops"))
    parser.add_argument("--device", default=os.environ.get("PERSONAL_OPS_DEVICE"))
    parser.add_argument("--surface", default="claude-code")
    parser.add_argument("--telemetry-home", default=os.environ.get("PERSONAL_OPS_TELEMETRY_HOME", "~/.local/share/personal-ops-telemetry"))
    args = parser.parse_args()
    root = Path(args.home).expanduser().resolve()
    try:
        payload = hook_input()
        personal_ops.init_home(root)
        collect_lifecycle(root, payload, args.event, args.device, Path(args.telemetry_home).expanduser().resolve(), args.surface)
        if args.event in ("Stop", "SessionEnd"):
            collect_transcript(root, payload, args.device, args.surface)
        elif args.event == "SessionStart":
            prepare_yesterday_evidence(root)
            cwd = str(payload.get("cwd") or "")
            messages = [value for value in (self_model_update_notice(root), *review_notifications(root, cwd)) if value]
            if messages:
                print("\n".join(messages))
    except Exception as exc:
        log_error(root, args.event, exc)
        return


if __name__ == "__main__":
    main()
