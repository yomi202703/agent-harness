"""Promise Tracker (Phase H, doc-first).

Stage 0: build_doc_state — N gemma calls (1 per doc), extract promises + declared status
Stage 1: filter to status ∈ {todo, partial, in_progress, missing, blocked, unknown}
Stage 2: grep_verify each candidate — 0 gemma calls (ripgrep only)
Stage 3: critic on doc_state — 1 gemma call for internal contradictions
Stage 4: unified_score + Hick's law top_k

Code は読まない (それは gemma-worker の役目)。改善ネタ探しではなく、
doc 申告と code 現実の付き合わせ確認のみ。
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Literal

from improver.discover.critic import critique_doc_state
from improver.discover.deduper import dedup_key, unified_score
from improver.discover.doc_state import DocPromise, build_doc_state
from improver.discover.grep_verify import VerifyResult, verify_against_declaration
from improver.discover.recency import collect_recency_signal

logger = logging.getLogger(__name__)


# Map verification result → backlog kind for scoring.
def _kind_from_verify(verify_status: str) -> str:
    return {
        "contradicted": "promise_contradicted",
        "needs_attention": "promise_partial",
        "verified_absent": "promise_missing",
        "verified_present": "promise_implemented",  # filtered out below
        "indeterminate": "promise_partial",
    }.get(verify_status, "promise_partial")


def _priority_from_verify(verify_status: str) -> Literal["low", "medium", "high", "critical"]:
    return {
        "contradicted": "critical",
        "needs_attention": "high",
        "verified_absent": "high",
        "indeterminate": "medium",
        "verified_present": "low",
    }.get(verify_status, "medium")  # type: ignore[return-value]


@dataclass
class ReportIssue:
    theme: str
    source_doc: str
    doc_excerpt: str
    promise_text: str
    declared_status: str
    verify_status: str
    verify_note: str
    found_refs: list[str] = field(default_factory=list)
    missing_refs: list[str] = field(default_factory=list)
    hit_files: list[str] = field(default_factory=list)
    suggested_priority: Literal["low", "medium", "high", "critical"] = "medium"
    score: float = 0.0
    why_surfaced: str = "high_impact"
    doc_mtime: float | None = None
    critic_doubt: float = 0.0
    critic_rationales: list[str] = field(default_factory=list)


# Promises with these declared statuses are NOT candidates (already done or filtered).
_SKIP_FOR_BACKLOG = {"implemented"}


def _normalize_promise(text: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace for fuzzy comparison."""
    t = text.lower()
    t = re.sub(r"[^\w\s぀-ヿ一-鿿]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


_DUP_THRESHOLD = float(os.environ.get("IMPROVER_DUP_THRESHOLD", "0.85"))


def _merge_near_duplicates(issues: list[ReportIssue]) -> list[ReportIssue]:
    """Collapse promises whose normalized text is ≥_DUP_THRESHOLD similar.

    Keeps the highest-scored representative (issues is already sorted by score desc).
    Used to eliminate gemma's tendency to emit two near-identical promise rows
    (e.g. "Filenames must not be changed when archiving" repeated with minor rewording).
    """
    kept: list[ReportIssue] = []
    kept_norms: list[str] = []
    for issue in issues:
        norm = _normalize_promise(issue.promise_text)
        is_dup = False
        for prev in kept_norms:
            # Cheap exact-prefix check first to skip ratio() for obvious dups
            if norm == prev:
                is_dup = True
                break
            ratio = SequenceMatcher(None, norm, prev).ratio()
            if ratio >= _DUP_THRESHOLD:
                is_dup = True
                break
        if not is_dup:
            kept.append(issue)
            kept_norms.append(norm)
    return kept


async def build_report(
    repo: str | Path,
    *,
    recency_days: int = 14,
    use_critic: bool = True,
) -> dict[str, Any]:
    """End-to-end: doc_state → filter → grep_verify → critic → unified ranking.

    LLM calls: N docs + (1 if use_critic else 0) + 1 (recency focus inference) = ~N+2.
    Grep calls: linear in (filtered promises × mentioned refs).
    """
    repo_path = Path(repo).resolve()
    if not repo_path.is_dir():
        return {"status": "error", "error": f"not a directory: {repo_path}"}

    # Parallel: doc_state + recency
    recency_t = asyncio.create_task(collect_recency_signal(repo_path, days=recency_days))
    state_t = asyncio.create_task(build_doc_state(repo_path))
    recency = await recency_t
    state = await state_t

    if state.errors:
        logger.warning("doc_state errors: %s", state.errors[:3])

    recent_files: set[str] = set(recency.get("files_touched", []))

    # Filter to candidates (skip implemented; verify still applied for everything else)
    candidates = [(i, p) for i, p in enumerate(state.promises) if p.declared_status not in _SKIP_FOR_BACKLOG]

    # Stage 2: grep verify each candidate (sync, very fast)
    verify_results: dict[int, VerifyResult] = {}
    for i, p in candidates:
        vr = verify_against_declaration(
            repo_path,
            declared_status=p.declared_status,
            mentioned_symbols=p.mentioned_symbols,
            mentioned_files=p.mentioned_files,
        )
        verify_results[i] = vr

    # Also drift-check implemented ones (if doc says implemented but ref missing → contradicted)
    for i, p in enumerate(state.promises):
        if p.declared_status == "implemented" and i not in verify_results:
            vr = verify_against_declaration(
                repo_path,
                declared_status=p.declared_status,
                mentioned_symbols=p.mentioned_symbols,
                mentioned_files=p.mentioned_files,
            )
            if vr.status == "contradicted":
                verify_results[i] = vr

    # Stage 3: critic (1 call) — flag internal contradictions
    critic_report = None
    if use_critic and len(state.promises) >= 2:
        critic_report = await critique_doc_state(state.promises)
    doubt_by_idx = critic_report.doubt_by_promise if critic_report else {}
    rationale_by_idx: dict[int, list[str]] = {}
    if critic_report:
        for c in critic_report.contradictions:
            for idx in c.promise_indices:
                rationale_by_idx.setdefault(idx, []).append(
                    f"[{c.severity}] {c.issue}: {c.rationale}"
                )

    # Stage 4: build issues + score
    recency_weight = float(os.environ.get("IMPROVER_RECENCY_WEIGHT", "0.5"))
    top_k = int(os.environ.get("IMPROVER_TOP_K", "5"))

    doc_mtime_by = {d.path: d.mtime for d in state.docs}
    issues: list[ReportIssue] = []
    for idx, p in enumerate(state.promises):
        vr = verify_results.get(idx)
        if vr is None:
            continue  # implemented + no contradiction → not a backlog candidate
        if vr.status == "verified_present" and p.declared_status not in ("todo", "missing"):
            continue
        prio = _priority_from_verify(vr.status)
        kind = _kind_from_verify(vr.status)
        ev_for_score = {"confidence": 0.85, "severity": prio}
        doubt = doubt_by_idx.get(idx, 0.0)
        sc, why = unified_score(
            kind=kind,
            evidence=ev_for_score,
            doc_path=p.doc,
            recent_files=recent_files,
            doc_mtime=doc_mtime_by.get(p.doc),
            recency_weight=recency_weight,
            critic_doubt=doubt,
        )
        theme = p.text.split(":", 1)[0][:60] if ":" in p.text else p.text[:60]
        issues.append(ReportIssue(
            theme=theme,
            source_doc=p.doc,
            doc_excerpt=p.excerpt,
            promise_text=p.text,
            declared_status=p.declared_status,
            verify_status=vr.status,
            verify_note=vr.note,
            found_refs=vr.found_refs,
            missing_refs=vr.missing_refs,
            hit_files=vr.hits,
            suggested_priority=prio,
            score=sc,
            why_surfaced=why,
            doc_mtime=doc_mtime_by.get(p.doc),
            critic_doubt=doubt,
            critic_rationales=rationale_by_idx.get(idx, []),
        ))

    issues.sort(key=lambda i: (-i.score, -len(i.missing_refs)))
    issues = _merge_near_duplicates(issues)
    issues_top = issues[:top_k]
    themes = sorted({i.theme for i in issues_top})[:20]

    return {
        "status": "ok",
        "scanned_docs": [{"path": d.path, "mtime": d.mtime, "size": d.size} for d in state.docs],
        "summary": (
            f"Scanned {len(state.docs)} docs ({len(state.promises)} promises). "
            f"After verify+filter: {len(issues)} issues. "
            f"Critic flagged {len(critic_report.contradictions) if critic_report else 0} internal contradictions. "
            f"Returning top {len(issues_top)} (Hick's law cap = {top_k}). "
            f"Recency focuses ({recency.get('window_days')}d): "
            f"{len(recency.get('focuses', []))}."
        ),
        "current_focus": recency.get("focuses", []),
        "recent_changes": recency.get("changes", []),
        "issues": [asdict(i) for i in issues_top],
        "issues_all_count": len(issues),
        "themes": themes,
        "doc_state_errors": state.errors,
        "contradictions": [
            {"promise_indices": c.promise_indices, "issue": c.issue, "severity": c.severity, "rationale": c.rationale}
            for c in (critic_report.contradictions if critic_report else [])
        ],
    }


async def discover_via_promise_tracker(*, repo: str | Path, store) -> dict[str, Any]:
    """Insert report issues into backlog using unified score + why_surfaced + grep evidence."""
    report = await build_report(repo)
    if report.get("status") != "ok":
        return {"inserted": 0, "skipped": 0, "trace_ids": [], "by_playbook": {}, "report": report}

    known = await store.known_dedup_keys()
    inserted = 0
    skipped = 0
    for issue in report.get("issues", []):
        evidence = {
            "file": issue["source_doc"],
            "title": issue["theme"],
            "promise": issue["promise_text"],
            "doc_excerpt": issue["doc_excerpt"],
            "declared_status": issue["declared_status"],
            "verify_status": issue["verify_status"],
            "verify_note": issue["verify_note"],
            "found_refs": issue["found_refs"],
            "missing_refs": issue["missing_refs"],
            "hit_files": issue["hit_files"],
            "severity": issue["suggested_priority"],
            "doc_mtime": issue.get("doc_mtime"),
            "critic_doubt": issue.get("critic_doubt", 0.0),
            "critic_rationales": issue.get("critic_rationales", []),
        }
        kind = _kind_from_verify(issue["verify_status"])
        key = dedup_key(source="improver:promise_tracker", kind=kind, evidence=evidence)
        if key in known:
            skipped += 1
            continue
        row = await store.upsert_backlog(
            source="improver:promise_tracker",
            kind=kind,
            evidence=evidence,
            score=issue.get("score", 0.0),
            dedup_key=key,
            why_surfaced=issue.get("why_surfaced", "high_impact"),
        )
        if row is not None:
            inserted += 1
            known.add(key)
        else:
            skipped += 1

    return {
        "inserted": inserted,
        "skipped": skipped,
        "trace_ids": [],
        "by_playbook": {"promise_tracker": inserted},
        "report": report,
    }


__all__ = ["ReportIssue", "build_report", "discover_via_promise_tracker"]
