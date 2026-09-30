# docops fleet observations

Recorded 2026-10-01 by phase 6 of `_dev/plan/docops.md`. This is an observation,
not a check: the seven repositories below are outside this round and their content
moves without this plan. The check that keeps running is
`tests/test_docops_fleet_readonly.py`, which asserts the read-only property against
fixtures instead of against these trees.

## The read-only sweep

One row per repository, recorded by `skills/docops/scripts/sweep_fleet.py` and judged
by `sweep_fleet.py --check --expect-rows 7` (exit 0). Nothing was written into any of
them: `HEAD`, `git status --porcelain` and the `.git/index` mtime were captured before
and after the sweep and were identical in all seven.

| repository | exit | opted in | first diagnostic |
|---|---|---|---|
| `~/Projects/exsource-shelf` | 2 | no | docs/decisions: decisions root must contain units/ and relations/ (th... |
| `~/Projects/ivy` | 2 | no | docs/decisions: decisions root must contain units/ and relations/ (th... |
| `~/Projects/lab_akatsuki_pipeline` | 2 | no | docs/decisions: decisions root must contain units/ and relations/ (th... |
| `~/Projects/trawl` | 2 | no | docs/decisions: decisions root must contain units/ and relations/ (th... |
| `~/Projects/vault` | 2 | no | docs/decisions: decisions root must contain units/ and relations/ (th... |
| `~/Projects/TDF` | 2 | no | docs/decisions: decisions root must contain units/ and relations/ (th... |
| `~/harness/xlsx-jsf` | 2 | no | docs/decisions: decisions root must contain units/ and relations/ (th... |

All 7 rows name their own root as the first stdout line, no stream contains a
traceback, and no line of either stream names a path under another row's root.

## What the sweep found: 7 of 7 could not be evaluated

Every one of the seven exits **2**, not 0 or 1, and for the same reason: each has an
`AGENTS.md` but no decisions ledger, so `check_repo.py` hands the always-loaded checker
a `docs/decisions` that does not exist and the checker refuses to guess. Exit 2 is
"could not evaluate", which is the correct answer for a repository that has not adopted
the form -- and it is inert here, because **none of the seven opts in**: the phase 3
trigger needs `docs/TODO.jsonl` to be a file or `docs/decisions` to be a directory, and
neither holds in any of them. Their commits are unaffected.

This is worth recording rather than fixing: it means the gate cannot reach a repository
by accident. It also means adopting the form in one of these is a two-step move -- create
the ledger *and* satisfy the pointer rule -- because the first step alone arms the trigger.

## The two repositories that do opt in

| repository | opted in | effective `core.hooksPath` | docops block runs |
|---|---|---|---|
| `~/harness/agent-harness` | yes | `scripts/git-hooks` | **no -- bypassed** |
| `~/Projects/MSprimary` | yes | `~/harness/agent-harness/scripts/git-hooks-global` | yes |

`agent-harness` sets a **local** `core.hooksPath = scripts/git-hooks`, which overrides the
global dispatcher, and that local hook runs leak-check only -- it names neither the global
dispatcher nor `check_repo.py`. So the repository that owns the gate does not run it.
That is load-bearing today: `check_repo.py --root .` against `agent-harness` exits **1**
(two `AGENTS.md` bullets carry no pointer). Removing the local override without first
repairing those bullets would block every commit in `agent-harness`.

Not repaired here: phase 6's targets are this file and the fleet test, and `AGENTS.md`
is owner-authored. Recorded so the next round starts from a measurement.

## The gate actually stops a commit (done_criteria 2)

Four observations, each a real `git commit` or a real hook run, each with its exit status
captured to a file rather than read off a terminal:

| where | AGENTS.md | command | exit | output names `AGENTS.md` |
|---|---|---|---|---|
| `~/Projects/MSprimary` (live) | violation added | `git commit -- AGENTS.md` | **1** | yes |
| `~/Projects/MSprimary` (live) | clean | the global `pre-commit`, run in place | **0** | n/a |
| fixture, identical wiring | violation added | `git commit -- AGENTS.md` | **1** | yes |
| fixture, identical wiring | clean | `git commit` | **0** | n/a |

The refused attempt was run against the live repository because that is the observation
the criterion is about, and it writes nothing: the check reads the working tree, so the
shared index was never touched, no commit object was created, and `git status --porcelain`
was byte-identical before and after.

The **accepted** attempt was run in a fixture rather than in `MSprimary`, because it has
to create a commit. Two reasons, in order: another session is working in that tree, and a
throwaway commit in a client repository is not reversible without rewriting history that
is not mine. A clone was tried first and is not usable -- leak-check refuses any commit
touching `MSprimary/AGENTS.md` from a fresh clone, because line 1 carries the client name
and the clone has none of the repository's history to compare against. That refusal is
leak-check's, not the docops gate's, so a clone cannot observe this criterion at all.

The fixture is wiring-identical where it matters: no local `core.hooksPath`, so it inherits
the same global dispatcher, and the trigger fires on the same two paths. Its accepted commit
printed the dispatcher's own root line, which is `check_repo.py` reporting that it ran.
