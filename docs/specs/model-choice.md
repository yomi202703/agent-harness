# Each workflow role runs the provider, model and effort chosen for it by name

## Scope

Completion condition: each of the five workflow roles is started with the
provider, model and effort its choice names, passed to the provider by name. The roles are the investigate agent
(`investigate`), the investigation bare check (`bare`), the lane writer
(`writer`), the lane fixing reviewer (`reviewer`) and the lane outside check
(`outside`). The candidate providers are `claude` and `codex`. A role's
model is the model of its own conversation. A lane writer or reviewer starts
no subagent: on Claude by `flags.py` `CLAUDE_DENIED_TOOLS`, which denies
`Agent` and `Workflow` (docs/specs/escalation.md item 7), and on Codex by codex-ops' `DEPTH0_ARGS`
(d-ah-20260930-134221). An investigate agent on Claude keeps every tool
but `Workflow`, which no role runs (item 1), and its subagents run on the
models Claude Code gives them (owner, 2026-11-29: 「今のまま」), within
its `availableModels` (item 1). No file, runtime setting, prompt or pairing rule on this machine moves a role onto another provider or model; the one exception on this machine is the answer to Claude Code's usage-credits consent prompt of a Fable model, which can continue a pane role's turn on the default model (item 1; owner, 2026-12-02: 「もし使うってなったら後悔するのかもなぁ」). A provider's service may still route a request to another model on its own side (Non-goals; owner, 2026-12-02: 「OK」). Today the CLI
defaults, `_dev/farm/codex-paused`, the cross-runtime reviewer pairing, the
Opus/Codex alternation of outside checks and the Codex-only workflow mode
each do that.

1. The choice. One file, chosen from what the provider offers. It is read
   when a lane round is allocated (`writer`, `reviewer` and `outside`, held
   in the round record from then on, items 3 and 4), when an investigation
   starts (`investigate`) and when a bare check starts (`bare`):
   - `harness/config/models.toml` holds one table per role, with
     `provider`, `model` and `effort`:
     - `writer`: `claude`, `claude-sonnet-5-5`, `high`;
     - `investigate`, `bare`, `reviewer` and `outside`: `claude`,
       `claude-opus-5-5`, `high`.

     Every role runs at standard speed, which no file chooses (owner,
     2026-11-29: 「全役を標準に固定」). Every Claude role carries
     `"fastMode": false` and, in its `env`, `CLAUDE_CODE_DISABLE_FAST_MODE`
     `1`, which Claude Code documents as disabling fast mode entirely, in
     its `--settings`, so a `/fast` the owner turns on, which Claude Code
     saves to the owner's user settings as `fastMode`, or turns on while
     using Fable 5.2, does not reach a role (Preconditions). Every Codex role is passed
     `-c features.fast_mode=false`, which the config reference documents
     as enabling "Fast mode controls advertised by the active model" and
     with which, in codex 0.171.0's source and as measured, codex drops a
     `priority` tier from any source, and
     `-c features.ultrafast_mode=false`, which gates the `ultrafast` tier
     that `features.fast_mode` does not (owner, 2026-12-02: 「どちらも
     そうする」; Preconditions), and
     `-c service_tier=default` (owner, 2026-11-30: 「両方渡す」), codex's value for standard routing chosen
     on purpose, so the `service_tier` of the owner's
     `~/.codex/config.toml`, which a Codex pane worker and a Codex
     investigate agent load, and the catalog's default tier do not reach a
     role (Preconditions). Every Codex role is also passed
     `-c notice.hide_rate_limit_model_nudge=true`, so a Codex pane worker
     never shows the "Approaching rate limits" picker, whose first item
     switches the session to another model and which a prompt delivered
     with Enter could select (owner, 2026-11-30: 「役に渡して出さない」;
     Preconditions). The owner's own `~/.codex/config.toml` is not changed.


     `models.toml` is tracked in agent-harness. A role reads it as committed
     on the `main` branch of the harness checkout whose scripts start it
     (`git show main:harness/config/models.toml`), the checkout `_common.py`
     reads `_dev/farm/codex-paused` from today. Neither the
     branch that checkout has checked out nor an uncommitted edit in it
     counts, and a lane that edits the copy in its own worktree changes no
     role until the change is on main. A choice changes only by a commit
     landed on main, which the owner decides (owner, 2026-11-29: 「main に
     commit されたものだけ読む」). The ref read is that checkout's local
     `main`, not `origin/main`: it is the main of the checkout whose scripts
     run the roles, landing brings it up to the landed commit
     (`integrate.sh` fast-forwards it, and `land_records.py` brings it up
     after a merge on the service). A change merged on the service takes
     effect once local `main` holds it (Non-goals).
     Each script that reads it (`round.py`, `scripts/investigate.py`,
     `bare.py`, `providers.py`, `harness/supervisor/supervisor.py`) finds
     that checkout from its
     own resolved file path (`Path(__file__).resolve()`), as
     `scripts/investigate.py` and `outside_check.py` already find
     `harness/barecheck/scripts/bare.py` relative to their own path. A copy
     outside a checkout reads no `main` and is refused as below.
     The harness reads no repository setting, git config key or
     environment variable in its place (owner, 2026-11-29: 「上書きをなくす」).

     This changes d-ah-20261006-162029, whose default writer profile is a
     Codex writer with a Claude reviewer.
   - The models and efforts a role may name are the ones its provider
     offers, read from the provider rather than written in the harness
     (owner, 2026-11-29: 「動的に動くことって可能？…
     プロバイダーのやつ依存で捉えて」). The Supervisor reads each provider's
     list in each pass of its hourly job, after the update (item 6),
     and holds it with the time it was read. A start does not read a list
     itself: `spawn.py`, `scripts/investigate.py start`, `bare.py`,
     `outside_check.py` and `providers.py` ask the Supervisor through its
     socket, as `supervisor.py whoami` does (`rpc`), for the list it holds
     (owner, 2026-11-29: 「Supervisor に問う」). A Supervisor that does not
     answer, or that holds no readable list for that provider, refuses the
     start as an unreadable list does below, with the reason named. A start
     waits for the answer as `rpc` does today (4 s). A request that comes
     before the Supervisor's first read since it started has ended is
     answered once that read ends (owner, 2026-11-30: 「読み終わるまで
     待たせる」); measured, a read took about a second (Preconditions), and
     a start with no answer within the 4 s is refused as by a Supervisor
     that does not answer (owner, 2026-12-02: 「1で良い」). A Supervisor still running code
     from before this work answers the request at once with the refusal
     "unsupported operation" (measured, Preconditions), so every start is
     refused, naming that answer, until it is restarted (Non-goals). The Supervisor's
     hourly job (item 6) runs its commands as subprocesses of its event
     loop, as it runs `monitor.py` (`asyncio.create_subprocess_exec`), so
     its socket keeps answering while the job runs.
     - Claude: the `models` of the response to an `initialize` control
       request, sent to `claude -p --input-format stream-json
       --output-format stream-json --verbose` (without `--verbose` it exits
       with "When using --print, --output-format=stream-json requires
       --verbose", measured 2026-11-29), whose stdin is then closed, run by the
       Supervisor in a new empty directory with the `--settings` the Claude
       roles carry (below) and the flags `bare.py` `argv` passes to keep the
       owner's settings and extensions out (`--safe-mode`,
       `--setting-sources ""`, `--strict-mcp-config`,
       `--disable-slash-commands`), so no hook of the owner's runs at a read
       (owner, 2026-11-29: 「bare と同じフラグで読む」; read with the owner's
       user settings, it started their four `SessionStart` hooks, and with
       `--safe-mode` none, with the same 14 models, Preconditions). The
       list then reflects the `--settings` JSON alone. A model or effort
       limit in the owner's user settings or in a worked repository's
       settings would not be in it; none sets one (Preconditions). The
       pane's shell sets no variable that changes the model or effort
       (Preconditions). The Supervisor's try (item 6) runs with the owner's
       settings and extensions kept out, so it shows how the provider's
       version runs the combination itself, not a difference the settings,
       hooks or `~/.codex/config.toml` a pane worker loads would make
       (owner, 2026-11-30: 「今のまま、言い過ぎを直す」; Non-goals).
       This list is what Claude Code offers to choose from, as its `/model`
       picker does; a model Claude Code would run by name but does not list
       is not offered. A model is offered when it is an entry's
       `resolvedModel`, the full model id that a transcript's
       `message.model` names; an alias such as `opus` or `haiku`, an entry's
       `value`, is not a choice. An effort is offered when it is in that
       entry's `supportedEffortLevels`, a list of strings. `ultracode`,
       which the CLI reference lists among `--effort`'s options, is in no
       entry's list and so is not offered (Preconditions). This exchange is
       not in Claude Code's CLI reference. The Agent SDK's TypeScript
       reference documents its response as `SDKControlInitializeResponse`,
       whose `models` are the `ModelInfo` entries `supportedModels()`
       returns, with `resolvedModel` optional and present from Claude Code
       2.1.197 (code.claude.com/docs/en/agent-sdk/typescript, read
       2026-11-29). An entry with no `resolvedModel` offers no model, since
       the SDK documents the field as optional. The list is held with the
       version the response names in `claude_code_version`, not the one
       `claude --version` printed, as Claude Code updates itself in the
       background between the two; a response without it is unreadable. A run that prints no
       response to the request, and a response that does not hold
       `models` as a list of entries, are unreadable, as below. The harness
       calls the `claude` CLI, as its other Claude calls do, and not the
       Agent SDK, which nothing in the tree uses. A model
       Anthropic has deprecated is offered while Claude Code lists it: the
       entries hold no deprecation or retirement field (owner, 2026-11-29:
       「プロバイダーのやつ依存で捉えて」). A Fable entry
       such as `claude-fable-5-2` is offered like any other (owner,
       2026-11-29: 「選択肢に出す」). Naming one in `models.toml` is the
       owner's choice to run that role on it: a `-p` role (a bare check or a
       Claude outside check) may then bill usage credits without asking,
       and a pane role (the writer, the reviewer or the investigate agent)
       that meets Claude Code's usage-credits consent prompt waits until
       it is answered, by the owner or by a later prompt `deliver.py`
       sends with Enter. An answer to switch to the default model runs
       the rest of that turn on it, the one way on this machine a role
       leaves its chosen model (Scope). Claude Code itself saves an answer to continue on
       Fable at the terminal while signed in with `/login` for later
       sessions; this work writes no settings file for it (Preconditions,
       Non-goals; owner, 2026-12-02: 「受け入れて書き直す」, and Fable
       kept choosable for pane roles: 「正直fableは使わないのだが、もし使う
       ってなったら後悔するのかもなぁって」).
     - Codex: the catalog `codex debug models` prints, run under a new
       `CODEX_HOME` of its own that holds only a link to the owner's
       `auth.json` and is removed afterwards, as codex-ops' prompt-only call
       makes and removes its home (`_prompt_environment`, with a login the
       run refreshed copied back by `_keep_refreshed_login`). No other codex
       process uses that home, so its `models_cache.json` is written only by
       this run. The list is taken only when it is the service's: its
       entries, less the `base_instructions` field the command adds to each
       one, equal the `models` of that home's `models_cache.json`, which the
       run writes, and the cache's `client_version` is the running codex's
       version. When the fetch fails, the command prints the catalog bundled
       with the binary and exits 0 without a word (Preconditions,
       f-ah-20261129-152129); a list that is not the cache's, or a home with
       no cache after the run, is unreadable, as below. Measured, that list
       equals the one read under the owner's `~/.codex` (Preconditions).
       The CLI reference marks `codex debug models` Experimental, and the
       cache's fields are not documented: output in another form after a
       codex update (`update_codex` refuses no build for its version) is
       unreadable and refuses every Codex role, with the reason named,
       until the reading is changed. `codex app-server`'s `model/list` is
       not used in its place: when its fetch fails it too answers with the
       bundled catalog and no error, writing the failure only to its log
       (Preconditions). A model is offered when it
       is the `slug` of an entry whose `visibility` is `list`, the models
       the Codex model picker shows; a `hide` entry such as `gpt-reserve`
       or `codex-auto-review` is not offered. An effort is offered when it
       is the `effort` of an object in that entry's
       `supported_reasoning_levels`. An entry whose `upgrade` is set, a model
       for which the service recommends a migration, is not offered: a Codex
       pane started on it stops at a migration choice whose first option
       moves it to the newer model (Preconditions). Its refusal names
       `upgrade.model` and, when set, `upgrade.retirement_at` (owner,
       2026-11-29: 「選べないものとして断る」).

     A model whose entry lists no effort is not offered, because every role
     names an effort (owner, 2026-11-29: 「選択肢に出さない」).

     A worker or check whose choice its provider does not offer is refused
     before anything starts. The refusal names the role, its choice and what
     the provider offers for that model, or that the model is not offered.
     A provider whose list cannot be read, or whose output does not hold the
     fields above, refuses the role the same way, with the reason named.
     Each provider runs an effort it does not support as another without
     a word (Preconditions), so this refusal is where that is caught
     before a start. A cap in settings the list read keeps out (above) is
     not caught by it; none is set (Preconditions).

     A lane round's choice is checked again each time the round starts a
     worker or starts an outside check. A resume, which delivers to a
     worker already running on its choice, is not checked (owner,
     2026-12-02: 「確かめない」). When the provider no
     longer offers it, that start is refused as above and the round stops
     with the refusal, naming the model. The round does not move to another
     choice. The lane's next round is allocated on the `models.toml` choice
     of that moment (owner, 2026-11-29: 「今回は維持、途中切替は Follow-up」).
     A Supervisor that does not answer at such a start, or whose last read
     of that provider's list was unreadable, such as a Codex catalog that
     fell back to the bundled one, stops the round the same way, with the
     reason named. The Supervisor holds the result of its last read of
     each provider: the list, or, when that read was not readable, only
     the reason; a list from an earlier read is not kept in its place
     (owner, 2026-11-30: 「捨てて断る」). Nothing asks
     again within the round, as `round.py` has no retry
     (docs/specs/escalation.md item 5). The Supervisor makes that stop an
     ESCALATION to the row's origin session, as it makes every other round
     stop, and its answer starts the lane's next round
     (docs/specs/farm-rebuild.md item 4).

     The cache's `client_version` is compared with the version of the
     binary the Supervisor just read. Nothing at a start updates a
     provider: the update moves to the Supervisor (item 6).
   - Whether a provider version, model and effort have run as chosen is
     the Supervisor's to try and report, not a start's (item 6). A start
     neither reads nor waits for that try, and is not refused on its
     result (owner, 2026-11-29: 「別に断るとかはいらないと思います。というのも
     動いているmodelがあるのであればそれ自体が証拠で、作業を止める必要性はない」).
   - `harness/workers/scripts/providers.py` prints, for each provider, the
     models and efforts it offers, as the Supervisor holds them, with the
     time they were read, so the owner chooses
     from them (owner, 2026-11-29: 「選択肢を与えられる、みたいな形の方が
     良さそうだ。そもそもaiがそういうのを選ぶ余地を無くしたい」).
     `providers.py --check FILE` reads the given `models.toml` and prints,
     for each role, whether its provider offers its choice now and, when
     not, what it offers for that model, so a change can be checked before
     it lands (owner, 2026-11-29: 「providers.py で確かめられるようにする」).
     The repository's common check does not run it, since it needs the
     Supervisor and the lists it read from the providers' services.
   - A role whose `models.toml` cannot be read at that ref, or whose table
     is missing or lacks `provider`, `model` or `effort`, is refused before
     anything starts, with the reason named. A file that holds a table
     other than the five roles, or a key other than `provider`, `model`
     and `effort` in a role's table, is unreadable: every role is refused,
     naming that table or key, and `providers.py --check` reports it the
     same way (owner, 2026-12-02: 「断る」). Nothing reads another copy in
     its place.
   - A provider the provider table (item 2) does not hold is refused, with
     the role and the value named, before anything starts.
   - A model and an effort are passed to the provider as given, as
     `harness/workers/scripts/flags.py` passes a Claude model and effort
     today (docs/specs/lane-sonnet.md). No setting on this machine moves a
     role onto another model:
     - Claude shows the error of a model it cannot run, which ends the turn
       (docs/specs/lane-sonnet.md Preconditions). No settings file a Claude
       role reads sets `fallbackModel` or `availableModels`, nothing passes
       `--fallback-model` (Preconditions), and the only `availableModels`
       a role carries holds its own chosen model (below), so Claude neither
       moves a failed request to another model nor replaces the named one.
     - Every Claude worker and check starts with `"switchModelsOnFlag":
       false` in its `--settings`, so a request Claude flags is not moved to
       another model. `flags.py` `claude_args` puts it beside
       `CLAUDE_WORKER_ENV`. `harness/barecheck/scripts/bare.py` `argv`
       passes it with `--settings`, because its `--setting-sources ""`
       loads no settings file, so the owner's own
       `"switchModelsOnFlag": false` does not reach a check today
       (Preconditions). A check's flagged request then ends as an error or a
       refusal.
     - The writer, the reviewer and the investigate agent, when Claude,
       start with `"availableModels"` holding only their chosen model in
       their `--settings`. Claude Code documents that when the fallback
       target of a flagged request is blocked by `availableModels` it
       shows no choice and the request ends with the refusal, so a pane
       worker never stops at the choice whose first option switches the
       model and which a prompt delivered with Enter could select
       (Preconditions): `deliver.py` sends a later prompt, such as
       `scripts/investigate.py`'s `[review]` message or `tell`, without
       reading whether such a choice is showing (owner, 2026-11-30:
       「worker だけ封じる」, then 2026-12-02 for the investigate agent:
       「investigate も封じる」). The writer and the reviewer start no
       subagent (`CLAUDE_DENIED_TOOLS`). A subagent of the investigate
       agent whose model the allowlist blocks runs, as Claude Code
       documents, on the newest permitted version of a blocked family
       alias, else on `CLAUDE_CODE_SUBAGENT_MODEL`, which nothing sets
       here, else on the investigate agent's own model (Preconditions).
       Explore, Plan and general-purpose run on that model already, but
       for Explore under a Fable choice: Claude Code runs it on the Opus
       model the `opus` alias resolves to, which the allowlist then
       blocks, so Explore runs on the Fable model too and may bill usage
       credits (owner, 2026-12-03: 「OK」). A
       subagent with a model of its own, such as `claude-code-guide` on
       Haiku or `statusline-setup` on Sonnet, now runs on the investigate
       agent's model instead. This change of the subagents' models from
       today is accepted, 「今のまま」 of 2026-11-29 giving way to
       「investigate も封じる」 (owner, 2026-12-02: 「OK」). The Supervisor's list read uses the `--settings` the
       Claude roles share, without `availableModels`; its try carries
       `"availableModels"` holding only the model it tries (item 6).
     - Every Claude role, the investigate agent among them, starts with
       `CLAUDE_CODE_DISABLE_ULTRATHINK` `1` in the `env` of its
       `--settings`, beside `"switchModelsOnFlag": false`, so the keyword
       `ultrathink` in a prompt neither raises a turn to `xhigh` nor adds
       its instruction (Preconditions; owner, 2026-11-29: 「全 Claude 役で
       無効にする」). `scripts/investigate.py start` passes the investigate
       agent the same `--settings`.
     - Every Claude role, the investigate agent among them, also starts
       with `CLAUDE_CODE_DISABLE_WORKFLOWS` `1` in the `env` of its
       `--settings`, so no role runs a dynamic workflow: the `Workflow`
       tool is absent, and neither the keyword `ultracode` nor the
       `ultracode` setting starts one (owner, 2026-12-02:
       「ultracodeやプロバイダーのworkflowコマンドは全部使わない。」;
       Preconditions). Every Codex role already starts with codex-ops'
       `DEPTH0_ARGS`, which `exec_argv` and `tui_args` pass, so none starts
       a subagent or multi-agent run.
     - Codex fails at the API with a 400 for a model the service does not
       know (`skills/codex-ops/reference/codex-manual.md` §3).
   - Every role names its model and effort to its provider. None runs a
     CLI's own default, such as `~/.claude/settings.json` `"model": "opus"`
     and its `effortLevel`, or `~/.codex/config.toml`.

