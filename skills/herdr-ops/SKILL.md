---
name: herdr-ops
description: Delegate work to herdr CLI agents with report-based completion and isolated writer worktrees; use inside `HERDR_ENV=1`.
hooks:
  PreToolUse:
    - matcher: "Agent|Task|Workflow"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_delegation.py"
    - matcher: "Bash"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_herdr_commands.py"
---

# herdr-ops

The owner talks to you; workers you start on herdr do the work. You discuss, brief, review and report — no file reads, retries or test output in this context (d-ah-20261003-084907). Scripts pin herdr 0.9.0 / protocol 22 and refuse other versions.

## Held by code

- `spawn.py --env KEY=VALUE` is repeatable, confirms exports before agent start, refuses credential and `HERDR_*` keys, and records keys only in the ledger, trace and stdout.

- Session hooks: `deny_delegation.py` refuses `Agent`, `Task` and `Workflow` (d-ah-20261003-095547). `deny_herdr_commands.py` refuses server-wide calls, splits, workspace creation/closure, machine dispatch and any herdr group or leaf without arguments. Its header lists the denied calls; `--help` passes. Use `pending.py` to list your workers.
- Scripts print one JSON line, capped at 1024 bytes (overflow at `detail_path`); validated `review_summary.py` envelopes retain all findings within 4096 bytes. An error carries `code`, `message` and `next`: do what `next` says.
- `HERDR_ENV=1` is required; `pin_check.py` refuses versions off the pin. `cleanup.py` closes only its ledger's tabs. `deliver.py` and `wait_report.py` stop on `blocked`; `wait_any.py` batches it. Completion is the report file (tmp-then-rename) alone, never `--wait`, `agent wait` or `agent read`.

## Yours

- `blocked` and `needs_decision` are your turn within the authority tiers of the global layer (d-ah-20261006-150646): answer them yourself and report; only a merge, an irreversible act or a finding that repeats an already-fixed theme goes to the owner. Never answer with `send-keys`.
- Merging is the owner's act. Report branch, worktree, verdict, checks, diffstat and findings; worktrees survive tab cleanup.
- A worker's shell is outside the hook; the brief `deliver.py` composes carries the same list to it.

## Recipe

```bash
S=~/.claude/skills/herdr-ops/scripts
RUN="$HOME/.local/state/herdr-ops/runs/$(date +%Y%m%dT%H%M%S)-$$"; mkdir -p "$RUN"
python3 $S/pin_check.py || exit 1
python3 $S/spawn.py --name w1 --created-file "$RUN/ledger.json" || exit 1
# task.txt contains the task; deliver adds the report/attempt protocol
python3 $S/deliver.py --target w1 --created-file "$RUN/ledger.json" --task-file "$RUN/task.txt" || exit 1
# A large brief: --prompt-timeout-ms bounds `agent prompt` (default 30000); result has brief_bytes, prompt_s.
# Repeat spawn/deliver for other workers on this ledger.
python3 $S/wait_any.py --created-file "$RUN/ledger.json"  # one background task
# Re-arm with --after-seq <batch last_seq>; ack through that seq after handling.
python3 $S/cleanup.py --created-file "$RUN/ledger.json"
```

Use `wait_any.py` by default for more than one worker. Read `reference/ops/multiwait.md` for batches, immediate re-arm, post-handling ack and keyed answers. `wait_report.py --target <pane> --report <path>` remains the single-worker/diagnostic path; use `wait_any` for background jobs too.

## Readers and writers

A writer gets `--write` and its own branch and worktree (`--worktree` for a farm lane). After its report lands, spawn a reader reviewer with `--cwd <writer worktree>`, deliver `--reviewer --base <base_commit> --branch <branch>` with the writer's task file and a separate report, wait, then run `review_summary.py --report <path>`. Read only that validated review summary; never run `git diff` on a writer branch or read raw test output. For `changes-needed` or `blocking`, send the findings to a writer round on the same branch.

## Read next

Read only the named section.

- Before a writer: `reference/ops/readers-writers.md`, then `reference/ops/recipe-writer.md`.
- Before `--kind codex` or `claude`, or a `--model`/`--effort` question: `reference/ops/recipe-kinds.md`.
- For a writer brief: `reference/recipes.md` (a1); add `deliver.py --writer`.
- For more on an error: `reference/ops/refusals.md`, then `reference/recipes.md` (b).
- On `needs_decision`/`worker_blocked`, or after a restart or compaction: `reference/ops/mid-task-restart.md`; run `pending.py` first.
- For other flags or hot-path reasons: `reference/ops/hot-path.md`.
- Before an orchestra: `reference/ops/orchestra.md`, `reference/recipes.md` (a2).
- After pin mismatch, upgrade or script change: `reference/recipes.md` (c); `reference/ops/read-next-full.md` for `smoke_live.py`.
- On a stuck pane: `reference/model.md` §5, then `reference/contract-0.9.0.md`.
- When unsure a call is yours: `reference/ops/judgment.md`.
