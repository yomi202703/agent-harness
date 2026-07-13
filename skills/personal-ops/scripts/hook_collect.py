#!/usr/bin/env python3
"""Non-blocking Claude Code hook adapter for personal-ops ingestion."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

import personal_ops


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


def collect_transcript(root: Path, payload: dict[str, Any], device: str | None) -> None:
    raw_path = payload.get("transcript_path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return
    path = Path(raw_path).expanduser()
    if not path.is_file():
        return
    args = argparse.Namespace(
        home=str(root), path=str(path), surface="claude-code", device=device,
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


def review_reminder(root: Path) -> str | None:
    yesterday = personal_ops.now().date() - timedelta(days=1)
    date = yesterday.isoformat()
    shards = list((root / "00-inbox" / "pending").rglob(f"{date}.*.jsonl"))
    review = root / "30-reviews" / "daily" / date[:4] / date[5:7] / date[8:10]
    if shards and not review.exists():
        return f"personal-ops: {date} has {len(shards)} pending source shard(s). Run the daily review when convenient."
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", choices=("SessionStart", "Stop", "SessionEnd"), required=True)
    parser.add_argument("--home", default=os.environ.get("PERSONAL_OPS_HOME", "~/personal-ops"))
    parser.add_argument("--device", default=os.environ.get("PERSONAL_OPS_DEVICE"))
    args = parser.parse_args()
    root = Path(args.home).expanduser().resolve()
    try:
        payload = hook_input()
        personal_ops.init_home(root)
        if args.event in ("Stop", "SessionEnd"):
            collect_transcript(root, payload, args.device)
        elif args.event == "SessionStart":
            reminder = review_reminder(root)
            if reminder:
                print(reminder)
    except Exception as exc:
        log_error(root, args.event, exc)
        return


if __name__ == "__main__":
    main()