2. The provider table. A provider is one entry of one module,
   `harness/workers/scripts/providers.py`. Every place that today branches
   on a worker kind or runtime being `claude` or `codex` reads the entry
   instead. The entry holds:
   - its executable;
   - its model and effort flags;
   - the flags that start an unattended worker;
   - the form of the one-line first prompt;
   - its later-prompt route;
   - its read-only checks (items 4 and 5);
   - how it reads what it offers (item 1), its version, its update and the
     try (item 6).

   The places that branch today are:
   - `harness/workers/scripts/`: `spawn.py` (`AGENT_ARGV0`, the Codex
     pre-launch update, which this work removes (item 6), the `--kind`
     handling), `_start.py`
     (`ARGV_PROMPT_KINDS`, `AGENT_ARGV0`, the blocked-launch hold),
     `deliver.py`, `flags.py`, `_reports.py` and `round.py`;
   - `scripts/investigate.py`;
   - `harness/barecheck/scripts/bare.py`;
   - `harness/workers/scripts/outside_check.py`;
   - `harness/farm/row_material.py`.

   Code that only one provider needs stays in that provider's entry:
   - Codex: the version check of codex-ops and the `codex queue`
     later-prompt route (d-ah-20261009-120938);
   - Claude: `CLAUDE_WORKER_ENV` and the denied tools of `flags.py`
     (docs/specs/escalation.md item 7).

   The blocked-launch hold of `_start.py` (15 s for Claude, the full
   observation window for Codex, f-ah-20261026-030544,
   f-ah-20261119-175814) is a value of the entry.

