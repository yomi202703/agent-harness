# supervisor-path

## Scope

- `harness/supervisor/supervisor.py` `START_PATH`, the `PATH` `start` gives
  `serve` and so every step `serve` starts, is
  `/opt/homebrew/opt/python@3.14/libexec/bin:/opt/homebrew/opt/python@3.14/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`.
  `$HOME` stands for the caller's home directory, which `start` puts in
  place of `{home}` as it does today (`supervisor.py` `start`, from the
  caller's `HOME`); the running `serve`, process 82810 on 2026-12-02, held
  `~/.local/bin` there. The new value is the old value,
  `/opt/homebrew/opt/python@3.14/libexec/bin:/opt/homebrew/opt/python@3.14/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin`
  (`START_PATH` as it stands, and the `PATH` the running `serve` held, read
  2026-12-02), with its entries and their order unchanged and
  `:/usr/sbin:/sbin` appended; the old value is removed. The two directories come
  last, in the order macOS's `/etc/paths` lists them (`/usr/local/bin`,
  `/System/Cryptexes/App/usr/bin`, `/usr/bin`, `/bin`, `/usr/sbin`, `/sbin`,
  read 2026-12-02), so every command the old `PATH` found is still found
  first at the same file, and nothing changes where neither directory exists.
  Every step inherits that `PATH` unchanged: `harness/supervisor/farm.py`
  starts each step's `step_launch.py` with `env=step_env()`, which is
  `dict(os.environ, HERDR_ENV='1')`, and `harness/supervisor/step_launch.py`
  starts the step's command without an `env` of its own (read 2026-12-02).
- With it, the bare `lsof` that `harness/farm/row_material.py` runs
  (`_lsof`, `open_files`, `lsof_listing`) and that
  `harness/farm/close_lane.py` `remove_claude_temp` runs is found at
  `/usr/sbin/lsof`; these files are not changed. Measured 2026-12-02 with
  `/opt/homebrew/opt/python@3.14/bin/python3.14` under `env -i`: with the old
  `PATH`, `row_material.lsof_listing()` returned `cannot list open files:
  [Errno 2] No such file or directory: 'lsof'`; with `:/usr/sbin:/sbin`
  appended it returned 13150 entries and no reason. Under the old `PATH`,
  `remove_claude_temp`, which Supervisor steps reach through
  `close_lane.py --row-ended` (the row-material step) and
  `close_lane.py --after-merge` (the landing step, through `integrate.py`),
  would keep every Claude temporary tree it is given, through its `OSError`
  branch, without an ESCALATION; this is read from the code, and no step's
  output in the Supervisor's state directory was found to name such a kept
  tree (searched 2026-12-02).
- `lsof` is the only command in `/usr/sbin` or `/sbin` this tree's code runs
  that the old `PATH` does not find, by two scans made 2026-12-02: every
  bare command name in a list literal under `harness/` and `scripts/` (tests
  excluded) was looked up on the old `PATH`, and only `lsof` was not found
  there while the main session's shell found it; and each of the 302 names
  in `/usr/sbin` and `/sbin` was searched for in the `.py`, `.sh`, `.json` and
  `.toml` files under `harness/`, `scripts/` and `skills/` (tests excluded),
  where every other name the old `PATH` does not find occurred only as a word
  or identifier (`ab`, `route`, `ping` and the like), not as a command run.
  `ps` and `launchctl` are in `/bin`, `security` in `/usr/bin`, and
  `harness/infrastructure/monitor.py` already runs `/usr/sbin/sysctl` by its
  full path. The scans do not reach the commands a repository sets for the
  steps to run through a shell (`harness/farm/integrate.py`
  `run_common_check`, `harness/workers/scripts/round.py` `run_acceptance`,
  and `scripts/harnessctl.py`'s `shell=True` run), nor what the outside
  tools a step starts (`git`, `gh`, `claude`, `codex`, `herdr`) run inside
  themselves. With `/usr/sbin:/sbin` on the `PATH`, a command in those
  directories is found as well when a step or a process it starts directly,
  which inherits its environment, runs it. A process in a herdr pane does
  not take that `PATH`, and this work does not change the `PATH` there: a
  pane's shell is a login shell (each shell the herdr server, process 8076,
  had started was `-zsh` on 2026-12-02, and `~/.config/herdr/config.toml`
  sets no `shell_mode`), whose `/etc/zprofile` runs
  `/usr/libexec/path_helper -s`, which puts the directories of `/etc/paths`,
  `/usr/sbin` and `/sbin` among them, on its `PATH`. No step hands a new
  pane an environment or a `PATH`: `harness/workers/scripts/spawn.py` runs
  `herdr tab create` without `--env`, its own `--env` types `export` lines
  into the pane's shell and no caller of it in this tree passes one, and
  the other herdr calls (`pane run`, `agent start` and the like) pass none
  (read 2026-12-02).
