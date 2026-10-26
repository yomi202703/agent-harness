# herdr-ops recipes

## (a) Worker brief template

Put the task alone in a UTF-8 file, then run:

```bash
python3 "$S/deliver.py" --target w1 --task-file "$RUN/task.txt" --report "$RUN/report.md"
```

`scripts/_common.py:PROTOCOL_TEMPLATE` is the single source of the report/status
protocol. `deliver.py` composes it with the task, saves `<report dir>/brief.txt`,
and sends that text. `--report` must be an absolute, already expanded path;
completion is the report published through `publish_report.py`, bound to its
ledger entry and sealed (`_reports.complete`), not the bare report file. `--text-file` sends a raw brief
unchanged for re-prompts or an existing orchestra brief.

## (a1) Writer brief addition

For a worker spawned with `--write`, add `--writer` to the task-file delivery.
`scripts/_common.py:WRITER_PROTOCOL` adds the commit, worktree, read-only linked
inputs, and no push/merge/rebase instructions. Put the assigned
`writer.worktree`, `writer.branch`, `writer.base_commit`, linked input paths,
and any relevant main-tree context in the task file; these describe this task.
Name the commits in the report. A large `writer.main_dirty` is in the spawn
result's `detail_path`, not necessarily inline on stdout.

## (a2) Orchestra brief template

When the task needs several workers, the worker you spawn is the orchestra. Its brief is the worker brief plus the command, the skill's location, and the shape of its children. It is still one worker to you: one report file, one ledger entry, `cleanup.py` last.

```
<protocol composed by deliver.py --task-file/--report; a raw --text-file brief also needs _common.py:publication() for the entry, or its report never completes>

You are the orchestra. You are in a herdr pane, and the herdr-ops skill at
<abs skill dir>/SKILL.md holds the caller choices and each script's --help
holds its mechanics. Read it, then read the relevant sections under
<abs skill dir>/reference/ops/ (especially orchestra.md,
readers-writers.md and refusals.md). Run the recipe from
<abs skill dir>/scripts/ for every worker you need.
Spawn each worker into a new tab with spawn.py, one ledger file at
<abs run dir>/ledger.json, fresh attempt report paths allocated by spawn.py under <abs run dir>/,
and wait on the ledger with wait_any.py. Follow ops/multiwait.md: immediately
re-arm above each batch last_seq and ack only after handling; relay owner
questions with keys, then deliver the answer with --resolve-key to durably record it and close its exact revision before any send; replay keeps the same id and text. Run cleanup.py on your ledger
before you write your own report. Never spawn a worker any other way, and
never touch a tab your ledger does not name.

<task, including what each child is for and what each child's report must
contain>
```

The orchestra reads the same SKILL.md you do, so its scripts and pins are yours; nothing in the brief restates them. `<abs skill dir>` is the installed path the orchestra's runtime can read (`~/.claude/skills/herdr-ops` and `~/.agents/skills/herdr-ops` both link to the canonical package). A child that itself needs children is briefed as an orchestra again; depth is bounded by the brief, not by a flag.

For direct multi-worker runs, use `reference/ops/multiwait.md`; the following
wait_report rows are the compatible single-worker diagnostic path.

## (b) Orchestrator order and the branch for each code

One ledger per run (`--created-file`); `cleanup.py` runs last even after a failure. The branch for each code:

