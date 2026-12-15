# load-cause

## Aim

New investigation Specs start without a suggestion to run end-to-end
tests. On 2026-12-15 the owner asked through the main session to remove
only that item from the Spec template.

## Repository

~/harness/agent-harness

## Scope

Under `## Verification` in `scripts/investigation-spec.md`, the three
lines beginning with `- Test: End to end where it can be` are gone.
Nothing replaces them. The property-based item and every other byte
stay as they were. This changes the template defined by
`docs/specs/verify-kinds.md` item 1 (d-ah-20261210-184529).

## Verification

- Test: Compare the template before and after the change. The only
  difference is deletion of the first Verification item and its two
  continuation lines. The property item is byte-for-byte identical.
- Test: Read a fresh draft from `scripts/investigate.py:spec_draft`.
  Its Verification section has exactly the property item. The name
  and repository substitutions and the remaining sections are intact.

## Preconditions

Both the ordinary launcher and `harness/supervisor/hosted.py` use
`spec_draft`. The form checker in `scripts/todo_v3.py` reads the current
template. As a consequence, the removed text in an older draft will
no longer be flagged merely for matching the template. The unchanged
property item remains subject to that check. The separate rule for the
previously removed mutation item stays in place.

## Narrow path

### N1
- change: Remove the three lines of the first Verification item from
  `scripts/investigation-spec.md`. The property item becomes the only item.
- reason: The change is one deletion in one template. The script checks
  the exact item and its neighbors and preserves every other byte.
- script: _dev/explore/load-cause/n1_remove_e2e.py

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

No other file changes. No replacement guidance, changes to validation
code, edits to existing Specs or drafts, or changes to tests, acceptance,
browser behavior or which tasks may use end-to-end verification.

## Execution notes

- The change N1 describes was already on main when this lane opened:
  commit 3e669e4df ("Narrow path N1 of investigation load-cause") deletes
  exactly the three lines of the first Verification item from
  `scripts/investigation-spec.md` and nothing else. This lane therefore
  makes no change to the template.
- `_dev/explore/load-cause/n1_remove_e2e.py`, the script N1 names, does not
  exist in this worktree.
- Verification 1: `git diff 3e669e4df~1 3e669e4df -- scripts/investigation-spec.md`
  shows only those three deletions, and the property item is unchanged.
  The template at this lane's HEAD equals the template after 3e669e4df.
- Verification 2: `spec_draft` on this tree returns a draft whose
  Verification section holds only the property item; the name and
  repository substitutions are made and no placeholder is left.
- `ruff check scripts/investigate.py` passes.
