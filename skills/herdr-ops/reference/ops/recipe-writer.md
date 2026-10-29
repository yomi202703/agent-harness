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
directory, and carries unclosed earlier findings. Caller task files are refused.
The reviewer reads the diff and commit messages and runs those checks. Read the validated round envelope,
following `detail_path` for overflow, never the writer diff or raw test output.
The same round directory supplies prior findings to a fresh revision attempt.
`prior` links exact path/line matches. The reviewer gets unclosed earlier finding ids
and appends ` same_theme_as: R:I <label>` to a finding line that follows on from
one, with exactly one label: `left_behind` (the earlier finding's defect is still
there), `introduced` (a new defect the fix created) or `moved` (the earlier
defect now at another site). The validator admits only earlier ids and these
labels; records retain id and label and count `repeats`. Every left_behind finding
exits 14 for the session, including a second or later occurrence on the same
item (d-ah-20261018-042134). The next round requires `--approach-brief FILE`.
Spec changes, undelegated acts and landing remain the owner's. For an
introduced or moved repeat the caller chooses another round as for any finding. Report branch, worktree, verdict, checks, diffstat and
findings. Merging is the owner's act.

Verify handed items on the current branch. A spec mismatch cites a Spec or
existing contract passage (a decision unit, SKILL.md or reference file) that
the code disagrees with: take it as correct and fix it without a test; never
close it as wrong. A bug claims a failure (a crash, wrong result, or lost or
corrupted state): write a test reproducing the claimed failure and run it to
decide, rather than reasoning. If it fails, fix the bug and rerun until it
passes; if it passes, close the handed item as wrong. There is no exception
for bugs hard to test. Apply the same method to the reviewer's own search:
fix a suspected bug only after its reproducing test fails; neither fix nor
report one whose test passes.

Write these tests under `_dev/explore/` in the lane worktree, which git ignores.
Do not keep a test whose run showed the finding wrong. A test that failed before
the fix caught a real defect: keep it under `_dev/explore/kept-tests/` as a
`test_*.py` file until the lane closes. Do not delete or weaken a kept test.
Along with the task's checks and the reproducing tests, every fixing reviewer
runs every kept test before its verdict, when that directory holds a test:
`python3 -m pytest -q -p no:cacheprovider _dev/explore/kept-tests`.
A failing kept test is a finding to fix: fix it and rerun until every kept test
passes, or report it as a finding when its fix is outside the row's requirements.
At lane close, a kept test reaches main only as a regression guard that caught
a real defect, with valid RED before the fix and GREEN after, its line in
the skill's `EVIDENCE.jsonl`, and only outside the contract's forbidden paths; commit
that tracked guard on the lane branch. Any other kept test goes with the worktree
when the lane closes and the worktree is removed.

Close fixed, already resolved or out of scope items with
`closed: R:I <disposition>: <one-line reason>`. Close a wrong bug finding with
`closed: R:I wrong: test <path> passed: <one-line reason>`, where `<path>` starts
with `_dev/explore/`. `review_summary.py` checks that shape only and includes
the test path in the admitted item's `test` field.
Use left_behind only when the defect is confirmed still present.
`review_summary.py` returns `closed_items` separately from findings, within the
same 1500-byte report bound, and the line numbers of `closed:` lines it could
not admit (bad shape or unknown id) in `rejected_closures`; those items stay open. `round.py` persists those closures and omits the
closed defect and its earlier repeated/moved occurrences from later briefs and
registries; a fresh confirmation that it remains takes precedence over a
closure (d-ah-20261016-190818).

After any left_behind (exit 14), `--approach-brief FILE` accepts only a
non-empty JSON array, with exactly these fields per entry:

```json
[
  {"item_id": "2:1", "quote": {"file": "docs/decisions/units/UNIT.md", "text": "verbatim passage"}}
]
```

