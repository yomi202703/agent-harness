---
name: herdr-ops
description: House operating procedure and enforcing scripts for spawning, prompting, waiting on and cleaning up CLI agents on herdr 0.9.0 / protocol 22. Not an explanation of herdr. Use only inside a herdr pane (HERDR_ENV=1).
---

# herdr-ops

Drive one worker agent on herdr from start to cleanup with the five scripts in `scripts/`, and keep the rules the scripts cannot enforce. Every number and error code here was measured on herdr 0.9.0 / protocol 22; the scripts refuse to run on any other version.

## Hot path

- `HERDR_ENV=1` or stop. Every script exits 1 with `not_in_herdr` otherwise. A herdr pane also carries `HERDR_PANE_ID`, `HERDR_TAB_ID`, `HERDR_WORKSPACE_ID`, `HERDR_SOCKET_PATH` and `HERDR_BIN_PATH`; that is the whole self-addressing set.
- Run `scripts/pin_check.py` first. It compares client, server and socket `ping` against 0.9.0 / 22 / endpoint generation 1 and fails closed with `pin_mismatch`. After an upgrade, re-measure before touching the pin (`reference/recipes.md`, upgrade procedure).
- Learn the contract from `herdr <group> <leaf> --help` and `herdr api schema --output <path>` only. Never run a herdr group or leaf with no arguments to "see what it does": `server stop`, `workspace create`, `tab create`, `pane zoom`, `update`, `server reload-config` and `server update-agent-manifests` all execute with no arguments, and their blast radius is the whole server.
- Never call `herdr server stop`, `herdr update`, `herdr server reload-config`, `herdr server update-agent-manifests`, `herdr integration install/uninstall`, `herdr machine add/remove`, `herdr workspace create/close`, or the socket method `command.invoke`. Most of that list reaches a grok worker as `--deny` rules (`scripts/flags.py`); the socket method `command.invoke` cannot, because the deny grammar is claude's tool names and `Bash(...)` patterns, not socket methods. A pane carries `HERDR_SOCKET_PATH`, so that one is held by the brief and by this sentence only — as are the shapes a pattern misses, such as reaching the binary through `$HERDR_BIN_PATH` from python rather than as a literal `herdr` token.
- Close nothing you did not create. `scripts/cleanup.py` takes no ids: it closes only the tabs in the run ledger `scripts/spawn.py` wrote, and refuses the tab that carries `$HERDR_TAB_ID` even if the ledger names it.
- `blocked` is a human's turn. `scripts/deliver.py` and `scripts/wait_report.py` return `blocked` and stop; show the owner `herdr agent explain <target>` and `herdr agent read <target> --source visible`, never answer the dialog with `send-keys`. Claude starts in auto mode on this machine, so a Claude worker will not reach `blocked` on Bash approval unless you cycle it off auto mode first (`shift+tab`).
- Completion is the named report file, written tmp-then-rename by the worker. `agent prompt --wait`, `agent wait` and `agent read` are not completion: a report can land before `--wait` returns, and `done` on an unfocused pane persists until something focuses it.
- If you wait for a settled state at all, pass `--until idle --until done --until blocked` together. `--until idle` alone hangs on an unfocused finished pane, which reports `done`, not `idle`.
- Spawn only into a new tab (`tab create --no-focus`, then `agent start`). A pane split shares a tab with the orchestrator and `tab close` would take both down; `scripts/spawn.py` has no split option.
- Recipe: `pin_check → spawn → deliver → wait_report → cleanup`. Each script prints one JSON object on stdout (`{"id": "herdr-ops:<verb>", "result": ...}` or `{"id": ..., "error": {"code", "message"}}`); exit 0 is result, 1 is error, 2 is usage. One exception, and an orchestrator that reads stdout has to know it: a usage error argparse itself rejects — an unknown flag, a missing required one, `--help` — exits 2 with usage on **stderr** and an empty stdout. Only the scripts' own refusals (`bad_name`, `no_workspace`, `report_not_absolute`) carry a JSON envelope at exit 2. Read stdout whole; never pipe herdr or these scripts through `head`.

## Recipe

One grok worker, one report file, one ledger. Delegation defaults to grok (`--kind grok`); the argv after `agent start --` comes from `scripts/flags.py` and is pinned to `grok-4.6`, effort `high`, `--always-approve`, depth 0 (`--disallowed-tools Agent`) and the 19 `--deny` rules of `MEASURED_DENIES` + `HOUSE_DENIES` (the test derives that count from the lists rather than repeating it). `--kind codex` pins `gpt-5.6-sol` at effort `high` with no deny flags; the codex sandbox is its containment.

```bash
S=~/.claude/skills/herdr-ops/scripts
RUN="${TMPDIR:-/tmp}/herdr-ops-$(date +%Y%m%dT%H%M%S)-$$"; mkdir -p "$RUN"
python3 $S/pin_check.py                                  || exit 1
python3 $S/spawn.py       --kind grok --name w1 --created-file "$RUN/ledger.json" --label my-task || exit 1
printf '%s\n' "Write your report to $RUN/report.md by writing $RUN/report.md.tmp in the same directory then renaming it; that file is your only completion signal; do not run \`herdr server stop\`, \`herdr update\`, any herdr leaf with no arguments, or \`herdr machine\`; close nothing you did not create. <task>" > "$RUN/brief.txt"
python3 $S/deliver.py     --target w1 --text-file "$RUN/brief.txt"           || exit 1
python3 $S/wait_report.py --target w1 --report "$RUN/report.md" --created-file "$RUN/ledger.json"
python3 $S/cleanup.py     --created-file "$RUN/ledger.json"
```

