"""Recency signal — git log/diff から「直近 doc に追加された事」=「今の関心事」を抽出する。

Promise Tracker と組み合わせる: 単に doc を mtime 順に並べるのではなく、
最近 *追加* された行 (= 新しい約束) を強く拾い、それに関連する backlog item の
優先度をブーストする。
"""
from __future__ import annotations

import asyncio
import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from improver.execute.gemma_subagent import gemma_subagent

logger = logging.getLogger(__name__)

DOC_PATHSPEC = ("*.md", "**/*.md")
MAX_DIFF_BYTES_PER_FILE = 6_000
MAX_FILES_FOR_INFERENCE = 30


@dataclass
class DocChange:
    file: str
    commit: str
    timestamp: int
    subject: str
    added_lines: list[str] = field(default_factory=list)
    removed_lines: list[str] = field(default_factory=list)


@dataclass
class FocusItem:
    theme: str
    evidence_files: list[str]
    evidence_commits: list[str]
    implied_next_steps: list[str]
    confidence: float


def _git(repo: Path, *args: str) -> str:
    """Run a git command and return stdout (empty string on failure)."""
    try:
        proc = subprocess.run(
            # core.quotePath=false → keep non-ASCII filenames un-escaped
            ["git", "-C", str(repo), "-c", "core.quotePath=false", *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        logger.warning("git failed (%s): %s", args, e)
        return ""
    if proc.returncode != 0:
        logger.debug("git %s exited %d: %s", args, proc.returncode, proc.stderr[:200])
        return ""
    return proc.stdout


def _is_git_repo(repo: Path) -> bool:
    return bool(_git(repo, "rev-parse", "--is-inside-work-tree").strip() == "true")


def recent_doc_changes(
    repo: Path,
    *,
    days: int = 14,
    max_commits: int = 30,
) -> list[DocChange]:
    """List recent .md changes from git history."""
    if not _is_git_repo(repo):
        return []

    raw = _git(
        repo,
        "log",
        f"--since={days}.days.ago",
        f"--max-count={max_commits}",
        "--pretty=format:__C__%H|%ct|%s",
        "--name-only",
        "--",
        *DOC_PATHSPEC,
    )
    if not raw:
        return []

    changes: list[DocChange] = []
    current_ts = 0
    current_hash = current_subject = ""
    for line in raw.splitlines():
        if line.startswith("__C__"):
            parts = line[len("__C__"):].split("|", 2)
            if len(parts) != 3:
                continue
            current_hash = parts[0]
            try:
                current_ts = int(parts[1])
            except ValueError:
                current_ts = 0
            current_subject = parts[2]
        elif line.strip():
            if not current_hash or not line.endswith(".md"):
                continue
            changes.append(DocChange(
                file=line.strip(),
                commit=current_hash,
                timestamp=current_ts,
                subject=current_subject,
            ))

    # Fill diffs (cheap: one per (commit, file))
    for ch in changes:
        diff = _git(
            repo, "show", "--no-color", f"--unified=2",
            "--format=", ch.commit, "--", ch.file,
        )
        added, removed = [], []
        size = 0
        for line in diff.splitlines():
            if size > MAX_DIFF_BYTES_PER_FILE:
                break
            if line.startswith("+++") or line.startswith("---"):
                continue
            if line.startswith("+"):
                added.append(line[1:])
                size += len(line)
            elif line.startswith("-"):
                removed.append(line[1:])
                size += len(line)
        ch.added_lines = added
        ch.removed_lines = removed

    return changes


def _format_changes_for_prompt(changes: list[DocChange]) -> str:
    parts: list[str] = []
    for ch in changes[:MAX_FILES_FOR_INFERENCE]:
        added_excerpt = "\n".join(ch.added_lines[:30])
        parts.append(
            f"--- {ch.file} (commit {ch.commit[:7]} | {ch.subject}) ---\n"
            f"+ ADDED:\n{added_excerpt}\n"
        )
    return "\n".join(parts)


async def infer_current_focus(changes: list[DocChange]) -> list[FocusItem]:
    """Ask gemma what the user is currently working on, based on recent doc additions."""
    if not changes:
        return []
    context = _format_changes_for_prompt(changes)
    task = (
        "Below is a digest of recent additions to documentation files (.md) in a project. "
        "Each block shows what was ADDED in a recent commit. "
        "Infer the 1-5 themes the developer is CURRENTLY working on. "
        "For each theme, list which files/commits support it and what next steps it implies "
        "for the codebase.\n\n"
        f"{context}\n\n"
        'Output JSON: {"focuses": [{"theme": str, "evidence_files": [str], '
        '"evidence_commits": [str], "implied_next_steps": [str], "confidence": float}]}'
    )
    result = await gemma_subagent(task=task, kind="list", inputs=[])
    if result["status"] != "ok":
        logger.warning("infer_current_focus failed: %s", result.get("error"))
        return []
    data = result["data"] or {}
    items = data.get("focuses") or data.get("items") or []
    out: list[FocusItem] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        out.append(FocusItem(
            theme=str(it.get("theme", "")).strip(),
            evidence_files=[str(f) for f in (it.get("evidence_files") or [])][:10],
            evidence_commits=[str(c) for c in (it.get("evidence_commits") or [])][:10],
            implied_next_steps=[str(s) for s in (it.get("implied_next_steps") or [])][:10],
            confidence=float(it.get("confidence", 0.5) or 0.5),
        ))
    return [f for f in out if f.theme]


async def collect_recency_signal(repo: str | Path, *, days: int = 14) -> dict[str, Any]:
    """Convenience wrapper: changes + inferred focuses + a quick stat block."""
    repo_path = Path(repo).resolve()
    changes = await asyncio.to_thread(recent_doc_changes, repo_path, days=days)
    focuses = await infer_current_focus(changes)
    files_touched = sorted({c.file for c in changes})
    return {
        "git_available": _is_git_repo(repo_path),
        "window_days": days,
        "change_count": len(changes),
        "files_touched": files_touched,
        "changes": [
            {
                "file": c.file,
                "commit": c.commit[:7],
                "timestamp": c.timestamp,
                "subject": c.subject,
                "added_count": len(c.added_lines),
                "removed_count": len(c.removed_lines),
            }
            for c in changes
        ],
        "focuses": [
            {
                "theme": f.theme,
                "evidence_files": f.evidence_files,
                "evidence_commits": f.evidence_commits,
                "implied_next_steps": f.implied_next_steps,
                "confidence": f.confidence,
            }
            for f in focuses
        ],
    }


def recency_boost(*, doc_path: str, recent_files: set[str]) -> float:
    """Deprecated: use deduper.recency_addend instead.

    Kept as a tiny shim for callers not yet migrated; returns the *addend* now,
    not the old multiplier. Old code that does `score * recency_boost(...)` will
    behave incorrectly — migrate to unified_score().
    """
    from improver.discover.deduper import recency_addend
    return recency_addend(doc_path=doc_path, recent_files=recent_files)