| stage | code | what the orchestrator does |
|---|---|---|
| any | `not_in_herdr` | you are not in a herdr pane; nothing ran. Move to the pane, do not fake the variables. |
| pin_check | `pin_mismatch` | stop the whole run; go to (c). Do not apply these recipes to another binary. |
| pin_check | `server_down`, `socket_error` | herdr is not serving; stop. Never start or stop the server from a script. |
| spawn | `bad_name`, `no_workspace` | exit 2 with a JSON envelope, before any tab exists and before the ledger is touched. `--name` must match `^[a-z][a-z0-9_-]{0,31}$`; `--workspace` must be given or `$HERDR_WORKSPACE_ID` set. Fix the call; nothing to clean up. |
| spawn | `--focus`, `--from-pane`, `--split`, `--allow-subagents` | argparse rejects them as unknown: exit 2 with a `usage` JSON envelope on stdout and `ERROR:`/`NEXT:` lines on stderr; nothing is created. The scripts never spawn into a split, fan-out uses an orchestra worker, (a2). |
| spawn | `occupied` | the new pane already runs an agent process; the tab is in the ledger. Run `cleanup.py --created-file <ledger> --attempt-id <that entry's attempt_id>`, which closes that tab and leaves the ledger open, then spawn again under a new name. The ownership check binds only this entry's own agent or its idle shell, so an agent it cannot bind to the entry is refused as `close_failed` with `failure_event: TERMINAL_REFUSAL`: do not rerun, give the owner the tab id, and spawn under a new name all the same; a full `cleanup.py` stamps `cleaned_at`, after which spawn refuses the ledger as `report_in_use`. |
| spawn | `timeout` | 8 `agent_pane_busy` retries (250 ms apart) or the start timeout expired; the tab is in the ledger with `started: false`. Run `cleanup.py --created-file <ledger> --attempt-id <that entry's attempt_id>` (a full `cleanup.py` stamps `cleaned_at`, and spawn then refuses the ledger as `report_in_use`), then retry once with the same defaults under the next `--attempt-number` (the same one is `dispatch_unknown`); a second `timeout` is a hole, report it. |
| spawn | `error` | `tab create` or `agent start` failed with another code (in the message). Clean up, report. |
| spawn | `agent_name_not_found` | The ledger-bound worker vanished: normalized `WORKER_GONE`. Keep its worktree and ledger. `round.py` records `infrastructure_hold`, with no retry spent, when the loss overlaps a recorded outage or sleep, otherwise `died` before its counted retry and `exhausted` after it; spawn does not create a hidden replacement tab. Standalone callers inspect and clean their ledger before allocating a new worker (contract §11). |
| deliver | `blocked` | the prompt was rejected or a later `agent get` observed blocked; no re-prompt was sent. Show the owner `herdr agent explain <target>` and `herdr agent read <target> --source visible`; never `send-keys`. |
| deliver | `agent_not_ready` | start has not reached `interactive_ready`; spawn should have waited. Clean up and respawn rather than busy-looping prompts. |
| deliver | `agent_prompt_stalled` | two prompts, no `working` or `done` within `--timeout-ms`, and `agent get` still reads idle/ready. Save `agent explain` and `agent read --source recent --lines 400`, clean up, fix the brief or the worker, rerun. |
| deliver | `report_identity_missing` | JSON exit 2: `--report` was bound by spawn but no ledger beside it or in its parent names it, so a brief would carry an attempt id `publish_report.py` refuses; nothing is written or sent. Pass `--created-file` naming the ledger. |
| deliver | `delivery_unconfirmed` | the wait did not confirm delivery and `agent get` failed or returned a state other than idle/ready/working/done/blocked, or the pane remains `done` from before this prompt. No re-prompt was sent; inspect the agent and report before deciding to retry. |
| wait_report | `needs_decision` | the worker appended `needs-decision:` to `<report>.status`. Answer `line` yourself within the authority tiers (d-ah-20261006-150646, superseded by d-ah-20261010-130955, d-ah-20261010-161500, d-ah-20261013-124703, d-ah-20261013-210432, d-ah-20261019-215321, d-ah-20261016-180016, d-ah-20261014-122731), the owner only for Spec changes, undelegated acts and landing; send the answer with `deliver.py`; rerun the wait with `--status-from <status_lines>`. An orchestra relays a child's question in its own status file the same way. |
| wait_report | `worker_blocked` | the worker appended `blocked:`. Decide from `line` whether the worker can go on, within the same tiers; show the owner only what the tiers assign them. Resume as for `needs_decision`, or clean up. |
| wait_report | `blocked` | as for deliver. |
| wait_report | `died` | `agent get` says `agent_not_found`, no sealed report landed, and the entry's launched process, if it has a launch line, no longer holds that line in its pane; while it holds it, or while `pane process-info` has not answered, the wait goes on. Fail the worker; `cleanup.py` will report the tab `already_gone`. |
| wait_report | `protocol_violation` | the worker went `idle`/`done` for `--hold-ms` (3 s) with no published report, or, with one published, past `--hold-ms` plus the seal's idle settle and one poll without sealing. Check the brief's path is absolute first; one re-prompt is a judgment call, then clean up. For a worker with declared background jobs use wait_any instead: a pane reads `done` while work it backgrounded is still running (contract §5). Rebrief it as an orchestra, (a2). |
| wait_report | `--subagent-hold-ms` | argparse rejects it as unknown (exit 2, usage on stderr, empty stdout); it went with the ledger-selected long hold. |
| wait_report | `report_identity_missing` | JSON exit 2: no single ledger entry binds `--report` and the target. Pass `--created-file` naming the ledger when it is not beside the report or in its parent directory. |
| wait_report | `timeout` | only reachable when the caller passed `--timeout-ms`; no sealed report within it. Do not treat as complete, and do not treat it as a verdict on the worker either: a worker that stopped reaches `died`, `blocked` or `protocol_violation` on its own, so a bound that expired means the pane was still reading `working` when it did. That is not the same as knowing the worker is making progress — herdr reports the pane, not the task. Read the pane, then decide whether to keep waiting (rerun `wait_report.py` with no bound) or clean up. |
| wait_report | `error` | `agent get` failed with a code other than `agent_not_found`; the message carries it. Not a timeout. |
| cleanup | `close_failed` | a `tab close` errored, the tab is still listed, or the ownership check did not confirm the pane is this run's. If the ownership check refused the pane as foreign or occupied (terminal), do not rerun: give the owner the id. Otherwise (a close error, or an ownership check a transient herdr failure left unconfirmed) run `cleanup.py` once more; if the id is still in `leftover`, give the owner the id. |

