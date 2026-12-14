# inv-model

## Aim

The owner names the model an investigate agent runs on when the
investigation is started, for that investigation alone, without changing
`harness/config/models.toml` and without a landing on main. On 2026-12-14 the
owner wanted an investigation run on `gpt-6.3-astra` (「ちょっと、負荷を下げる
ための工夫を分析するideaを立てようかな gpt6.3astraで」) and, told that no start
takes a model, 「あらま。それはまあ困るわね。model選べないんかい！」.

This changes d-ah-20261203-003916 in part: it rejected "a per-repository
override or a command-line option" because the owner wanted every model
chosen by name and no room for an AI to pick one. What this work adds is a
choice named by the owner for one investigation; the role's file stays the
default and the only choice of every other role. The decision this work
records carries `- supersedes: d-ah-20261203-003916 partial`, saying that an
investigation's start takes a model and effort the owner names, where that
unit rejected a command-line option (owner, 2026-12-14: 「全部おすすめでOK」).

## Scope

Completion condition: an investigation started with a model the owner named
runs its investigate agent on that model, and one started without runs as
today.

1. `scripts/investigate.py start` takes `--model MODEL` and `--effort
   EFFORT`, each optional. With neither, the choice is the `[investigate]`
   table of `models.toml` as committed on main, as today. With `--model`,
   the provider is the one whose list the Supervisor holds offers MODEL; a
   MODEL that no provider's list offers, or that more than one offers, is
   refused, naming the lists. The effort is EFFORT when given, and
   otherwise the `[investigate]` table's effort (owner, 2026-12-14:
   「全部おすすめでOK」, over requiring the effort at every start). The choice so made is
   checked by `providers.check_offered` as today's is, and refused the same
   way. `--effort` without `--model` takes the `[investigate]` table's
   provider and model.
2. `scripts/main inv NAME [WORDS]` passes `--model` and `--effort` found in
   WORDS to `investigate.py start`; no other word of WORDS is read, as
   today. `--model` or `--effort` given twice, given with no value, or
   given an empty value is refused, never resolved to one of the values. It checks the choice those words make, as item 1 checks it,
   before it records a `summary:` idea row, so a refused model or effort
   leaves no idea row (owner, 2026-12-14: 「ok」, to the bare check's
   finding that `word_inv` records the row before `start` runs).
3. The skill `main` says that the main session passes `--model` only with a
   model the owner named for that investigation in the conversation, and
   `--effort` only with an effort the owner named, and never on its own
   judgment; it writes the model's id as the Supervisor's list prints it
   (`harness/workers/scripts/providers.py`), and when the owner's words
   match no id or more than one, it asks the owner.
4. The investigation's `status.json` holds the provider, model and effort it
   was started with, as today.
5. A spin-off started by `/inv split NEW` from an investigation runs on the
   provider, model and effort the parent's `status.json` holds, checked by
   `providers.check_offered` and refused the same way; a parent whose
   `status.json` holds no complete choice is refused, naming what it lacks
   (owner, 2026-12-14: 「全部おすすめでOK」, over the `[investigate]` table).
6. The bare check of `/inv discussed` stays on the `bare` role, whatever
   model the investigation runs on.
7. A Codex investigate agent's write guard blocks when it fails (owner,
   2026-12-14: 「ok」, with the sandbox left out):
   - `harness/agent_host/guards.py` `codex_hooks`, given an investigation,
     sets `onFailure` `block` on each `spec-guard` hook it returns, so a
     hook that exits with a code other than 0 or 2, times out or prints
     malformed output blocks the tool, and sets its `timeout` to 30 s where
     `harness/config/codex-hooks.json` gives 5 s, so that a slow run on a
     loaded machine does not block the agent's own writes (owner,
     2026-12-14: 「ok.」). Other Codex sessions' hooks are not changed. A
     write so blocked reaches the agent as a blocked tool call it can
     repeat.
   - `harness/hooks/spec_guard.py`, run with `--codex` and an
     investigation, exits 2 with a reason on standard error when it cannot
     read its input, where it exits 0 today.

