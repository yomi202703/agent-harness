"""Compliance Engine — improver の中核共通ロジック。

intent (あるべき姿) と evidence (現実) を gemma に照合させ、ギャップを
分類する。Phase 1 (Promise Tracker)、Phase 4 (verify A/B) ともに
このエンジンを薄くラップして使う。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from improver.execute.gemma_subagent import gemma_subagent

ComplianceStatus = Literal["matches", "partial", "missing", "contradicted", "unknown"]


@dataclass
class ComplianceResult:
    status: ComplianceStatus
    confidence: float
    evidence: str
    gaps: list[str] = field(default_factory=list)
    raw: str = ""

    @property
    def is_satisfied(self) -> bool:
        return self.status == "matches"


def _normalize_status(s: str) -> ComplianceStatus:
    s = (s or "").lower().strip()
    # backwards-compatible synonyms — older callers used different vocab
    aliases = {
        "implemented": "matches",
        "achieves_intent": "matches",
        "match": "matches",
        "satisfied": "matches",
        "pass": "matches",
        "fail": "missing",
        "not_implemented": "missing",
        "absent": "missing",
        "regression": "contradicted",
        "contradiction": "contradicted",
    }
    s = aliases.get(s, s)
    if s in ("matches", "partial", "missing", "contradicted", "unknown"):
        return s  # type: ignore[return-value]
    return "unknown"


async def check_compliance(
    *,
    intent: str,
    evidence_inputs: list[str | Path] | None = None,
    context_label: str = "evidence",
    extra_context: str | None = None,
) -> ComplianceResult:
    """Ask gemma whether `evidence_inputs` satisfy `intent`.

    Args:
        intent: One sentence "what should be true / implemented / happen".
        evidence_inputs: Files / paths / literal strings showing the current reality.
        context_label: Label used in the prompt (e.g. "code files", "after change", "doc").
        extra_context: Optional additional context (e.g. "before" snapshot when checking after).

    Returns:
        ComplianceResult with status, confidence, evidence pointer, and gap list.
    """
    task_parts = [
        f"INTENT (what should be true):\n  \"{intent}\"",
        "",
        f"You are inspecting {context_label} that purports to satisfy the intent.",
    ]
    if extra_context:
        task_parts.extend(["", "--- ADDITIONAL CONTEXT ---", extra_context])
    task_parts.extend([
        "",
        "Decide one of: matches, partial, missing, contradicted, unknown.",
        "Report any specific gaps (things stated in intent but absent or wrong in evidence).",
        "",
        'Output JSON: {"status": "<one of above>", "confidence": <0-1>, '
        '"evidence": "<one sentence pointing to file/symbol/line>", '
        '"gaps": ["<short gap description>", ...]}',
    ])
    task = "\n".join(task_parts)

    result = await gemma_subagent(task=task, kind="classify", inputs=evidence_inputs or [])
    if result["status"] != "ok":
        return ComplianceResult(
            status="unknown",
            confidence=0.0,
            evidence=str(result.get("error", "gemma error")),
            raw=str(result.get("raw", "")),
        )
    data = result["data"] or {}
    gaps_raw = data.get("gaps", []) or []
    gaps = [str(g) for g in gaps_raw if g][:20]
    return ComplianceResult(
        status=_normalize_status(str(data.get("status", "unknown"))),
        confidence=float(data.get("confidence", 0.0) or 0.0),
        evidence=str(data.get("evidence", ""))[:500],
        gaps=gaps,
        raw=result.get("raw", ""),
    )