`item_id` must identify an open item handed to this round's reviewer. `file`
must be `docs/TODO.jsonl` or the handed row's own decision unit, with `text`
appearing verbatim there (only the handed row is searched in the queue).
`round.py` refuses free text, unknown ids, other files, added fields and
paraphrases before allocating or dispatching the next round. The saved entries
are checked again when composing a brief. If no quotation answers the item,
ask the owner (d-ah-20261017-022706, superseded by d-ah-20261017-183604).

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
| `blocked` | 12 | A herdr `blocked` worker with no report needs input or permission approval. Resolve it externally, then `--resume`; approval is never automated and the retry is not spent. |
| `infrastructure_hold` | 2 | A failure overlapped a recorded outage or sleep. After recovery `--retry` rechecks the existing report and worker without spending the counted retry; a live attempt keeps its deadline. |
| `needs_decision` | 12 | Deliver the recorded question's answer with `--resolve-key`, then `--resume`. The matching key and question event need a durable answer record; receipts are optional. `--retry` is refused. |
| `died` | 2 | `--retry` once on the same record and round number; `--resume` is refused. Includes worker/controller death, failure, timeout and recoverable delivery failures; inside a recorded outage or sleep a worker's death, failure, timeout or delivery failure stops as `infrastructure_hold` instead, while a lost controller stays `died`. |
| `exhausted` | 2 | The retry failed or its controller died; the session handles the row. Neither flag is allowed. |
| `terminal` | 2 | The error names a cause an answer or retry cannot fix, including missing/corrupt state, run identity mismatch or invalid delivery target. Neither flag is allowed. |

Exit 12 preserves the tabs, ledger, reports and status files. The caller handles
the surfaced question; the script never answers it. Use `pending.py` and the
recorded ledger to locate the question. Before any send,
`deliver.py --resolve-key` requires a quotation found verbatim in that worker's
row or its named decision unit, using the ledger's `cwd` and `task_id`.
If neither answers the question, ask the owner and pass their exact words with
`--owner-answer`; the durable text marks those words as the owner's.
`deliver.py --resolve-key` commits the question revision, a stable answer id and
exact answer text to `answer-<id>.json`, with a monotonic per-question sequence.
The highest sequence is latest; repeating its text reuses its id. This answers the question independently
of delivery; a record-write failure sends nothing. Receipt writes are best
effort evidence and never determine closure. Recovery reads the final report
and status file first: a completed worker advances without a send, even if its
pane is unchanged or gone. With no completion, a living worker receives the
latest durable answers, including with zero receipts; a gone worker uses the
shared recovery policy: `infrastructure_hold` if the loss overlaps a recorded
outage or sleep, otherwise `died` if the counted retry is unspent, `exhausted` if
spent. Every replay uses the same id and text and tells
the worker to acknowledge an applied id without applying it twice. The next
generated brief includes those records. Manually closing a key cannot authorize
resume, and an older answer cannot satisfy a newer question using that key.

A retry preserves commits and completed writer work, and records `retry_count`
and the previous attempt identities before any spawn, delivery or close. Only a
read-only `herdr agent get` of an unfinished worker comes first: it stops the
retry as `blocked` or `infrastructure_hold` without spending it. A still-working
attempt can finish; before a replacement is spawned, cleanup closes every tab
recorded in the round's ledger, including attempts a dead spawn published before
returning. An unfinished living worker receives recorded answers under their original ids; a replacement
receives them in its generated brief. The worker deadline defaults to 60 minutes (`--timeout-ms 3600000`),
extended by recorded outage and sleep seconds.
A controller lost without an outcome is recorded as `died` (or `exhausted` after
its retry) when the next caller acquires the lock. A missing/corrupt round record
is preserved, with a terminal `stop.json` beside it; a new round is not allocated.
An unfinished round without a recovery flag refuses a duplicate start.
Worker observations, including delivery refusals, use the shared normalizer
and recovery policy in `_worker_failure.py`. The normalized `failure_event`
and persisted retry count determine the stop state: vanished workers and
transient failures are `died` if the retry is unspent, `exhausted` if spent,
unless they overlap a recorded outage or sleep (`infrastructure_hold`);
terminal refusals name a cause an answer or retry cannot fix. Cleanup closes
only that round's tabs, keeping its worktree. Inspect the named cause and trace
when an error stops the round.

After the owner merges:

```bash
python3 "$S/worktrees.py" list --repo "$REPO"
python3 "$S/worktrees.py" close --repo "$REPO" --branch "$WRITER_BRANCH"
```

Farm lanes close with `~/harness/agent-harness/harness/farm/close_lane.py --repo "$REPO"`.
