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

The owner talks to you; the work is done by workers you start on herdr, in the shape of kunchenguid/firstmate. You discuss, brief, review and report, and you do not do the work yourself: the point is a conversation whose context holds no file reads, retries or test output, and panes the owner can watch or type into (d-ah-20261003-084907). Invoking this skill turns on a PreToolUse hook (frontmatter, `scripts/deny_delegation.py`) that refuses `Agent`, `Task` and `Workflow` for the rest of the session: work a subagent does is invisible to the owner and dies with the session (d-ah-20261003-095547). A session that never invokes herdr-ops never loads it.

Drive each worker from start to cleanup with the scripts in `scripts/`, and keep the rules the scripts cannot enforce. Every herdr number and error code here was measured on herdr 0.9.0 / protocol 22; the scripts refuse to run on any other version.

## Readers and writers

- A worker that only reads runs in your cwd. `spawn.py` records the tree's `git status` and `cleanup.py` reports any line that appeared since as `reader_wrote` — a warning, since another session writing the same tree looks the same.
- A worker that writes is spawned with `--write` and runs in a worktree of its own (d-ah-20261003-084905, d-ah-20261003-085908). In a git repository without `harness/farm/`, `spawn.py` cuts it from HEAD on `deleg/<name>-<stamp>` under `~/.local/state/herdr-ops/worktrees/`. A claude writer meets Claude Code's folder-trust dialog only when the repository itself is untrusted: Claude Code checks the primary checkout's trust for a worktree, wherever the worktree sits (d-ah-20261003-094751). That dialog is `blocked`, the owner's turn; never answer it and never pre-register trust. In a repository with a farm, open the lane with `harness/farm/open_lane.py` first and pass its path as `--worktree`; `spawn.py` never cuts there. Outside a git work tree a writer is refused.
- The worktree gets what git does not carry by link from the main tree: `data/`, `.env`, `.venv` and `node_modules`, each only if the main tree ignores it, a directory as a real directory of per-child symlinks so the ignore rules still match (d-ah-20261003-090732, d-ah-20261003-091530). `data/` holds inputs only; a tree that writes into it is fixed on its own queue. An install a worker runs lands in the main tree's environment.
- HEAD is the base. What is uncommitted in the main tree is not in the worktree; `spawn.py` returns it as `writer.main_dirty`, and the brief should say so when it matters.
- A writer commits on its own branch: `--write` lifts `Bash(git commit *)` from a grok worker's argv and nothing else; `git push` stays denied (d-ah-20261003-091100).
- Nothing merges. When a writer's report lands, read `git diff <base_commit>..<branch>` yourself — that review is the last check — then tell the owner the branch, the worktree, the diff stat and any check result. Merging is the owner's act (d-ah-20261003-085907); `exec_guard`'s `farm-bare-merge` refuses it from you anyway.
- `cleanup.py` closes tabs and never touches a worktree. `worktrees.py list` shows every `deleg/*` branch with its worktree, `merged` and `ahead`; `worktrees.py close --branch <b>` removes one only once it is merged, or with `--discard` when the owner dropped it, and refuses a dirty worktree. Farm lanes close with `harness/farm/close_lane.py`.

## Hot path

