"""Backwards-compatible thin wrapper around the Compliance Engine.

Earlier callers used compare_before_after(before, after, plan_intent) which
returned {achieves_intent, regressions, improvements, confidence}.
Internally it now delegates to check_compliance, keeping the same output shape.
"""
from __future__ import annotations

from typing import Any

from improver.engine.compliance import check_compliance


async def compare_before_after(
    *,
    before: str,
    after: str,
    plan_intent: str,
) -> dict[str, Any]:
    """Judge whether `after` achieves `plan_intent` given `before` as context."""
    cr = await check_compliance(
        intent=plan_intent,
        evidence_inputs=[after],
        context_label="the AFTER snapshot",
        extra_context=f"BEFORE snapshot (for diff context only):\n{before}",
    )
    achieves = cr.status == "matches"
    # gaps from contradicted/missing become regressions; partial → improvements list
    regressions: list[str] = []
    improvements: list[str] = []
    if cr.status in ("contradicted", "missing"):
        regressions = cr.gaps
    elif cr.status == "partial":
        improvements = cr.gaps  # things still to do
    return {
        "status": "ok" if cr.status != "unknown" or cr.evidence else "error",
        "achieves_intent": achieves,
        "regressions": regressions,
        "improvements": improvements,
        "confidence": cr.confidence,
        "raw": cr.raw,
        "compliance_status": cr.status,
    }
