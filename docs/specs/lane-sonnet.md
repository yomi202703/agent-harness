# A lane's Claude writer starts on Sonnet 5.5 at effort high

## Scope

Completion condition: a lane round whose writer is a Claude worker starts
that writer on `claude-sonnet-5-5` at effort high, and its reviewer keeps
running on Opus. A Claude worker's session is launched by the first
`deliver.py` with `claude`, the `agent_argv` its spawn ledger entry records,
and its brief line (`harness/workers/scripts/deliver.py`). In the lane, the
condition shows as the writer's entry holding `--model claude-sonnet-5-5
--effort high` in `agent_argv` with `model` `claude-sonnet-5-5` and `effort`
`high`, and the reviewer's entry holding neither word in `agent_argv` and
null `model` and `effort`, as today; the reviewer's Opus comes from the
owner's Claude settings (Preconditions), and the transcripts that show it are
read in Follow-ups.

Today `harness/workers/scripts/round.py` `spawn_worker` calls `spawn.py` with
`--kind` and no `--model` or `--effort` for the writer and the reviewer alike,
so both run the Claude CLI's default, which on this machine is Opus
(`~/.claude/settings.json` holds `"model": "opus"` and, in `modelSettings`,
`"claude-opus-5-5": {"effortLevel": "high"}`).
`harness/workers/scripts/flags.py` `args_for` refuses an effort for a Claude
worker with `ValueError("effort")`, which `spawn.py` reports as
`effort_unsupported`.

Finished:

1. `round.py` `spawn_worker` starts the `writer` role, when the kind it
   starts is `claude`, with `--model claude-sonnet-5-5 --effort high` passed
   to `spawn.py`. This holds for the loop round 1 writer and for the writer of
   the round after a stopped round whose writer had not published its report.
   `round.py` names that model and that effort in one place. The `reviewer`
   role, including the fixing reviewer that runs as a writer in the lane
   worktree, is started as today, with no `--model` and no `--effort`, so it
   runs the CLI's default, Opus. A writer or reviewer started as `codex`
   (a Codex-only repository, or `--writer-kind codex` while
   `_dev/farm/codex-paused` is absent) is started as today, on codex-ops'
   pin.
2. `flags.py` `claude_args` takes an effort and, when given one, adds
   `--effort <level>` to the Claude argv beside `--model`; `args_for` passes a
   Claude worker's effort to it instead of raising `ValueError("effort")`.
   The `effort_unsupported` refusal in `harness/workers/scripts/spawn.py`,
   which only that `ValueError` reached, is removed. The texts that describe
   the old refusal are rewritten to say Claude takes `--model` and
   `--effort`: the module docstring of `spawn.py` ("Claude accepts --model
   and refuses --effort"), and the module docstring and the `claude_args`
   comment of `flags.py` ("Effort is not passed: the flag for it has not been
   measured"). No `.md` file outside `docs/decisions/`, `docs/specs/` and
   `_dev/` describes the old refusal or the lane workers' model.
3. The spawn ledger entry and spawn result of a Claude worker record the
   `model` and `effort` it was started with, as `spawn.py` already records
   `args.model` and `args.effort`; the entry's `agent_argv` holds the
   `--model` and `--effort` words `flags.py` built; and the round record's `writer.model`
   holds `claude-sonnet-5-5` through `round.py`'s existing copy of the
   entry's `model`.

## Preconditions

- The owner chose on 2026-11-26 to run the lane writer on Sonnet 5.5 at
  effort high by default and keep the reviewer on Opus: the trial was asked
  for as 「sonnet5.5 highをlane実行役で走らせてみたい」, and after it
  「既定でlane sonnetにしてみるか.」 and
  「reviewerはもちろんopusの方が良いだろうが。」 (row t-ah-20261126-190805).
- The installed Claude CLI (2.1.332) lists `--effort <level>` (low, medium,
  high, xhigh, max) and `--model <model>`. On 2026-11-26
  `claude -p --model claude-sonnet-5-5 --effort high` ran a lane writer brief
  to one commit with `scripts/check.py` passing.
- An effort given with `--effort` is overridden by a `CLAUDE_CODE_EFFORT_LEVEL`
  environment variable or a level picked in the session
  (code.claude.com/docs/en/model-config). On 2026-11-26 no process on this
  machine, the herdr server included, held `CLAUDE_CODE_EFFORT_LEVEL`, and
  `harness/config/settings.toml` declares the whole `env` table of the Claude
  settings, which holds only `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`. The env that
  `flags.py` gives a Claude worker holds none of it either, and nobody picks a
  level in a lane pane.
- No settings file caps Sonnet 5.5's effort: on 2026-11-26 neither
  `~/.claude/settings.json` nor `~/.claude/settings.local.json` held
  `maxEffortLevel` or `availableModels`, no managed settings directory
  (`/Library/Application Support/ClaudeCode`) existed, and no file of this
  tree names `maxEffortLevel`. The trial session of 2026-11-26 on this
  machine and account (`~/.claude/projects/-Users-ivymee-harness-trial-sonnet-152936/`)
  recorded all 112 of its assistant turns on `claude-sonnet-5-5` at effort
  `high`.
- The reviewer runs Opus at effort high because the owner's
  `~/.claude/settings.json` holds `"model": "opus"` and
  `"modelSettings": {"claude-opus-5-5": {"effortLevel": "high"}}`; those
  keys are the owner's own, which `harness/config/settings.toml` leaves to
  the Claude UI. The Claude reviewers of lane 152936-1, rounds 9 to 12
  (2026-11-20 to 2026-11-22), ran every turn on `claude-opus-5-5` at effort
  `high`, as their transcripts show.
- A skill or subagent with `effort` in its frontmatter runs at that level
  whatever the session was launched with (code.claude.com/docs/en/model-config).
  A Claude lane worker starts no subagent, because `flags.py` denies it the
  `Agent` and `Workflow` tools, and on 2026-11-26 no skill or command under
  this tree, `~/.claude/` or an enabled plugin set `effort` or `model` in its
  frontmatter.
- On 2026-11-26 neither `~/.claude/settings.json` nor
  `~/.claude/settings.local.json` held `fallbackModel`, and no file of this
  tree names it, so a writer whose model is unavailable is not moved to
  another model: the CLI retries the same model and shows the error, which
  ends the turn.
- The owner's `~/.claude/settings.json` holds `"switchModelsOnFlag": false`,
  so the CLI does not move a cybersecurity-flagged Sonnet 5.5 request to
  Sonnet 5 on its own; it pauses at the pane for a choice. A biology-flagged
  Sonnet 5.5 request, which has no fallback model, ends with the refusal and
  no pause (code.claude.com/docs/en/model-config). Either way the writer
  stays on `claude-sonnet-5-5`.
- `harness/workers/scripts/wait_any.py` stops a round whose worker's pane
  herdr reports `blocked` as `worker_blocked`, and records a worker whose
  pane has settled idle past the grace period without its report as `died`,
  whatever the cause. A writer stopped by an unavailable model or a flagged
  request is handled so, as any Claude lane worker is today.

## Follow-ups

- Once this work is on main, read the transcripts under `~/.claude/projects/`
  of the writer and the reviewer of the first lane round started with a
  Claude writer, and confirm that every assistant turn of the writer names
  `claude-sonnet-5-5` in `message.model` and `high` in `effort`, and every
  turn of the reviewer names an Opus model.

## Non-goals

- The reviewer, the outside checks (`outside_check.py`), the investigate
  agent and the bare check keep their models and efforts. The reviewer's
  model and effort keep following the owner's Claude settings; this work does
  not pin them.
- `spawn.py` neither sets nor clears `CLAUDE_CODE_EFFORT_LEVEL`.
- The writer's argv carries no `--fallback-model`.
- A writer started after a stopped round is started on `claude-sonnet-5-5`
  at effort high like any other writer; nothing moves a writer to Opus or to
  another model because an earlier writer stopped.
- How the CLI handles a request its classifier flags is not changed, and no
  Claude setting is changed.
- The round record gains no `effort` field.
- No option, flag or per-lane setting chooses the writer's model or effort.
- `flags.py` and `spawn.py` do not check a Claude effort word against the
  CLI's levels; they pass the word given to `--effort` as given.
- Nothing measures or compares how lanes with a Sonnet writer go against
  lanes with an Opus writer (owner, 2026-11-26, asked whether to: leave it
  out).
- The Codex model and effort pin of codex-ops is not changed.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.
