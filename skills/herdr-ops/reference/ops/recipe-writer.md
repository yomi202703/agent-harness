## Recipe: writer review

Spawn a writer with `--write` (and `--worktree <lane>` in a farm repository), and deliver with `--writer`. Keep its task file, including the checks to run. Spawn returns `writer.{worktree,branch,base_commit}`; use those values below. After the writer's report lands, give the reviewer its own run directory (`$RUN/reviewer`) with its own ledger and wait state:

```bash
python3 $S/spawn.py --kind claude --name r1 --cwd "$WRITER_WORKTREE" --created-file "$RUN/reviewer/ledger.json" --report "$RUN/review.md"
python3 $S/deliver.py --target r1 --created-file "$RUN/reviewer/ledger.json" --reviewer --base "$BASE_COMMIT" --branch "$WRITER_BRANCH" --task-file "$RUN/task.txt" --report "$RUN/review.md"
python3 $S/wait_report.py --target r1 --report "$RUN/review.md"  # background
# Only after completion:
python3 $S/review_summary.py --report "$RUN/review.md"
python3 $S/cleanup.py --created-file "$RUN/reviewer/ledger.json"
```

Stop on an error and follow its `next`. The reviewer reads the diff and commit messages and runs the named checks. The first mate reads only the validated review envelope, never `git diff` on the writer branch or raw test output. Report branch, worktree, verdict, checks, diffstat and findings to the owner. If a complete envelope overflows the ordinary stdout cap, review summaries preserve all fields within 4096 bytes. A malformed report must be rewritten by the reviewer, not inspected by the first mate.

For `changes-needed` or `blocking`, send the findings to a writer round on the same branch and review again. Merging is the owner's act. Cleanup closes ledgered tabs only. After the owner merges:

```bash
python3 $S/worktrees.py list --repo "$REPO"
python3 $S/worktrees.py close --repo "$REPO" --branch "$WRITER_BRANCH"
```

Farm lanes close with `harness/farm/close_lane.py`.

Use `wait_any.py --created-file "$RUN/reviewer/ledger.json"` when the reviewer may run background jobs or when reviewing with several workers. Ack and recovery use that same ledger. A second run identity beside the writer ledger is refused at spawn as `run_identity_mismatch`.
