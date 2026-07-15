"""軽量検証 (LLM 不要) — doc に言及された symbol/file が repo に存在するか ripgrep で確認。

doc-first 設計の核: doc が source of truth、code は申告と現実の付き合わせ確認に過ぎない。
gemma-worker が code を「改善視点」で読むのとは責務が違う。
"""
from __future__ import annotations

import logging
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

logger = logging.getLogger(__name__)

VerificationStatus = Literal[
    "verified_present",     # doc 申告と code 現実が一致 (implementedと申告 + 存在)
    "verified_absent",      # doc 申告と code 現実が一致 (missing と申告 + 不在)
    "contradicted",         # 矛盾 (implemented 申告 だが code に無い ← drift)
    "needs_attention",      # missing 申告だが code に痕跡あり (実装途中?)
    "indeterminate",        # mention 無し or grep で判別不能
]


@dataclass
class VerifyResult:
    status: VerificationStatus
    hits: list[str] = field(default_factory=list)        # repo-relative paths with hits
    missing_refs: list[str] = field(default_factory=list)  # symbols/files NOT found
    found_refs: list[str] = field(default_factory=list)    # symbols/files found
    note: str = ""


# Skip dirs commonly excluded from code search — keep grep cheap and avoid noise.
GREP_EXCLUDES = (".venv", "venv", "node_modules", ".git", ".improver",
                 "__pycache__", "_archive", "dist", "build", ".next")


def _ripgrep_files(repo: Path, pattern: str, *, max_hits: int = 20) -> list[str]:
    """Find files containing pattern. Uses rg (preferred) or grep (fallback)."""
    excludes_rg: list[str] = []
    for d in GREP_EXCLUDES:
        excludes_rg += ["-g", f"!{d}/**"]
    cmds = (
        ["rg", "--files-with-matches", "--no-ignore-vcs", "-S", *excludes_rg, "--", pattern, str(repo)],
        ["grep", "-r", "-l", "-I", pattern, str(repo)],
    )
    for cmd in cmds:
        try:
            res = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=10)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
        if res.returncode in (0, 1):  # 0=hits, 1=no hits — both valid
            lines = [l for l in res.stdout.splitlines() if l]
            out: list[str] = []
            for line in lines[:max_hits]:
                try:
                    out.append(str(Path(line).resolve().relative_to(repo)))
                except ValueError:
                    continue
            return out
    return []


# A "symbol" reference is treated as a regex \bNAME\b to avoid substring matches.
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _symbol_pattern(name: str) -> str:
    if _IDENT_RE.match(name):
        return rf"\b{re.escape(name)}\b"
    return re.escape(name)


def verify_mentions(
    repo: Path,
    *,
    mentioned_symbols: list[str],
    mentioned_files: list[str],
) -> tuple[list[str], list[str], list[str]]:
    """Returns (found_refs, missing_refs, all_hit_files).

    found_refs: references the doc mentioned that ARE present in the repo
    missing_refs: references the doc mentioned that are NOT in the repo
    all_hit_files: union of files where any reference was found
    """
    found: list[str] = []
    missing: list[str] = []
    all_hits: set[str] = set()

    # 1) File-path mentions: check existence directly
    for fpath in mentioned_files:
        target = repo / fpath
        if target.exists():
            found.append(fpath)
            all_hits.add(fpath)
        else:
            # Maybe it's a glob-ish reference; try a quick rg by basename
            base = Path(fpath).name
            if base and len(base) > 3:
                hits = _ripgrep_files(repo, _symbol_pattern(base), max_hits=3)
                if hits:
                    found.append(fpath)
                    all_hits.update(hits)
                    continue
            missing.append(fpath)

    # 2) Symbol mentions: grep with word boundary
    for sym in mentioned_symbols:
        if not sym or len(sym) < 3:
            continue
        hits = _ripgrep_files(repo, _symbol_pattern(sym), max_hits=5)
        if hits:
            found.append(sym)
            all_hits.update(hits)
        else:
            missing.append(sym)

    return found, missing, sorted(all_hits)


def verify_against_declaration(
    repo: Path,
    *,
    declared_status: str,
    mentioned_symbols: list[str],
    mentioned_files: list[str],
) -> VerifyResult:
    """Decide one of VerificationStatus based on declared_status × grep findings.

    Logic table:
                       has_mentions       no_mentions
        implemented   any missing →           indeterminate
                       contradicted (drift)   (can't verify)
                       else verified_present
        in_progress   missing → indeterminate / found → verified_present (partial OK)
        partial       (same as in_progress)
        todo/missing  found → needs_attention (code exists, doc says no)
                       missing → verified_absent
        blocked       found → needs_attention (work started?)
                       missing → indeterminate (intentional pause)
        unknown       only describes hits; status stays indeterminate
    """
    if not (mentioned_symbols or mentioned_files):
        return VerifyResult(status="indeterminate", note="no mentioned symbols/files in doc")

    found, missing, hits = verify_mentions(
        repo,
        mentioned_symbols=mentioned_symbols,
        mentioned_files=mentioned_files,
    )

    has_any_found = bool(found)
    has_any_missing = bool(missing)

    if declared_status == "implemented":
        if has_any_missing and not has_any_found:
            status: VerificationStatus = "contradicted"
            note = "doc says implemented, but no mentioned refs exist in code"
        elif has_any_missing:
            status = "contradicted"
            note = f"doc says implemented but {len(missing)} of {len(found)+len(missing)} refs missing"
        else:
            status = "verified_present"
            note = "all mentioned refs found"
    elif declared_status in ("in_progress", "partial"):
        status = "verified_present" if has_any_found else "indeterminate"
        note = "in-progress refs found" if has_any_found else "no refs found yet"
    elif declared_status in ("todo", "missing"):
        if has_any_found:
            status = "needs_attention"
            note = "doc says todo/missing but found related symbols — possibly in progress"
        else:
            status = "verified_absent"
            note = "confirmed absent"
    elif declared_status == "blocked":
        if has_any_found:
            status = "needs_attention"
            note = "blocked but work has begun — re-evaluate"
        else:
            status = "indeterminate"
            note = "blocked, no refs"
    else:  # unknown
        if has_any_found and not has_any_missing:
            status = "verified_present"
            note = "status unknown in doc, but refs all present (likely implemented)"
        elif has_any_missing and not has_any_found:
            status = "verified_absent"
            note = "status unknown in doc, refs absent (likely missing)"
        else:
            status = "indeterminate"
            note = "mixed signal, manual triage"

    return VerifyResult(
        status=status,
        hits=hits,
        found_refs=found,
        missing_refs=missing,
        note=note,
    )


__all__ = ["VerificationStatus", "VerifyResult", "verify_mentions", "verify_against_declaration"]
