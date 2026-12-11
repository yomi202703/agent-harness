# herdr-socket

## Aim

`supervisor.py start` gives the Supervisor it starts herdr's socket path
whether or not its caller gives one (owner, 2026-12-11, relayed from
investigation native-window of kotodane: 「どちらでも使えるようにする、が正しいかな」,
then 「ok」). A Supervisor started from a process that only has launchd's
environment, such as kotodane opened from Finder, is then subscribed to
herdr's agent status while herdr runs, instead of faulting with
`HERDR_SOCKET_PATH not configured`.

## Scope

- When the caller's environment holds `HERDR_SOCKET_PATH`, `start` passes
  that value on to `serve` unchanged and does not ask herdr, as it does
  today.
- When the caller's environment holds none, `start` asks herdr where its
  socket is with `herdr status server --json` and passes the `socket` field
  of the answer on to `serve` as `HERDR_SOCKET_PATH`. herdr names its
  socket in that answer whether or not its server runs (measured
  2026-12-12 with herdr 0.9.0: `running` true or false, `socket` present
  in both), and the herdr command answers by herdr's own resolution
  (`--session`, then `HERDR_SOCKET_PATH`, then `HERDR_SESSION`, then the
  default session socket, per herdr's socket-api documentation). herdr
  0.9.0 puts the default session socket at `herdr/herdr.sock` under
  `XDG_CONFIG_HOME` when that is set, else under `$HOME/.config`, and a
  `HERDR_SESSION` socket in `sessions/` beside it, in a directory named
  for the session;
  `HERDR_CONFIG_DIR` does not move it (measured 2026-12-12 with
  `herdr status server --json`). herdr's
  documentation does not describe the `--json` answer of `status server`
  (its CLI reference and socket-api page, read 2026-12-12 at 0.9.5), so
  the answer's shape is what was measured, not a documented interface.
- The fallback asks herdr rather than writing herdr's default socket path
  into `start`, and only `start` changes (owner, 2026-12-12).
- `HERDR_BIN_PATH` joins `START_ENV`, so `serve` gets it from `start`'s
  caller when the caller has it (owner, 2026-12-12). Today `serve`'s
  `herdr_call` (snapshot and wake) never sees the caller's
  `HERDR_BIN_PATH` and runs `herdr` on `START_PATH`. herdr's own panes set
  `HERDR_BIN_PATH` to the herdr that runs them.
- `start` finds herdr the way `serve`'s `herdr_call` then does:
  `HERDR_BIN_PATH` from the caller's environment, else `herdr` on
  `START_PATH`. `start` and the Supervisor it starts so ask the same herdr
  command, and the socket `start` passes on is the one that command
  resolves for the snapshot.
- When herdr cannot be asked (no herdr command, a non-zero exit, an answer
  that is not JSON or holds no `socket` string, or no answer within the
  time `herdr_call` allows), `start` passes no `HERDR_SOCKET_PATH`, still
  starts the Supervisor, and says why in its output.
- `start`'s output line for `HERDR_SOCKET_PATH` names where the value came
  from: the calling environment, or herdr's answer, or why there is none.
- Only `start` changes. `serve`, started directly, still reads
  `HERDR_SOCKET_PATH` only from its own environment, so the tests that
  start `serve` without it stay off the owner's herdr.

## Verification

- Test: End to end where it can be: the work is started from where it is
  started in use and runs for real as far as can be undone, and the item
  says what is seen.
  - `supervisor.py start`, run with a state directory and a `HOME` of the
    test's own, an environment holding no `HERDR_SOCKET_PATH`, and
    `HERDR_BIN_PATH` naming a stand-in herdr that answers
    `status server --json` with a socket path in the test's own storage:
    the started `serve` process's environment (as `ps eww` shows it) holds
    that path as `HERDR_SOCKET_PATH` and the stand-in as `HERDR_BIN_PATH`,
    and `start`'s output names the path as herdr's answer.
  - The same with `HERDR_SOCKET_PATH` in the calling environment: `serve`
    holds the caller's value, the stand-in herdr records no
    `status server` call, and the output names the calling environment.
  - The same with a stand-in herdr that exits non-zero: `start` exits 0,
    `serve` holds no `HERDR_SOCKET_PATH`, and the output says why.
  - No test starts a Supervisor against the owner's running herdr (owner,
    2026-12-12). Every test that runs `start` has a stand-in herdr that
    both `start` and the Supervisor it starts call: named in
    `HERDR_BIN_PATH`, or placed in `.local/bin` under the test's own `HOME`
    with any inherited `HERDR_BIN_PATH` removed. It sets `HOME` and
    `XDG_CONFIG_HOME` to the test's own storage and removes
    `HERDR_SESSION`, so a herdr that resolves its default socket finds no
    running server. The two tests that run `start` today change so:
    - `tests/test_main_skill.py` (the test of `scripts/main restart`, which
      keeps its stand-in at `$HOME/.local/bin/herdr` and already sets
      `XDG_CONFIG_HOME` to its own storage) adds `HERDR_BIN_PATH` and
      `HERDR_SESSION` to the variables it removes.
    - `tests/test_agent_host_environment.py`
      (`test_supervisor_start_runs_serve_on_the_environment_this_trees_requirements_file_names`)
      names a stand-in herdr in `HERDR_BIN_PATH` and removes
      `HERDR_SESSION` and `XDG_CONFIG_HOME`.
  - The herdr installed on this machine, asked `status server --json`
    with no `HERDR_SOCKET_PATH`, answers with JSON holding a `socket`
    string (owner, 2026-12-12). This only reads herdr and starts no
    Supervisor; it turns red when a herdr update changes that answer.
