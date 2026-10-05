# herdr-ops operations index

Read by section, never whole: open only the one file under `ops/` that `SKILL.md`'s Read next names. Each file is one section of the old `SKILL.md`, moved verbatim on 2026-10-05; `contract-0.9.0.md` still wins on anything version-specific.

- `ops/purpose.md`: the purpose paragraph and the delegation-deny hook.
- `ops/readers-writers.md`: readers, writers, worktrees, linked files, merging, closing worktrees.
- `ops/hot-path.md`: `HERDR_ENV`, `pin_check`, the never-call list, cleanup, `blocked`, completion, waits, spawning, stdout and exit codes.
- `ops/recipe-kinds.md`: `--kind`, `--model`, `--effort` and the argv per kind (claude, codex).
- `ops/recipe-full.md`: the recipe block with the brief inline.
- `ops/recipe-writer.md`: writer flags, result fields, `worktrees.py` after a writer.
- `ops/multiwait.md`: run batches, sequence acknowledgement, keyed answers, pause and recovery.
- `ops/mid-task-restart.md`: `needs-decision`/`blocked` status lines, `pending.py`, `--report`, holds and timeouts.
- `ops/orchestra.md`: fan-out by nesting.
- `ops/refusals.md`: what each script's exit 0 means and its error codes.
- `ops/judgment.md`: what is judgment, not script.
- `ops/read-next-full.md`: the old full Read next list, including `scripts/smoke_live.py`.
