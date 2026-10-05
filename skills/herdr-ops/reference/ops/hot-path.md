<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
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


- Stdout JSON has a deterministic 1024-byte cap, newline included, enforced by
  `_common.output_line`. Oversized envelopes are saved losslessly as
  `detail-<script>-<pid>.json` beside the trace (or under the runs root when no
  trace directory is known). Stdout adds `detail_path` and `bytes_suppressed`.
  Strings over 200 characters become prefixes; large lists/dicts become counts.
  Routine scalars, writer identity/commit fields, report metrics and status
  lines are retained preferentially. If their combined size still exceeds the
  cap, largest lower-priority fields are pruned deterministically; the full
  values remain in the detail file when it can be written. An `OSError` leaves
  `detail_path: null` and a short `detail_error`, while stdout stays bounded. `smoke_live.py` reads that file when
  it needs full results and sets `HERDR_OPS_TRACE=<run dir>/trace.jsonl` for
  every step, including delivery and the pin check. Blocked diagnostics include
  both recent output (which may be refused) and the visible approval screen.
