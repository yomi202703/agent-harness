#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ALWAYS_LOADED = Path("harness/global/CLAUDE.md")

ROLE_DOCS = (
    Path("harness/global/reference/governance-decisions.md"),
    Path("harness/global/reference/governance-faq.md"),
    Path("harness/global/reference/governance-failures.md"),
)

GOVERNANCE_DOCS = (ALWAYS_LOADED, *ROLE_DOCS)


def absolute(relative: Path) -> Path:
    return ROOT / relative
