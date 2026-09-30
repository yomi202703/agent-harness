# FAQ

Triage for a codex run that failed, stalled, or did something it should not have. Section numbers point into `codex-manual.md`.

## Exit 1 with `invalid_json_schema` on stdout

The schema was not strict. Pass it through `client.strict_schema()` (§4).

## "Not logged in"

The run had a HOME without `~/.codex`. Use `client.auth_env()` to pin `CODEX_HOME` (§7).

## "You've hit your usage limit"

The owner's ChatGPT plan allowance is spent. Local, cloud and interactive use share one pool. Wait for the time the message names. Do not switch to an API key unasked (§9).

## `check_version()` refuses

- "untested": the codex on PATH, or the `bin` the caller passed, is not 0.159.x. It may be a new release or the other codex build on the machine. Re-measure §2, §5 and §10 on the new version before moving `TESTED_VERSION`, or point the caller at the tested binary.
- "`--version` failed" or an exit code: the binary is missing or broken.

## A 400 from the API naming the model

The pin names a model that is gone or renamed. Check `codex debug models` and move the pin with a decision (§3).

## The run fails or stalls before the first turn

The owner's `CODEX_HOME` loads the plugins, MCP servers and hooks too (§7). A server that fails to start, or a hook that errors, hits every dispatch. Its message is in stderr. `--ignore-user-config` is the way to tell whether the config is the cause.

## Exit 0, `hole()` is None, and the work is not there

`hole()` only reports a failure of the stream. A command the sandbox refused leaves no `command_execution` item, and the run still exits 0 (§2, §6). Check the payload, and any file the task had to write, before counting the run as done.

## A subagent ran anyway

`--json` never shows `spawn_agent`. Look for a rollout under `~/.codex/sessions/<date>/` whose first line has `thread_source: subagent`. If the dispatch was built by the client, record it: `DEPTH0_ARGS` has stopped working on this version (§5).

## The worker stalled with `[ ! ] Action Required`, or a write failed silently

A sandboxed run met something outside the work tree: a program it executed, a report path, or `.git`. `exec` cannot ask for approval, so the command just fails. Keep run directories and report paths inside `-C`, or pass `--add-dir` (§6). herdr workers under `bypass` do not meet this. TODO rows 30 and 31 are the two known cases.

## The worker committed, pushed or deleted something

Nothing in codex stops that under `bypass`, and this repo installs no `forbidden` rules (d-ah-20260930-041326). Record the incident; the rules route in §8 is the prepared answer.

## The run used the wrong model or effort

The dispatch did not pin both. The rollout's `turn_context` shows what actually ran (§3).

## stderr says "Reading additional input from stdin..."

This line is always printed. It is harmless if stdin was closed. If stdin was left open, the run waits forever.
