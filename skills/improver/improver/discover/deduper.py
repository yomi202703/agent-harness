from __future__ import annotations

import hashlib
import json
import math
import time
from typing import Any


def dedup_key(*, source: str, kind: str, evidence: dict[str, Any]) -> str:
    """Stable key for a finding."""
    file_ = evidence.get("file") or evidence.get("path") or ""
    stable = {
        k: evidence[k]
        for k in ("symbol", "name", "snippet", "message", "title")
        if k in evidence
    }
    payload = json.dumps([source, kind, file_, stable], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


_BASE_BY_KIND: dict[str, float] = {
    "deadcode": 0.4,
    "inconsistency": 0.7,
    "gap": 0.8,
    "optimization": 0.5,
    "critique": 0.6,
    "synthesis": 0.3,
    "promise_missing": 0.9,
    "promise_partial": 0.7,
    "promise_contradicted": 1.0,
}


def base_score(*, kind: str, evidence: dict[str, Any]) -> float:
    """Importance × confidence (no recency, no neglect). 0.0-2.0 range."""
    base = _BASE_BY_KIND.get(kind, 0.5)
    conf = float(evidence.get("confidence", 0.7))
    severity = {"low": 0.5, "medium": 1.0, "high": 1.3, "critical": 1.6}.get(
        str(evidence.get("severity", "medium")).lower(), 1.0
    )
    return round(base * conf * severity, 4)


def recency_addend(*, doc_path: str, recent_files: set[str]) -> float:
    """Additive boost (not multiplicative) for items in recently-touched docs.

    Returns 0.0-0.3. Replaces the old 1.6x multiplier — adding signal preserves
    visibility of older promises (Broken Windows / DeVault) while still surfacing
    current focus.
    """
    return 0.3 if doc_path in recent_files else 0.0


def neglect_addend(*, doc_mtime: float | None, base: float, now: float | None = None) -> float:
    """Logarithmic boost for promises in docs untouched for a long time.

    Caps at +0.4 to prevent ancient-but-trivial items from dominating.
    """
    if not doc_mtime:
        return 0.0
    now = now if now is not None else time.time()
    days = max(0.0, (now - doc_mtime) / 86_400.0)
    # log(1+days)/log(366) gives 0..1 over a year, then scaled
    raw = math.log(1.0 + days) / math.log(366.0)
    return round(min(0.4, raw * 0.4 * base), 4)


def unified_score(
    *,
    kind: str,
    evidence: dict[str, Any],
    doc_path: str = "",
    recent_files: set[str] | None = None,
    doc_mtime: float | None = None,
    recency_weight: float = 0.5,
    critic_doubt: float = 0.0,
) -> tuple[float, str]:
    """Combine base + recency + neglect into a single score.

    Returns (score, why_surfaced) where why_surfaced is the dominant signal.
    `critic_doubt` (0-1) attenuates the final score: high doubt → low score.
    """
    recent_files = recent_files or set()
    b = base_score(kind=kind, evidence=evidence)
    r = recency_addend(doc_path=doc_path, recent_files=recent_files)
    n = neglect_addend(doc_mtime=doc_mtime, base=b)

    combined = b + recency_weight * r + (1.0 - recency_weight) * n
    final = combined * (1.0 - max(0.0, min(1.0, critic_doubt)))

    # Decide dominant theme
    if r > n and r > 0.0:
        why = "recent_focus"
    elif n > 0.0 and n >= 0.15:
        why = "neglected"
    elif b >= 1.0:
        why = "high_impact"
    else:
        why = "high_impact"
    return round(final, 4), why


# Backward-compat shim — older callers import score()
def score(*, kind: str, evidence: dict[str, Any]) -> float:
    """Legacy entry: returns base_score for callers not yet migrated to unified_score."""
    return base_score(kind=kind, evidence=evidence)