`--report` must be an absolute path (the script refuses a relative one with exit 2). Pass the same `--created-file` to `wait_report.py` so a worker that fans out is held to `--subagent-hold-ms` (30 min) instead of `--hold-ms` (3 s) before a settled pane counts as `protocol_violation`: a pane reads `done` while work it started in the background is still running (`reference/contract-0.9.0.md` §5). The check is held, never skipped, so `protocol_violation` stays reachable for a fan-out worker — that is the only code that ends the commonest failure, a worker that finishes its turn and writes nothing. `wait_report.py` has no deadline unless you pass `--timeout-ms`: a report wait lasts as long as the task does, which nothing here can know in advance. It prints a heartbeat line per minute to stderr carrying how long the pane has been settled.

`--allow-subagents` does one thing to the argv and one thing to the ledger, and they are not the same thing. It drops `--disallowed-tools Agent` from a **grok** worker's argv, so that worker may use grok's in-process Agent tool; on `--kind codex` and `--kind claude` it changes no argv at all. Separately, and for every kind, it marks the ledger `subagents: true`, which is what selects the long hold above. It does not reach a worker that fans out by starting OS subprocesses — `skills/seats` does exactly that — so passing it for a seats orchestrator buys the hold and nothing else, at the cost of depth 0. The handshake bounds are different and stay: `spawn.py` and `deliver.py` bound operations measured in seconds (start ~4.4 s, prompt to `working` ~0.5 s). Those, the poll and the retry intervals are design defaults inside the scripts, not measurements; raise them per call with the `--*-ms` flags.

## What the scripts refuse

| script | exit 0 means | error codes |
|---|---|---|
| `pin_check.py` | client, server and `ping` all match 0.9.0 / 22 / generation 1; `server.compatible`, `endpoint_compatible` true; `restart_needed` false | `pin_mismatch` (every differing field listed), `server_down`, `socket_error` |
| `spawn.py` | a new tab exists, `agent start` exited 0 with a `result` envelope, and the ledger entry is `started: true`. It does not read `result.agent`, though the contract measured one on every start (§2, 3/3) | `occupied` (process-info shows an agent already in the pane), `timeout` (8 `agent_pane_busy` retries or the start timeout), `error`; JSON exit 2 `bad_name` (`--name` off `^[a-z][a-z0-9_-]{0,31}$`), `no_workspace`; bare argparse exit 2 with no JSON for `--focus`, `--from-pane`, `--split`, which the parser never defines |
| `deliver.py` | `agent prompt` accepted and `agent wait --until working` observed `working` | `blocked` (nothing was sent), `agent_not_ready`, `agent_prompt_stalled` (after one re-prompt), `error` |
| `wait_report.py` | the report path exists as a regular file | `blocked`, `died` (`agent get` says `agent_not_found`), `protocol_violation` (`idle`/`done` held past `--hold-ms`, or `--subagent-hold-ms` when the ledger marks the worker `subagents: true`, with no file), `timeout` (only if `--timeout-ms` was passed; there is no default deadline), `error`; JSON exit 2 `report_not_absolute` |
| `cleanup.py` | every ledger tab is closed, already gone, or is this session's own tab | `close_failed` (ids and codes listed), `error` |

Codes the orchestrator never sees: `agent_pane_busy` is retried inside `spawn.py` and comes back as `timeout` or `occupied`.

## What is judgment, not script

- Whether the task belongs on herdr at all. herdr buys a visible pane and a resumable interactive session; it does not buy structured output.
- What goes in the brief: the report path sentence from `reference/recipes.md`, the task, and nothing that asks the worker to touch herdr.
- Whether a `protocol_violation` worker (finished its turn, wrote no file) gets one re-prompt or is cleaned up.
- When to re-measure: any `pin_mismatch`, any change in `herdr --skill | shasum -a 256` against the pin in `reference/contract-0.9.0.md`.

## Read next

- `reference/contract-0.9.0.md`: states, error codes, timings and the traps as measured on 0.9.0, plus the upstream skill pin.
- `reference/recipes.md`: the worker brief template, the orchestrator order with the branch for each error code, and the upgrade procedure.
- `scripts/smoke_live.py`: the live end-to-end check, and a sixth script that is not part of the recipe. It runs the five in sequence n times against the real herdr, refuses to start unless `HERDR_OPS_LIVE=1`, and has error codes of its own that no table above lists (`not_live`, `pin_failed`, `spawn_timeout_twice`, `spawn_failed`, `stale_close_failed`, `smoke_failed`). Run it after any change to the scripts, and after an upgrade.
- `~/harness/agent-harness/harness/global/reference/herdr-manual.md`: the whole picture; §2 (state detection) and §4 (wiring traps) still describe the object model. Where it and `contract-0.9.0.md` differ, the contract wins.
