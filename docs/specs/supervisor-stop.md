# supervisor-stop

## Aim

`supervisor.py stop` stops the Supervisor again: it sends SIGTERM to the
Supervisor process the state directory last recorded as started, or says
that none was found, and exits 0. It is the first step of `/main restart`
in `skills/main/SKILL.md`.

What stands on main at 7ebd743a3:

- `harness/supervisor/supervisor.py` defines the module function
  `stop(directory)`, and `main()` calls `return stop(directory)` for the
  command `stop`.
- `main()` also assigns `stop = commands.add_parser('stop-run')` and
  `stop.add_argument('id')`, added by lane idle-nudge (586a5f86-1), which
  makes `stop` a local name of the whole of `main()`, so the command `stop`
  calls that parser.
- Run with `--state-dir` naming an empty scratch directory, `supervisor.py
  stop` ends with `TypeError: 'OneLineParser' object is not callable` and
  exit status 1. Pyright, with only call-argument checks, reports the same
  call: `Object of type OneLineParser is not callable`.
- With N1's change applied to a copy of that tree, the same run prints
  `No Supervisor was found, so nothing was signalled.` and exits 0, and a run
  whose scratch state directory records a stand-in process as the last
  started Supervisor sends that process SIGTERM, prints which process it
  signalled and exits 0; `supervisor.py stop-run --help` still names its
  argument `id`.

## Repository

~/harness/agent-harness

## Scope

1. In `main()` of `harness/supervisor/supervisor.py`, the parser of the
   command `stop-run` is held by the local name `stop_run`, so that the
   command `stop` calls the module function `stop(directory)`. Nothing else
   in the file changes.

## Verification

- Test: From the lane's worktree, `python3 harness/supervisor/supervisor.py
  stop`, with `--state-dir` naming an empty scratch directory, prints
  `No Supervisor was found, so nothing was signalled.` and exits 0.
- Test: From the lane's worktree, `supervisor.py stop`, with `--state-dir`
  naming a scratch directory whose registry records, as the last entry of
  `starts`, the pid and the `precise_start` of a process the test started,
  ends that process by SIGTERM, prints that it sent SIGTERM to that pid, and
  exits 0.
- Test: From the lane's worktree, `supervisor.py stop-run --help`, with
  `--state-dir` naming a scratch directory, exits 0 and names the
  positional argument `id`.
- Test: The repository's common check, `.agent-harness-check`, passes.

## Preconditions

## Narrow path

### N1
- change: In `main()` of `harness/supervisor/supervisor.py`, the two lines
  `stop = commands.add_parser('stop-run')` and `stop.add_argument('id')`
  become `stop_run = commands.add_parser('stop-run')` and
  `stop_run.add_argument('id')`; nothing else in the file changes.
- reason: A local name of `main()` is renamed in the two lines that use it,
  so that the name `stop` there means the module function again; the
  parser's command name, its argument and every other line stay as they
  are. It was measured on a copy of main: `stop` with no Supervisor exits 0
  instead of raising TypeError, and `stop` signals a recorded stand-in
  process. Until it lands, the first step of `/main restart` fails. The
  script refuses, changing nothing, unless the file holds the two lines
  exactly once, and the common check runs over the change.
- script: _dev/explore/supervisor-stop/n1_stop_run_parser.py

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

- A check in the common check that finds a call of a name bound to another
  kind of object, as pyright's call-argument check found this one.
- Stopping the Supervisor that runs on this machine.

## Execution notes

- The Scope item was already in the lane's tree when the worker began: commit
  648388882 (narrow path N1) holds `stop_run = commands.add_parser('stop-run')`
  and `stop_run.add_argument('id')` in `main()`, and the file has no other
  change. The worker made no change to `supervisor.py`.
- Measured in the lane's worktree: `stop` on an empty scratch state directory
  prints `No Supervisor was found, so nothing was signalled.` and exits 0; `stop`
  on a scratch registry whose last `starts` entry holds a started `sleep`
  process's pid and `precise_start` ends that process by SIGTERM (status 143),
  prints `Sent SIGTERM to the Supervisor, process 30239 started
  1797511721.218317.` and exits 0; `stop-run --help` exits 0 and names `id`;
  `.agent-harness-check` exits 0 (53 tests passed).
- `_dev/explore/supervisor-stop/n1_stop_run_parser.py`, named by the narrow
  path, is not in the lane's tree; nothing needed it.
