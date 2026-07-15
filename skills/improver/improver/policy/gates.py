from __future__ import annotations

from typing import Literal

Handler = Literal["codex", "gemma", "codex_with_gemma_assist"]


def route(*, kind: str, evidence: dict | None = None) -> Handler:
    """Decide who should handle a backlog item's execute phase.

    Phase C: minimal heuristics. Codex can override per-task; this is a
    suggestion the orchestrator surfaces in `next_action.suggested_handler`.
    """
    evidence = evidence or {}
    severity = str(evidence.get("severity", "medium")).lower()
    file_ = str(evidence.get("file", "")).lower()

    # High-risk kinds always go to Codex
    if severity in ("high", "critical"):
        return "codex"
    if kind in ("security", "data_migration", "auth", "crypto"):
        return "codex"

    # Routine/typesafe edits: gemma can draft, Codex reviews
    if kind in ("deadcode", "docstring", "rename") and severity == "low":
        return "codex_with_gemma_assist"

    # Test files: gemma can write tests, Codex approves
    if "/test" in file_ or file_.endswith(("_test.py", ".test.ts", ".spec.ts")):
        return "codex_with_gemma_assist"

    # Default: Codex with optional gemma assist for enumeration
    return "codex_with_gemma_assist"