- `HERDR_ENV=1` or stop. Every script that calls herdr exits 1 with `not_in_herdr` otherwise; `worktrees.py` is git only and runs anywhere. A herdr pane also carries `HERDR_PANE_ID`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`, `HERDR_SOCKET_PATH` and `HERDR_BIN_PATH`; that is the whole self-addressing set.
- Run `scripts/pin_check.py` first. It compares client, server and socket `ping` against 0.9.0 / 22 / endpoint generation 1 and fails closed with `pin_mismatch`. After an upgrade, re-measure before touching the pin (`reference/recipes.md`, upgrade procedure).
- Learn the contract from `herdr <group> <leaf> --help` and `herdr api schema --output <path>` only. Never run a herdr group or leaf with no arguments to "see what it does": `server stop`, `workspace create`, `tab create`, `pane zoom`, `update`, `server reload-config` and `server update-agent-manifests` all execute with no arguments, and their blast radius is the whole server.
- Never call `herdr server stop`, `herdr update`, `herdr server reload-config`, `herdr server update-agent-manifests`, `herdr integration install/uninstall`, `herdr machine add/remove`, `herdr --machine`, `herdr pane split`, `herdr workspace create/close`, or the socket method `command.invoke`. Most of that list reaches a grok worker as `--deny` rules (`scripts/flags.py`); the socket method `command.invoke` cannot, because the deny grammar is claude's tool names and `Bash(...)` patterns, not socket methods. A pane carries `HERDR_SOCKET_PATH`, so that one is held by the brief and by this sentence only. The same holds for the shapes a pattern misses, such as reaching the binary through `$HERDR_BIN_PATH` from python rather than as a literal `herdr` token. `herdr --machine` and `herdr pane split` are house denies added from the published v0.9.1 vendor card; this machine's binary is still 0.9.0, and the pin stays there until `reference/recipes.md` (c).
- Close nothing you did not create. `scripts/cleanup.py` takes no ids: it closes only the tabs in the run ledger `scripts/spawn.py` wrote, and refuses the tab that carries `$HERDR_TAB_ID` even if the ledger names it.
- `blocked` is a human's turn. `scripts/deliver.py` and `scripts/wait_report.py` return `blocked` and stop; show the owner `herdr agent explain <target>` and `herdr agent read <target> --source visible`, never answer the dialog with `send-keys`. Claude starts in auto mode on this machine, so a Claude worker will not reach `blocked` on Bash approval unless you cycle it off auto mode first (`shift+tab`).
- Completion is the named report file, written tmp-then-rename by the worker. `agent prompt --wait`, `agent wait` and `agent read` are not completion: a report can land before `--wait` returns, and `done` on an unfocused pane persists until something focuses it.
- If you wait for a settled state at all, pass `--until idle --until done --until blocked` together. `--until idle` alone hangs on an unfocused finished pane, which reports `done`, not `idle`.
- Spawn only into a new tab (`tab create --no-focus`, then `agent start`). A pane split shares a tab with the orchestrator and `tab close` would take both down; `scripts/spawn.py` has no split option. The published v0.9.1 card says an omitted `pane split` target is the calling pane when `HERDR_PANE_ID` is set.
- Recipe: `pin_check → spawn → deliver → wait_report (background) → review → cleanup`. Each script prints one JSON object on stdout (`{"id": "herdr-ops:<verb>", "result": ...}` or `{"id": ..., "error": {"code", "message"}}`); exit 0 is result, 1 is error, 2 is usage. One exception, and an orchestrator that reads stdout has to know it: a usage error argparse itself rejects — an unknown flag, a missing required one, `--help` — exits 2 with usage on **stderr** and an empty stdout. Only the scripts' own refusals (`bad_name`, `no_workspace`, `report_not_absolute`) carry a JSON envelope at exit 2. Read stdout whole; never pipe herdr or these scripts through `head`.

## Recipe

One worker, one report file, one ledger. Run `wait_report.py` in the background (Claude Code: Bash `run_in_background`) and keep talking to the owner; you are re-invoked when it exits, with the report or an error code. `--kind` chooses the agent (`grok`, `codex`, `claude`). `--model` is that agent's model id. It is required for `grok`, where the scripts do not pick one. For `codex` it may be omitted and then lands on codex-ops' pin. `--effort` defaults to `high` for `grok` and to codex-ops' pin for `codex`. For `grok`, the argv after `agent start --` is `-m <model> --effort <effort> --always-approve`, depth 0 (`--disallowed-tools Agent`), and the 21 `--deny` rules of `MEASURED_DENIES` + `HOUSE_DENIES` (the test derives that count from the lists rather than repeating it). For `codex`, the argv is codex-ops' `tui_args`; read `codex-ops` for what it holds and what bounds the worker. Before a codex pane starts, `spawn.py` runs codex-ops' `update_codex()`: when Homebrew has a newer codex it upgrades it and admits it with `remeasure.py --live --admit`, which spends plan allowance and takes minutes; the result rides in `codex_update`. The TUI's own update prompt is off, because the brief's first Enter would pick "Update now" and type the rest into the shell (d-ah-20261005-002700). A codex-ops refusal, a failed upgrade or a failed admission included, is exit 2 `codex_refused`. For `claude`, `--model` is optional and is passed as `--model`; `--effort` is refused because that flag is unmeasured. Any other kind takes its argv after `--` and refuses `--model`.

```bash
S=~/.claude/skills/herdr-ops/scripts
RUN="$HOME/.local/state/herdr-ops/runs/$(date +%Y%m%dT%H%M%S)-$$"; mkdir -p "$RUN"
python3 $S/pin_check.py                                  || exit 1
python3 $S/spawn.py       --kind grok --model "$MODEL" --name w1 --created-file "$RUN/ledger.json" --report "$RUN/report.md" --label my-task || exit 1
printf '%s\n' "Write your report to $RUN/report.md by writing $RUN/report.md.tmp in the same directory then renaming it; that file is your only completion signal; do not run \`herdr server stop\`, \`herdr update\`, any herdr leaf with no arguments, or \`herdr machine\`, or \`herdr --machine\`; close nothing you did not create. If you need a decision from me, append one line \`needs-decision: <question>\` to $RUN/report.md.status and end your turn; if you cannot continue, append \`blocked: <why>\` there; I answer in this pane. <task>" > "$RUN/brief.txt"
python3 $S/deliver.py     --target w1 --text-file "$RUN/brief.txt"           || exit 1
python3 $S/wait_report.py --target w1 --report "$RUN/report.md"   # in the background; add --status-from N to resume
python3 $S/cleanup.py     --created-file "$RUN/ledger.json"
```

For a writer, add `--write` to `spawn.py` (and `--worktree <lane>` in a farm repository); its result carries `writer.{worktree, branch, base_commit, linked, skipped, main_dirty}`, and `cleanup.py`'s result carries `writers[].{branch, worktree, commits, uncommitted}`. Afterwards:

```bash
python3 $S/worktrees.py list  --repo "$REPO"
python3 $S/worktrees.py close --repo "$REPO" --branch deleg/w1-<stamp>   # once the owner merged it
```

## Asking mid-task and surviving a restart

A worker that needs the owner appends `needs-decision: <question>` to `<report>.status` and ends its turn; one that cannot continue appends `blocked: <why>`. Any other line, `paused:` included, is record only. `wait_report.py` reads that file before the pane, so the wait ends as `needs_decision` or `worker_blocked` instead of `protocol_violation`, carrying `line` and `status_lines`. Put the question to the owner, send the answer with `deliver.py`, and start the wait again with `--status-from <status_lines>` so the answered line does not wake it twice. (d-ah-20261003-095546)

Runs live under `~/.local/state/herdr-ops/runs/` (`HERDR_OPS_RUNS_ROOT` overrides) and `spawn.py --report` records each worker's report path in the ledger. After a restart or a compaction, before anything else, run `python3 $S/pending.py`: every run whose ledger `cleanup.py` has not marked `cleaned_at`, each worker with `tab_alive`, `report_exists`, `status_lines`, `last_wake` and, for a writer, its branch and commit count. Resume each wait from there or clean the run up. Which wake lines were already answered is not recorded; read the pane (`herdr agent read <target> --source visible`) when it is unclear. A `close_failed` cleanup leaves no mark, so the run stays listed. (d-ah-20261003-095548)

`--report` must be an absolute path (the script refuses a relative one with exit 2). The settled check is held, never skipped: a pane that reads `idle`/`done` for `--hold-ms` (3 s) with no file is `protocol_violation`, the only code that ends the commonest failure, a worker that finishes its turn and writes nothing. There is one hold and no ledger flag lengthens it. `wait_report.py` has no deadline unless you pass `--timeout-ms`: a report wait lasts as long as the task does, which nothing here can know in advance. It prints a heartbeat line per minute to stderr carrying how long the pane has been settled. The handshake bounds are different and stay: `spawn.py` and `deliver.py` bound operations measured in seconds (start ~4.4 s, prompt to `working` ~0.5 s). Those, the poll and the retry intervals are design defaults inside the scripts, not measurements; raise them per call with the `--*-ms` flags.

## The orchestra

Fan-out is nesting, not a longer hold. A task that needs several workers gets one worker briefed as the orchestra (`reference/recipes.md` (a2)): it runs this same recipe from its own pane, spawns each child with `spawn.py` into a tab of its own, waits on each child's report file, cleans up its own ledger, and only then writes the report you are waiting on. To you it is one worker with one report file, and `wait_report.py` reads its pane like any other. Every child is a pane `agent get` can read, a ledger entry `cleanup.py` can close, and an argv built the same way as every other worker of that `--kind`, with the `--model` the orchestra was given.

What this replaces is a worker that fans out by starting OS subprocesses inside its own pane. herdr cannot see those children: a pane reads `done` while work it backgrounded is still running (`reference/contract-0.9.0.md` §5), so the settled check has nothing to hold on. An earlier `--allow-subagents` flag answered that with a 30-minute hold selected by a ledger mark and by opening grok's in-process Agent tool; both are gone (d-ah-20260915-011), and depth 0 has no off switch in `scripts/flags.py`.

The orchestra's containment is not its deny list. The `herdr` rules in the argv anchor on the literal token, and the orchestra reaches herdr through `python3 …/spawn.py`, which they never match; that is intended, and it is why the argv still carries them (they stop a bare `herdr tab close` typed by hand). What holds the orchestra is what holds you: it spawns only through the scripts, its ledger names the only tabs it may close, and `cleanup.py` refuses the tab that carries its own `$HERDR_TAB_ID`. Its `$HERDR_WORKSPACE_ID` is yours, so its children land in your workspace; its `$HERDR_TAB_ID` is the tab you created for it, which your own `cleanup.py` closes last. Measured once on 0.9.0 (d-ah-20260915-011, evidence under `_dev/plan/herdr-api-skill/research/probes-0.9.0/live/orchestra/`): a grok orchestra with two grok children read `working` on every 2 s probe for the 345 s from delivery to its report, its two foreground `wait_report.py` calls (7.2 s and 17.5 s) included, so the 3 s hold never began; whether a foreground call lasting minutes keeps a pane `working`, and whether grok's Bash tool cuts one, is still unmeasured; its children's tabs appeared and disappeared in your workspace's `tab list` on schedule, its own `cleanup.py` closed all three (one from a failed start, see `reference/contract-0.9.0.md` on `agent_name_not_found`), and yours closed the orchestra's tab, leaving only your own. One nested run bounds nothing about deeper nesting or longer children.

## What the scripts refuse

| script | exit 0 means | error codes |
|---|---|---|
| `pin_check.py` | client, server and `ping` all match 0.9.0 / 22 / generation 1; `server.compatible`, `endpoint_compatible` true; `restart_needed` false | `pin_mismatch` (every differing field listed), `server_down`, `socket_error` |
| `spawn.py` | a new tab exists, `agent start` exited 0 with a `result` envelope, and the ledger entry is `started: true`. It does not read `result.agent`, though the contract measured one on every start (§2, 3/3) | `occupied` (process-info shows an agent already in the pane), `timeout` (8 `agent_pane_busy` retries or the start timeout), `error` (a writer's worktree is kept and named in the message), `git_failed`, `worktree_exists`; JSON exit 2 `bad_name` (`--name` off `^[a-z][a-z0-9_-]{0,31}$`), `no_workspace`, `model_required`, `effort_unsupported`, `model_unsupported`, `model_and_argv`, `not_git`, `farm_lane_required`, `bad_worktree`, `worktree_without_write`, `report_not_absolute`, all before any worktree or tab exists; bare argparse exit 2 with no JSON for `--focus`, `--from-pane`, `--split`, which the parser never defines, and `--allow-subagents`, which it no longer does |
| `deliver.py` | `agent prompt` accepted and `agent wait --until working` observed `working` | `blocked` (nothing was sent), `agent_not_ready`, `agent_prompt_stalled` (after one re-prompt), `error` |
| `wait_report.py` | the report path exists as a regular file | `needs_decision` and `worker_blocked` (a wake line in `<report>.status` at or after `--status-from`; `line`, `status_lines`, `status_file` ride in the error object), `blocked`, `died` (`agent get` says `agent_not_found`), `protocol_violation` (`idle`/`done` held past `--hold-ms` with no file), `timeout` (only if `--timeout-ms` was passed; there is no default deadline), `error`; JSON exit 2 `report_not_absolute`; bare argparse exit 2 with no JSON for `--created-file` and `--subagent-hold-ms`, which the parser no longer defines |
| `cleanup.py` | every ledger tab is closed, already gone, or is this session's own tab; `writers` and `reader_wrote` are reported, never acted on; the ledger gets `cleaned_at` (not on `--dry-run`) | `close_failed` (ids and codes listed), `error` |
| `pending.py` | every uncleaned ledger under the runs root, plus any `--created-file`, listed with each worker's tab, report and status. Read-only; outside herdr `tab_alive` is null | none of its own |
| `worktrees.py` | `list`: every `deleg/*` branch; `close`: the worktree removed and the branch deleted. Git only, no herdr call | `unmerged`, `dirty`, `no_branch`, `git_failed`; JSON exit 2 `not_git`, `no_into`, `not_deleg` |

Codes the orchestrator never sees: `agent_pane_busy` is retried inside `spawn.py` and comes back as `timeout` or `occupied`.

## What is judgment, not script

- Reader or writer. Nothing infers it; `--write` is your call, and a reader that wrote is only reported.
- Whether the work is still yours to do. If you are about to read files, retry, or run tests on the owner's behalf, that is a worker's job.
- Whether the task belongs on herdr at all. herdr buys a visible pane and a resumable interactive session; it does not buy structured output.
- Whether the task is one worker or an orchestra. An orchestra costs one more pane and one more report hop; it buys children herdr can see. A worker that fans out inside its pane is not an option this skill supports.
- What goes in the brief: the report path sentence from `reference/recipes.md`, the task, and nothing that asks the worker to touch herdr.
- Whether a `protocol_violation` worker (finished its turn, wrote no file) gets one re-prompt or is cleaned up.
- When to re-measure: any `pin_mismatch`, any change in `herdr --skill | shasum -a 256` against the pin in `reference/contract-0.9.0.md`.

## Read next

- `reference/contract-0.9.0.md`: states, error codes, timings and the traps as measured on 0.9.0, plus the upstream skill pin.
- `reference/recipes.md`: the worker and orchestra brief templates, the orchestrator order with the branch for each error code, and the upgrade procedure.
- `scripts/smoke_live.py`: the live end-to-end check, and a sixth script that is not part of the recipe. It runs the five in sequence n times against the real herdr, refuses to start unless `HERDR_OPS_LIVE=1`, and takes the same `--kind` and required `--model` as `spawn.py`. It has error codes of its own that no table above lists (`not_live`, `pin_failed`, `spawn_timeout_twice`, `spawn_failed`, `stale_close_failed`, `smoke_failed`). Run it after any change to the scripts, and after an upgrade. `--write` makes each run a writer round in a scratch repository it builds, with a fifth counted stage `write` (linked `data/`, a commit on the branch carrying the input, the main tree untouched) and every branch discarded afterwards; a claude or codex worker meets the folder-trust dialog there and ends `blocked`, so run it with grok (d-ah-20261003-101500).
- `reference/model.md`: the object model, state detection, the control surface, persistence and triage ── what the contract assumes rather than measures. Where it and `contract-0.9.0.md` differ, the contract wins.
