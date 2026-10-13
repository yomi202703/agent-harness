---
name: grill-run
description: Drive one admitted decision unit and its TODO rows on an existing farm lane through writer/reviewer rounds and optional six seats and final sweeps to READY_TO_LAND or an owner question.
---

# grill-run

A unit is an immutable decision record admitted after the owner-visible
chatgpt-app review, with one or more initial TODO rows naming it, one per phase
of its design (d-ah-20261007-111159): each quotes, verbatim, the passage it
builds (`quote`: file and text, checked by `scripts/check_todo.py` where the
queue policy's `quote_from` applies), and each after the first lists the one
before it in `depends_on`, so they form one order. Its text holds the owner's
standing authorization for seats. Further rows come only from the controller
during the run, carry `origin` and inherit their origin row's quotation; each
round's reviewer raises every change whose basis is not in the row's
quotation and every citation too vague to decide that.

Read [scripts/README.md](scripts/README.md) for the landed CLI, retry and recovery
protocols, and the repository's
[_dev/plan/grill-run-v2-design.md](../../_dev/plan/grill-run-v2-design.md) for the
full flow and governing decisions. Units with an optional hash-pinned `spec_ref`
use the spec as their sole task-specific build contract; see the README for
`lint_spec.py`, the schema/sample and the fresh read-only `validate_spec.py`
pre-admission path. Units without it retain the existing path. Start from the harness checkout with an
already provisioned, clean lane:

```sh
python3 skills/grill-run/scripts/run.py UNIT --repo /path/to/lane
python3 skills/grill-run/scripts/inspect_unit.py UNIT --repo /path/to/lane
```

The default lane is `unit-UNIT`, branch `lane/unit-UNIT`; `--lane NAME` selects an
existing lane. Admission and lane provisioning are caller prerequisites.
`run.py` works rows and commits their changes on that branch. Inspection
dispatches nothing and writes no queue; it can execute acceptance and the
check-only integration gate. Checkpoints live under the lane's per-worktree git
directory at `grill-run/UNIT/`; preserve them for continuation and diagnosis.

Choose `--no-seats` at run start to skip every seat, including the first pass
and final sweeps:

```sh
python3 skills/grill-run/scripts/run.py UNIT --repo /path/to/lane --no-seats
```

The checkpoint fixes the choice. Resume and inspection inherit it when no mode
flag is given; `--seats` explicitly selects the default six-seat mode. A flag
that conflicts with the checkpoint returns `BLOCKED` (22) without changing it.
New runs without a flag and older checkpoints without a recorded mode use
seats. Inspection accepts the same flags; creating the first checkpoint fixes
the mode too. No-seats retains writer/reviewer rounds and readiness checks.

## Read the result

Both commands return JSON. Unit states are derived in this precedence order:

| State | Meaning and caller action | Exit |
|---|---|---|
| `BUSY` | Another live run holds the unit lock; leave it alone. | 20 |
| `RUNNABLE` | An open row has done dependencies and no live worker; the controller works the ranked row. | 23, inspection only |
| `NEEDS_SEATS` | In seated mode, no row is operable or structurally blocked and a first pass or final sweep is due; the controller runs the next seat. | 24, inspection only |
| `WAITING_OWNER` | Rows need the owner's answer; hand over every question and every blocked row. | 21 |
| `BLOCKED` | A structural problem, refused queue edit, failed gate or state gap prevents progress; report the reason and evidence. | 22 |
| `READY_TO_LAND` | Every row is done, every acceptance passes, and integration checks pass against current main; seated mode also requires an empty final sweep on this head. Hand the branch to the owner. | 0 |

Row statuses are `open` (work now or after dependencies), `waiting_owner`
(question in `reason`), `blocked` (structural cause in `reason`) and `done`
(reviewer ok and optional acceptance passed). Only the controller writes the
queue, including statuses and new rows. Workers report; reviewers declare
completion. A worker/reviewer commit touching the queue refuses the round.

In seated mode, the controller exhausts operable work and runs the six fixed
seats in order, working their derived rows as they become operable. Once all
rows are done it sweeps all six again; new rows require work and another sweep. First-pass seats
can proceed beside owner waits. There is no round or sweep cap. Follow the
README for seat details.

## Owner handoff

Never decide landing, an irreversible act, a worker's `needs_decision`, or a
`same_theme_as` recurrence yourself. Pass the exact question, row/finding ids,
earlier finding and attempted fix to the owner. A recurrence is a mark labelled
`left_behind`: the earlier finding's defect still there after its fix
(d-ah-20261010-130955). Every `same_theme_as` mark carries one label, and
`run.py` refuses one without it; `introduced` (a new defect the fix created) and
`moved` (the earlier defect at another site) go to the next round, or to a new
open row from a seat. In a round, the first left_behind on an item is the
controller's: it writes a new reviewer brief into the next round and never
restarts a writer; a second left_behind on that item waits for the owner
(d-ah-20261013-124703). A seat matching an already done row waits for the owner.
An incomplete or unreadable outside check marks the row `blocked` and spends no
round. ChatGPT's shared client sends the whole material by prompt file; its
returned argv and inherited environment still undergo the OS limit preflight.
On a transport refusal, follow the recorded byte counts and recovery guidance
before retrying the check.
An underived proposal and an exhausted retry also need the owner's answer.

Record only an answer the owner actually gave:

```sh
python3 skills/grill-run/scripts/run.py UNIT --repo /path/to/lane --answer ROW 'Exact owner words'
```

The controller appends those words to `reason`, reopens the row and starts a new
round directory carrying earlier findings and the answer. It preserves old
rounds and the queue baseline. Never edit the queue or reset checkpoints to
resume. At `READY_TO_LAND`, hand over the plain Japanese ready explanation,
branch/worktree/head, checks and added-row counts per origin. The owner lands
with `integrate.sh`; exit 0 is readiness, not landing authorization.
`integrate.sh --check-only` exit 3 (stale-ready) also counts as ready when
every other check holds: the receipts were taken against an older main, and the
handoff names that main and the current one and says landing re-runs acceptance
on the merge. Exit 1 and any other non-zero exit, or a merge conflict, stay
`BLOCKED`.

## Deadlines

`run.py:DEADLINES` defines 60 minutes per writer/reviewer step, 10 minutes per
acceptance command, 30 minutes per seat and 20 minutes per chatgpt-app call.
A timeout retries one whole attempt once without spending a round; the second
waits for the owner. Worker failures, invalid output and seat holes also consume
that one retry.
Whole-attempt retries include reading, parsing and final validation. Acceptance
failure after reviewer ok spends the round and becomes next-round evidence.
The spawning scope closes its owned process group and herdr ledger before
returning; failed cleanup blocks the controller. See the README for recovery.
