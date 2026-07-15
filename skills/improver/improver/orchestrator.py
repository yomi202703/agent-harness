from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from improver.bootstrap import resolve_db_path
from improver.discover.project_briefing import synthesize_briefing
from improver.discover.promise_tracker import discover_via_promise_tracker
from improver.discover.runner import discover
from improver.policy.gates import route
from improver.store.sqlite import Store

logger = logging.getLogger(__name__)

# Default is "promise" only because the gemma-worker subprocess fan-out
# (4 playbooks × multi-iteration) can take 30+ minutes on medium repos.
# Opt into "promise+gemma" explicitly when you want a code-side audit too.
DISCOVER_MODE = os.environ.get("IMPROVER_DISCOVER_MODE", "promise")
# promise        : Promise Tracker only (doc-first, recommended default)
# promise+gemma  : also run gemma-worker playbooks (slow, code-side audit)
# gemma          : gemma-worker playbooks only (no doc scan, rare)

MAX_BACKLOG_ITEMS = int(os.environ.get("IMPROVER_MAX_BACKLOG_ITEMS", "10"))


async def run_loop(
    *,
    repo: str,
    continue_: bool = False,
    item_id: int | None = None,
    rediscover: bool = False,
) -> dict[str, Any]:
    """5 フェーズの状態機械エントリ (Phase B 時点では Discover + Synthesize まで)。

    Phase D で verify, Phase E で auto-continue を結線する。
    """
    # Prefer project-local DB if repo has been bootstrapped
    db_path = resolve_db_path(repo)
    store = Store(path=db_path) if db_path else Store()
    await store.init()

    # Phase 0: explicit item targeting
    if item_id is not None:
        item = await store.get(item_id)
        if not item:
            return _result(
                phase="synthesize",
                next_action="done",
                note=f"item_id={item_id} not found",
            )
        return _result(
            phase="synthesize",
            next_action="human_plan",
            backlog_top=[item],
            current_item_id=item_id,
        )

    # Phase 1: Discover (skip when --continue, run fresh when --rediscover)
    discover_summary: dict[str, Any] | None = None
    if rediscover:
        await store.clear_open()
    if not continue_:
        discover_summary = {}
        if DISCOVER_MODE in ("promise", "promise+gemma"):
            discover_summary["promise"] = await discover_via_promise_tracker(repo=repo, store=store)
        if DISCOVER_MODE in ("gemma", "promise+gemma"):
            discover_summary["gemma"] = await discover(repo=repo, store=store)

    # Phase 2: Synthesize — top N items, annotate with route hint
    top = await store.top_open(limit=MAX_BACKLOG_ITEMS)
    for item in top:
        item["suggested_handler"] = route(kind=item["kind"], evidence=item["evidence"])

    if not top:
        # Distinguish "genuinely nothing to do" from "doc extraction silently failed".
        # If every doc returned an error and the backlog is empty, this is a setup
        # problem (missing WORKER_LLM_* keys, gemma unreachable, etc).
        promise_report = (discover_summary or {}).get("promise", {}).get("report", {}) if discover_summary else {}
        doc_errors = promise_report.get("doc_state_errors") or []
        scanned = len(promise_report.get("scanned_docs") or [])
        if doc_errors and scanned > 0 and len(doc_errors) >= scanned:
            return _result(
                phase="discover",
                next_action="needs_setup",
                discover_summary=discover_summary,
                note=f"every doc failed extraction ({len(doc_errors)}/{scanned}) — likely env/LLM setup issue",
                setup_error={
                    "first_errors": doc_errors[:3],
                    "hint": "Check WORKER_LLM_* keys and that the gemma endpoint is reachable.",
                },
            )
        return _result(
            phase="discover",
            next_action="done",
            discover_summary=discover_summary,
            note="no open backlog items",
        )

    next_action = "human_plan"
    current = top[0]["id"]

    # Phase 5: Project briefing (LLM synthesis with evidence grounding).
    # Failure is silent — orchestrator returns the same shape minus `briefing`.
    briefing = await _build_briefing(repo=repo, top=top, discover_summary=discover_summary)

    return _result(
        phase="synthesize",
        next_action=next_action,
        backlog_top=top,
        current_item_id=current,
        discover_summary=discover_summary,
        briefing=briefing,
    )


async def _build_briefing(
    *, repo: str, top: list[dict], discover_summary: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Run Stage 5 if enabled; return None on any failure (orchestrator falls back)."""
    if os.environ.get("IMPROVER_BRIEFING_ENABLED", "true").lower() in ("0", "false", "no"):
        return None
    report = (discover_summary or {}).get("promise", {}).get("report") if discover_summary else None
    if not report:
        return None
    try:
        return await synthesize_briefing(top=top, report=report, recency=None, repo=Path(repo))
    except Exception as e:  # never crash run_loop because of briefing
        logger.warning("briefing synthesis raised: %s", e)
        return None


def _result(
    *,
    phase: str,
    next_action: str,
    verdict: str | None = None,
    backlog_top: list[dict[str, Any]] | None = None,
    current_item_id: int | None = None,
    discover_summary: dict[str, Any] | None = None,
    metrics: dict[str, Any] | None = None,
    note: str | None = None,
    setup_error: dict[str, Any] | None = None,
    briefing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "phase": phase,
        "verdict": verdict,
        "backlog_top": backlog_top or [],
        "current_item_id": current_item_id,
        "metrics": metrics or {},
        "next_action": next_action,
        # scheduled_wakeup_request is only set by `complete --verdict PROMOTE`
        # (see cli.py:_run_complete). orchestrator.run_loop never schedules.
        "scheduled_wakeup_request": None,
    }
    if discover_summary is not None:
        out["discover_summary"] = discover_summary
    if note:
        out["note"] = note
    if setup_error:
        out["setup_error"] = setup_error
    if briefing:
        out["briefing"] = briefing
    return out
