# Preconditions and constraints in a Spec

## Scope

`scripts/investigate.py` starts each new Spec draft from a template with a
fixed `## Constraints` section. This replaces the empty draft prepared for a
new Spec. The investigation agent edits the sections for the work at hand.
When preparing the draft for review, `scripts/investigate.py` takes the
`## Constraints` section directly from the template. The reviewed draft and
the Spec committed at adoption carry the same template-supplied
`## Constraints` text.

The fixed section states the following rules.

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

`SPEC_RULES` defines `## Preconditions` as an optional section for completed
human actions and other prerequisites outside the lane that Scope relies on.
Work that can only happen after landing belongs in `## Follow-ups`. When a
decision changes, Scope states the new behaviour.

`SPEC_RULES` states how the headings agree. Each Scope item is deliverable
under the lane contract and the worker instructions in `scripts/todo_v3.py`
and `harness/workers/scripts/_common.py`. Preconditions identify the
completed outside work that Scope relies on. Scope respects the constraints
and excludes outcomes assigned to `## Non-goals` or `## Follow-ups`. A
decision record the lane relies on is a Preconditions item once it is
available for the lane to use.

## Non-goals

- Adopting the original proposal in idea row `t-ah-20261119-182632` as the
  scope of this Spec, including its requirement for a lane's first pull
  request to include a decision unit or relation.

## Follow-ups

- Define separate roles for the investigation bare check and the lane bare
  check. Give the investigation check the Spec under review and use general
  practice, supported by web research, to ask about assumptions or choices it
  leaves open. Both checks use their supplied review material without looking
  up past decisions or browsing other files under `docs/`. Decide whether the
  lane check can retain its current review criteria.
- Check past changes to recorded decisions to see whether the relation was
  written and whether a reader can find both the earlier decision and the
  current one by following a live citation, looking up either ID, or starting
  with a keyword search that finds either unit. Use those findings to refine
  who records relations and when, and how readers discover them, so that
  finding either decision gives the reader a way to reach the other while
  preserving the earlier record as written.

## Execution notes

New investigation drafts use `scripts/investigation-spec.md`. The bare
check and new admission use the same template Constraints section. The
review digest covers the rendered draft, so changes to Scope or Preconditions
require a fresh bare check.

A disposable Git rehearsal verified that a new draft uses the template, an
existing draft can still be refined, and edited draft Constraints are
replaced with the template text in both the review and admission commits.

For a reply without Scope, review and admission both derive Scope from the
original reply and preserve it verbatim under Source text. The digest covers
the derived Scope. A disposable admission commit verified that the reply is
preserved and the reviewed Constraints are present. When the draft has no
Constraints heading, the renderer inserts the section before the first
heading at the same level so it remains visible above trailing code examples.
