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

On exit 12, round.py preserves the tabs, ledger, reports and status files. The
caller handles the surfaced question; the script never answers it. Recover using
`pending.py` and the recorded ledger, deliver an authorized answer with
`--resolve-key`, then rerun the same `round.py` command with `--resume`.
It resumes a saved wait attempt; a blocked delivery instead delivers the saved
brief to the same pane and attempt before waiting. It continues the same round
and chain. Clear a pane delivery block before resuming that path. An unresolved
question still returns exit 12. A recoverable delivery error other than blocked
also returns exit 12 and can resume on the saved attempt; accepted input is
followed by waiting rather than sending the brief again.
`deliver.py --resolve-key` saves the answer and closes
its question even when the accepted prompt's delivery check is unconfirmed
(exit 1, `prompt_sent: true`, `delivery_confirmed: false`). Its receipt carries
the caller's words into the next generated brief. A rejected prompt leaves the
question open.

Use `--retry` once after a controller or worker dies, fails or times out. The
record keeps its round number and counts the retry, preserving commits and a
completed writer's work. A round with no exit code cannot use `--resume`.
A still-working attempt can finish; before any replacement is spawned, cleanup
closes every tab recorded in the round's ledger, including attempts published by
a spawn whose controller died before saving its identity. The writer/reviewer
deadline defaults to 60 minutes (`--timeout-ms 3600000`). A
second retry is refused for the caller to escalate; no new round is allocated
for timeout recovery. An unfinished round without a recovery flag still refuses
a duplicate start. If a review is malformed, ask the reviewer
to rewrite its report and rerun `review_summary.py`; never inspect the malformed content.
Cleanup with the recorded ledger closes only that round's tabs, not its worktree.
Errors name the next move; inspect the record and trace before retrying.

After the owner merges:

```bash
python3 "$S/worktrees.py" list --repo "$REPO"
python3 "$S/worktrees.py" close --repo "$REPO" --branch "$WRITER_BRANCH"
```

Farm lanes close with `harness/farm/close_lane.py`.
