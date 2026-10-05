---
name: herdr-ops
description: Delegate work from the conversation to CLI agents on herdr 0.9.0/protocol 22 — spawn, prompt, wait in the background, clean up, and give writers a git worktree of their own; use only inside `HERDR_ENV=1`.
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

The owner talks to you; workers you start on herdr do the work. You discuss, brief, review and report — no file reads, retries or test output in this context (d-ah-20261003-084907). Numbers and codes were measured on herdr 0.9.0 / protocol 22; the scripts refuse any other version.

## Held by code

- Two hooks run for the session once this skill is in use. `deny_delegation.py` refuses `Agent`, `Task` and `Workflow` (d-ah-20261003-095547). `deny_herdr_commands.py` refuses the herdr calls whose blast radius is the whole server (`server stop`, `update`, `pane split`, `workspace create/close`, `--machine`, the socket method `command.invoke`; its header holds the list) and any herdr group or leaf run with no arguments, read-only ones included (`herdr tab list` is refused, `herdr tab list --json` passes, and `pending.py` lists your own workers); `--help` passes.
- Every script prints one JSON line of at most 1024 bytes (overflow at `detail_path`); read stdout whole. An error carries `code`, `message` and `next`: do what `next` says.
- Outside `HERDR_ENV=1` every script stops (`not_in_herdr`), and `pin_check.py` fails closed on a version off the pin. `cleanup.py` closes only its ledger's tabs. `deliver.py` and `wait_report.py` stop on `blocked`. Completion is the report file (tmp-then-rename) alone, never `--wait`, `agent wait` or `agent read`.

## Yours

- `blocked` and `needs_decision` are the owner's turn: show them, never answer with `send-keys`.
- Nothing merges; merging is the owner's act (d-ah-20261003-085907). A writer's branch, worktree and diff stat go to the owner; `cleanup.py` closes tabs only, so the worktree and branch outlive it for that review and for `worktrees.py`.
- A worker's shell is outside the hook; the brief `deliver.py` composes carries the same list to it.

## Recipe

```bash
S=~/.claude/skills/herdr-ops/scripts
RUN="$HOME/.local/state/herdr-ops/runs/$(date +%Y%m%dT%H%M%S)-$$"; mkdir -p "$RUN"
python3 $S/pin_check.py || exit 1
python3 $S/spawn.py --kind claude --name w1 --created-file "$RUN/ledger.json" --report "$RUN/report.md" --label my-task || exit 1
# task.txt contains the task; deliver adds the report protocol
python3 $S/deliver.py --target w1 --task-file "$RUN/task.txt" --report "$RUN/report.md" || exit 1
python3 $S/wait_report.py --target w1 --report "$RUN/report.md"   # background
python3 $S/cleanup.py --created-file "$RUN/ledger.json"
```

Each script prints one JSON line, at most 1024 bytes; overflow is saved at `detail_path`. Read stdout whole.

## Readers and writers

A reader runs in your cwd. A writer gets `--write` and its own worktree and branch (a farm lane via `--worktree`); review `git diff <base_commit>..<branch>` yourself, then report branch, worktree and diff stat to the owner.

## Read next

Read only the one file named; `reference/ops/` files are single sections, never read together.

- Before a writer: `reference/ops/readers-writers.md`, then `reference/ops/recipe-writer.md`.
- Before `--kind codex` or `claude`, or a `--model`/`--effort` question: `reference/ops/recipe-kinds.md`.
- For a writer brief: `reference/recipes.md` (a1); add `deliver.py --writer`.
- When an error's `next` is not enough: `reference/ops/refusals.md`, then `reference/recipes.md` (b).
- On `needs_decision`/`worker_blocked`, or after a restart or compaction: `reference/ops/mid-task-restart.md`; run `pending.py` first.
- When a hot-path rule above needs its reason or a flag not shown (waits, splits, exit 2): `reference/ops/hot-path.md`.
- Before an orchestra: `reference/ops/orchestra.md`, `reference/recipes.md` (a2).
- After a `pin_mismatch`, an upgrade or a script change: `reference/recipes.md` (c); `reference/ops/read-next-full.md` for `smoke_live.py`.
- On a stuck pane: `reference/model.md` §5, then `reference/contract-0.9.0.md`.
- When unsure a call is yours: `reference/ops/judgment.md`.
