# doc-script-gate audit trail

Plan: `_dev/plan/doc-script-gate.md`. Rounds ledger (primary source for the raw
findings and dispositions): `~/.claude/seats-rounds/doc-script-gate-a2bf03a1/`.
Seats: `coldread`, `assumption`, `attacker`, `citation`. Runtime: `codex`
(`SEATS_DEFAULT_RUNTIME`).

## Before the seats: input gate and frame doubt

`gate.py` passed with 0 live questions after the five name questions bred by
replacing done_criteria's instance were resolved on the owner's word.

`frame_doubt.py diff` returned non-zero on `done_criteria`:

```
done_criteria: live-only 「scripts/check_todo.py」「scripts/check.py」
               「scripts/git-hooks/pre-commit」「check_todo.py」「check.py」
               seat-only 「」
```

Reading `frame_doubt.py`, the diff compares **proper-noun tokens only**
(`slots.proper_tokens`). The owner's recorded words carry no file name, so a
table that satisfies the gate's own requirement of a concrete instance will
always show live-only names and the diff can never reach zero. The comparison
that carried information was the seat's prose reconstruction, which raised one
substantive point: the owner's words alone do not agree that implementation
passing is the completion condition. That is answered by the marked readings at
`said#6` (three checks into the pre-commit hook) and `said#9` (existing
violations all fixed, check landed enabled), both of which the owner answered
`OK` and neither of which the seat was shown. No frame change was taken.

An earlier statement in the session treated this diff as independent
corroboration of a different error. It was not: it is the same instrument
reporting the same structural fact. Corrected here for the record.

## Round 1

```
seats-rounds doc-script-gate-a2bf03a1 round 1: 32 findings (coldread=7,
assumption=13, attacker=8, citation=4), 32 folded
```

Every finding was true; none was refuted. The four that changed the plan's shape
rather than its wording:

- **A circular dependency between Phase 2 and Phase 4**
  (`r1-coldread-1`, `r1-assumption-5`, `r1-attacker-1`). Phase 2's table
  requires every enforcer it names to be registered in the route, including the
  gate itself, but registration sat in Phase 4 — so Phase 3's exit-0 acceptance
  could never be reached. The gate is now registered in Phase 2 and the route
  goes red for exactly one phase, which is what the constraint asks for; Phase 2
  asserts `P2-ROUTE-RED-OK` and `P2-RED-AT-GATE-OK` so the redness is located.
  The rejected order is now written into "Rejected alternatives".
- **No phase observed a commit actually stopping** (`r1-coldread-4`).
  done_criteria's sixth item is 「わざと違反させた木で commit が実際に止まる」, and
  running `sh scripts/git-hooks/pre-commit` observes the script, not the
  boundary — it would pass even if `core.hooksPath` were never wired.
  `scripts/hook_probe.py` now sets `core.hooksPath` in the clone and runs a real
  `git commit`.
- **Phase 4's clean-hook check passed with no new section present**
  (`r1-coldread-3`, `r1-attacker-5`). Phase 4 now also creates
  `tests/test_hook_wiring.py`: one blocked commit per newly wired section, each
  asserting that section's own tag.
- **A false absence claim of mine** (`r1-citation-0`). My grep pattern was
  `32768|32,768|1200|1,200` and missed the underscore form, so
  `tests/test_check_always_loaded.py:71` and `:82` (`32_768`, `1_200`) were
  invisible to it. Verified by reading those lines. The claim is corrected and
  the forbidden-literal table gained `32_768` and `1_200`.

The rest, in groups: `2>&1 | tail -1` returning tail's status in three phases
(`attacker` measured it printing `FAILED (errors=1)` and exiting 0) and
Validation blocks with no accumulated status, both closed by `set -e` plus
`>/dev/null 2>&1 && echo TOKEN`; the relation check selectable by an unrelated
unit and blind to the edge's type, closed by a `basis=doc-script-gate` marker in
both records' provenance and a `^- type: constrained-by$` assertion; three
`check_todo.py` pointer lines where the constraint asks for one per document;
the probe cloning `HEAD` while earlier phases sat uncommitted, closed by a
Global Constraint; "four checks it did not list before" when only one is new;
the authoring stage never carried as a deliverable, now written into Phase 3 as
the stage itself; and eight `assumption` findings on Consumes and Produces
blocks that named interfaces without carrying their contracts.

**Accepted rather than fixed**, inside `r1-attacker-7` / `r1-citation-3`: the
`git status --porcelain` before/after comparison cannot attribute a change to
the test and cannot see a file that was already dirty. The clone leak is the
failure that matters and both test modules now assert each `HOOK-CLONE` path is
gone; content-hashing the tree would cost more than the risk it removes. This
reopens if a test in this plan writes inside the repository, or if the probe
stops printing `HOOK-CLONE`.