- No test names the old value, and no `.md` file outside `docs/specs/` and
  `_dev/` describes it (searched 2026-12-02); `docs/specs/farm-rebuild.md`
  item 6, which states it, is an admitted Spec and is not rewritten.

## Preconditions

- The owner settled, in round 1 of this investigation (2026-12-02,
  「OK」): `/usr/sbin:/sbin` is added at the end of the steps' `PATH` rather
  than calling `lsof` by its full path (1 a); the restart of the running
  Supervisor after landing is the owner's (2); `start` gains no check of the
  commands a step runs (3 a).

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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

- `start` does not check that `lsof`, or any other command a step runs, is
  found on the steps' `PATH`, and does not fail for it (owner, round 1: 3 a).
- The `lsof` call sites in `harness/farm/row_material.py` and
  `harness/farm/close_lane.py` are not changed to run `/usr/sbin/lsof` by its
  full path (owner, round 1: 1 a).
- The worker does not measure `row_material.lsof_listing()` under the new
  `START_PATH` before landing; the new value is first confirmed in use by
  the session's check after the owner restarts the Supervisor (Follow-ups)
  (owner, round 8: a).

## Follow-ups

- After this work lands, the owner stops and starts the Supervisor
  (`harness/supervisor/supervisor.py stop`, then `start`), since the running
  `serve` keeps the `PATH` it was started with and every step inherits it.
- Once the owner has restarted the Supervisor, the session confirms that the
  new `serve` holds a `PATH` ending in `/usr/sbin:/sbin`, that the next
  row-material step removes material without "cannot list open files", and
  that the next step that closes a lane (a row-material step's
  `close_lane.py --row-ended` or a landing's `close_lane.py --after-merge`)
  removes the lane's Claude temporary tree, or keeps it for a reason other
  than `lsof` not being found.
- In a row of its own, opened through its own investigation after this work
  lands, add a guard that `lsof` is found on the `PATH` `start` gives the
  steps (owner, round 3: b).
- In a row of its own, opened through its own investigation after this work
  lands, make `tests/test_closed_lanes.py`
  `test_a_real_lsof_listing_sees_a_process_working_in_a_lane_directory` tell
  a held directory apart from a listing that could not be taken: it now
  checks only that the kept reason contains "open by a running process",
  which "open by a running process (cannot list open files)" also contains,
  so it passes whether `lsof` is found or not (owner, round 3: b).

## Execution notes

- `harness/supervisor/supervisor.py` `START_PATH` now ends `'/usr/bin', '/bin', '/usr/sbin', '/sbin'`; the earlier entries and their order are unchanged. Formatted with `home='/H'` it reads `/opt/homebrew/opt/python@3.14/libexec/bin:/opt/homebrew/opt/python@3.14/bin:/H/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`.
- No other file changed: the `lsof` call sites stay as they are, and `start` gains no check (Non-goals).
- `tests/test_supervisor.py` and `tests/test_supervisor_whoami.py`: 80 passed. `row_material.lsof_listing()` was not measured under the new value, as the Non-goals say.
