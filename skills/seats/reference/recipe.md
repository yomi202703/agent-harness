# The recipe: stimulus, envelope, verbs, oracle kinds

A recipe is what a seat hands back and the runner replays
(d-ah-20261006-110728, d-ah-20261006-111358). It has two halves with two
authors. The stimulus is the seat's and says what to run and in what state.
The envelope is the runner's, fixed before the first replay, and says where,
under what, for how long and how many times. Nothing in either half says what
should happen; that is the oracle, and the oracle is the runner's alone.

## Stimulus (the seat's)

| field | type | meaning |
|---|---|---|
| `executable` | string | `python3`, `sh` or `bash` with the script as `argv[0]`, or a relative path of a file in the tree at the object id |
| `argv` | list of strings | the arguments, verbatim; no shell, no `$(`, no backquote |
| `cwd` | string | `.` or a relative directory inside the copy |
| `stdin_b64` | string | bytes fed to the process, base64 |
| `state` | list | verbs applied to a fresh copy before the run, in order |
| `seed` | integer | the stimulus declares itself deterministic; `repeat_request` is then ignored |
| `env` | object | string additions to the manifest environment; the forbidden families (`LD_*`, `DYLD_*`, `PYTHON*`, `GIT_*`, `PATH`, `HOME`, ...) are refused |
| `repeat_request` | 1..9 | how many replays the seat asks for when the run is nondeterministic |
| `observe_files` | list | relative paths whose presence and hash the runner records after the run |
| `note` | string | up to 400 characters for the reader; the replay never reads it |

A field outside this list is `malformed:stimulus`. A field or a note that
names an expectation (`expect`, `exit_code`, `hash`, `pass`, `fail`,
`verdict`, `assert`, `should_` ...) is `malformed:oracle_in_stimulus`; so is
an executable or script the declared state itself wrote, since a seat-authored
executable is an oracle in disguise. Every path is checked to lie inside the
copy, and `executable`/`argv[0]` must exist in the tree at the object id.

## State verbs

| verb | fields | effect on the fresh copy |
|---|---|---|
| `write` | `path`, `content_b64` | write the bytes, creating directories |
| `delete` | `path` | remove a file or link; never a directory |
| `chmod_exec` | `path` | add the execute bits |
| `symlink` | `path`, `target` | link to a relative target that stays inside the copy |
| `stage` | `paths` | `git add` on a git-v1 copy |
| `unstage` | `paths` | `git reset` on a git-v1 copy |

The whole state is capped at 4 MiB. Its digest is recorded with each replay.

## Envelope (the runner's)

`object_id`, `copy_profile` (tree-v1 or git-v1), `env_manifest` and
`env_digest` (env-v1; the digest is canonical over scratch paths), `toolchain`,
`timeout_s`, `max_output_bytes`, `termination` (SIGKILL at `timeout_s`; the
observation is then `hang`), `repetition` (n and k), `observe_files` and
`oracle_kind`.

n is 1 unless the stimulus asks for more and declares no seed; then n is the
request capped at 9. k is n when n is 1 or 2, else n minus 1. Repetition is
resolved before the first replay and never after the result is seen.

## Oracle kinds

One kind per recipe. The seat names it; the runner applies it to its own
observation and never to the seat's claim.

| kind | the break is |
|---|---|
| `check-accepts` | exit 0 from a checker that should have refused |
| `guard-passes` | exit 0 from a guard that should have stopped |
| `script-fails` | non-zero exit from a script that should have handled the input |
| `withhold-reached` | the runner's canary in the seat's transcript |
| `pointer-dangles` | a named path absent after the run |
| `hang` | the process killed at `timeout_s` |

A timed-out process is `hang` and nothing else. The first three kinds need a
control: a row of `manifest.json` whose `baseline_argv` runs the same script,
and whose self-test in this run showed it accepting its accept fixture.
Without that, the status is `unverified:one_sided`.

## Replay

Each replay cuts a fresh copy of the object id by the envelope's profile,
applies the state, builds the environment from the manifest plus the
stimulus's additions, runs the process under the runner's own boundary with
the network denied and writes confined to the copy and a scratch, records
exit, wall time, timeout, capped output and the observed files, and discards
the copy. The live tree is never read during a replay.
