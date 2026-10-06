## Recipe: writer review

Use `round.py` for a lane's writer/reviewer round:

```bash
python3 "$S/round.py" --lane "$LANE" --worktree "$WRITER_WORKTREE" \
  --branch "$WRITER_BRANCH" --base "$BASE_COMMIT" --unit "$UNIT" --row "$ROW" \
  --task-file "$RUN/task.txt" --round-dir "$RUN/rounds"
```

The writer defaults to codex and the reviewer to claude; `--writer-kind claude`
reverses them. The task names the assignment and checks. The reviewer reads the
diff and commit messages and runs those checks. Read the validated round envelope,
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
question still returns exit 12. Other unfinished error rounds refuse duplicate starts. If a review is malformed, ask the reviewer
to rewrite its report and rerun `review_summary.py`; never inspect the malformed content.
Cleanup with the recorded ledger closes only that round's tabs, not its worktree.
Errors name the next move; inspect the record and trace before retrying.

After the owner merges:

```bash
python3 "$S/worktrees.py" list --repo "$REPO"
python3 "$S/worktrees.py" close --repo "$REPO" --branch "$WRITER_BRANCH"
```

Farm lanes close with `harness/farm/close_lane.py`.