**Removed from the plan this round** (shrink): the four inline `python3 -c`
fixture constructions in Phase 4's Validation, which became
`tests/test_hook_wiring.py` and a four-row table; `check_docs`/`Result` out of
Phase 2's Produces into the phase body; the new unit id out of Phase 3's
Produces; and the `P5-RESIDUE` branch with the bullet that referred to it.

Plan after round 1: 644 lines, longest phase 150 (Phase 3), cap 200. All five
Validation blocks pass `sh -n`.

## Round 2

```
seats-rounds doc-script-gate-a2bf03a1 round 2: 15 findings (coldread=3,
assumption=4, attacker=5, citation=3), 15 folded
```

Fifteen findings, six distinct defects, every one true and none refuted. Four of
the six were measured in this session before the fix was written.

- **Round 1's `set -e` fold was wrong** (`r2-coldread-2`, `r2-assumption-0`,
  `r2-attacker-0`, `r2-citation-0`). `set -e` does not fire on the left of
  `&&`, and round 1 left every token joined that way, so the fix I recorded as
  closing the `| tail -1` problem closed nothing. Measured:
  `sh -c 'set -e; false && echo A; true && echo B'` prints `B` and exits 0.
  Every `&&` is now gone from all five Validation blocks — each check is its
  own command and its token is echoed on the line below. Verified:
  `sh -c 'set -e; false; echo SHOULD-NOT-PRINT; true; echo LAST'` exits 1 and
  prints nothing.
- **The clean probe could never print `HOOK-EXIT 0`** (`r2-coldread-0`,
  `r2-assumption-1`, `r2-attacker-2`, `r2-citation-1`). Measured in a throwaway
  repository: a commit with nothing staged runs the pre-commit hook and then
  exits 1 with `nothing to commit, working tree clean`; the same commit with
  `--allow-empty` runs the hook and exits 0. `P4-CLEAN-OK` and Phase 5's case 1
  were both unreachable. The probe now commits with `--allow-empty` always.
- **A `CLAUDE.md` fixture is blocked by hook section 2, not by its own check**
  (`r2-coldread-1`, `r2-attacker-4`, `r2-citation-2`).
  `scripts/render_harness.py:186-191` generates `harness/generated/AGENTS.md`
  from `harness/global/CLAUDE.md`, and section 2 runs `render_harness.py
  --check`, so two of Phase 4's four fixtures were stale by construction and
  could never reach their own section. The probe now runs `render_harness.py`
  inside the clone after applying `--replace`. The cost is written into the
  plan rather than left implicit: no probe here can observe section 2.
- **Phase 4's probe would have exercised the hook Phase 4 replaces**
  (`r2-assumption-2`, `r2-attacker-3`). The clone carries `HEAD`, and Phase 4's
  own `scripts/git-hooks/pre-commit` is uncommitted while Phase 4 validates.
  Round 1's commit-before-next-phase constraint did not reach the phase's own
  targets. The probe now copies this working tree's hook over the clone's, and
  `P4-WIRED-OK` observes that it did: the new sections' tags cannot appear
  otherwise.
- **`! cmd && echo TOKEN` accepted a crash as a finding** (`r2-attacker-1`).
  Phase 2's acceptance requires exit 1; the check accepted any non-zero.
  Replaced by capturing the status and testing `[ "$s" -eq 1 ]`, verified to
  reject exit 2 and accept exit 1. The token is renamed `P2-NONZERO-OK` →
  `P2-EXIT1-OK` so its name states what it asserts, and a new fallback bullet
  covers exit 2 or higher as the check crashing rather than finding.
- **The worktree fallback wrote into this repository** (`r2-assumption-3`).
  Measured: `git -C <worktree> config core.hooksPath OTHERPATH` wrote the value
  into the main repository's `.git/config`, and it survived
  `git worktree remove --force`. The fallback is removed and replaced with
  `git clone --no-local`; the bullet now forbids the worktree route by name and
  carries the measurement.

Plan after round 2: 719 lines, longest phase 156 (Phase 3), cap 200. All five
Validation blocks pass `sh -n` and none contains `&&`.

## Round 3 — wave 1 converged

```
seats-rounds doc-script-gate-a2bf03a1 round 3: 0 findings from all 4 seats
(coldread=0, assumption=0, attacker=0, citation=0) — converged
```

No holes in any of the three rounds. 47 findings raised in total, 47 folded,
none refuted and none declined to the owner.

## Wave 2 — `outside`

Why this seat and not another: after round 2 the plan's load-bearing claims are
no longer about this repository but about how four tools behave — POSIX `set
-e` around `&&`, `git commit`'s exit code with nothing staged, `git worktree`
sharing `.git/config`, and when git runs a pre-commit hook. I measured each of
those in this session, but a measurement on one machine with one git is not the
documented behaviour, and `outside` is the only seat with a search layer that
can read the documentation. It is dispatched on the panel's 47 findings with
the seat names stripped, and is told that a contradiction is worth more to me
than a confirmation.