Codes that never reach you: `agent_pane_busy` (retried inside `spawn.py`).

## (c) Upgrade procedure (after `herdr update`, which the owner runs)

1. `herdr status --json`: read `client.version`, `client.protocol`, `client.endpoint_protocol_generation`; confirm `server.compatible` and `server.endpoint_compatible`.
2. `herdr api schema --output _dev/plan/herdr-api-skill/research/herdr-schema-<ver>.json` (no model call; that directory already holds `herdr-schema-0.8.2.json` and `herdr-schema-0.9.0.json`, and there is no `research/` at the repository root). Diff the method set against the previous schema: methods are `schemas.request.oneOf[].properties.method.const`.
3. `herdr --skill | shasum -a 256` against the pin in `contract-0.9.0.md`. A changed hash means the vendor card moved; re-run the skill-vs-report comparison.
4. Copy `~/harness/agent-harness/_dev/plan/herdr-api-skill/brief-0.9.0.md` to a new `brief-<ver>.md`, update the pin and the questions the diff raised, spawn one claude worker with `spawn.py --created-file <ledger> --report <abs path>/REPORT-<ver>.md` so the ledger entry binds that report, brief it as the orchestra per (a2) so its probe workers are tabs of their own, deliver the brief with `deliver.py --task-file brief-<ver>.md --report <same path> --created-file <ledger>` so the worker publishes the report through `publish_report.py`, and run `wait_report.py --report <same path> --created-file <ledger>`. A `REPORT-<ver>.md` the worker writes directly, unbound to an entry, is never sealed and is refused `report_identity_missing`.
5. Only then change `pin_check.py`'s defaults and write `contract-<ver>.md` from the new report. The pin moves after the measurement, never before.
6. In the same change, re-read `model.md` against the new report: relabel every row the report re-measured, and correct or delete every row it contradicts. `model.md` has no upgrade of its own; this step is it.
