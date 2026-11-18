# herdr-ops and leak-check are harness parts, not skills

## Scope

The owner, 2026-11-12: 「そろそろherdropsとleakcheckをskillではなくharness側に移したいんだよなー。skillじゃないもん」

herdr-ops and leak-check stop being skills and become parts of the harness,
beside `harness/farm/` and `harness/supervisor/`.

### Where they live

- The contents of `skills/herdr-ops/` move to `harness/workers/`, named by
  its role rather than by the tool it drives, and the contents of
  `skills/leak-check/` move to `harness/leak-check/`, each keeping its own
  inner layout (workers: `scripts/` with `scripts/tests/`;
  leak-check: `hooks/`, `reference/`, `tests/`, `leak_scan.sh`,
  `leak_scan.py`, `relativize.py`, `.leak-denylist.example`). After the move
  neither `skills/herdr-ops/` nor `skills/leak-check/` exists, and no symlink
  or other shim stands at the old paths. The owner, 2026-11-12, chose one
  folder named by its role, with the move only (「1でいいよ」).
- `harness/workers/scripts/codex_client.py` stays a relative symlink to
  `skills/codex-ops/scripts/client.py`, its target path adjusted to the new
  depth, and the `requires = ["codex-ops"]` that `registry.toml` held for
  herdr-ops goes with the herdr-ops table.
- The machine's untracked denylist `skills/leak-check/.leak-denylist`, which
  `leak_scan.sh` reads beside itself, moves with it to
  `harness/leak-check/.leak-denylist` with its terms unchanged, and the
  `.gitignore` entry `/skills/leak-check/.leak-denylist` becomes
  `/harness/leak-check/.leak-denylist`. The file is untracked, so landing
  does not carry it; `scripts/harnessctl.py install`, which the main
  checkout's `post-merge` hook runs after a merge into main, moves it: when
  `skills/leak-check/.leak-denylist` exists and
  `harness/leak-check/.leak-denylist` does not, install moves the file there
  and removes the then-empty `skills/leak-check/`. After the merge that lands
  this work, `leak_scan.sh doctor` in the main checkout reports the global
  denylist with the same number of terms as before.
- `skills/herdr-ops/scripts/non_grill_inventory.py` inventories every skill
  and is not part of the workers; it moves to `scripts/non_grill_inventory.py`.
- The moved test suites stay on the route as they are today:
  `scripts/check.py` runs `harness/workers/scripts/tests` as it runs
  `skills/herdr-ops/scripts/tests` now, `scripts/check_test_evidence.py`
  reads `harness/workers/scripts/tests/EVIDENCE.jsonl` and
  `harness/leak-check/tests/EVIDENCE.jsonl`, and the guard ids in those two
  ledgers name the moved test files.
- The skill-only records `skills/herdr-ops/scripts/script_ownership.json` and
  `skills/leak-check/scripts/script_ownership.json` are removed; the non-grill
  inventory no longer lists herdr-ops or leak-check. That record is the only
  file in `skills/leak-check/scripts/`, so leak-check has no `scripts/` after
  the move, and the `sys.path` entry `harness/farm/controller.py` adds for
  `skills/leak-check/scripts` (nothing is imported from it) is removed.

### No skill entrance

- `skills/herdr-ops/SKILL.md` and `skills/leak-check/SKILL.md` are removed,
  and `registry.toml` has no `[skills.herdr-ops]` or `[skills.leak-check]`
  table. After `scripts/harnessctl.py install`, `~/.claude/skills/` has no
  `herdr-ops` or `leak-check` entry and no other skill surface lists them.
