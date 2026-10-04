---
name: herdr-ops
description: Delegate work from the conversation to CLI agents on herdr 0.9.0/protocol 22 — spawn, prompt, wait in the background, clean up, and give writers a git worktree of their own; use only inside `HERDR_ENV=1`.
hooks:
  PreToolUse:
    - matcher: "Agent|Task|Workflow"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_delegation.py"
---

# herdr-ops

The owner talks to you; workers you start on herdr do the work. You discuss, brief, review and report — no file reads, retries or test output in this context (d-ah-20261003-084907). This skill's hook refuses `Agent`, `Task` and `Workflow` for the session (d-ah-20261003-095547). Numbers and codes were measured on herdr 0.9.0 / protocol 22; the scripts refuse any other version.

## Never

- Outside `HERDR_ENV=1`, stop (`not_in_herdr`). Run `pin_check.py` first; `pin_mismatch` fails closed.
- Never call `herdr server stop`, `herdr update`, `herdr server reload-config`, `herdr server update-agent-manifests`, `herdr integration install/uninstall`, `herdr machine add/remove`, `herdr --machine`, `herdr pane split`, `herdr workspace create/close`, the socket method `command.invoke`, or any herdr group or leaf with no arguments.
- Close nothing you did not create; `cleanup.py` closes only its ledger's tabs.
- `blocked` is the owner's turn: show it to them, never answer it with `send-keys`.
- Completion is the report file (tmp-then-rename) only, never `--wait`/`agent wait`/`agent read`.
- Nothing merges; merging is the owner's act (d-ah-20261003-085907).

## Recipe

```bash
S=~/.claude/skills/herdr-ops/scripts
RUN="$HOME/.local/state/herdr-ops/runs/$(date +%Y%m%dT%H%M%S)-$$"; mkdir -p "$RUN"
python3 $S/pin_check.py || exit 1
python3 $S/spawn.py --kind grok --model "$MODEL" --name w1 --created-file "$RUN/ledger.json" --report "$RUN/report.md" --label my-task || exit 1
# brief.txt = the report-path sentence from reference/recipes.md (a) + the task
python3 $S/deliver.py --target w1 --text-file "$RUN/brief.txt" || exit 1
python3 $S/wait_report.py --target w1 --report "$RUN/report.md"   # background
python3 $S/cleanup.py --created-file "$RUN/ledger.json"
```

Each script prints one JSON object; read stdout whole, never through `head`.

## Readers and writers

A reader runs in your cwd. A writer gets `--write` and its own worktree and branch (a farm lane via `--worktree`); review `git diff <base_commit>..<branch>` yourself, then report branch, worktree and diff stat to the owner.

## Read next

- Before the first run of a session, any writer, `--kind codex`/`claude`, or a flag not shown above: `reference/operations.md` (Hot path, Readers and writers, Recipe).
- On any error code from a script: `reference/operations.md` (What the scripts refuse), then `reference/recipes.md` (b).
- On `needs_decision`, `worker_blocked`, or after a restart or compaction: `reference/operations.md` (Asking mid-task and surviving a restart); run `pending.py` first.
- Before writing a brief: `reference/recipes.md` (a), (a1) for a writer.
- Before an orchestra: `reference/operations.md` (The orchestra), `reference/recipes.md` (a2).
- After a `pin_mismatch` or upgrade, or after changing scripts: `reference/recipes.md` (c), `reference/contract-0.9.0.md`, `scripts/smoke_live.py`.
- On a stuck pane or a state you cannot explain: `reference/contract-0.9.0.md`, then `reference/model.md` §5.
- When unsure whether a call is yours to make: `reference/operations.md` (What is judgment, not script).
