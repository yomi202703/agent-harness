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

# Each role document is named for the role it holds.  ``governance-decisions.md``
# was ``governance-decisions.md`` until 2026-10-01; what d-ah-20260807-003 kept
# explicitly was the file, on the ground that the unit-form templates have no
# other home, which a rename does not touch.  The reason recorded for keeping the
# name -- that frozen records cite it -- did not survive measurement: n=23 units
# and n=2 relations cite the old name, and the ledger already cites three files
# that no longer exist at all (``visual-design.md`` from n=11 units,
# ``check_ascii_width.py`` from n=11, ``ascii-structure.md`` from n=1), so a
# frozen record naming a path that has moved is this ledger's normal state rather
# than a cost a live name should be bent around (d-ah-20261001-222844).
ROLE_DOCS = (
    Path("harness/global/reference/governance-decisions.md"),
    Path("harness/global/reference/governance-todo.md"),
    Path("harness/global/reference/governance-faq.md"),
    # Added 2026-10-05 with the fourth role (d-ah-20261005-013713).
    Path("harness/global/reference/governance-failures.md"),
)

GOVERNANCE_DOCS = (ALWAYS_LOADED, *ROLE_DOCS)


def absolute(relative: Path) -> Path:
    """Resolve one governance path against the repository root."""
    return ROOT / relative