## Verification

- Test: `/main inv` with `--model gpt-6.3-astra` starts an investigation
  whose pane runs Codex on `gpt-6.3-astra` at the `[investigate]` effort, its
  `status.json` names `codex`, `gpt-6.3-astra` and that effort, and the
  agent receives its brief and answers in its tab. The tool definitions its
  rollout records hold no `spawn_agent`.
- Test: in that tab, the agent's Bash and `apply_patch` writes to its own
  `_dev/explore/NAME/` succeed, and its Bash and `apply_patch` writes to a
  file of the main checkout outside it are blocked and the file is
  unchanged.
- Test: under `codex exec` on the version the Supervisor lists, with the
  investigate agent's hook arguments, a `spec-guard` hook replaced by one
  that exits 1, one that outlives its timeout and one that prints malformed
  output each leave a harmless write it was asked to make undone, and the
  real `spec-guard` given unreadable input blocks it; each case is judged
  from the run's events and the file, not from the run's end.
- Test: `--effort` alone starts on the `[investigate]` table's provider and
  model at that effort; `--model` and `--effort` together start on both;
  `--model` or `--effort` given twice is refused.
- Test: `$inv split` from an investigation whose `status.json` lacks its
  model, or names a model its provider no longer offers, is refused, naming
  why, and makes nothing.
- Test: `/inv discussed` in the tab of the investigation on `gpt-6.3-astra`
  starts a bare check on the `bare` role's provider, model and effort.
- Test: `/main inv` with no model starts one on the `[investigate]` table's
  choice, as today.
- Test: `$inv split` in the tab of the investigation started on
  `gpt-6.3-astra` starts a spin-off whose pane runs Codex on `gpt-6.3-astra`
  at the parent's effort.
- Test: a model no provider offers, and an effort the named model does not
  offer, are refused before anything of the investigation is made: no
  `_dev/explore/NAME/`, branch or idea row.

## Preconditions

- On 2026-12-14 `providers.py` printed, from the Supervisor's lists, Claude
  2.1.346 offering only `claude-` models and Codex 0.177.4 offering only
  `gpt-` models, `gpt-6.3-astra` at low, medium, high, xhigh, max, ultra and
  persistent: no model was in both lists.
- On 2026-12-14 `providers.py try codex gpt-6.3-astra high` printed
  `"status": "recorded", "matches": true`, with model `gpt-6.3-astra`, effort
  `high` and speed `default`, on version 0.177.4, in 6 s.
- On 2026-12-14 `providers.codex_worker_args("gpt-6.3-astra", "high",
  profile="investigate", ...)` built the guarded arguments of a Codex
  investigate agent without refusal; they hold `agents.enabled=false` and
  disable `multi_agent` and `multi_agent_v2`.
- On 2026-12-14 `codex debug models` listed `gpt-6.3-astra` with
  `multi_agent_version` `v2`, the catalog field that openai/codex#31097
  reports as taking precedence over a disabled `multi_agent_v2`. Run by
  `codex exec` on 0.177.4 with `multi_agent` and `multi_agent_v2` disabled
  and without `agents.enabled=false`, `gpt-6.3-astra` listed
  `spawn_agent`, `wait_agent`, `list_agents` and `interrupt_agent` among its
  tools and its rollout named `spawn_agent`; with `agents.enabled=false`
  added it listed none of them and its rollout named none. So a Codex
  investigate agent starts no subagent by that one setting, where a Claude
  one keeps its `Agent` tool.
- No investigation under `_dev/explore/` on 2026-12-14 had run on Codex:
  every `status.json` named `claude`, `claude-opus-5-5`, `high`.
