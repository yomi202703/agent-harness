## Recipe: writer review

Use `round.py` for a lane's writer/reviewer round:

```bash
python3 "$S/round.py" --lane "$LANE" --worktree "$WRITER_WORKTREE" \
  --branch "$WRITER_BRANCH" --base "$BASE_COMMIT" --unit "$UNIT" --row "$ROW" \
  --round-dir "$RUN/rounds"
```

The writer defaults to codex and the reviewer to claude; `--writer-kind claude`
reverses them. The row must exist and be open in the worktree's `docs/TODO.jsonl`,
and name the supplied unit. The generated task names the row, queue and units
directory, and carries all earlier findings. Caller task files are refused.
The reviewer reads the diff and commit messages and runs those checks. Read the validated round envelope,
following `detail_path` for overflow, never the writer diff or raw test output.
The same round directory supplies prior findings to a fresh revision attempt.
`prior` links exact path/line matches. The reviewer gets all earlier finding ids
and appends ` same_theme_as: R:I` to a finding line for a semantic repeat. The
validator admits only earlier ids; records retain the mark and count `repeats`.
The caller chooses escalation and whether to run another round. Report branch, worktree, verdict, checks, diffstat and
findings. Merging is the owner's act.

## Manual cases: parallel workers and recovery

For independent parallel assignments, spawn writers with `--write` and their own
worktrees (`--worktree` in a farm), then deliver `--writer`. Use the spawn result's
attempt id and report paths with one `wait_any.py` per run ledger. For each writer
that completes, spawn an opposite-family reader with `--cwd <writer worktree>`.
Deliver `--reviewer --base <base_commit> --branch <branch> --task-file <task>`
with that reviewer's ledger and attempt id, then wait and run `review_summary.py`.
A second ledger identity needs a separate directory, never one beside an existing
ledger's wait state. Read `multiwait.md` for re-arm, ack and keyed answers.

Every stopped round persists `stop_state` in `round-<N>.json`; recovery flags
are checked against that state, independently of the exit code:

| State | Exit | Recovery |
| --- | --- | --- |
| `needs_decision` | 12 | Deliver the recorded question's answer with `--resolve-key`, then `--resume`. The matching key and question event need a sent-answer receipt and a closed question. `--retry` is refused. |
| `died` | 2 | `--retry` once on the same record and round number; `--resume` is refused. Includes worker/controller death, failure, timeout and recoverable delivery failures. |
| `exhausted` | 2 | The retry failed or its controller died; the row goes to the owner. Neither flag is allowed. |
| `terminal` | 2 | The error names a cause an answer or retry cannot fix, including missing/corrupt state, run identity mismatch or invalid delivery target. Neither flag is allowed. |

Exit 12 preserves the tabs, ledger, reports and status files. The caller handles
the surfaced question; the script never answers it. Use `pending.py` and the
recorded ledger to locate the question. `deliver.py --resolve-key` saves the
answer and closes its question at the first accepted prompt, before confirmation.
The receipt also records closure intent for that revision; recovery replays it
and journals the closure after an interrupted publication.
Any later delivery failure keeps the receipt (`prompt_sent: true`,
`delivery_confirmed: false` until confirmed) and closure; the delivery command's
error exit does not change the stopped round's `stop_state`. The receipt carries
the caller's words into the next generated brief. A first prompt rejected before
acceptance leaves the question open. Manually closing a key alone cannot authorize
resume, and an older answer cannot satisfy a newer question using that key.

A retry preserves commits and completed writer work, and records `retry_count`
and the previous attempt identities before any external action. A still-working
attempt can finish; before a replacement is spawned, cleanup closes every tab
recorded in the round's ledger, including attempts a dead spawn published before
returning. Accepted input is followed by waiting rather than sending the brief
again. The worker deadline defaults to 60 minutes (`--timeout-ms 3600000`).
A controller lost without an outcome is recorded as `died` (or `exhausted` after
its retry) when the next caller acquires the lock. A missing/corrupt round record
is preserved, with a terminal `stop.json` beside it; a new round is not allocated.
An unfinished round without a recovery flag refuses a duplicate start.
`deliver.py` marks refusals with `recoverable`; round.py honors that producer
contract, with unmarked delivery refusals treated as terminal. Cleanup closes
only that round's tabs, keeping its worktree. Inspect the named cause and trace
when an error stops the round.

After the owner merges:

```bash
python3 "$S/worktrees.py" list --repo "$REPO"
python3 "$S/worktrees.py" close --repo "$REPO" --branch "$WRITER_BRANCH"
```

Farm lanes close with `harness/farm/close_lane.py`.