3. Workers in a herdr pane, and the investigate agent. A lane round starts
   its writer and its reviewer on the `writer` and `reviewer` choices.
   `scripts/investigate.py start` starts the investigate agent on the
   `investigate` choice, keeping `--permission-mode bypassPermissions` for
   Claude (owner, 2026-11-10, `agent_argv`). A Claude or Codex worker is
   started through `spawn.py` with the entry's flags, and its first
   `deliver.py` launches it as today (a private script run in the pane's
   idle shell, the brief named in one command-line line; f-ah-20261009-161132,
   d-ah-20261009-190153). A later prompt goes by `codex queue` for Codex and
   `herdr agent prompt` for Claude, as today.
   - A Claude worker gets `--model` and `--effort`.
   - A Codex worker gets the chosen model and effort in place of codex-ops'
     pin. `flags.py` `codex_args` stops refusing a model or effort other
     than `codex_client.MODEL`/`TUI_EFFORT`, and `codex_client.tui_args`
     takes them. For these roles this changes:
     - d-ah-20261003-101812 and d-ah-20261007-005052, under which
       `codex_args` refuses anything but the pin;
     - d-ah-20261119-175814 and d-ah-20261119-181603, which set the pin's
       model and effort.

     codex-ops' pin stays the model and effort of every Codex dispatch
     outside the five roles. `tui_args` keeps `DEPTH0_ARGS`
     (`agents.enabled=false`, multi-agent off; d-ah-20260930-134221), so a
     Codex worker starts no subagent.

   The round record's `writer` and `reviewer` hold the `provider`, `model`
   and `effort` read from `models.toml` when the round is allocated, and
   every worker of the round, started or resumed, uses them; an edit to
   `models.toml` during the round does not reach it. The investigation's
   `status.json` records the choice its agent was started with. The spawn
   ledger entry records them too, as `spawn.py` records `model` and
   `effort` today.

   Round records stored before this work stay readable as they are: their
   `kind` names the provider, and `workflow_runtime` is ignored. Such a
   round, which holds no choice, is not continued: its next step,
   starting or resuming a worker or running an outside check, is refused,
   naming the round, and the round stops as for a withdrawn choice
   (item 1). Its work goes on only in a round allocated after this work
   (owner, 2026-11-29: 「止まるのを受け入れる」; 2026-12-02: 「再開しない」,
   and 「そのワークには反映しないが新規ワークが反映以降に出来上がる」). No
   worker is started on a CLI default.

   An investigation's `status.json` stored before this work holds
   `runtime` and no `provider`; its `runtime` is read as its provider.
   `harness/farm/row_material.py` reads that provider where it reads
   `status.get("runtime")` today.

4. The lane outside check. Every outside check of a round runs on the
   `outside` choice.
   - The round record holds that choice from its allocation, beside
     `writer` and `reviewer`, and every check of the round uses it. A round
     stored before this work holds none and runs no check (item 3).
   - Each check record names the choice it ran on.
   - A check with no findings is repeated on the same commit as a fresh
     check by the same choice.
   - A round is done only when two checks by that choice found nothing on
     the same judged commit, with acceptance passing and no item open.

   This changes:
   - d-ah-20261028-211649, which repeated a check by the other family;
   - the clause of d-ah-20261010-161500 that fixes the checker by round and
     alternates it, which d-ah-20261013-124703 left standing;
   - d-ah-20261026-125400, whose default outside checker is Codex on every
     loop round;
   - d-ah-20261026-125053, under which every outside check runs on bare Opus
     or on Codex, so that a Claude check runs on its chosen model.
   - `outside_check.py` `client_for` and its `--client opus|codex` are
     removed. `round.py` passes the choice.
   - A Claude choice runs the check of `bare.py` on the snapshot, as the
     Opus check does today (`opus_check`). Only an answer that parses as
     the check's findings list counts as a check, as `bare.py` `call` reads
     it today: a non-zero exit or an `is_error` result is `Failed`, and an
     answer with no findings object is `Unreadable`. A flagged request's
     error or refusal therefore never counts as a check that found
     nothing.
   - A Codex choice runs today's rally, under `WEB_NO_SHELL`, with the
     chosen model and effort.
   - The docstrings of `round.py` and `outside_check.py` that describe the
     odd/even alternation and the other-family repeat are rewritten to
     this.

5. The investigation bare check runs on the `bare` choice, read when the
   check starts. It no longer follows the investigate agent's runtime
   (`status.get("runtime")` in `scripts/investigate.py`). On Claude,
   `bare.py` passes the chosen model and effort in place of
   `--model opus --effort high`. On Codex it runs today's Codex
   investigation review with the chosen model and effort. `bare.py`'s
   `--runtime` is removed, and its command line takes no provider, model
   or effort: a check run from it reads the `bare` choice from
   `models.toml` as item 1 says, so nobody who runs it chooses a model
   (owner, 2026-11-29: 「上書きをなくす」, 「aiがそういうのを選ぶ余地を無くしたい」).
   `scripts/investigate.py` and `outside_check.py` call `bare.py`'s
   functions in their own process, passing the `bare` choice and the
   round's `outside` choice.

6. The Supervisor updates the providers and tries each role's choice
   (owner, 2026-11-29: 「てかそういうのもsupervisorが自動的にチェックしていたらいいのにね。
   mainは自分でコマンドを実行、ではなくsupervisorが伝えるだけ、とかの方がかなりシンプルな実装になりそうだし。」,
   then 「この Spec で Supervisor 形までやる」 and
   「updateをsupervisorが走らせることできるのか。それならもっとシンプルになるね」).
   - Once an hour (「1 時間ごと」), the resident Supervisor
     (`harness/supervisor/supervisor.py serve`) reads `claude --version`
     and `codex --version`, runs `claude update` and codex-ops'
     `update_codex()`, and reads both versions again. Each command of the
     job, `update_codex()` and the try call client.py gains (below) among
     them, runs as a child process of the event loop
     (`asyncio.create_subprocess_exec`, the Python calls through the
     Supervisor's own interpreter, `sys.executable`, importing client.py,
     as its default `monitor_argv` runs `monitor.py`), so its time limit (below) applies to
     it and the socket keeps answering. It is a scheduled
     job as `monitor.py` is (docs/specs/supervisor-owns.md item 1): its
     interval is a setting beside `monitor_seconds`, 3600 by default, and
     started with `--config` the Supervisor runs it only when the file
     names it, and then with the commands the file names, as `scheduled()`
     takes `monitor.py`'s argv from the file today, so an isolated check
     never touches the real machine. Its first pass runs as soon as the
     Supervisor starts, as `monitor.py`'s first run does (`last_monitor`
     starts at 0), and the next ones an interval apart (owner, 2026-11-30:
     「起動してすぐ全部」). The job runs one pass at a time: no pass starts
     while the previous pass, its update included, is still running, and
     the next pass starts an interval after the previous one started or,
     when that one ends later, as soon as it ends. The first pass reads the lists before its update
     too, and that read is the Supervisor's first read of item 1, so an
     update that does not end keeps no start waiting (owner, 2026-11-30:
     「起動時は先に一覧を読む」). Measured, `update_codex()` took a median of
     1.7 s over the 93 runs `spawn.py`'s traces under `_dev/` record,
     and 215 s at most, once (read 2026-11-30).
   - `spawn.py` no longer calls `update_codex()` before a Codex pane
     starts, and its ledger entry no longer holds `codex_update`. The
     Codex TUI's own update prompt stays off (`UPDATE_ARGS`). This changes
     where d-ah-20261005-002700 runs the update, from each Codex pane
     start (「もしherdrで起動した時にくるんだったらupdateも同時にやるべきでしょう」)
     to the Supervisor's hourly job.
   - Claude Code keeps updating itself as it does today, and the hourly
     reading of its version sees a version it installed between two
     passes (「2がいいかもしれん」). Nothing watches a binary's path
     under `~/.local` (「.localに私は依存したくないんだよな」).
   - The Supervisor's registry holds, for each provider, version, model
     and effort, whether it was tried and what the try found; a new
     version has no record, so its combinations are untried again
     (「そもそもsupervisor自身がその確認したかしていないかという状態自体を保持している&update起点でそれが確認されていない状態にされる」).
     After the hourly update, for each role of `models.toml` as committed
     on the local `main` of the Supervisor's own checkout (item 1) whose
     choice, with its provider's version as just read (for Claude, the
     `claude_code_version` of the list just read), has no record and
     is offered (below), the Supervisor tries it:
     - Claude: one `claude -p` turn asking for a one-word answer, with
       `--model` and `--effort` as chosen, a new `--session-id`, the flags
       `bare.py` `argv` passes to keep the owner's settings and extensions
       out (`--safe-mode`, `--setting-sources ""`, `--strict-mcp-config`,
       `--disable-slash-commands`) and the `--settings` the Claude roles
       carry (item 1) with `"availableModels"` holding only the chosen
       model, as the pane roles carry it, so a chosen id the
       allowlist does not match shows as another model in the transcript
       (owner, 2026-12-02: 「全ての試しに付ける」), in a new empty
       directory. Its transcript,
       `<session>.jsonl` under `~/.claude/projects/`, must hold at least
       one `assistant` line, and every `assistant` line must name the
       chosen model in `message.model`, the chosen effort in `effort`, and
       `standard` in `message.usage.speed` (Preconditions). The try is
       recorded under the version its `assistant` lines name in `version`.
     - Codex: one `codex exec --json` turn asking for a one-word answer,
       with `DEPTH0_ARGS`, run as codex-ops' prompt-only call runs (an
       empty working directory, network off, a `HOME` and a `CODEX_HOME`
       of its own, the latter linking the owner's `auth.json`), but with
       `-m` and `model_reasoning_effort` as chosen and
       `features.fast_mode=false`, `features.ultrafast_mode=false` and
       `service_tier=default` in place of codex-ops' pin. `prompt_only` in `skills/codex-ops/scripts/client.py`, which
       `harness/workers/scripts/codex_client.py` links to, pins `MODEL`
       and `EFFORT` and removes its directories with nothing read today;
       client.py gains the call that takes the model and effort and
       returns what that home's rollout recorded before the directories
       are removed. That rollout, under `sessions/`, must hold at least one
       `turn_context` line, and every one must name the chosen model in
       `model` and the chosen effort in `effort`, and its
       `thread_settings` must name `service_tier` `default`; and the run's
       `--json` stream must hold no item of type `error`, the form in which
       codex reports a reroute or a tier it leaves out (Preconditions).
       codex-ops' `outcome()` does not judge such items, so the try reads
       them itself. A try whose stream holds an `error` item differs from
       its choice: it is reported, naming the item's message, and
       recorded as a try whose record differs, as one naming another
       model is (owner, 2026-12-03: 「OK」).

     A try is recorded only when its run completed and its record was
     read, whether that record matches the choice or differs from it, and
     a combination with a record is not tried again. A record is not read
     when, for Claude, an `assistant` line lacks `message.model`, `effort`
     or `message.usage.speed` (a `<synthetic>` line holds `speed` null),
     or, for Codex, a `turn_context` line lacks `model` or `effort` or no
     `thread_settings` names a `service_tier`, which is the speed Codex
     records. A try whose run
     fails or reaches its limit, or whose record cannot be found or read,
     is reported and not recorded, so the next pass tries it again, its
     notice repeated only as below (owner, 2026-11-30: 「判定できたものだけ記録」). Each provider runs an effort it does not support
     as another without a word (Preconditions); the try is where a version
     that does so for a listed effort is seen.
   - In the same pass, after the update and before any try, the
     Supervisor reads each provider's list (item 1) and checks every role's
     choice against it, as `providers.py --check` does (「確かめて伝える」, at
     「updateコマンドをsupervisorがやってupdateした時」). A choice found not offered is a fault
     whose reason names the role, its choice and what the provider offers
     for that model, reported as the faults below are.
   - `update_codex()` keeps its lock file under
     `~/.local/state/codex-ops` (`state_dir()`, `CODEX_OPS_STATE`), so an
     update a Supervisor started again starts waits for one an earlier
     Supervisor left running, rather than running a second `brew` upgrade
     beside it (owner, 2026-12-03: 「OK」).
   - Each command of the pass runs under a time limit, as `monitor.py`
     runs under `MONITOR_TIMEOUT_SECONDS` today: 10 minutes for
     `claude update` and for `update_codex()`, 2 minutes for a list read
     and for each `--version` read, and 5 minutes for a try (owner,
     2026-11-29: 「コマンドごとに上限」; the `--version` reads, 2026-12-03:
     「OK」). A `--version` read, a list read or a try that reaches its limit is stopped with every
     process it started (its own process group), recorded as a fault of
     the job, and reported as a failed command is. An update that reaches
     its limit is not stopped, so a `brew` upgrade is never cut off
     halfway: reaching the limit is recorded and reported, and the pass
     waits for the update to end before it reads the lists (owner,
     2026-11-30: 「更新は止めず知らせる」). A `--version` read that fails or
     reaches its limit is reported as a failed command is. When the
     `codex --version` read after the update gives no version, that
     pass's read of the Codex list is unreadable, its reason naming the
     version read, so the Codex roles are refused until a later pass
     reads it (「捨てて断る」), and no Codex choice is tried in that pass.
     A `claude --version` read that gives no version changes nothing
     else: the Claude list and tries take their version from the list
     read (item 1).
   - An update that fails, a `--version` read that gives no version, a
     list that cannot be read, a choice not
     offered, and a try whose run
     fails, whose record cannot be found, whose record names another
     model, effort or speed, or lacks any of them, or whose `--json`
     stream holds an `error` item, are each reported in one
     notice to the owner, naming the role, the combination and what
     differed or the error. A fault met again with the same command and
     the same reason at the next pass is recorded but not reported again;
     it is reported again once its reason changes, or once that command
     has succeeded and then fails again (owner, 2026-11-29: 「変わるまで 1 回」).
     The notice goes to every session whose `liveness` is `open`, whose
     repository is the agent-harness main checkout and that is not a
     worker, as the Supervisor delivers only to an `open` session today
     (`reserve`) (「その条件のセッションすべて」), each through the wake
     route its registry entry records, as `send_notice` sends the farm's
     notices. A fault reaches no session while there is none; the
     registry then keeps it as not yet reported, and the next pass that
     finds such a session reports it (owner, 2026-12-02: 「次の回にまた
     知らせる」). Nothing a try finds
     refuses or stops a start or a round: the try adds no refusal to
     those items 1 and 3 name, and the main session does not run these
     checks itself.
   - `supervisor.py audit` shows the records of the tries and the job's
     faults, each with the reason last met; `send_notice` keeps no notice
     it sent.

