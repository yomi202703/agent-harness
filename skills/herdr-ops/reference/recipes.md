# herdr-ops recipes

## (a) Worker brief template

Put the task alone in a UTF-8 file, then run:

```bash
python3 "$S/deliver.py" --target w1 --task-file "$RUN/task.txt" --report "$RUN/report.md"
```

`scripts/_common.py:PROTOCOL_TEMPLATE` is the single source of the report/status
protocol. `deliver.py` composes it with the task, saves `<report dir>/brief.txt`,
and sends that text. `--report` must be an absolute, already expanded path;
completion remains the final report file. `--text-file` sends a raw brief
unchanged for re-prompts or an existing orchestra brief. Keep a grok worker's
request under the 200K token cliff (grok manual); herdr cannot observe it.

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
<protocol composed by deliver.py --task-file/--report, or from _common.py:PROTOCOL_TEMPLATE for a raw --text-file brief>

You are the orchestra. You are in a herdr pane, and the herdr-ops skill at
<abs skill dir>/SKILL.md holds the recipe. Read it, then read the relevant
sections under <abs skill dir>/reference/ops/ (especially orchestra.md,
readers-writers.md and refusals.md). Run the recipe from
<abs skill dir>/scripts/ for every worker you need.
Spawn each worker into a new tab with spawn.py, one ledger file at
<abs run dir>/ledger.json, one report file per worker under <abs run dir>/,
and wait on each report with wait_report.py. Run cleanup.py on your ledger
before you write your own report. Never spawn a worker any other way, and
never touch a tab your ledger does not name.

