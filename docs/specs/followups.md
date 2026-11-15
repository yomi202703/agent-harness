# Work the owner decides to do after a Spec's work is on main as a TODO row

## Scope

Work that the owner decides, while a Spec is investigated, to do after that
Spec's work lands is on main as a TODO row by the time that work is on main.
A reader of main's queue finds it there without reading the landed Spec, and
judges from the row's status alone whether to start it.

Such later work is distinct from an exclusion. An exclusion states what the
work does not do and becomes no row; `## Non-goals` holds exclusions only.

This Spec builds on `docs/specs/discard-words.md` (row
t-ah-20261114-042908, done): an idea row carries `summary`, the session's
own sentence stating what the work is asked to do, and `summary_date`.

### The Spec's `## Follow-ups` section

A Spec states each piece of such later work as one item of its
`## Follow-ups` section: one top-level `- ` list item, whose text, its
continuation lines joined by single spaces, is the investigate agent's own
sentence stating what that later work is asked to do. A Spec with no later
work has no `## Follow-ups` section.

A `## Follow-ups` item is not the work of the lane that implements the Spec
holding it: neither that lane's worker nor any check of that lane judges the
lane by it. Every text that hands that lane's agents the Spec as the
authority states this; those that name the Spec's Scope and Non-goals as what
to judge by state it beside them:

- the worker's brief, `worker_brief` in `scripts/todo_v3.py`;
- the reviewer rule `SPEC_REVIEW_RULE` in `harness/workers/scripts/_common.py`
  and `QUOTATION` in `harness/workers/scripts/round.py`;
- the Codex outside check's `prompt` in
  `harness/workers/scripts/outside_check.py`;
- the "Checking" part of `skills/barecheck/reference/check.md`, which the
  Opus outside check sends through `skills/barecheck/scripts/bare.py`: beside
  "a Spec's Scope, Non-goals and acceptance included", it states that a
  Spec's `## Follow-ups` items are later work, not behaviour the authority
  requires of the target.

`docs/specs/spec-writing.md` states the section, that its items are not the
implementing lane's work, and that `## Non-goals` holds exclusions only. In
`scripts/investigate.py`, the "Writing the Spec" text (`SPEC_RULES`) states
the same, and the role text (`ROLE`), which says the Spec states only the
finished behaviour, says that it also states, in `## Follow-ups`, the later
work the owner decides.

### Rows made on adoption

When the owner's `/adopt NAME` admits the Spec (`scripts/investigate.py
adopt`, which runs `scripts/todo_v3.py admit`), the admission makes one row
per `## Follow-ups` item, with status `after`, `spec: null`, `summary` that
item's text, `summary_date` the date of the admission, and `depends_on`
naming the admitted row. These rows are written in the same commit as the
admission on the branch `investigate/NAME`, so they reach main with the
lane's pull request.

### The `after` status

`after` is a new row status in `scripts/todo_v3.py`: the row waits for the
row its `depends_on` names to be done and is not started. `depends_on` alone
already makes `/adopt` refuse such a row until that row is done; the status
is added so that the row's state itself shows it, for a session unrelated to
the investigation (owner, 2026-11-15: 「状態で示したいんだよなぁ。関係ないsessionがみて開始するべきかどうかを判断できるように.」). Like an `idea`
row, it has `spec: null` and a `summary`, is never handed to a lane, and
`/investigate` does not start on it.

When `todo_v3.py reconcile` makes a row done, every `after` row whose
`depends_on` names that row becomes `idea`, in the same write that makes that
row done. On main an `after` row is therefore seen only while that row is
not done there, such as after its lane landed with CONTINUE.

`docs/specs/todo-v3.md`, which describes the row statuses and what an
admission and a reconciliation write, and `docs/specs/branch-lanes.md`,
which describes what `/adopt` commits on the investigation's branch, state
the `after` status and the rows made from `## Follow-ups`.

## Non-goals

- Specs already on main are not searched for later work written in their
  `## Non-goals` or elsewhere; no row is made for them by this work.