7. The ledger records this work's choice. It holds one decision unit
   stating the role choice of items 1 to 5 and the Supervisor's update
   and try of item 6, and one `supersedes` relation from it to each
   decision this Scope changes:
   - extent `whole`: d-ah-20261026-125400 (the default outside checker);
   - extent `partial`: d-ah-20261005-002700 (the update at each Codex pane
     start), d-ah-20261006-162029 (its default writer profile),
     d-ah-20261003-101812 and d-ah-20261007-005052 (the pin `codex_args`
     enforces, for the five roles), d-ah-20261119-175814 and
     d-ah-20261119-181603 (the pin's model and effort, for the five roles),
     d-ah-20261028-211649 (the other-family repeat), d-ah-20261010-161500
     (the clause that fixes the checker by round and alternates it) and
     d-ah-20261026-125053 (bare Opus as the Claude outside check).

8. Removed, with the code and text that only they use:
   - `_dev/farm/codex-paused` as an input: `_common.py` `CODEX_PAUSE` and
     `family`, and their uses in `round.py` and `outside_check.py`;
   - the cross-runtime reviewer pairing and `round.py --writer-kind`
     (`reviewer = "claude" if writer == "codex" else "codex"`);
   - `round.py` `CLAUDE_WRITER_MODEL`. The writer's Sonnet now comes from
     `models.toml`;
   - `scripts/investigate.py` `CLAUDE_MODEL`;
   - the Codex-only workflow mode: `_worktree.py` `workflow_runtime` and
     the git config key `agent-harness.workflowRuntime`, with its reads in
     `round.py` (the `workflow_runtime` record field, its validation and
     the `round_runtime_changed` refusal) and `scripts/investigate.py`;
   - `tests/test_codex_workflow.py::test_codex_workflow_keeps_all_roles_on_codex`,
     which guards the Codex-only mode and `codex-paused`, and its line in
     `tests/EVIDENCE.jsonl`.

   These `.md` files describe the replaced behaviour and are rewritten in
   this work. A search on main 48770dd48 (2026-12-02) of every `.md` file, done again on main f07365d4e (2026-12-02), whose `.md` changes since are all under `docs/specs/`,
   outside `docs/specs/` and `_dev/` found no other (`docs/failures/` holds
   no `.md` file, and neither `.md` file under `docs/decisions/` describes
   these):
   - `README.md`, its "Codex-only workflow" section, which describes the
     mode and its `gpt-6.2-sol` at `high`. It is rewritten to describe the
     role choice of item 1: the file, the defaults and the two providers,
     and that `providers.py` prints what each offers now, with no list of
     models written in the README.
   - `skills/codex-ops/reference/codex-manual.md` §3, which says Codex bare
     checks, lane outside reviews and herdr workers run on the pin. It is
     rewritten to say those roles run on their choice, and other dispatches
     on the pin. Its §11 note that harness/workers' `spawn.py` calls
     `update_codex()` before the pane starts is rewritten to say the
     Supervisor calls it hourly (item 6).
   - `README.md`, its Supervisor timed-work paragraph and the
     `serve --config` settings it lists, which name `monitor.py` every 60
     seconds as the only recurring job (beside the retired launchd jobs
     booted out at each start). They are rewritten to name the hourly
     update and try of item 6, its setting and the commands `--config`
     names for it.

   No `.md` file names `bare.py --runtime` or `outside_check.py --client`.

## Preconditions

- Rows t-ah-20261128-035013 (docs/specs/no-ledger.md: the bare check runs
  the investigation review alone, with no file tool) and
  t-ah-20261127-120906 (docs/specs/git-hooks.md: no git hooks ship) have
  landed on main and are `done` there: lane 035013-1 by PR #435 and lane
  120906-1 by PR #445. Both rows are `done` on main.
  The owner chose on 2026-11-29 to do this work after those two and
  after the farm-rebuild work (row t-ah-20261124-171211,
  docs/specs/farm-rebuild.md), and to bring this Spec to the main that
  holds it (「farm-rebuild の後にする」; f-ah-20261129-191723). Lane
  171211-1's change landed on main by PR #568; on main f07365d4e, equal
  to origin/main (read 2026-12-02), the row is still `open` and the lane
  has no close record; the change being on main is what this work relies
  on (owner, 2026-12-02: 「main に入ったので足りる」). On that main `harness/farm/controller.py` and
  `harness/config/agent-supervisor.plist` are gone, the bare check's
  scripts are under `harness/barecheck/scripts/` and the barecheck
  skill is removed (docs/specs/bare-redundancy.md), and every file this
  Scope names as existing is present; `harness/config/models.toml` and
  `harness/workers/scripts/providers.py` are not, and this work adds them.
- The Supervisor on main f07365d4e (read 2026-12-02), whose `START_PATH` lane 031538-1 (docs/specs/supervisor-path.md, PR #583) changed after 48770dd48:
  - `supervisor.py start` starts the `serve` of its checkout with
    `INTERPRETER`, in a session of its own, with `START_ENV`'s variables
    the caller holds (`HERDR_SOCKET_PATH`, `HOME`, `USER`, `LOGNAME`,
    `SHELL`, `TMPDIR`, `SSH_AUTH_SOCK`, `__CF_USER_TEXT_ENCODING` and
    `AGENT_SUPERVISOR_STATE_DIR`) and `PATH` `START_PATH`, which holds
    `~/.local/bin`, `/opt/homebrew/bin`, `/usr/sbin` and `/sbin`. Nothing starts it at login or
    restarts it; the main session runs `start` on the owner's word
    (README "Resident Supervisor"). Its registry is under
    `~/.local/state/agent-harness/supervisor`.
  - The running `serve` (started 2026-12-02 05:22, after the last change
    to `supervisor.py` on main, 25b152f31 at 05:21) held in its environment (`ps eww`) only
    `HERDR_SOCKET_PATH`, `HOME`, `LOGNAME`, `PATH`, `SHELL`,
    `SSH_AUTH_SOCK`, `TMPDIR`, `USER`, `__CF_USER_TEXT_ENCODING` and
    `__PYVENV_LAUNCHER__`, its `PATH` being `START_PATH`. Under that
    `PATH`, `claude` is `~/.local/bin/claude` (2.1.334) and `codex` is
    `/opt/homebrew/bin/codex` (codex-cli 0.171.0, 0.173.0 after the
    measurement below). Started on 2026-11-29
    from an interactive session with only the variables `START_ENV` names,
    in a session of its own and a new empty directory, an `initialize` of
    `claude -p` with the Claude roles' `--settings` returned 14 models and
    the owner's account, a `claude -p` turn with `bare.py`'s isolating
    flags answered, and `codex login status` printed "Logged in using
    ChatGPT" (Claude Code 2.1.332).
  - Measured on 2026-12-02 from a process started as `start` starts
    `serve` (`INTERPRETER`, only `START_ENV`'s variables, `PATH`
    `START_PATH`, stdin closed, no terminal, a session of its own, a new
    empty directory), its children run the hourly job's commands:
    `claude update` exited 0 in 1.4 s, printing "Claude Code is up to
    date (2.1.334)"; `update_codex()`, finding `brew` at
    `/opt/homebrew/bin/brew` and `git` and `curl` in `/usr/bin`, upgraded
    the codex cask from 0.171.0 to 0.173.0 in 50.3 s; `codex debug models`
    under a new `CODEX_HOME` linking the owner's `auth.json` exited 0 in
    0.4 s with 12 entries; and codex-ops' `prompt_only` answered "ok" in
    4.2 s. On codex-cli 0.173.0, `codex features list` lists `fast_mode`
    and `ultrafast_mode`, and the binary holds the key
    `hide_rate_limit_model_nudge`; the other codex facts of these
    Preconditions were read on 0.171.0.
  - Started without `--config`, it runs `monitor.py once` every
    `monitor_seconds` (60), under `MONITOR_TIMEOUT_SECONDS` (50), as an
    event-loop subprocess (`run_monitor`, `asyncio.create_subprocess_exec`),
    the first as soon as it starts (`last_monitor` starts at 0); with
    `--config`, `scheduled()` takes `monitor_argv` from the file and runs
    nothing the file does not name. It runs the farm's rounds
    (`round.py`) as subprocesses from its farm thread while its event loop
    answers its socket (`rpc`, timeout 4 s). `handle` raises
    "unsupported operation" for an `op` it does not know, which the socket
    answers as `ok` false with that reason; sent `{"op": "model_lists"}`
    through `rpc`, the running `serve` answered at once and `rpc` raised
    `Refused("unsupported operation")` (2026-12-02, before and again
    after the restart at 05:22).
  - It sends a one-off notice through `send_notice`, which keeps nothing,
    to a registered session through the wake route its registry entry
    records. A session of its registry holds `repository`, `liveness`
    and, for a worker, `worker`, and none holds a `role` or `name`. Of the
    five sessions whose repository is the agent-harness main checkout and
    that are not workers, two were `open`, one `unknown` and two `closed`
    (read 2026-12-02, before and again after the restart at 05:22).
    `e.fault` records a job's fault in `faults`, which `audit` shows.
- The entries of the owner's `~/.codex/models_cache.json` (codex
  0.171.0, 12 entries, read 2026-11-30) hold no field naming a minimum
  client version; the cache names the `client_version` it was fetched
  for. Two `list` entries, `gpt-5.6-sol` and `gpt-5.6-terra`, hold an
  `upgrade` with `retirement_at` 2026-12-23.
- Codex's rate-limit model reminder, in openai/codex at tag
  `rust-v0.171.0`, the installed version, and on `main` (read
  2026-11-30): `codex-rs/tui/src/chatwidget/rate_limits.rs` sets
  `RATE_LIMIT_SWITCH_PROMPT_THRESHOLD` 90 and, once a rate-limit window's
  used percent reaches it, shows after the turn a picker titled
  "Approaching rate limits" whose items are "Switch to <model>" first,
  whose action overrides the turn context's model and effort, then "Keep
  current model" and "Keep current model (never show again)"; it is not
  shown while `notice.hide_rate_limit_model_nudge` is true, which the TUI
  reads from the loaded config, which holds the `-c` overrides (at the
  tag, `LocalSettings::from(&config)` takes `config.notices`; on `main`,
  `LocalSettings::from_layers` over `config_layer_stack`). The installed codex 0.171.0 holds the key
  `hide_rate_limit_model_nudge`, and the owner's `~/.codex/config.toml`
  `[notice]` sets only `hide_full_access_warning` (read 2026-11-30).
- With Claude Code 2.1.332 (measured 2026-11-30): the `initialize`
  response held `claude_code_version` `2.1.332`; the union of its
  entries' `supportedEffortLevels` was `low`, `medium`, `high`, `xhigh`
  and `max`; `claude --help` lists `--effort` as "(low, medium, high,
  xhigh, max)"; and each `assistant` line of a transcript held `version`
  `2.1.332`. The CLI reference (code.claude.com/docs/en/cli-reference)
  lists `ultracode` among `--effort`'s options, and the Agent SDK's
  `supportedEffortLevels` type lists the other five only.
