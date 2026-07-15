"""Critic — doc 内自己矛盾を検出する 1 件 1 call の軽量チェッカ。

Phase G の頃の「code 由来 finding を 3 役割で疑う」は廃止。新責務:
全 promise 集合を 1 prompt に投げて、矛盾ペア (同 feature を 2 doc で違うステータスで
記述、競合する決定、依存関係の logic 不整合 etc) を列挙させる。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from improver.discover.doc_state import DocPromise
from improver.execute.gemma_subagent import gemma_subagent

logger = logging.getLogger(__name__)


@dataclass
class Contradiction:
    promise_indices: list[int]   # which DocPromise entries are in conflict
    issue: str                   # short description
    severity: str = "medium"     # low | medium | high
    rationale: str = ""


@dataclass
class CriticReport:
    contradictions: list[Contradiction] = field(default_factory=list)
    raw: str = ""
    error: str | None = None

    @property
    def doubt_by_promise(self) -> dict[int, float]:
        """Per-promise doubt score (0-1) — promise tracked in any contradiction gets
        weight proportional to count + severity."""
        sev_w = {"low": 0.2, "medium": 0.5, "high": 0.8}
        out: dict[int, float] = {}
        for c in self.contradictions:
            w = sev_w.get(c.severity, 0.5)
            for idx in c.promise_indices:
                out[idx] = min(1.0, out.get(idx, 0.0) + w)
        return out


def _format_promises_for_critic(promises: list[DocPromise], *, max_chars: int = 6000) -> str:
    lines: list[str] = ["INDEX  DOC  STATUS  PROMISE"]
    chars = 0
    for i, p in enumerate(promises):
        line = (
            f"{i:3d}  {p.doc[:30]:30s}  {p.declared_status:12s}  "
            f"{p.text[:140]}"
        )
        lines.append(line)
        chars += len(line)
        if chars > max_chars:
            lines.append("... (truncated)")
            break
    return "\n".join(lines)


async def critique_doc_state(promises: list[DocPromise]) -> CriticReport:
    """1 LLM call. Reviews all promises for internal contradictions."""
    if len(promises) < 2:
        return CriticReport()
    listing = _format_promises_for_critic(promises)
    task = (
        "You are a SPEC CRITIC reviewing a set of project promises extracted from docs. "
        "Find INTERNAL CONTRADICTIONS — pairs/groups of promises that conflict with each "
        "other. Examples of contradiction:\n"
        "  - Same feature described with different declared_status across docs\n"
        "  - Two decisions that imply incompatible designs\n"
        "  - Dependency: A says 'X is implemented', but B says 'X is blocked / missing'\n"
        "  - Scope contradiction: one says 'in scope', another says 'out of scope'\n\n"
        f"PROMISES:\n{listing}\n\n"
        "If no contradictions, return empty list. Be conservative — only flag genuine conflicts.\n"
        'Output JSON: {"contradictions": [{'
        '"promise_indices": [<int>, <int>...], '
        '"issue": "<short headline>", '
        '"severity": "low|medium|high", '
        '"rationale": "<one sentence>"'
        "}]}"
    )
    result = await gemma_subagent(task=task, kind="list", inputs=[])
    if result["status"] != "ok":
        return CriticReport(error=result.get("error"), raw=result.get("raw", ""))
    data = result["data"] or {}
    items = data.get("contradictions") or data.get("items") or []
    contradictions: list[Contradiction] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        idxs_raw = it.get("promise_indices") or []
        idxs = [int(i) for i in idxs_raw if isinstance(i, (int, float))]
        if len(idxs) < 2:
            continue
        sev = str(it.get("severity", "medium")).lower()
        if sev not in ("low", "medium", "high"):
            sev = "medium"
        contradictions.append(Contradiction(
            promise_indices=idxs,
            issue=str(it.get("issue", ""))[:200],
            severity=sev,
            rationale=str(it.get("rationale", ""))[:300],
        ))
    return CriticReport(contradictions=contradictions, raw=result.get("raw", ""))


__all__ = ["Contradiction", "CriticReport", "critique_doc_state"]