Brief: `_dev/plan/doc-script-gate.audit-briefs/outside.txt`.

### Round 4 — what `outside` returned

```
seats-rounds doc-script-gate-a2bf03a1 round 4: 0 findings from all 5 seats
(outside=0, coldread=carried, assumption=carried, attacker=carried,
citation=carried) — converged
```

`rounds.py` dispatched only the new seat and carried the four whose read of the
plan had not gone stale. `outside` landed `ok`, not a hole, on runtime
`chatgpt` (`resolved_model chatgpt:最新/max`; no cost, no session id and no
token count, which is what that row costs), and returned `findings: []` after
reading nine pages: the POSIX shell command-language chapter, `git-commit`,
`githooks`, `git-clone`, `git-worktree`, `git-config`, `git-status`, and
Python's `unittest` and `subprocess`.

**What that zero is and is not.** It contradicted none of the four tool claims
round 2 rests on, having looked at the documentation for every one of them.
It is not positive confirmation: a web seat's evidence is the `url_resolves`
row `verify.py` fetches and judges, and a zero carries no rows, so nothing here
was verified by the verifier. The measurements in this session remain the
primary evidence and the documentation is now on record as not contradicting
them.

## After convergence: a defect no seat was asked to find

`grill-exec`'s own grader refused the plan. `python3
~/.claude/skills/grill-exec/scripts/phases.py check` reported `phases=5
problems=21`: every `**Targets**`, `**Interfaces**`, `**Validation**` and
`**When it does not work**` read as missing, and Phase 3's `**Escalation**`
with them. The cause is `BLOCK_RE` at `scripts/phases.py:93`,
`^\*\*([^*]+)\*\*\s*(?:[（(][^)）]*[)）])?\s*[:：]\s*(.*)$` — it requires a
colon after the bold name, and this plan wrote those five headers bare with
their content on the lines below. `**Acceptance**:` and `**Escalation**:`
carried colons already, which is why only those two mostly passed.

No seat raised it because no seat was asked to run the consumer. Twenty-one
colons added; `phases.py check` now reports `problems=0` and `phases.py list`
grades all five phases `ok`, meaning each carries its six blocks and a runnable
Validation command. The five `sh` blocks still pass `sh -n` and the plan is
still 719 lines with a longest phase of 156.

The lesson belongs in the trail rather than the plan: a plan's first consumer is
a script, and this audit ran four rounds without once asking that script what it
thought. A later loop should seat `execute` on the plan's own grader from round
one.

## Round 5 — converged on the current draft

```
seats-rounds doc-script-gate-a2bf03a1 round 5: 0 findings from all 5 seats
(coldread=0, assumption=0, attacker=0, citation=0, outside=0) — converged
```

No holes. Run after the twenty-one colons, so every seat's zero is a zero on the
draft as it now stands rather than on the one they last read. `outside` was
dispatched cold because runtime `chatgpt` cannot resume.

## The audit in total

| | |
| --- | --- |
| rounds | 5 |
| seats | `coldread`, `assumption`, `attacker`, `citation` (runtime `codex`), `outside` (runtime `chatgpt`, from round 4) |
| holes | none, in any round |
| findings raised | 47 |
| folded | 47 |
| refuted | 0 |
| declined | 0 |
| to the owner | 0 |
| found after convergence, by the plan's own grader | 1 |

Nothing was refuted, which is the pattern the skill already measured across
every loop: 96% of everything ever raised is answered by making the plan
bigger. What kept this one from only growing: four inline fixture scripts moved
out of a Validation block into a Target, three duplicate pointer lines removed,
a `Produces` list cut twice, and one branch deleted with the bullet that
referred to it.

**The one risk accepted rather than removed** (`r1-attacker-7`,
`r1-citation-3`): Phase 5's `git status --porcelain` before/after comparison
cannot attribute a change to the test and cannot see a file that was already
dirty. The clone leak is the failure that matters, and both test modules assert
each `HOOK-CLONE` path is gone; content-hashing the tree would cost more than
the risk it removes. This reopens if a test in this plan writes inside the
repository, or if the probe stops printing `HOOK-CLONE`.

## Final state

- plan: 719 lines; phases 61 / 120 / 156 / 155 / 89, cap 200
- `phases.py check`: `phases=5 problems=0`; `phases.py list`: all five `ok`
- all five `sh` Validation blocks pass `sh -n`, and none contains `&&`
- nothing in this plan is committed or executed; the working-tree files are
  `_dev/plan/doc-script-gate.md`, `_dev/plan/doc-script-gate.audit.md` and
  `_dev/plan/doc-script-gate.audit-briefs/`