- The owner's `~/.claude/settings.json` holds `modelSettings` with one
  entry, `claude-opus-5-5`, whose only key is `effortLevel` `high`; no
  `modelSettings` entry holds `maxEffortLevel`, and
  `~/.claude/settings.local.json` holds no `modelSettings` (read
  2026-11-29).
- The owner's `~/.claude/settings.json` sets `PostToolUse`, `PreToolUse`,
  `SessionStart`, `UserPromptSubmit` and `Stop` hooks, among them four
  `SessionStart` hooks (`herdr-agent-state.sh`, `human_input_stale.py`,
  `supervisor_signal.py`, `supervisor_waiter.py`). An `initialize` of
  `claude -p` in a new empty directory with only the Claude roles'
  `--settings` printed four `hook_started` lines before its response;
  with `--safe-mode`, `--strict-mcp-config` and
  `--disable-slash-commands` added, with or without
  `--setting-sources ""`, it printed none, and each returned the same 14
  models (measured 2026-11-29, Claude Code 2.1.332). `claude --help` says
  `--safe-mode` starts "with all customizations (CLAUDE.md, skills,
  installed plugins, hooks, MCP servers, …) disabled" while "Auth, model
  selection, built-in tools and plugins, and permissions work normally".
- The owner's choices, 2026-11-29:
  - writer Sonnet, the other roles Opus, all at effort high, named rather
    than taken from a CLI default (「やりたいのはmodel自体を変える、既定でsonnet & bare opus」,
    and for the reviewer 「既定opus」);
  - the pause and the other exceptions removed (「pausedとかも全部削除だな」);
  - providers as candidates, not removed (「全部外す、とかではなく既定で選べる選択肢の候補、にはできないのか？　サブスク系claude, サブスク系codex, サブスク系agy」);
  - the choice as one machine file;
  - the outside check repeated by the same choice;
  - the Codex-only mode removed;
  - the investigate agent kept on Opus;
  - the provider table;
  - an investigate agent's subagents left on Claude Code's own models
    (「今のまま」);
  - no per-repository override (「上書きをなくす」);
  - a Codex model with an announced `upgrade` refused (「選べないものとして断る」);
  - each provider version, model and effort tried once, which replaced
    comparing each turn's record before the work is taken
    (「報告を確定する前に照合する」) and the choices that followed from it
    (「/adopt の時に照合」, 「食い違いとして扱う」, 「adopt を断る」,
    「照合せずに adopt する」): 「確かめる必要があるのって、updateが入った直後くらいだよね？
    てことはそれを起点にするみたいなのってできないのか？」, then 「組み合わせごとに試す」;
    the try then moved from each start to the Supervisor, which also runs
    the updates hourly, reports to the main sessions and refuses nothing
    (item 6, with the owner's words quoted there);
  - `models.toml` read only as committed on main (「main に commit されたものだけ読む」);
  - a model that takes no effort not offered (「選択肢に出さない」);
  - Claude's Fable models offered like the others, with their usage-credit
    billing and consent prompt as Claude Code documents them
    (「選択肢に出す」);
  - `ultrathink` turned off in every Claude role (「全 Claude 役で無効にする」);
  - the providers' lists read and held by the Supervisor, and a start
    asking it (「Supervisor に問う」);
  - every role at standard speed: first a speed per role in
    `models.toml` (「models.toml で役ごとに決める」, for Codex's
    `service_tier` and Claude's `fast_mode`), then, told that Claude's
    fast mode bills only usage credits on a subscription and falls back
    to standard speed when they run out, that the setting alone does not
    turn it on for Fable 5.2, and that Codex's Fast uses more of the plan,
    fixed at standard for every role (「全役を標準に固定」);
  - a list the Supervisor could not read left until its next hourly
    read, with the main sessions told (「mainに連絡」);
  - a new Codex release installed at the next hourly update (「すぐ入れる」);
  - rounds in flight at landing left to stop on a worker with no
    recorded choice (「止まるのを受け入れる」);
  - the owner's own sessions' model and effort left to the UIs
    (「UI のまま」);
  - `providers.py` checking a `models.toml` before it lands
    (「providers.py で確かめられるようにする」);
  - a lane round keeping its choice to its end, stopping when the provider
    withdraws it, and switching during a round left to a TUI
    (「今回は維持、途中切替は Follow-up」);
  - the models and efforts read from each provider rather than written in
    the harness, and
    a list of them printed for the owner to choose from
    (「ここら辺はaiが自分でどれがいいか、を決めるというよりも選択肢を与えられる、みたいな形の方が良さそうだ。そもそもaiがそういうのを選ぶ余地を無くしたい」,
    「2で、かつ動的に動くことって可能？たとえばgpt5.6ってつい最近まではあったorあるけどなくなったんだよねそれをプロバイダーのやつ依存で捉えて、みたいな」);
  - agy left out of this work and taken up later, after its measured
    behaviour (Follow-ups): 「agy流石にキモすぎるな」, then 「followupsにするかぁ」.
- Decision records and an admitted Spec this Scope keeps, each current on
  main as read on 2026-11-29: d-ah-20261009-120938 (the first `deliver`
  starts a worker with its brief on the command line, and Codex takes
  later prompts by its thread), d-ah-20261009-190153 (the launch script run
  in the pane's idle shell), d-ah-20260930-134221 (a Codex pane worker
  starts with `DEPTH0_ARGS`, so it starts no subagent),
  d-ah-20261013-124703 (a writer works only round 1, and from round 2 a
  fixing reviewer takes the round's open items, so the roles of a round
  are a writer, a reviewer and the outside check), and
  docs/specs/escalation.md item 7 (Claude workers' denied tools). Of the
  decisions item 7 supersedes, d-ah-20261007-005052 and
  d-ah-20261119-175814 are already partly superseded (relations
  r-ah-20261119-180406 and r-ah-20261119-181702, extent `partial`), and
  d-ah-20261010-161500 is partly superseded by d-ah-20261013-124703 and
  d-ah-20261013-210432 (relations r-ah-20261013-124703 and
  r-ah-20261013-210435, each a partial supersession by its provenance).
  The parts this Scope changes still stand. Every decision item 7
  supersedes is on main (43a29dad2 read 2026-11-29, and 48770dd48 and
  f07365d4e read 2026-12-02, whose relations added since name none of
  them), and no
  relation supersedes d-ah-20261005-002700, d-ah-20261006-162029,
  d-ah-20261003-101812, d-ah-20261119-181603, d-ah-20261028-211649,
  d-ah-20261026-125400 or d-ah-20261026-125053; the relations naming
  them as their object are `constrained-by` and `enabled-by` only.
  Of what item 8 removes, the cross-runtime reviewer pairing is the
  default writer profile of d-ah-20261006-162029, which item 7 supersedes
  in part; no decision unit records the rest: `_dev/farm/codex-paused`
  came in commit 0eae78f8c (2026-11-08, after f-ah-20261107-225425), which
  added no unit, and the Codex-only mode in commit 79f2bbcd1 (2026-11-19),
  whose one unit, d-ah-20261119-175814, is the Codex pin item 7 names; no
  unit names `codex-paused`, `CODEX_PAUSE`, `workflowRuntime` or
  `workflow_runtime` (searched 2026-11-29).
  docs/specs/lane-sonnet.md is
  on main. Its Preconditions say that, with no `fallbackModel` set
  anywhere, a Claude worker whose model is unavailable is not moved to
  another model: the CLI shows the error, which ends the turn.
- The providers' installs and updates:
  - `claude update --help` says "Check for updates and install if
    available; package-manager installs update through the package
    manager". Claude Code here is the native install, and Claude Code
    documents that a native install updates itself in the background, on
    starting and periodically while running, with the new version taking
    effect at the next start (code.claude.com/docs/en/setup, read
    2026-11-29). No settings file of the owner sets `DISABLE_AUTOUPDATER`
    or `autoUpdates`.
  - None of the `.claude` settings files of agent-harness and of the
    repositories under `~/Projects` sets `maxEffortLevel`,
    `availableModels`, `model` or `effortLevel` (searched 2026-11-29).
  - `codex` is the Homebrew cask (`/opt/homebrew/bin/codex` links into
    `Caskroom/codex/0.171.0`), which `update_codex()` updates;
    `spawn.py` is its one caller (main f07365d4e, read 2026-12-02).
- Claude settings, read 2026-11-29 with Claude Code 2.1.332:
  - The owner's `~/.claude/settings.json` holds `"switchModelsOnFlag":
    false`, and neither it nor `~/.claude/settings.local.json` sets
    `fallbackModel`, `availableModels`, `maxEffortLevel`, `modelOverrides`
    or `modelPicker`. No managed settings file exists
    (`/Library/Application Support/ClaudeCode/` is absent). No
    `.claude/settings.json` or `.claude/settings.local.json` of
    agent-harness or of the repositories under `~/Projects`
    sets either key, `maxEffortLevel`, `modelOverrides` or `modelPicker`.
    No `ANTHROPIC_` variable (such as `ANTHROPIC_MODEL`,
    `ANTHROPIC_DEFAULT_*_MODEL` or `ANTHROPIC_CUSTOM_MODEL_OPTION`) is set in
    this session's environment or the herdr server process's environment.
    No MDM policy holds Claude Code settings (`/Library/Managed Preferences`
    is absent, and `defaults read com.anthropic.claudecode` names no
    domain). The `initialize` response names the account as a personal
    Claude Ultra subscription, not an organization with an admin console
    from which server-managed settings come. `flags.py` passes no
    `--fallback-model`.
  - `CLAUDE_CODE_EFFORT_LEVEL`, which Claude Code ranks above `--effort`,
    is set in none of: this session's environment, the herdr server
    process's environment, `launchctl`, and the owner's shell profiles.
    `harness/config/settings.toml` declares the `env` of the owner's
    Claude settings as its whole value, holding only
    `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE`, and install removes any other entry.
    No `.claude/settings*.json` of agent-harness or of the repositories
    under `~/Projects` holds an `env` table (read 2026-11-29). The
    running `serve` holds neither it nor any `ANTHROPIC_` variable in its
    environment (read 2026-12-02, above).
  - Claude Code documents: with `switchModelsOnFlag` `false`, "where no
    dialog can show, such as a `-p` run, the flagged request ends as an
    error" (settings-reference), or "ends the turn with a refusal"
    (model-config); unset, it switches automatically. The
    settings-reference `fallbackModel` entry says: "Without a chain, Claude
    Code retries the same model and then surfaces the server's error, and
    you retry or switch models yourself", with the default "unset, so a
    failed request isn't retried on another model" (read 2026-11-29).
    Of a model named with `--model` that `availableModels` blocks,
    model-config ("Restrict model selection") says: "Claude Code replaces
    the value at startup with a warning naming both the requested and
    substituted models, and the session starts on the default model"; an
    entry matches a model family such as `sonnet`, a version prefix, which
    "also matches later model IDs that extend it with another segment", or
    a full model ID (read 2026-12-02). The same page says:
    "Claude Code then pauses at a flagged request that would switch
    models and gives you two options: switch to the fallback model, or
    edit the prompt and retry", "After a fallback, the session continues
    on the fallback model", and "When the fallback target is blocked by
    `availableModels`, Claude Code doesn't show the prompt. The flagged
    request ends with the refusal" (read 2026-11-30). Measured on
    2026-11-30 with `--settings '{"availableModels":["claude-haiku-5-5"]}'`
    and `bare.py`'s isolating flags: `--model claude-haiku-5-5` ran on
    `claude-haiku-5-5`, and `--model claude-sonnet-5-5` ran on
    `claude-opus-5-5`. Measured again on 2026-12-02 (Claude Code 2.1.333)
    with `--output-format stream-json --verbose`, the second run exited 0
    with nothing on stderr; its stream held a `system` line of level
    `warning` reading "Model \"claude-sonnet-5-5\" is restricted by your
    organization's settings. Using claude-opus-5-5 instead.", and its
    `assistant` line named `claude-opus-5-5`.
  - Measured on 2026-12-02 (Claude Code 2.1.333) with `--settings`
    holding `"availableModels": ["claude-sonnet-5-5"]`,
    `"switchModelsOnFlag": false` and `CLAUDE_CODE_DISABLE_WORKFLOWS` `1`,
    `--model claude-sonnet-5-5`, `--allowedTools WebFetch` and
    `--disallowedTools` `Monitor`, `Agent` and `Workflow`: WebFetch
    fetched https://example.com and the answer quoted its title "Example
    Domain"; the run exited 0 with no warning line, and its result's
    `modelUsage` named `claude-sonnet-5-5` and `claude-haiku-5-5`, the
    latter outside the allowlist.
  - Measured three times each on 2026-12-02: an `initialize` of `claude
    -p` with `bare.py`'s isolating flags and the Claude roles'
    `--settings` answered in 0.2 to 0.3 s and the process ended at 1.1 s
    (14 models, Claude Code 2.1.333), and `codex debug models` under a new
    `CODEX_HOME` linking the owner's `auth.json` ended in 0.4 to 0.6 s (12
    entries, codex-cli 0.171.0).
  - The sub-agents page (code.claude.com/docs/en/sub-agents, read
    2026-12-02) says: "If an `availableModels` allowlist in your settings
    blocks the model set for a subagent other than `web-fetch`, the
    subagent runs on the first of these that applies: 1. For a blocked
    family alias, the newest permitted version in that family, on
    providers that support this substitution 2. The model in
    `CLAUDE_CODE_SUBAGENT_MODEL`, if you set it, under these same rules
    3. The main conversation's model, or the spawning subagent's model
    for a nested subagent". It lists Explore's model as "the parent
    conversation's model. When the parent conversation runs Fable,
    Explore runs on Opus or stays on Fable, based on how you connect",
    with a Claude subscription "the Opus model that the `opus` alias
    resolves to", Plan's as inheriting from the parent
    conversation and general-purpose's as "the parent conversation's
    model by default", and `statusline-setup` on Sonnet and
    `claude-code-guide` on Haiku. Neither the owner's Claude settings,
    the repository's `harness/config/*.toml` nor this machine's
    environment sets `CLAUDE_CODE_SUBAGENT_MODEL` (searched 2026-12-02).
  - Model-config says an `availableModels` version prefix "also matches
    later model IDs that extend it with another segment" (read
    2026-12-02). Claude Code 2.1.333 holds an `availableModelsMatch`
    setting, `prefix` (the default) or `exact`, which its own description
    says "stops a model ID entry from allowing other versions". Measured
    on 2026-12-02 with `bare.py`'s isolating flags and `--settings`:
    `availableModels` `["claude-haiku-5"]` let `--model claude-haiku-5-5`
    run on `claude-haiku-5-5`, and `["claude-opus-5"]` let `--model
    claude-opus-5-5` run on `claude-opus-5-5`, each with no warning line,
    with `availableModelsMatch` `exact` beside it and without.
  - The workflows page (code.claude.com/docs/en/workflows, read
    2026-12-02) says: "Set `CLAUDE_CODE_DISABLE_WORKFLOWS=1`. Read at
    startup, so it applies wherever you set it", and "When workflows are
    disabled: The `ultracode` keyword no longer triggers a run, and the
    **Ultracode** toggle is removed from `/effort`"; it calls
    "Ultracode" "a Claude Code setting that turns on automatic workflow
    orchestration for the session", and says the keyword does not start
    a workflow in "a prompt passed with `-p`". Measured on 2026-12-02
    with `bare.py`'s isolating flags: the `init` line of a `claude -p`
    turn listed the `Workflow` tool with no `--settings`, and did not
    with `--settings '{"env":{"CLAUDE_CODE_DISABLE_WORKFLOWS":"1"}}'`,
    nor with `--disallowedTools=Monitor,Agent,Workflow`, the tools
    `flags.py` `CLAUDE_DENIED_TOOLS` denies. The owner's
    `~/.claude/settings.json` sets no `ultracode` key.
  - Claude Code documents that `ultrathink` typed at the terminal prompt
    raises that turn to `xhigh` (from v2.1.311), and that setting
    `CLAUDE_CODE_DISABLE_ULTRATHINK` to `1` "in your shell or in a settings
    file" turns the keyword off, including its in-context instruction
    (from v2.1.316; model-config, "Use ultrathink for one-off deep
    reasoning"). Claude Code is 2.1.332 here.
  - `bare.py` `argv` passes `--setting-sources ""`. Measured on
    2026-11-29: under `--safe-mode --setting-sources ""`, a `--settings`
    JSON still took effect (an `env` entry it set was seen by the run's
    shell).
- What each provider offers, and what it does with an effort it does not
  support, measured on 2026-11-29:
  - Claude Code 2.1.332 answered an `initialize` control request on
    `claude -p --input-format stream-json --output-format stream-json
    --verbose` with a `models` list. Each entry holds `value`, `resolvedModel` and,
    for a model that takes an effort, `supportsEffort` and
    `supportedEffortLevels`: `claude-opus-5-5` and `claude-sonnet-5-5`
    list `low` to `max`, `claude-opus-4-6` lists `low`, `medium`, `high`
    and `max`, and `claude-haiku-4-5-20251001` lists none.
  - The same list held `haiku` resolving to `claude-haiku-5-5`, and
    `fable` resolving to `claude-fable-5-2`, beside `claude-fable-5-1` and
    `claude-fable-5`, each listing `low` to `max`. No field of an entry
    says whether the model bills usage credits. Claude Code documents that,
    depending on the plan and seat tier, Fable usage can bill to usage
    credits; that an interactive session can then show a consent prompt to
    continue on Fable or switch to the default model, which mid-session
    either ends the turn or continues it on the default model; and that
    with `-p` "Claude Code never asks for consent" and bills the request
    without asking (code.claude.com/docs/en/model-config, read
    2026-11-29). The same section says: "When you're signed in with
    `/login` and continue on Fable at the terminal or in VS Code, Claude
    Code saves that choice for later sessions", "The mid-session prompt
    waits until you answer", and "If you send a message while the prompt
    is open, the turn can end the same way"; it does not give the
    options' order or which is selected first, and names no setting that
    turns the prompt off or answers it (read 2026-12-02).
  - The transcript of a `claude -p` session holds, on each `assistant`
    line, `message.model` (`claude-opus-4-6`) and `effort` (`high`).
    Of the `assistant` lines of the 400 transcripts last written under
    `~/.claude/projects/`, read 2026-11-29, every one of `claude -p` runs
    (`entrypoint` `sdk-cli`), on `claude-opus-5-5`, `claude-sonnet-5-5`,
    `claude-haiku-5-5` and `claude-opus-4-6`, held `message.usage.speed`
    `standard`; eleven lines of interactive sessions of Claude Code 2.1.197
    to 2.1.293 held no `speed`, and `<synthetic>` lines hold it null. The Claude API documents that every
    response's `usage.speed` names the speed that served it, `fast` or
    `standard` (platform.claude.com/docs/en/build-with-claude/fast-mode,
    read 2026-11-29).
  - The `initialize` response's model entries hold `supportsFastMode`
    true for `claude-opus-5-5`, `claude-fable-5-2`, `claude-opus-5` and
    `claude-opus-4-8`, and no such field for the others, among them
    `claude-sonnet-5-5`. With `--settings '{"fastMode":false}'` its
    `fast_mode_state` was `off`, and with `'{"fastMode":true}'` `on`
    (measured 2026-11-29). With `--settings`
    `'{"fastMode":false,"env":{"CLAUDE_CODE_DISABLE_FAST_MODE":"1"}}'`,
    and with the same but `"fastMode":true`, `fast_mode_state` was `off`
    and `fast_mode_disabled_reason` `disabled_by_env`; with no `--settings`
    and with `'{"fastMode":false}'` alone the reason was
    `sdk_opt_in_required` (measured 2026-11-29, Claude Code 2.1.332, each
    in a new empty directory). The Agent SDK's TypeScript reference lists
    `disabled_by_env` among the codes of that field
    (code.claude.com/docs/en/agent-sdk/typescript, read 2026-11-29). Claude Code documents that `/fast` and
    `"fastMode": true` in the user settings file persist across sessions,
    and that fast mode set on a model without it leaves the session on
    that model with fast mode off (code.claude.com/docs/en/fast-mode,
    read 2026-11-29). No settings file of the owner sets `fastMode`.
    The same page says "On Fable 5.2, fast mode persists only if you
    turned it on while using Fable 5.2" and "Another option to disable
    fast mode entirely is to set `CLAUDE_CODE_DISABLE_FAST_MODE=1`".
    The same page says that on subscription plans fast mode "is available
    via usage credits only", drawing on them "even if you have remaining
    usage on your plan"; that Claude Code retries a fast request rejected
    for spent credits at standard speed; that on Fable 5.2 the setting
    "alone has no effect until you run `/fast` while using Fable 5.2";
    and that fast mode for Opus 4.8 is removed on 2026-11-30. The Codex
    catalog describes its `priority` tier as "2x speed, increased usage"
    or "1.5x speed", by model.
  - A bare check that `investigate.py idle` started on 2026-11-29, with
    `bare.py` `argv`'s flags and its `--session-id`, left its transcript
    under `~/.claude/projects/`, in the directory named after its tree in
    the temporary directory, with `message.model` `claude-opus-5-5` and
    `effort` `high` on each `assistant` line.
  - `claude -p --model claude-haiku-5-5 --effort high "/lowfx"`, whose
    project skill `lowfx` sets `effort: low` in its frontmatter, recorded
    `effort` `low` on its `assistant` line. No skill, command or plugin a
    role loads today sets `effort` or `model` in its frontmatter: none
    under `~/.claude/skills`, `~/.claude/commands`, the enabled plugins
    (`pyright-lsp`, `slack`), or the `.claude` and `skills` directories of
    agent-harness and of the repositories under `~/Projects`
    (searched 2026-11-29). This investigation's own transcript recorded
    `effort` `high` on every line, and its requests `output_config`
    `effort` `high`, the turns answering a pasted message with the keyword
    "ultrathink" among them; the documented raise to `xhigh` is for the
    word typed at the terminal prompt (above).
  - In the spawn ledgers of the 40 most recent lane rounds, read
    2026-11-29, 41 Claude entries hold `model` and `effort` null, 2 Claude
    writer entries hold `claude-sonnet-5-5` and `high`, and 1 Codex entry
    holds `gpt-6.1-sol` and `high`. A lane round resumes a worker by
    `deliver.py --answer-id` to its recorded `pane_id` (`round.py` `run`),
    not by starting it again (main f07365d4e). `scripts/investigate.py`
    `notify` and `tell` deliver to the investigate agent's tab through
    `deliver.py`, which reads the pane's `agent_status` before a later
    prompt and refuses only when it cannot read it. `scripts/investigate.py` starts a Codex
    investigate agent with `spawn.py --kind codex` and a Claude one with
    `spawn.py -- ` and `agent_argv`.
  - `harness/workers/scripts/codex_client.py` is a link to
    `skills/codex-ops/scripts/client.py` (main f07365d4e).
  - `claude -p --model claude-opus-4-6 --effort xhigh` exited 0, with
    nothing on stderr in text or stream-json output, and its transcript
    recorded `"effort":"high"` (f-ah-20261129-142835). Claude Code
    documents that an unsupported level falls back to the highest
    supported level at or below it (code.claude.com/docs/en/model-config).
  - `~/.codex/config.toml` sets no `model_catalog_json`, so the catalog is
    not read from a local file.
  - `codex debug models` (codex-cli 0.171.0) printed the entries of
    `~/.codex/models_cache.json` (`fetched_at`, `etag`, `client_version`,
    `models`), each with a `base_instructions` field the cache's entries do
    not hold and otherwise equal (f-ah-20261129-154046), refreshing the cache when it was a few
    minutes old and reusing it when it was a minute old. Under a new
    `CODEX_HOME` holding only a link to the owner's `auth.json`, it wrote
    that home's `models_cache.json` and printed its 12 entries the same
    way. With `HTTPS_PROXY`, `HTTP_PROXY` and
    `ALL_PROXY` pointing at a closed port and the cache about four minutes
    old, it exited 0 with nothing on stderr, left the cache unchanged, and
    printed the catalog `--bundled` prints: 14 entries, among them
    `gpt-5.5`, `gpt-daybreak-blue-latest` and `gpt-daybreak-red-latest`,
    which the service's 12 do not hold (f-ah-20261129-152129). Each entry
    holds `slug`, `visibility` (`list`, or `hide` for `gpt-reserve` and
    `codex-auto-review`), `supported_reasoning_levels` (objects with
    `effort` and `description`) and `upgrade` (an object with `model`,
    `migration_markdown` and `retirement_at`, or null).
  - Under a new `CODEX_HOME` holding only a link to the owner's
    `auth.json`, `codex debug models` printed, less `base_instructions`,
    the same 12 entries as that home's new cache and as the run under the
    owner's `~/.codex`, with the same `etag` and `client_version` 0.171.0,
    and left the link in place. The owner's `~/.codex/config.toml` sets
    `model`, `model_reasoning_effort` and `service_tier`, and no
    `model_providers` table or `model_catalog_json`.
  - The Codex CLI reference lists `codex debug models` as `experimental`:
    "Print the raw model catalog Codex sees, including an option to
    inspect only the bundled catalog" (learn.chatgpt.com/docs/cli/reference,
    read 2026-11-29).
  - `codex app-server`'s `model/list`, asked after `initialize` and
    `initialized` with the same closed-port proxy, answered with no error
    and 11 models of the bundled catalog, among them `gpt-5.5`, and left
    the cache unchanged; only its stderr log said "failed to refresh
    available models". With the network open it listed the 10 `list`
    entries of the service's catalog.
  - The catalog sets `upgrade` on `gpt-5.6-sol` (to `gpt-6.2-sol`) and
    `gpt-5.6-terra` (to `gpt-6.1-terra`), each retiring 2026-12-23, and on
    no other entry. In a herdr pane, `codex -m gpt-5.6-sol` with
    `DEPTH0_ARGS` and the bypass flag showed "GPT-5.6 Sol retires on
    December 23, 2026. Switch to GPT-6.2 Sol to continue working in Codex."
    with "› 1. Try new model" selected and "2. Use existing model", and
    herdr read the pane `idle`. `~/.codex/config.toml` was unchanged after
    the run.
  - A rollout's `turn_context` lines hold `model` and `effort`; no line of
    it names a model the service answered with.
  - Under a new `HOME` and `CODEX_HOME` as `prompt_only` makes them, with
    its profile, `PROMPT_ONLY_ARGS` and `DEPTH0_ARGS`, a `codex exec
    --json` turn run with `-m gpt-6.1-sol` and
    `model_reasoning_effort=low` in place of the pin exited 0 and left a
    rollout under that home's `sessions/` whose `turn_context` named
    `gpt-6.1-sol` and `low`; the `auth.json` link was still a link
    (codex-cli 0.171.0, 2026-11-29).
  - A service reroute is not written to the rollout. In the source of
    codex-cli 0.171.0 (tag `rust-v0.171.0` of github.com/openai/codex),
    `codex-rs/rollout/src/policy.rs` lists `EventMsg::ModelReroute` among
    the "Transient, non-durable events" it does not persist. `codex exec
    --json` turns it into a completed `error` item whose message is
    `model rerouted: FROM -> TO (REASON)`
    (`codex-rs/exec/src/event_processor_with_jsonl_output.rs`), and the
    app-server sends it as `model/rerouted` with `fromModel`, `toModel`
    and `reason`, whose one value is `highRiskCyberActivity`
    (learn.chatgpt.com/docs/app-server.md and the protocol schema, read
    2026-11-29). No rollout under `~/.codex/sessions/` holds the word
    `reroute`.
  - Each catalog entry holds `service_tiers`, a list of objects with
    `id`, `name` and `description`; every entry today lists one, `id`
    `priority` named "Fast". The config reference says of `service_tier`:
    "Use `fast` or another tier advertised by the active model;" and
    "`fast` maps to the request value `priority`."
    (learn.chatgpt.com/docs/config-file/config-reference, read
    2026-11-29); it does not say what `default` or an unset key does.
    Measured with codex-cli 0.171.0, in a home as `prompt_only` makes it,
    `-m gpt-6-luna` at `low`: `-c service_tier=` `default`, `priority`
    and `fast` each exited 0 with no `error` item, and `bogus` exited 0
    with the `error` item "Configured service tier `bogus` is not
    advertised as supported for model `gpt-6-luna` and will be omitted
    from requests." The rollout's `event_msg` line held
    `payload.thread_settings.service_tier` as given (`default`,
    `priority`); its `turn_context` lines hold no tier. In the source of
    codex-cli 0.171.0 (`codex-rs/protocol/src/config_types.rs`),
    `SERVICE_TIER_DEFAULT_REQUEST_VALUE` is `"default"`, the
    "Request/config sentinel for explicit standard routing", which "means
    the user intentionally selected no service tier, so model catalog
    defaults should not apply"; `fast` and `priority` both map to the
    request value `priority` (`ServiceTier::from_request_value`), which
    `codex-rs/core/src/config/mod.rs` drops when the fast-mode feature is
    off. In the same source (`codex-rs/features/src/lib.rs`),
    `fast_mode` and `ultrafast_mode` are stable features on by default,
    and `service_tier_enabled` gates `ultrafast` on `ultrafast_mode`,
    `flex` on nothing, and every other tier on `fast_mode`; the config
    reference documents `features.fast_mode` as "Enable Fast mode controls
    advertised by the active model (stable; on by default)". Measured on
    2026-11-30 the same way: with `-c features.fast_mode=false`,
    `service_tier=default` exited 0 with `thread_settings.service_tier`
    `default` and no `error` item, as without it, and
    `service_tier=priority` exited 0 with no `service_tier` in
    `thread_settings` and no `error` item. `codex features list` (codex-cli
    0.171.0, 2026-12-02) shows `fast_mode` and `ultrafast_mode` stable and
    on, and with `-c features.ultrafast_mode=false` shows `ultrafast_mode`
    false.
  - codex-ops' `outcome()` fails a run on an `error` event with no
    `turn.completed` after it and on `turn.failed`, and reads no item
    (`skills/codex-ops/scripts/client.py`); the reroute and the left-out
    tier above are completed items of type `error`.
  - `codex exec -m gpt-6-luna -c model_reasoning_effort=ultra`, an effort
    the catalog does not list for that model, exited 0 and its rollout
    recorded effort `medium` (f-ah-20261129-142811). An effort outside the
    API's values (`bogus`) failed with a 400.
- Measured on 2026-11-29: under `--settings '{"maxEffortLevel":"medium"}'`,
  the `initialize` response listed `supportedEffortLevels` `low` and
  `medium` only for every model. Claude Code documents that a higher level
  runs at the cap, and that the lowest cap of any scope applies
  (code.claude.com/docs/en/settings-reference and /settings).
- A Claude check under `--setting-sources ""` did not take the owner's
  `switchModelsOnFlag` (f-ah-20261129-142744, item 1).
- Codex subagents, measured on 2026-11-29 with codex-cli 0.171.0:
  `codex exec` with `DEPTH0_ARGS` (`-c agents.enabled=false`,
  `--disable multi_agent_v2`, `--disable multi_agent`), which codex-ops'
  `tui_args` passes to every Codex pane worker under d-ah-20260930-134221,
  recorded `multi_agent_version` `disabled` in the rollout's
  `turn_context`, and no `spawn_agent`, for `gpt-6.1-terra` at `ultra`,
  `gpt-6-astra` at `high`, `gpt-5.6-luna` at `high`, and `gpt-6-luna`
  asked for `ultra`, which ran at `medium` (above). `codex debug models` lists `multi_agent_version` `v2` for the
  first two and the pin `gpt-6.2-sol`, and `v1` for `gpt-5.6-luna`.
## Follow-ups

- Once this work is on main, read the transcripts or rollouts of the
  writer, the reviewer and the outside checks of the first lane round
  started after it. Confirm that every turn of each one's own
  conversation ran on the model and effort its choice names.
- Investigate adding agy (Antigravity CLI) as a third provider of the
  provider table, for the roles where it can run. This investigation
  measured agy 1.5.19 on 2026-11-29 and found, among others:
  - in a herdr pane, agy stops on a folder-trust prompt in every folder
    and worktree it has not seen, even under a trusted parent, while print
    mode (`-p`) asks nothing;
  - in `--input-format stream-json`, a prompt given with `-p` is dropped,
    and the prompt goes on stdin;
  - a message longer than about 190 KB is cut without notice (185,000
    bytes reached it whole, 200,000 did not);
  - print mode offers no page-fetch tool, though `init` lists
    `read_url_content`, so it reads the web only through `search_web`;
  - a model name with an effort suffix refuses a different `--effort`;
  - permission rules live in `~/.gemini/antigravity-cli/settings.json`,
    and a check can run under a HOME of its own holding a `Library` link.

  The same investigation decides whether agy may be the `investigate`
  provider.

  The owner put agy out of this work on 2026-11-29 (「agy流石にキモすぎるな」,
  「followupsにするかぁ」), having earlier asked for it as a candidate
  (「サブスク系claude, サブスク系codex, サブスク系agy」).
- Investigate a TUI in which a person changes a role's provider, model and
  effort, including during a lane round, as the Claude and Codex apps let
  a person switch models mid-conversation. It decides how such a change
  reaches a round in flight and how it bears on the two clean outside
  checks by one choice (owner, 2026-11-29: 「将来的にはtuiも用意し、人間がuiでいじれる感じにしようかなって思っているんだよね。てことは途中で切り替えられるのも想定しておく必要がある」).
- Investigate moving into the repository, applied by the Supervisor,
  what the harness relies on that lives only in private or temporary
  directories, under `~/.local`, or in a provider's own settings, beyond
  the model choice of this work (owner, 2026-11-29: 「もっとsupervisorに集約できるものがあったらどんどん集約していきたい。
  個人的にprivateやtmp, .local, プロバイダーにしかない設定などは全部集約されていくべきだと思っている」,
  with the settings kept in the repository and the Supervisor applying
  them: 「リポジトリに置き Supervisor が当てる」, and the rest left to a
  separate investigation: 「モデル関係だけここ、残りは別調査」).
- Investigate taking herdr out: the Supervisor would start each worker
  headless and hold its process, its state and its later prompts (owner,
  2026-11-29: 「herdrへの依存もなくしてsupervisorに一本化できたらいいんだけどね」,
  and chose a separate investigation for it).
- Investigate moving every hook the harness sets in Claude Code into the
  Supervisor, so the harness no longer relies on Claude Code's hooks
  (owner, 2026-11-29: 「正直hookって全部supervisorに移行しようと思っているんだよね。claudeの機能に依存するものを無くそうと思っている.」,
  as a Follow-up of its own: 「別の Follow-up にする」).
- Remove the empty file `_dev/farm/codex-paused` from the main checkout,
  which nothing reads once this work is on main.

## Non-goals

- Nothing switches a role's provider or model when that provider stops
  answering, or moves work in flight from one provider to another. Idea
  row t-ah-20261126-191843 holds that.
- No agent hook of `harness/config/hooks.toml` is added for Codex.
- Claude and Codex workers keep herdr as their terminal layer.
- How a lane round sees a Claude pane worker waiting at its Fable
  usage-credits consent prompt is not changed, and nothing keeps a later
  prompt `deliver.py` sends from answering that prompt, whose answer to
  continue on Fable Claude Code saves for later sessions (owner,
  2026-12-02: 「受け入れて書き直す」).
- Nothing reads the Codex catalog between two hourly reads, so a model
  the service marks with `upgrade` in that time is not refused until the
  next read (owner, 2026-11-30: 「1 時間のずれは受け入れる」).
- Nothing narrows a role's `availableModels` entry to the one version it
  names: an entry also permits the model ids that extend it, and
  `availableModelsMatch` is not passed, `exact` having had no effect in
  `--settings` (Preconditions; owner, 2026-12-02: 「受け入れて Non-goals
  に書く」).
- Nothing limits or reports the usage credits a role chosen on a Fable
  model bills.
- Nothing checks `models.toml` against the providers' lists on its own
  before a change lands.
- Nothing reads a role's own transcript or rollout: the Supervisor's try,
  run with the owner's settings and extensions kept out, is the only look
  at how a combination runs, and a difference that the settings, hooks or
  `~/.codex/config.toml` a pane worker loads would make is not seen by it. A role running on another
  model or effort than its choice is not detected; among such switches
  are a Codex safeguard rerouting a request
  (learn.chatgpt.com/docs/cyber-safety), which the rollout does not hold;
  a skill or command whose frontmatter sets `effort` or `model`, none of
  which a role loads today (Preconditions); a Claude turn continued on the
  default model at Fable's usage-credits consent prompt; and a role
  started on a version Claude Code installed before the next hourly pass
  tried it.
- No record of a try is removed or expires; a combination with a record
  is not tried again.
- The owner's own sessions keep the model and effort the owner picks in
  Claude Code and Codex: `~/.claude/settings.json` `model`, `effortLevel`
  and `modelSettings`, and `~/.codex/config.toml` `model` and
  `model_reasoning_effort`, stay written by their UIs, and
  `scripts/render_harness.py` `UI_OWNED_SETTINGS_KEYS` is not changed
  (owner, 2026-11-29: 「UI のまま」).
- Claude Code's own updating is not turned off or changed.
- The harness keeps no list of its own of deprecated or retired models.
- This work does not restart the resident Supervisor (owner, 2026-11-30:
  「着地のときに自分でやる」).
- Nothing handles an update that does not end. Such an update keeps
  every later pass from starting until it is gone and the Supervisor is
  started again, a Codex update that an earlier Supervisor left running
  holding the next one at `update_codex()`'s lock (item 6):
  the lists are not read again and nothing is tried, the owner having
  been told once the update reached its 10-minute limit (item 6) (owner,
  2026-12-02: 「終わらないことなどない気がするんだけど」, then 「OK」).
- Nothing keeps Claude Code's own helper requests on a role's chosen
  model: WebFetch's reading of a fetched page, for one, runs on a model
  Claude Code picks, outside the role's `availableModels`, and is not a
  turn of the role's own conversation (Preconditions; owner, 2026-12-02:
  「OK」).
- The Supervisor tries a combination only in its hourly pass: a choice
  newly on main runs untried until the next pass, and a choice a round in
  flight holds that main no longer names is not tried (owner, 2026-11-29:
  「1 時間ごとだけ」).
- Lane rounds in flight when this work lands are not drained or carried
  over; how they stop is item 3's (owner, 2026-11-29: 「止まるのを受け入れる」).
  Nothing orders when this work lands among other lanes; that is the
  owner's choice (owner, 2026-12-02: 「このspec最後に入れるかぁ」).
- Nothing moves a checkout's local `main` except as landing does today;
  fast-forwarding and pushing main otherwise are the owner's acts.
- Nothing keeps the hourly Codex update from overlapping a Codex run or a
  pane start, as `spawn.py`'s update today does not keep it from
  overlapping other Codex processes.
- Nothing prepares for a Claude Code release that makes `--bare` the
  default of `-p`. Claude Code documents that `--bare` "will become the
  default for `-p` in a future release" and that in bare mode it "never
  reads OAuth credentials or the system keychain", with no release named
  and no flag to opt out (code.claude.com/docs/en/headless, read
  2026-11-30; owner, 2026-11-30: 「そのときに直す」).
- Nothing serializes a refresh of the owner's Codex login among the codex
  processes that use the owner's `auth.json`: the Supervisor's list reads
  and tries link it into their homes as codex-ops' prompt-only call links
  it today, while pane workers and the owner's sessions use it in
  `~/.codex`. OpenAI's auth guide says not to share one `auth.json`
  across concurrent jobs, that Codex refreshes it when `last_refresh` is
  older than about 8 days or on a `401`, and names "another machine or
  concurrent job rotated the token first" as a reason to log in again
  (learn.chatgpt.com/docs/auth/ci-cd-auth, read 2026-11-29).
- No provider beyond `claude` and `codex` is added; agy is left to
  Follow-ups.
- The model map of `scripts/render_harness.py`, which maps Claude typed
  agents onto Codex custom agents, is not changed. codex-ops' pin stays
  the model and effort of every Codex dispatch outside the five roles.
- This work adds nothing to any Claude or Codex settings file of the
  owner, `harness/config/settings.toml`'s managed `env` included; what it
  sets reaches a role only through that role's own flags. Claude Code
  itself may still save an answer to a Fable usage-credits consent
  prompt given in a pane role for later sessions (item 1).
- Nothing measures or compares how the providers or models do.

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
