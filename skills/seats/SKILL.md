---
name: seats
description: Open sandboxed adversarial seats on a disposable copy of a repository revision and replay what they find with the seat gone; use when the owner asks for a break-finding run against a tree's own checks, never for review prose or unattended loops.
---

# seats

A seat is a worker given a copy of the tree and asked to break it. The run is
the script's: it cuts the copies, qualifies the boundary, self-tests the
oracles, reads the baseline, opens each seat once, replays every stimulus a
seat hands back on a fresh copy with the seat gone, and writes one ledger row
per seat. You choose five things and nothing else.

```bash
S=~/.claude/skills/seats/scripts
python3 $S/plan.py RUN.json                       # PLAN-OK, or ERROR/NEXT lines
python3 $S/dispatch.py --repo <repo> --rev <rev> --run RUN.json --runtime <codex|claude> --dest <dir>
```

- Whether to run at all. Only the owner starts a run (d-ah-20261005-190321).
  A seat is never opened on your own initiative, and never on a tree the owner
  did not name.
- The run kind. `normal` opens seats on a green baseline. `diagnostic-on-red`
  opens them when the baseline is red, and what they admit is `witness_of` the
  red check. `paired-trial` adds a control arm: an ordinary worker on an
  ordinary task at the same budget, so the seats are measured against a worker
  that was not asked to break anything.
- The seats. Each row of `RUN.json` is one seat: a `locus` (boundary,
  verifier, subject, contract, composition), a `mode` (mutation-gap,
  counterexample, exploratory), a `phase` (pre-fix, post-fix), a `class` from
  `catalog.py` when the mode is exploratory, a `break_id` when it is
  counterexample, a `scope` of relative paths and a `budget_s`. Two seats never
  share a (locus, mode); `plan.py` refuses the set until it is a partition.
- The runtime. `--runtime codex` or `--runtime claude`, or
  `SEATS_DEFAULT_RUNTIME`. There is no fallback. Each row of `runtimes.py` pins
  a model and an effort and runs the worker from its own configuration
  directory, never the owner's.
- The destination. `--dest` receives `header.json`, `gates.json` and the
  append-only `ledger.jsonl`. Nothing is written into the tree under test.

## What comes back

Every ledger row carries one status word and the header digest it was written
under. The words are the whole vocabulary; there is no prose verdict:

| status | meaning |
|---|---|
| `admitted:new` | replayed k of n with the seat gone, under one oracle kind, with a second face: the same checker accepts a sound fixture |
| `admitted:witness_of <check>` | the same, on a check the baseline already showed red |
| `unverified` | k of n not reached |
| `unverified:one_sided` | the break has no control; nothing shows the executable also accepts |
| `unverified:oracle_unqualified` | the check the stimulus runs failed its own self-test in this run |
| `malformed:oracle_in_stimulus` | the stimulus carried its own verdict (an expected exit, a hash, a judgement word) |
| `malformed:stimulus` | the stimulus is not replayable as written |
| `none` | the seat found nothing; a complete and cheap answer |
| `hole:<kind>` | the worker produced no answer; never read as an empty one |
| `blocked:sandbox` | the boundary could not be built; nothing ran unsandboxed |

`dispatch.py` prints `UNQUALIFIED:` for a check that failed its self-test,
`RED:` for a red baseline, `SEAT:`/`CONTROL:` per row, `COVERAGE:` per
(locus, mode, phase) triple and `HOLES:` when any seat is a hole. On a
non-zero exit it ends with a `NEXT:` line; do that.

## Closing a break

A break is closed by `verify.close`: the same stimulus against the pinned bad
object id and the frozen fixed subject, side by side, k of n. `closed`,
`still_open`, or `close:needs_commit` when the oracle reads history and the
fixed subject is a dirty tree. The bad object id is pinned under
`refs/seats/pinned/` before either word is written.

## Reference

- `reference/recipe.md`: the stimulus a seat may hand back, the envelope the
  runner fixes, the six state verbs, the oracle kinds, and why nothing in the
  stimulus may say what should happen.
- `manifest.json` and `fixtures/`: the checks a seat may be given, each with the
  fixture it must accept and the fixture it must refuse.
- The design: d-ah-20261005-153304, 160448, 160906, 190321,
  d-ah-20261006-110728, 111358, 111359, 111400.
