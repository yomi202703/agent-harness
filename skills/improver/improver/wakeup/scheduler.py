from __future__ import annotations

import os
from typing import Any


def _auto_continue() -> bool:
    """Re-read env at call time so .env loaded post-import is respected."""
    return os.environ.get("IMPROVER_AUTO_CONTINUE", "true").lower() not in ("0", "false", "no")


def wakeup_request_for_promote(*, completed_item_id: int) -> dict[str, Any] | None:
    """Build a ScheduleWakeup request that Codex should fire after a PROMOTE.

    Returns None if auto-continue is disabled (IMPROVER_AUTO_CONTINUE=false),
    signaling Codex not to schedule. The CLI's `--interactive` flag bypasses
    this entirely from the caller side.
    """
    if not _auto_continue():
        return None
    return {
        "delay_seconds": 60,
        "prompt": "/next-task --continue",
        "reason": f"item {completed_item_id} promoted, fetching next backlog item",
    }