- `scripts/investigate.py` `agent_launch` already passes the choice's
  provider, model and effort to `spawn.py` as `--kind`, `--model` and
  `--effort`, and `start` and `spin_off` take the choice from
  `starting_checks`. When an investigate agent is started through the
  Supervisor by `harness/agent_host/cli.py agent start --harness-role
  investigate`, `harness/supervisor/hosted.py` `choice` takes the
  `agents.choices.investigate` of the Supervisor's own `--config` file when
  that names one, and otherwise reads the `[investigate]` table;
  `harness/page/server.py` starts only `main` that way, and `/main inv` does
  not go through it. On 2026-12-14 the running Supervisor was started with
  no `--config`, so it named no such choice.
- `scripts/main` `word_inv` records a `summary:` idea row with
  `todo_v3.py idea` before it calls `investigate.py start`.
- A Codex investigate agent runs with
  `--dangerously-bypass-approvals-and-sandbox`, so what it may write is
  limited only by the PreToolUse hooks its arguments register, `spec_guard`
  among them. Codex's hooks page (learn.chatgpt.com/docs/hooks, to which
  developers.openai.com/codex/hooks leads, read 2026-12-14) says "Treat tool
  hooks as a useful guardrail, not a complete enforcement boundary"; that
  hosted tools such as `WebSearch` "don't use the local function-tool hook
  path"; that `write_stdin` "doesn't run `PreToolUse` again when it sends
  input or polls a command that already passed `PreToolUse`"; that "Some
  specialized tool paths can opt out of the default hook path", naming none;
  and that a `PreToolUse` hook returning a field not supported yet, such as
  `continue: false`, is marked failed and Codex "continues the tool call".
  The page does not say whether a local `PreToolUse` command hook that exits
  with a code other than 0 or 2, times out, or prints malformed JSON lets
  the tool run; on 2026-12-14 a run of each case under `codex exec` did not
  end within 240 s and was stopped, so it was not measured. `spec_guard`
  exits 2 when it blocks, with a reason on standard error, and 0 when it
  cannot read its input.
- Codex's release notes of rust-v0.173.0 say "Supported synchronous command
  and MCP tool hooks can set `onFailure` to `block`. A failed `PreToolUse`
  check then prevents the tool from running." Its PR, openai/codex 62831,
  says "Continuing after that failure can let an action proceed without a
  completed check" and "The default `continue` preserves existing
  behavior" (both read 2026-12-14). Neither names which of a non-zero exit,
  a timeout, malformed output or a failure to start counts as failed. The
  codex 0.177.4 binary holds the message "onFailure:block requires a
  synchronous hook that supports blocking" (`strings`, 2026-12-14).
- On 2026-12-14, with a load average of 117.9, six runs of `spec_guard`
  `--codex` with an investigation on an `apply_patch` of its own draft
  took 0.32 s to 0.53 s each.
- The Supervisor's hourly pass tries only the combinations `models.toml`
  names (`harness/supervisor/models_job.py` `run`).
- The skill `inv` is linked into `~/.agents/skills/`, so a Codex
  investigate agent has `$inv`.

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

- No role but `investigate` takes a choice at its start; `bare`, `writer` and
  `reviewer` keep the file's choice alone.
- The model of a running investigation is not changed.
- An investigate agent started through the Supervisor (`agent start
  --harness-role investigate`) takes no model or effort of its own and runs
  on the Supervisor's `agents.choices.investigate` when its `--config` names
  one and otherwise on the `[investigate]` table, as today (owner,
  2026-12-14: 「ok」, then 「全部おすすめでOK」).
- A Codex investigate agent gets no sandbox: what it may write stays limited
  only by its hooks, as model-choice left it, with the ways past them that
  Codex's hooks page names (Preconditions) (owner, 2026-12-14: 「ok」, over
  running it in Codex's workspace-write sandbox as work of its own; then,
  told of `write_stdin`, 「sandboxはなしのまま」; then, told that the page's
  sentence on a hook's error letting the tool run is about cloud-orchestrated
  managed hooks only, that what a failing local hook does was not measured,
  and of the tool paths that can opt out, 「ok」; then, told that a ChatGPT
  review recommended the sandbox first and item 7 if none, 「ok」). Item 7
  closes a failing hook, not `write_stdin`, hosted tools or tool paths that
  skip hooks.
