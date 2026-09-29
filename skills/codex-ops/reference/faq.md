# FAQ

Triage for a codex run that failed, stalled, or did something it should not have. Section numbers point into `codex-manual.md`.

## Exit 1 with `invalid_json_schema` on stdout

The schema was not strict. Pass it through `client.strict_schema()` (§4).

## "Not logged in"

The run had a HOME without `~/.codex`. Use `client.auth_env()` to pin `CODEX_HOME` (§7).

## "You've hit your usage limit"

The owner's ChatGPT plan allowance is spent. Local, cloud and interactive use share one pool. Wait for the time the message names. Do not switch to an API key unasked (§9).

## `depth0_catalog()` refuses

- "not in the catalogue": the pinned model is gone or renamed. Check `codex debug models` and move the pin with a decision.
- "unverified on this catalogue format": no model carries `multi_agent_version` any more. The depth-0 route has to be re-measured before any dispatch (§5).
- "`codex debug models` failed": the binary is missing or broken.

## A subagent ran anyway

`--json` never shows `spawn_agent`. Look for a rollout under `~/.codex/sessions/<date>/` whose first line has `thread_source: subagent`. If the dispatch was built by the client, record it: the depth-0 route has stopped working (§5).

## The worker stalled with `[ ! ] Action Required`, or a write failed silently

A sandboxed run met something outside the work tree: a program it executed, a report path, or `.git`. `exec` cannot ask for approval, so the command just fails. Keep run directories and report paths inside `-C`, or pass `--add-dir` (§6). herdr workers under `bypass` do not meet this. TODO rows 30 and 31 are the two known cases.

## The worker committed, pushed or deleted something

Nothing in codex stops that under `bypass`, and this repo installs no `forbidden` rules (d-ah-20260930-041326). Record the incident; the rules route in §8 is the prepared answer.

## The run used the wrong model or effort

The dispatch did not pin both. The rollout's `turn_context` shows what actually ran (§3).

## stderr says "Reading additional input from stdin..."

This line is always printed. It is harmless if stdin was closed. If stdin was left open, the run waits forever.
