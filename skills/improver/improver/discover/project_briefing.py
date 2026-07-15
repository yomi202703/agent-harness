"""Stage 5: Project Briefing — synthesize "the state of the project right now".

Input: top backlog items + promise_tracker report + recency signal.
Output: { narrative, next_step_direction, context_summary, evidence_table, generated_at }.

Design rules (from deep-strict 2026-05-24):
- Evidence grounding is mandatory: every factual sentence must cite an evidence ID.
- LLM does synthesis only — selection/prioritization stays in Python (unified_score).
- Output is a single abstract direction, not a candidate list. Codex will
  read the briefing and write the plan.
- Failure is silent: return None so orchestrator falls back to plain human_plan.
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from improver.execute.gemma_subagent import gemma_subagent

logger = logging.getLogger(__name__)

_EVIDENCE_ID_RE = re.compile(r"\[([A-Z]\d+(?:\s*,\s*[A-Z]\d+)*)\]")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。.!?])\s+|\n+")

_REQUIRED_TOP_KEYS = ("narrative", "next_step_direction", "context_summary")
_REQUIRED_DIRECTION_KEYS = ("summary", "rationale")


def _trim(s: str, n: int) -> str:
    s = (s or "").strip().replace("\n", " ")
    return s if len(s) <= n else s[: n - 1] + "…"


def _build_evidence_map(
    *, top: list[dict], report: dict, evidence_limit: int
) -> tuple[dict[str, dict], list[str]]:
    """Build the {id -> entry} table and the ordered prompt lines.

    ID conventions: D=doc, C=commit, F=touched-file, I=issue, B=backlog, T=theme.
    Order preserved for stable reading.
    """
    evidence: dict[str, dict] = {}
    lines: list[str] = []

    def _add(prefix: str, ref: str, snippet: str, kind: str, extra: dict | None = None) -> str:
        idx = sum(1 for k in evidence if k.startswith(prefix)) + 1
        eid = f"{prefix}{idx}"
        entry = {"id": eid, "kind": kind, "ref": ref, "snippet": _trim(snippet, 80)}
        if extra:
            entry.update(extra)
        evidence[eid] = entry
        lines.append(f"{eid}: {entry['snippet']}")
        return eid

    # Documents scanned
    for doc in (report.get("scanned_docs") or [])[:20]:
        mtime = doc.get("mtime")
        when = datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%d") if mtime else "?"
        _add("D", doc.get("path", ""), f"{doc.get('path','?')} (mtime={when}, size={doc.get('size',0)}B)", "doc")
        if len(evidence) >= evidence_limit:
            break

    # Recent commits
    for change in (report.get("recent_changes") or [])[:10]:
        if len(evidence) >= evidence_limit:
            break
        sha = (change.get("commit") or "")[:7]
        subject = change.get("subject", "")
        _add("C", sha, f"{sha} {subject}", "commit", {"file": change.get("file")})

    # Files touched (deduped against commits)
    for f in (report.get("current_focus") or [])[:5]:
        if len(evidence) >= evidence_limit:
            break
        theme = f.get("theme", "")
        _add("F", theme, f"focus: {theme}", "focus",
             {"evidence_files": f.get("evidence_files", [])[:3]})

    # Issues (Stage 1-4 output)
    for issue in (report.get("issues") or [])[:8]:
        if len(evidence) >= evidence_limit:
            break
        title = issue.get("theme") or issue.get("promise_text", "")[:60]
        vs = issue.get("verify_status", "?")
        ds = issue.get("declared_status", "?")
        _add("I", title, f"{title} (declared={ds}, verify={vs})", "issue")

    # Backlog top (decision-system scored)
    for item in (top or [])[:8]:
        if len(evidence) >= evidence_limit:
            break
        ev = item.get("evidence", {}) or {}
        title = ev.get("title") or ev.get("promise", "")[:60]
        _add("B", str(item.get("id")), f"id={item.get('id')} score={item.get('score'):.2f} {title}", "backlog",
             {"backlog_id": item.get("id")})

    # Themes (aggregate)
    for theme in (report.get("themes") or [])[:5]:
        if len(evidence) >= evidence_limit:
            break
        _add("T", theme, f"theme: {theme}", "theme")

    return evidence, lines


def _compute_risk(report: dict) -> str:
    errs = len(report.get("doc_state_errors") or [])
    contras = len(report.get("contradictions") or [])
    n = errs + contras
    if n == 0:
        return "low"
    if n <= 3:
        return "medium"
    return "high"


def _build_prompt(*, evidence_lines: list[str], top: list[dict], report: dict) -> str:
    schema = (
        '{\n'
        '  "narrative": "<markdown, 1-2 paragraphs with sections ### Shipped / '
        '### In progress / ### Blocked / ### Open questions. Every factual sentence '
        'must end with at least one citation in brackets, e.g. [D3] or [D3,C1]>",\n'
        '  "next_step_direction": {\n'
        '    "summary": "<one abstract sentence of strategic direction. Not a concrete task. >",\n'
        '    "rationale": "<2-4 sentences. Cite evidence IDs.>",\n'
        '    "evidence_ids": ["<id>", ...]\n'
        '  },\n'
        '  "context_summary": {\n'
        '    "themes": ["<short theme>"],\n'
        '    "main_concern": "<one phrase>"\n'
        '  }\n'
        '}'
    )

    backlog_lines: list[str] = []
    for item in (top or [])[:8]:
        ev = item.get("evidence", {}) or {}
        title = ev.get("title") or _trim(ev.get("promise", ""), 60)
        backlog_lines.append(
            f"- id={item.get('id')} score={item.get('score'):.2f} "
            f"kind={item.get('kind')} | {title}"
        )

    parts = [
        "## EVIDENCE (cite these IDs in your output)",
        *evidence_lines,
        "",
        "## CURRENT BACKLOG (Python-scored, top items)",
        *(backlog_lines or ["(empty)"]),
        "",
        "## DOC ERRORS / CONTRADICTIONS",
        f"doc_state_errors: {len(report.get('doc_state_errors') or [])}",
        f"contradictions: {len(report.get('contradictions') or [])}",
        "",
        "## INSTRUCTIONS",
        "Synthesize a project briefing using ONLY the EVIDENCE above.",
        "Output exactly this JSON schema (no other top-level keys):",
        schema,
        "",
        "Rules:",
        "- Every factual sentence in `narrative` must cite ≥1 evidence ID in brackets.",
        "- `next_step_direction.summary` is ONE sentence, abstract, strategic. Not a task.",
        "- Never mention paths, commits, or features not present in EVIDENCE.",
        "- If a section (Shipped/In progress/Blocked/Open questions) has no evidence, write '(none)'.",
    ]
    return "\n".join(parts)


def _split_sentences(narrative: str) -> list[str]:
    """Split narrative into sentences, stripping markdown headings and bullets."""
    out: list[str] = []
    for raw in _SENTENCE_SPLIT_RE.split(narrative or ""):
        s = raw.strip()
        if not s:
            continue
        # Skip pure heading lines
        if s.startswith("#"):
            continue
        # Strip leading bullet markers
        s = re.sub(r"^[-*+]\s+", "", s).strip()
        if not s:
            continue
        out.append(s)
    return out


def _check_grounding(
    *, briefing: dict, evidence_ids: set[str]
) -> tuple[list[str], list[str]]:
    """Return (sentences_without_citation, unknown_ids_referenced)."""
    missing: list[str] = []
    unknown: list[str] = []
    narrative = briefing.get("narrative", "")
    for sent in _split_sentences(narrative):
        matches = _EVIDENCE_ID_RE.findall(sent)
        if not matches:
            missing.append(sent[:120])
            continue
        for group in matches:
            for tok in (t.strip() for t in group.split(",")):
                if tok and tok not in evidence_ids:
                    unknown.append(tok)

    direction = briefing.get("next_step_direction") or {}
    rationale = direction.get("rationale", "")
    if rationale and not _EVIDENCE_ID_RE.search(rationale):
        missing.append("(next_step_direction.rationale lacks citation)")
    for tok in (t.strip() for t in re.findall(r"[A-Z]\d+", " ".join(direction.get("evidence_ids", [])))):
        if tok not in evidence_ids:
            unknown.append(tok)
    return missing, unknown


def _validate_schema(briefing: dict) -> str | None:
    """Return error message if schema fails, else None."""
    for k in _REQUIRED_TOP_KEYS:
        if k not in briefing:
            return f"missing top-level key: {k}"
    direction = briefing.get("next_step_direction")
    if not isinstance(direction, dict):
        return "next_step_direction must be an object"
    for k in _REQUIRED_DIRECTION_KEYS:
        if not direction.get(k):
            return f"next_step_direction.{k} is empty"
    if not isinstance(briefing.get("narrative"), str) or not briefing["narrative"].strip():
        return "narrative is empty"
    return None


async def _call_gemma(prompt: str, *, max_tokens: int) -> dict[str, Any]:
    return await gemma_subagent(
        task=prompt,
        kind="briefing",
        inputs=[],
        max_tokens=max_tokens,
    )


async def synthesize_briefing(
    *,
    top: list[dict],
    report: dict,
    recency: dict | None = None,  # currently sourced via report; kept for API symmetry
    repo: Path | str,
) -> dict | None:
    """Run Stage 5. Returns briefing dict on success, None on any failure.

    Never raises — orchestrator treats None as "fall back to plain human_plan".
    """
    if not isinstance(report, dict) or not report:
        return None

    evidence_limit = int(os.environ.get("IMPROVER_BRIEFING_EVIDENCE_LIMIT", "60"))
    max_tokens = int(os.environ.get("IMPROVER_BRIEFING_MAX_TOKENS", "3072"))
    strict = os.environ.get("IMPROVER_BRIEFING_GROUNDING_STRICT", "true").lower() not in ("0", "false", "no")

    evidence_map, evidence_lines = _build_evidence_map(
        top=top, report=report, evidence_limit=evidence_limit
    )
    if not evidence_map:
        logger.info("briefing: no evidence available")
        return None

    prompt = _build_prompt(evidence_lines=evidence_lines, top=top, report=report)

    # Attempt 1
    result = await _call_gemma(prompt, max_tokens=max_tokens)
    briefing, fail_reason = _extract_and_validate(result, evidence_map, strict=False)

    # Attempt 2 — strict retry if requested and grounding failed
    if briefing is None and result.get("status") == "ok":
        retry_prompt = (
            prompt
            + "\n\nPrevious attempt failed: "
            + (fail_reason or "unknown")
            + "\nFix the issues and output ONLY the JSON object."
        )
        result2 = await _call_gemma(retry_prompt, max_tokens=max_tokens)
        briefing, fail_reason = _extract_and_validate(result2, evidence_map, strict=strict)

    if briefing is None:
        logger.warning("briefing synthesis failed: %s", fail_reason)
        return None

    # Decorate with deterministic fields
    briefing["context_summary"] = {
        **(briefing.get("context_summary") or {}),
        "doc_coverage": len(report.get("scanned_docs") or []),
        "themes": (report.get("themes") or [])[:5],
        "risk_level": _compute_risk(report),
    }
    briefing["evidence_table"] = [
        {"id": e["id"], "kind": e["kind"], "ref": e["ref"]}
        for e in evidence_map.values()
    ]
    briefing["generated_at"] = datetime.now(tz=timezone.utc).isoformat()
    return briefing


def _extract_and_validate(
    result: dict, evidence_map: dict, *, strict: bool
) -> tuple[dict | None, str | None]:
    """Parse + schema-check + grounding-check. Returns (briefing | None, fail_reason | None)."""
    if result.get("status") != "ok":
        return None, f"gemma {result.get('error', 'error')}"
    data = result.get("data")
    if not isinstance(data, dict):
        return None, "non-object JSON"

    err = _validate_schema(data)
    if err:
        return None, f"schema: {err}"

    missing, unknown = _check_grounding(briefing=data, evidence_ids=set(evidence_map))
    if strict and (missing or unknown):
        reason = []
        if missing:
            reason.append(f"{len(missing)} sentences lack citations")
        if unknown:
            reason.append(f"unknown evidence ids: {sorted(set(unknown))[:5]}")
        return None, "grounding: " + "; ".join(reason)

    return data, None


__all__ = ["synthesize_briefing"]