- Test: A property where one can be stated: a rule that holds for every
  input of a kind, checked over many reproducibly generated inputs, with a
  result that depends neither on chance nor on how fast the test runs.
  - Over generated pairs of a calling environment (with or without
    `HERDR_SOCKET_PATH`) and a herdr answer (running, not running, non-zero
    exit, text that is not JSON, JSON without a `socket` string), the
    environment `start` builds for `serve` holds the caller's value when
    the caller gives one, else herdr's `socket` when herdr answers with
    one, else no `HERDR_SOCKET_PATH`; it holds the caller's
    `HERDR_BIN_PATH` exactly when the caller has one; and every other name
    in it is what it is today.
- Test: Mutation testing where a wrong result would not be tolerated:
  the code the work changes is altered on purpose, one small change at a
  time, and the item says which alterations no test noticed. Only the
  fast tests that reach the changed code run, one run at a time, never a
  test that drives a browser.
  - The code in `start` that chooses `serve`'s `HERDR_SOCKET_PATH` (the
    caller's value, herdr's answer, or none), reads herdr's answer, finds
    the herdr command, and the `HERDR_BIN_PATH` entry of `START_ENV`, is
    altered one small change at a time, since a wrong choice there points
    the Supervisor at another herdr or at none. The property test and the
    fast tests of `start` that reach that code run against each
    alteration; the item says which alterations no test noticed.

## Preconditions

- herdr's `status server --json` answers with a `socket` field on this
  machine (measured 2026-12-12, herdr 0.9.0, both with herdr's server
  running and with a `HOME` under which none runs). This shape is not in
  herdr's documentation.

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

- `serve` finding herdr's socket by itself when started without `start`.
- Restarting the live Supervisor so that it takes up the change.
- A Supervisor following herdr when herdr's socket moves after `start`.
- What kotodane's native-window Spec says a Supervisor faults on when herdr
  does not run.

## Follow-ups

## Execution notes

2026-12-12, lane 2b1465bc-1.

- Implemented in `harness/supervisor/supervisor.py` (`serve_environment`,
  `herdr_socket`, `herdr_command`, `START_ENV`). No premise of this Spec
  turned out wrong.
- `start` runs the herdr command with the caller's whole environment, so that
  herdr's resolution sees the caller's `HERDR_SESSION` and `XDG_CONFIG_HOME`,
  with `PATH` set to `START_PATH` and `/` as the directory, so that it finds
  the command `serve` will find. `serve` itself still gets neither variable.
- Measured: from an environment holding only `HOME`, `USER` and a system
  `PATH`, the environment `start` builds holds
  `~/.config/herdr/herdr.sock`, named as herdr's answer. This read
  herdr and started no Supervisor.
- Tests: `tests/test_herdr_socket.py` holds the three end-to-end cases, the
  check of the installed herdr and the property (600 seeded inputs, which also
  cover a missing command, no answer in time and output that is not text).
- Mutation testing: 38 single alterations, run against the property and the
  five tests that run `start` for real; 34 were noticed. Not noticed:
  - the herdr call's `stdin=subprocess.DEVNULL` removed;
  - the quoted stderr cut at 301 characters instead of 300;
  - the caller's value looked for in `os.environ` instead of the built
    environment, which behaves the same, as `START_ENV` holds the name;
  - an empty `socket` string from herdr treated as none (the code passes it
    on, and this Spec does not say which is right).
