# fullauto-timeout

## Aim

A fullauto lane's workers start with `BASH_DEFAULT_TIMEOUT_MS` and
`BASH_MAX_TIMEOUT_MS` at 2147483647, the value every other lane worker
starts with and the largest Claude Code accepts, as
`docs/specs/score-loop.md` sets for them. A foreground command of a
fullauto worker then stays in the foreground, holding the worker's turn,
until it ends or about 24.8 days pass, where today Claude Code moves it to
the background at 24 hours. The owner, 2026-12-17, wanting to clear
agent-harness idea rows: 「agentharnessのideaを片付けていきたい」, then
`/main narrow fullauto-timeout` for this row; asked after the first bare
check, told that today a fullauto worker's foreground command is moved to
the background at 24 hours and runs on there, so that the change only
lengthens how long it holds the turn, from 24 hours to about 24.8 days,
with the notice to the main session each 30 minutes and its stop standing:
「最大値に上げる」.

What stands today, read 2026-12-17 on main at c3e81e62c:

- `CLAUDE_WORKER_ENV` in `harness/workers/scripts/flags.py` holds both
  variables at 2147483647, set by idle-nudge Scope item 8: the largest a
  Node timer holds as it is, Claude Code having no setting for no limit,
  with a notice to the main session each 30 minutes a lane worker's command
  runs in place of a limit.
- `CLAUDE_FULLAUTO_WORKER_ENV` in the same file, added by score-loop, holds
  both at 86400000 (24 hours). `claude_args` takes it for the spawn profile
  `fullauto` (`claude_worker_args` of `harness/workers/scripts/providers.py`),
  `CLAUDE_WORKER_ENV` for another lane worker and `CLAUDE_INVESTIGATE_ENV`
  otherwise.
- `docs/specs/score-loop.md` says a fullauto lane's workers start with both
  variables "at the largest Claude Code accepts" (the owner: 「はい」);
  86400000 is short of that since idle-nudge measured 2147483647.
- The run notices of idle-nudge item 8 reach a fullauto worker's command as
  they reach any lane worker's: `command_watch` and `run_watch` of
  `harness/supervisor/` take a command as a lane worker's through
  `lane_of_session` of the session that runs it, not through its spawn
  profile.
- Claude Code's tools reference (https://code.claude.com/docs/en/tools-reference,
  read 2026-12-17): when a foreground command reaches its timeout, Claude
  Code can move it to the background; with
  `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` it stops instead. A local
  session worked in from a terminal has no time limit on background
  commands; in an unattended session (`-p`, the Agent SDK) a
  `BASH_DEFAULT_TIMEOUT_MS` above 1800000 replaces the default background
  time limit, and an effective ceiling above 2 hours becomes the background
  maximum.
- A fullauto lane's workers carry no `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`
  and run as interactive Claude Code in herdr panes
  (`harness/workers/scripts/spawn.py`, profile `fullauto` from
  `harness/workers/scripts/round.py`); `roles.start_of` of
  `harness/supervisor/roles.py`, which starts host-run agents through the
  Agent SDK, gives workers the profile `lane` and never `fullauto`. So
  today a fullauto worker's foreground command is moved to the background
  at 24 hours and runs on there with no time limit, and the background
  time limit of unattended sessions reaches no fullauto worker.
- Measured 2026-12-17 on Claude Code 2.1.351: `claude -p` with
  claude-haiku-5-5 and settings `env` holding
  `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1` and both variables at
  2147483647 ran a foreground command that waits 5 s and prints
  `slept-ok`, with no timeout given, and returned `slept-ok`.

## Repository

~/harness/agent-harness

## Scope

1. `CLAUDE_FULLAUTO_WORKER_ENV` in `harness/workers/scripts/flags.py` holds
   `BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS` at 2147483647 and
   `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP` at 1, and no other key.

## Verification

- Test: From the lane's worktree, the arguments `claude_worker_args` of
  `harness/workers/scripts/providers.py` gives for the profile `fullauto`
  carry settings whose `env` holds `BASH_DEFAULT_TIMEOUT_MS` and
  `BASH_MAX_TIMEOUT_MS` at 2147483647,
  `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP` at 1 and the keys of
  `CLAUDE_ROLE_ENV`, and not `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`; for
  the profile `lane` the `env` holds both variables at 2147483647 and
  `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` at 1; for the profile
  `investigate` it holds neither variable.

## Preconditions

## Narrow path

### N1
- change: In `CLAUDE_FULLAUTO_WORKER_ENV` of
  `harness/workers/scripts/flags.py`, `BASH_DEFAULT_TIMEOUT_MS` and
  `BASH_MAX_TIMEOUT_MS` go from 86400000 to 2147483647; nothing else in the
  file changes.
- reason: Two string values in one dictionary change to the value
  `CLAUDE_WORKER_ENV` of the same file already holds on main, which
  idle-nudge measured Claude Code to accept and which was measured again on
  Claude Code 2.1.351 for this Spec; it brings the code to what
  `docs/specs/score-loop.md` already sets, and the owner chose it after the
  first bare check. The fullauto workers that read it are already watched
  by the run notices that stand in for the limit. The script refuses,
  changing nothing, unless the file holds the dictionary as it stands on
  main, and the common check runs over the change.
- script: _dev/explore/fullauto-timeout/n1_fullauto_bash_limit.py

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- It does not change `CLAUDE_WORKER_ENV`, `CLAUDE_INVESTIGATE_ENV`, the
  agent host's environment, or a Spec under `docs/specs/`.
- It does not change the run notices, `command_watch` or `run_watch`.
- It does not run a fullauto round.

## Execution notes

- Scope item 1 already held when this lane opened: narrow path N1 (commit
  1ad39567a, merged by PR #1269) had set `BASH_DEFAULT_TIMEOUT_MS` and
  `BASH_MAX_TIMEOUT_MS` of `CLAUDE_FULLAUTO_WORKER_ENV` to 2147483647, and the
  dictionary holds exactly those two and
  `CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP` at 1. This lane changed no code.
- The Verification test was run from the lane's worktree through
  `claude_worker_args` for the profiles `fullauto`, `lane` and `investigate`;
  every assertion of the Verification held. `ruff check` on
  `harness/workers/scripts/flags.py` passed.