<task, including what each child is for and what each child's report must
contain>
```

The orchestra reads the same SKILL.md you do, so its scripts, denies and pins are yours; nothing in the brief restates them. `<abs skill dir>` is the installed path the orchestra's runtime can read (`~/.claude/skills/herdr-ops` and `~/.agents/skills/herdr-ops` both link to the canonical package). A child that itself needs children is briefed as an orchestra again; depth is bounded by the brief, not by a flag.

## (b) Orchestrator order and the branch for each code

One ledger per run (`--created-file`); `cleanup.py` runs last even after a failure. The branch for each code:

| stage | code | what the orchestrator does |
|---|---|---|
| any | `not_in_herdr` | you are not in a herdr pane; nothing ran. Move to the pane, do not fake the variables. |
| pin_check | `pin_mismatch` | stop the whole run; go to (c). Do not apply these recipes to another binary. |
| pin_check | `server_down`, `socket_error` | herdr is not serving; stop. Never start or stop the server from a script. |
| spawn | `bad_name`, `no_workspace` | exit 2 with a JSON envelope, before any tab exists and before the ledger is touched. `--name` must match `^[a-z][a-z0-9_-]{0,31}$`; `--workspace` must be given or `$HERDR_WORKSPACE_ID` set. Fix the call; nothing to clean up. |
| spawn | `--focus`, `--from-pane`, `--split`, `--allow-subagents` | argparse rejects them as unknown: exit 2, usage on stderr, **empty stdout**. An orchestrator parsing stdout gets `""`, not an error object. The scripts never spawn into a split, and depth 0 has no off switch: fan-out is an orchestra worker, (a2). |
| spawn | `occupied` | the new pane already runs an agent process; the tab is in the ledger. Run `cleanup.py`, then spawn again under a new name. |
| spawn | `timeout` | 8 `agent_pane_busy` retries (250 ms apart) or the start timeout expired; the tab is in the ledger with `started: false`. Run `cleanup.py`, then retry once with the same defaults; a second `timeout` is a hole, report it. |
| spawn | `error` | `tab create` or `agent start` failed with another code (in the message). Clean up, report. One code seen once: `agent_name_not_found` (`no longer owns the target terminal`) on a child start 12 s after a sibling's; a fresh `spawn.py` under the same name succeeded and `cleanup.py` closed the dead tab too (contract §12). Treat a second sighting as the retrigger for retrying it inside `spawn.py`. |
| deliver | `blocked` | the prompt was rejected or a later `agent get` observed blocked; no re-prompt was sent. Show the owner `herdr agent explain <target>` and `herdr agent read <target> --source visible`; never `send-keys`. |
| deliver | `agent_not_ready` | start has not reached `interactive_ready`; spawn should have waited. Clean up and respawn rather than busy-looping prompts. |
| deliver | `agent_prompt_stalled` | two prompts, no `working` or `done` within `--timeout-ms`, and `agent get` still reads idle/ready. Save `agent explain` and `agent read --source recent --lines 400`, clean up, fix the brief or the worker, rerun. |
| deliver | `delivery_unconfirmed` | the wait did not confirm delivery and `agent get` failed or returned a state other than idle/ready/working/done/blocked, or the pane remains `done` from before this prompt. No re-prompt was sent; inspect the agent and report before deciding to retry. |
| wait_report | `needs_decision` | the worker appended `needs-decision:` to `<report>.status`. Put `line` to the owner; send the answer with `deliver.py`; rerun the wait with `--status-from <status_lines>`. An orchestra relays a child's question in its own status file the same way. |
| wait_report | `worker_blocked` | the worker appended `blocked:`. Show the owner `line`; whether the worker can go on is theirs. Resume as for `needs_decision`, or clean up. |
| wait_report | `blocked` | as for deliver. |
| wait_report | `died` | `agent get` says `agent_not_found`: the pane or tab is gone and no file landed. Fail the worker; `cleanup.py` will report the tab `already_gone`. |
| wait_report | `protocol_violation` | the worker went `idle`/`done` for `--hold-ms` (3 s) with no file. Check the brief's path is absolute first; one re-prompt is a judgment call, then clean up. If the worker was told to fan out inside its pane, that is the cause: a pane reads `done` while work it backgrounded is still running (contract §5). Rebrief it as an orchestra, (a2). |
| wait_report | `--created-file`, `--subagent-hold-ms` | argparse rejects them as unknown (exit 2, usage on stderr, empty stdout); both went with the ledger-selected long hold. |
| wait_report | `timeout` | only reachable when the caller passed `--timeout-ms`; no file within it. Do not treat as complete, and do not treat it as a verdict on the worker either: a worker that stopped reaches `died`, `blocked` or `protocol_violation` on its own, so a bound that expired means the pane was still reading `working` when it did. That is not the same as knowing the worker is making progress — herdr reports the pane, not the task. Read the pane, then decide whether to keep waiting (rerun `wait_report.py` with no bound) or clean up. |
| wait_report | `error` | `agent get` failed with a code other than `agent_not_found`; the message carries it. Not a timeout. |
| cleanup | `close_failed` | a `tab close` errored or the tab is still listed. Run `cleanup.py` once more; if the id is still in `leftover`, give the owner the id. |

Codes that never reach you: `agent_pane_busy` (retried inside `spawn.py`).

## (b2) What the worker's argv forbids that its task may need

`scripts/flags.py` denies `Bash(git push *)` to every grok worker, orchestra included, and `Bash(git commit *)` to every grok worker that is not spawned with `--write`. A writer runs in a worktree of its own on a `deleg/*` branch, where a commit moves only that branch, so it may commit (d-ah-20261003-091100). A reader runs in your tree: a reader whose task ends in a commit cannot finish it, and nothing reconciles the two: the deny rule wins. If the task needs a commit, it is a writer; respawn it with `--write` rather than handing a reader a way around its own deny list.

The rules are `Bash(...)` patterns, so they bind the accidental path and not a determined one — measured 2026-09 on a grok worker of the house fan-out skill, a worker denied `Bash(rm *)` said so and deleted the file with `unlink`. The same applies to every `herdr` rule here: they anchor on the literal token `herdr`, a pane also carries `$HERDR_BIN_PATH`, and an orchestra's `python3 …/spawn.py` passes them by design. The containment that holds is the cwd, the ledger and the brief.

## (c) Upgrade procedure (after `herdr update`, which the owner runs)

1. `herdr status --json`: read `client.version`, `client.protocol`, `client.endpoint_protocol_generation`; confirm `server.compatible` and `server.endpoint_compatible`.
2. `herdr api schema --output _dev/plan/herdr-api-skill/research/herdr-schema-<ver>.json` (no model call; that directory already holds `herdr-schema-0.8.2.json` and `herdr-schema-0.9.0.json`, and there is no `research/` at the repository root). Diff the method set against the previous schema: methods are `schemas.request.oneOf[].properties.method.const`.
3. `herdr --skill | shasum -a 256` against the pin in `contract-0.9.0.md`. A changed hash means the vendor card moved; re-run the skill-vs-report comparison.
4. Copy `~/harness/agent-harness/_dev/plan/herdr-api-skill/brief-0.9.0.md` to a new `brief-<ver>.md`, update the pin and the questions the diff raised, spawn one grok worker with `spawn.py` and brief it as the orchestra per (a2) so its probe workers are tabs of their own, deliver the brief, and `wait_report.py` on `REPORT-<ver>.md`.
5. Only then change `pin_check.py`'s defaults and write `contract-<ver>.md` from the new report. The pin moves after the measurement, never before.
6. In the same change, re-read `model.md` against the new report: relabel every row the report re-measured, and correct or delete every row it contradicts. `model.md` has no upgrade of its own; this step is it.