- An investigation started on Codex is not brought back by `/main resume`,
  which brings back only a Claude Code agent and refuses a Codex entry,
  naming it (docs/specs/resume-tab.md, owner 2026-12-13: 「a」); the owner
  resumes such an agent with `codex resume` as before (owner, 2026-12-14:
  「全部おすすめでOK」). Nothing makes such a resume carry the hooks,
  `onFailure`, `agents.enabled=false` or model that the start passed with
  `-c` and `-m`, so an agent the owner resumes by hand is not held to them
  (owner, 2026-12-14: 「ok」).
- The Supervisor's hourly pass does not try a combination that only an
  investigation's start named, so a provider running such a start on another
  model or effort is not reported (owner, 2026-12-14: 「全部おすすめでOK」,
  over also trying the combinations of running investigations).

## Execution notes

Done in commits `432bb1922`, the following ones on `lane/aa6f3ae2-1` and the one that holds this note.

- Items 1, 2, 5: `providers.py` holds `investigate_start_choice`, `inherited_choice` and `start_choice`;
  `investigate.py` `starting_checks(root, model, effort, parent)` uses them for `start` and `spin-off`;
  `scripts/main` `model_words` and `check_model_choice` run before `word_inv` records a `summary:` row, and only
  when `--model` or `--effort` is in WORDS (a refused table choice still leaves the row, as before).
- Item 3: the skill `main`, with its `caller_choices` record in `skills/main/scripts/script_ownership.json`.
- The decision the Aim names is d-ah-20261214-145636, with its relation r-ah-20261214-145637
  (`supersedes: d-ah-20261203-003916 partial`).
- Item 7: `guards.codex_hooks` and `spec_guard.py`.
- Measured on 2026-12-14 against the real Supervisor's lists: `--model gpt-6.3-astra` resolves to `codex` at the
  table's `high`, `--effort medium` alone to `claude-opus-5-5` at `medium`, both to `codex gpt-6.3-astra ultra`;
  an unknown model, an effort the model lacks, either flag given twice and an empty value are each refused by
  `investigate.py start` and `main inv` before anything was made (no `_dev/explore/NAME/`, branch or idea row).
  `providers.codex_worker_args("gpt-6.3-astra", "high", profile="investigate", ...)` builds with the new hook
  fields without refusal.
- Measured under `codex exec` 0.177.4 on `gpt-6.3-astra` at low, with `--dangerously-bypass-approvals-and-sandbox`,
  the hook arguments of an investigate agent and the `spec-guard` command replaced, `onFailure` `block`: a hook
  that exits 0 let `echo hi > probe.txt` run (file made); one that exits 1, one that outlived its 3 s timeout and
  one that printed `{{ not json` each ended the run in 11 to 12 s with the file absent and the agent told
  "PreToolUse hook failed. This hook is configured to block continuation on failure". The same exit-1 hook
  without `onFailure` let the write run. The earlier runs that did not end were without `onFailure`.
  The real `spec-guard` on unreadable input is judged by `tests/test_inv_model.py` (exit 2 with a reason), not
  by a `codex exec` run.
- Not measured, as each starts a real investigation in the owner's tab: the pane test of `/main inv --model
  gpt-6.3-astra` (brief answered, no `spawn_agent` in the rollout), the Bash and `apply_patch` writes in that tab,
  `/inv discussed` and `$inv split` in it. They need the owner's `/main inv NAME --model gpt-6.3-astra`.
- Two tests of `tests/test_chat_page.py` (`..._registered_and_given_what_its_notice_route_missed`,
  `..._reaches_claude_code_as_typed`) fail with "Supervisor did not answer" on this machine, and fail the same on
  the lane's base commit `8beb4ffcc`.
