<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## Read next (the full list)

- `reference/contract-0.9.0.md`: states, error codes, timings and the traps as measured on 0.9.0, plus the upstream skill pin.
- `reference/recipes.md`: the worker and orchestra brief templates, the orchestrator order with the branch for each error code, and the upgrade procedure.
- `scripts/smoke_live.py`: authorized live validation after script changes or an upgrade; unit tests use fake herdr. Requires `HERDR_OPS_LIVE=1`; takes `--kind` (default `claude`), optional `--model`/`--effort`, and `--out <dir>`.
  `--write` reuses `~/.local/state/herdr-ops/smoke-repo`; `HERDR_OPS_SMOKE_REPO` overrides the default and `--repo PATH` wins. New repos have one commit, a committed marker and ignored `data/input.txt`. Existing paths must be marked Git roots, clean on main, with no `deleg/*` branches; refusals name leftovers and leave paths untouched. Output and repo paths must not overlap. The fifth stage checks linked data, a commit carrying the input and an unchanged main tree; each run's branch is discarded afterwards.
  Run `--trust-setup` once per kind: one reader tab stays open, with its name and ledger printed as JSON; startup trust blocks still exit 0. The owner answers the folder-trust dialog in that pane, then runs `cleanup.py --created-file <ledger>`. Scripts send no keys. Normal writer startup blocks add `trust_needed: {"repo": <path>, "kind": <kind>}` to summary.json and clean up as usual.
- `reference/model.md`: the object model, state detection, the control surface, persistence and triage ── what the contract assumes rather than measures. Where it and `contract-0.9.0.md` differ, the contract wins.