- `harness/leak-check/README.md` holds what the leak-check SKILL.md held:
  the scanner interface, the choices left to the caller (choosing when to
  scan and which public surface to protect, and naming private terms for the
  repository's denylist) and its two reference pointers.
  `harness/global/CLAUDE.md` gains one `- Read` pointer line for that README
  stating when to read it, and `harness/generated/AGENTS.md` is rendered
  again. The line cites a decision unit, recorded under
  `docs/decisions/units/` with this work, that records herdr and leak-check
  becoming harness parts in the owner's words above.
- `harness/workers/` has no README. What the herdr-ops SKILL.md held is
  carried by the code: the worker-family rule (Claude by default, its model
  optional and effort refused; Codex on codex-ops' model and effort pin;
  other kinds by explicit argv after `--`) is the one `spawn.py` and
  `flags.py` already enforce. Nothing replaces SKILL.md with a written
  explanation of the scripts. No always-loaded file tells an agent to run the
  `harness/workers/` scripts by hand, including `deliver.py` to send text to
  another tab, and no `- Read` pointer names them. The herdr-ops owner-authority
  line ("Reserve Spec changes, undelegated acts, landing on main and
  irreversible acts for the owner.") is not carried anywhere: landing on main
  and irreversible acts stay reserved by the global Authority rule, and the
  reservation of Spec changes and undelegated acts ends with the skill
  (owner, 2026-11-12, choosing to drop them).
  Delegation goes through the farm controller and `scripts/investigate.py`,
  and a worker runs the `publish_report.py` command its brief hands it.

### No hook on the agent's choice of tool

The owner, 2026-11-12, on the PreToolUse hooks the herdr-ops SKILL.md declared:
「禁止というよりworkflowを一本化したら回避できるもんじゃないのか？agentの意思決定全く介入せず」

The owner, 2026-11-12, on the refusals of server-wide herdr commands and
`send-keys` in `deny_herdr_commands.py`: 「無くして良さそうだ.」

- `deny_delegation.py` (refuses `Agent`, `Task` and `Workflow`) and
  `deny_herdr_commands.py` (refuses server-wide herdr commands such as
  `server stop`, `update`, `machine add|remove`, `workspace create|close`,
  `pane split` and calls carrying `--machine`, argument-less herdr calls,
  `command.invoke`, and `agent|pane send-keys`) are removed and are not
  registered in `harness/config/hooks.toml` or anywhere else. No hook
  refuses a tool or a herdr command because herdr is in use; hooks that
  refuse for another reason, such as `clean-fork` on `Agent|Task`, are
  unchanged.
- The worker brief (`PROTOCOL_TEMPLATE` in `harness/workers/scripts/_common.py`)
  no longer tells the worker which herdr commands not to run, to learn a
  command with `--help`, or to close nothing it did not create (owner,
  2026-11-12, choosing to remove them with the hook). The brief keeps what
  the scripts themselves read: how the report is written and published, and
  the `needs-decision:` and `blocked:` lines in the status file (the
  `paused:` line is removed, docs/specs/escalation.md item 7).
- Delegation to herdr workers is carried by the harness's own tools, which
  already call the herdr scripts: the farm controller
  (`harness/farm/controller.py`, `harness/farm/close_lane.py`) and
  `scripts/investigate.py`. They call them at `harness/workers/scripts/`.

### investigate.py carries the main session's herdr calls

The owner, 2026-11-12, chose that `scripts/investigate.py` gains entrances for
what the main session now reaches by running herdr-ops scripts by hand, as the
investigate SKILL.md tells it to: sending text with `deliver.py` and reading
the report with `wait_report.py`. The SKILL.md's third hand call, closing the
tab with `cleanup.py`, gets no entrance (below).

- `scripts/investigate.py` has two more modes, each taking `--name NAME`
  and using the ledger recorded in `_dev/explore/NAME/status.json`:
  `tell --text TEXT` delivers TEXT to that investigation's agent, prefixed
  `[main session] `, calling the scripts in `harness/workers/scripts/`
  itself; `report` prints the newest summary `investigate.py` published for
  that investigation after a bare check (Spec path, check state, finding
  count, time), or says at once that none is published yet. `report` reads
  the published summary file and calls no workers script, so it neither
  waits nor seals the attempt, and it does not stop a later `tell`: while the
  agent's tab is open, `tell` reaches it however many times `report` has run.
- The agent's tab is closed only by `investigate.py adopt`, as today. No mode
  closes it without adoption (owner, 2026-11-12: 「必要ない」), and the
  investigate SKILL.md's instruction to close the tab with `cleanup.py` is
  removed.
- `skills/investigate/SKILL.md` names these modes and no herdr script, and
  `skills/investigate/scripts/script_ownership.json` is reviewed again
  against it: its `reviewed_sha256` is the new SKILL.md's, its
  `caller_choices` quote the new lines, and the non-grill inventory still
  passes.

### Live references follow; records do not

- Every live reference to the old paths names the new ones: code, hooks,
  checks, configuration, and current docs. These include
  `harness/farm/close_lane.py`, `harness/farm/controller.py`,
  `harness/hooks/git_gate.py`, `harness/supervisor/supervisor.py`,
  `harness/global/reference/governance-failures.md`, `scripts/check.py`,
  `scripts/check_leak_wiring.py`, `scripts/investigate.py`,
  `scripts/repo_policy.py`, `scripts/status_view.py`, the moved files' own
  self-references (such as
  the scanner search list below), and the skills that
  name herdr-ops (such as `skills/investigate/`).
- Records are not rewritten: decision units and relations, failure records,
  row state records, and Specs of done or dropped rows keep the paths they
  were written with.
- The leak gate keeps working through the move, each scan through the same
  component as today with the moved files: `scripts/repo_policy.py` runs
  `harness/leak-check/hooks/pre-commit` and `post-commit` at commit; at push,
  in a repository with `.agent-harness.json` (agent-harness among them) its
  publication scan runs `harness/leak-check/leak_scan.sh`, and in any other
  repository, bare ones included, it runs `harness/leak-check/hooks/pre-push`. `scripts/check_leak_wiring.py` passes.
- The scanner search list in `leak_scan.sh` doctor and in the `hooks/`
  scripts replaces `~/.claude/skills/leak-check/` with `harness/leak-check/`
  under the agent-harness install, found as the global hooks find it (git
  config `agent-harness.installRoot`, else `~/harness/agent-harness`). In a
  repository that reaches the gate through the global `core.hooksPath`,
  `leak_scan.sh doctor` finds the scanner. `leak_scan.sh install` points a
  repository's local `core.hooksPath` at `harness/leak-check/hooks`. On this
  machine no repository's local `core.hooksPath` names
  `skills/leak-check/hooks` (measured 2026-11-12: the only local override is
  agent-harness's own `scripts/git-hooks`), so none needs re-pointing.

## Non-goals

This work does not change what leak-check scans or when. Adding security
checks to leak-check and running leak-check from the Supervisor
(`docs/specs/leak-check-supervisor.md`) stay outside this Spec.

The move does not split `harness/workers/` by role (lane rounds into
`harness/farm/`, starting and reaching workers into `harness/supervisor/`).
Moving the herdr calls into the Supervisor belongs with the separate Spec
below.

A Supervisor entrance through which one session sends text to another,
addressed by name, is its own Spec (owner, 2026-11-12: 「別specにしましょうか。」).

## Execution notes

- Lane 141238-1, round 1: moved with `git mv`; `codex_client.py` now links
  `../../../skills/codex-ops/scripts/client.py`. The hook search lists read the
  install root as `git config agent-harness.installRoot`, else
  `$HOME/harness/agent-harness`, and also keep `$top/harness/leak-check/` for
  the agent-harness tree itself. Before the merge, a repository outside this
  tree finds no scanner under `~/harness/agent-harness/harness/leak-check/`;
  measured in a fresh `git init` with `installRoot` set to this worktree, doctor
  finds it.
- `harnessctl.py install` moves `skills/leak-check/.leak-denylist` and removes
  `skills/leak-check/` only if then empty; the main checkout also holds
  untracked `skills/leak-check/_dev/`, `__pycache__/` and
  `scripts/tests/`, so the directory stays there with them. The main
  checkout's denylist held 1 term on 2026-11-12. A sandbox `install --dry-run`
  printed `RETIRE managed` for the four `herdr-ops`/`leak-check` discovery links.
- The decision unit the new `- Read` pointer cites is
  d-ah-20261112-190524, written in this lane because the Spec asks for it.
- `harness/leak-check/tests/no_writes.py` keeps reading the old path at its
  pinned historical `BASE` commit, which predates the move.
- Specs of other open rows and `tests/EVIDENCE.jsonl` evidence text were left
  as written; `governance-failures.md` held no old path.
