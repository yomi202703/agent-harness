#!/usr/bin/env python3
"""The one list of documents that carry this repository's governance rules.

Three checkers read it -- ``check_doc_roles.py``, ``check_doc_script_gate.py``
and ``check_doc_pointers.py`` -- so splitting a governance document is one edit
here instead of one edit per checker.  Each of those three used to hard-code the
same pair of paths, which meant a split would have made two of them report an
evaluation error about a file that had been moved deliberately.

The two kinds of document are not interchangeable:

``ALWAYS_LOADED`` is read at the start of every session, from whatever working
directory that session happens to have.  A path it names must therefore resolve
without one, which is what ``check_doc_pointers.py`` enforces.

``ROLE_DOCS`` are read only when the job named beside the pointer is in hand.
One role each, and each one reachable from the layer above it by exactly one
pointer.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ALWAYS_LOADED = Path("harness/global/CLAUDE.md")

# The name ``doc-governance-detail.md`` is kept rather than renamed to its role:
# the owner kept the file explicitly (d-ah-20260807-003, "because which ledger
# form a repo is on is read off the repo and the unit-form templates have no
# other home"), and about 200 frozen records cite it by that name.  It holds the
# decision-record role.
ROLE_DOCS = (
    Path("harness/global/reference/doc-governance-detail.md"),
    Path("harness/global/reference/governance-todo.md"),
    Path("harness/global/reference/governance-always-loaded.md"),
    Path("harness/global/reference/governance-faq.md"),
)

GOVERNANCE_DOCS = (ALWAYS_LOADED, *ROLE_DOCS)


def absolute(relative: Path) -> Path:
    """Resolve one governance path against the repository root."""
    return ROOT / relative
