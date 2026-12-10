# tool-approval

## Aim

Every agent the harness starts, through the host or, until the switch, in
herdr, runs the harness's guards as its vendor's own hooks, given from two
least templates the repository holds, one for Claude Code's settings and
one for Codex's hooks, each in that vendor's own shape; the Supervisor
relays no tool call and judges none itself, and what the templates do not
set is left to the vendor (owner, 2026-12-10, in leave-herdr's tab:
「大半のものはvenderに委ねるべきだ。supervisortomlが担当するのは,最低限設けるべき設定ぐんだ。それ以上のものには触れない。」;
in agent-host's tab:
「完全にやめるか。でclaudesettingjsonとcodexhooksjsonの最低限テンプレートを作ろうか」,
then 「b」, to the templates being tool-approval's; in this tab: 「1」, to
two templates in the vendors' own shape in place of `hooks.toml`,
`settings.toml` and `supervisor.toml`).

## Scope

1. Two templates stand in the repository:
   - `harness/config/claude-settings.json`, in the shape of a Claude Code
     settings file, holding `disableSkillShellExecution` `true`; `env`
     with `AGENT_HARNESS_GIT_GUARD` `"1"` and
     `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` `"30"`; `enabledPlugins` with
     `"agent-harness@inline"` `true` (item 5); and `hooks` with nine
     guards: on `PreToolUse`, `exec-guard`, `heredoc-guard` and
     `idle-wait-guard` on `Bash`, `clean-fork` on `Agent|Task`,
     `spec-guard` on `Bash|Write|Edit|MultiEdit` and `page-guard` (item 3)
     on every tool; on `PostToolUse`, `visual-guard`, `render-guard` and
     `shape-guard` on `Edit|Write`;
   - `harness/config/codex-hooks.json`, in the shape of Codex's
     `hooks.json`, holding on `PreToolUse` `exec-guard`, `heredoc-guard`
     and `idle-wait-guard` on `Bash`, `spec-guard` on `Bash|apply_patch`
     and `page-guard` on every tool, and on `PostToolUse` `visual-guard`,
     `render-guard` and `shape-guard` on `apply_patch`; `clean-fork` is
     left out, as a Codex agent at depth 0 starts no subagent (owner,
     2026-12-10: 「1」, to giving Codex the same guards on the kinds of call
     it makes, after 2026-12-08's
     「そういうcodexとclaudecodeで場合分けしないようにしたい.」).

   Each hook's command carries the `AGENT_HARNESS_HOOK=<id>` mark it
   carries now, and names the Python and the main checkout by the
   placeholders `{python}` and `{root}`, filled where the template is
   given (items 2 and 4) as `scripts/render_harness.py` fills them now;
   for a Codex investigate agent, `spec-guard`'s command also gets the
   arguments naming its investigation and main checkout, as
   docs/specs/stay-in-main.md item 2 gives them, in both items.
   `obs-budget` is in neither: it refused no call in the 608 Claude Code
   transcripts of the 30 days to 2026-12-10 (owner, 2026-12-10:
   「OK」); its tests are removed, and its script stays as a stub that
   exits 0, since a running Claude Code session keeps the hooks it
   started with and refuses each call whose hook's script is missing
   (owner, 2026-12-10: 「a」, to deleting it later). `harness/config/hooks.toml`,
   `harness/config/settings.toml` and the renderer's and the Supervisor's
   (`harness/agent_host/service.py` `env_table`) reading of them give
   way to the two templates and to item 4's file; `statusLine`, which only
   the terminal screen reads, is written by the install no longer, and the
   value `~/.claude/settings.json` holds stays as the owner's own, as
   `theme` does.
2. An agent the host starts gets the templates through its `start.json`,
   as agent-host's items 5 and 6 take them:
   - a Claude Code agent of any role, main included, started with
     `--setting-sources project`, gets `claude-settings.json` filled,
     merged over the settings `harness/supervisor/roles.py` `start_of`
     gives its role, written inline into its `--settings`,
     together with the `permissions.ask` commands and `autoMode` the
     Supervisor reads from the owner's `~/.claude/settings.json` at the
     agent's start, which no lane's PR changes (owner, 2026-12-09: the
     permission settings an agent runs with come only from that file;
     「OK」, to keeping `permissions.ask` there as the owner's own, after
     f-ah-20261209-115026), put to the owner through `can_use_tool`;
   - a Codex agent gets `codex-hooks.json` filled as the `hooks` of the
     `config` of each `thread/start` and `thread/resume`, the page's
     included, the rest of the `config` kept: the hooks, which
     `start.json` holds, and a `state`, made afresh each time, trusting each of those hooks by the
     hash Codex computes for it and turning off the herdr integration's
     hooks as `without_herdr_hooks` of `harness/agent_host/codex.py` does
     now; an owner's hook keeps the owner's trust, and no `hooks.state`
     `roles.py` translates from item 4's arguments is kept. After each, before the thread takes a prompt, `hooks/list`
     with its id must list each template hook once, with its event, matcher and
     command, enabled and trusted, and each herdr hook disabled, or, as
     when the list cannot be had, the thread gets no prompt and the owner
     is told why; agent-host measured with 0.175.0 that in a turn only the
     hooks so listed ran. The Supervisor has
     Codex compute each hash, as `hooks/list` by the id of an ephemeral
     thread started with the hooks, no `state` and no turn gives it, and
     caches it in its state directory under the Codex version and the
     filled declaration, written whole at once; an unreadable entry counts
     as a miss, a miss asks Codex, and a hook the check finds untrusted
     drops its entry (owner, 2026-12-10:
     「Codex自身にハッシュを算出させてキャッシュする」). Measured by
     tool-approval on 2026-12-10 with 0.175.0, once each: another
     `app-server` process in another cwd gave the same hash, a changed
     command a new one, a cached hash for a changed command left the hook
     `modified`, and such a thread ran no `SessionStart` hook.
   A resume keeps the declarations `start.json` holds, and a changed
   template changes none of them; one holding none, made before this
   work, gets the template's, saved, at its next resume. The scripts they
   name are the main checkout's (owner, 2026-12-10, to so changing landed
   `codex.py`: 「agenthostを上書きするって感じかな」).
3. A new guard, `harness/hooks/page_guard.py`, keeps an agent from
   reaching leave-herdr's page or the Supervisor's socket on its own, by
   which it could answer its own approval, send input to another agent or
   run a shell command outside its sandbox (leave-herdr's items 6 and 10;
   owner, 2026-12-08, in leave-herdr's tab: 「1」, to closing this in
   tool-approval). It refuses a call whose shell command, path read,
   searched or written, or URL fetched names the page's key file
   `outputs/page/key` by a path ending `page/key`, the running Supervisor's `control.sock` by a
   path into its state directory (`~/.local/state/agent-harness/supervisor/`
   unless `AGENT_SUPERVISOR_STATE_DIR` moves it) written absolute or from
   `~` or `$HOME`, or the page's port on a loopback address (`127.0.0.1`,
   `localhost`, `::1`), the port read from `page.json` beside the key
   file, and no port judged while no record can be read; and a call of a Claude Code agent that is `ListAgents`, or
   a shell command expanding `CLAUDE_CODE_MESSAGING_SOCKET` or
   `CLAUDE_CODE_MESSAGING_TOKEN` (`$NAME` or `${NAME`) or holding `cc-socks`
   with a `/` right before or after it, or a path read, searched or
   written holding a component beginning `cc-socks`, where Claude Code
   2.1.337 puts its messaging socket (read by agent-host, 2026-12-09).
   The content a write puts, a search's pattern, and a name written in no
   such form are not judged, so a Spec and the code and tests that make
   this guard can hold and search these words, and a `control.sock` in a state directory a test makes for itself
   stays allowed. A command that builds such a name, a `SendMessage` to a
   session whose name the agent has from elsewhere, and a search of
   `outputs/`, where the key file lies, pass: as every guard, this one is a
   guardrail against an agent's mistakes, not a boundary an agent cannot
   get around. It refuses a call whose payload is not JSON, and otherwise passes
   one naming no path, command or URL.
4. Until the switch of leave-herdr's Follow-up
   t-ah-a9c21aa1c32af73c7eb0ae9cf0f8156d, an agent started in herdr reads
   the user's settings, and `scripts/harnessctl.py install` keeps them in
   step with the templates, the owner's own keys and hooks kept as the
   marker merge keeps them now: it writes `claude-settings.json` filled,
   and the hooks of the herdr integration (`supervisor-signal`,
   `supervisor-waiter`, `human-input-stale`), from one file of their own,
   `harness/config/herdr-hooks.json`, into `~/.claude/settings.json`, and
   that file's Codex hooks into `~/.codex/hooks.json`, which holds no
   guard. A Codex agent started in herdr gets `codex-hooks.json`, trusted
   as item 2 trusts it, the hooks of `~/.codex/hooks.json` left to run, as `-c
   hooks.<Event>` and one `-c hooks.state` in the inline-table form, by the
   arguments `providers.py` and `codex_client.py` build, in place of
   `guarded_codex_args`'s one `spec-guard` (0.175.0 accepts each of these
   keys and refuses an unlisted one, measured 2026-12-10, once). Codex's trust of the hooks
   of `~/.codex/hooks.json` stays the owner's, given in Codex: the install
   writes no `hooks.state`.
5. A Claude Code agent the host starts gets the repository's skills, which
   it would otherwise not load from `~/.claude/skills/` under
   `--setting-sources project` (leave-herdr's item 4), by `--plugin-dir`
   naming the main checkout, which this work makes a plugin named
   `agent-harness` by a tracked `.claude-plugin/plugin.json`, so that
   `skills/` lies inside the plugin's root (Claude Code's plugin loading
   reference rejects a component reached through a link out of it);
   `enabledPlugins` of the template keeps it on. Each skill answers to
   `/NAME` and `/agent-harness:NAME` (measured on 2026-12-08, once each).
   A Codex agent reads `~/.agents/skills/`, whose links the
   install keeps (measured on 2026-12-09 with 0.174.0: each of the four
   skills listed once, at the repository's path). The page's notice that
   such an agent runs with neither (`harness/page/static/index.html`) is
   removed.
6. The guards read each vendor's call as it comes. A Codex hook is given
   `tool_name` `Bash` with the command in `tool_input.command`, as Claude
   Code's `Bash` is, and `tool_name` `apply_patch` with the patch's text in
   `tool_input.command`, whose `*** Add File:` and `*** Update File:` lines
   name the files and whose `+` lines are the lines written (measured on
   2026-12-10 with 0.174.0, once, `measure/cx_payload.py`, for
   `PreToolUse` and `PostToolUse` alike); `*** Delete File:` and `*** Move
   to:` lines name files too, each of which `page-guard` judges. So the guards on `Bash` read a Codex `Bash` call unchanged, and
   those on `PostToolUse` judge the files and lines an `apply_patch`
   names. A refusal is given to a Codex agent as
   to Claude Code's, by exit 2 with the reason on standard error, as
   `spec_guard.py` gives it now. A warning after a write is given to a Codex
   agent as `hookSpecificOutput.additionalContext`, not by exit 2 or
   `decision: block`: measured on 2026-12-09 with 0.174.0, once each, such
   context stood in the thread as a developer message of the same turn,
   while `decision: block` came back as the patch's error and the agent
   took the write as failed and tried again.
7. The git guard stays as the install sets it now: its copy at
   `~/.local/bin/git`, which `START_PATH` (docs/specs/supervisor-path.md)
   puts before `/usr/bin` for an agent the host starts and a Codex login
   shell puts before `/usr/bin/git` (measured on 2026-12-08), and
   `AGENT_HARNESS_GIT_GUARD`, from the template's `env` for a Claude Code
   agent and from `shell_environment_policy.set` of `~/.codex/config.toml`
   for a Codex agent, which the install writes as now.

## Verification

- Test: the guards' present tests pass with each script reading the
  calls they read now; `exec-guard`, `heredoc-guard`, `idle-wait-guard`
  and `spec-guard` refuse a Codex `Bash` call and `spec-guard` a Codex
  `apply_patch` that their rule refuses in Claude Code's, with the same
  message by exit 2, and pass what it passes; `visual-guard`,
  `render-guard` and `shape-guard` give for a Codex `apply_patch` of a file
  the warning they give for Claude Code's write of the same lines, as
  `additionalContext`, with exit 0.
- Test: `page-guard` refuses a read of the page's key file, a shell
  command naming `page/key`, a shell
  command naming the running Supervisor's `control.sock` by its state
  directory, a `curl` to the page's port on each loopback name and a fetch
  of that URL, `ListAgents`, a shell command expanding
  `$CLAUDE_CODE_MESSAGING_SOCKET` and ones naming `/tmp/cc-socks-`
  followed by the user's id, `/private/tmp/cc-socks/` and `cc-socks/` under
  `XDG_RUNTIME_DIR`, a read of a path through `/tmp/cc-socks/`, a Codex
  `apply_patch` moving a file to the key file's path, and a Codex MCP call
  naming the key file; and passes a `curl` to a loopback port while no
  port record stands, an MCP call naming none of these, `rg` with the key file's name alone, a read of another file named `key`, a `control.sock` in a state
  directory the test makes, `supervisor.py whoami`, `todo_v3.py admit`
  and `scripts/inv`, an Edit and a Write putting `cc-socks` and
  `CLAUDE_CODE_MESSAGING_SOCKET` into a file, a search with either as its
  pattern, `rg cc-socks`, and a read of `outputs/`.
- Test: the `start.json` the Supervisor writes for a Claude Code agent of each role,
  with a `~/.claude/settings.json` the test writes, holds the filled
  `claude-settings.json` with that file's `permissions.ask` and
  `autoMode`, and its argv `--plugin-dir` naming the main checkout; that
  for a Codex agent holds `codex-hooks.json` filled as the thread's
  `config`, a translated `hooks.state` dropped, with a `state` trusting them and disabling the herdr hooks of a
  `~/.codex/hooks.json` the test writes, a hook of the owner's own there
  left as it was; with a live Codex, a cache miss and a changed Codex
  version each ask Codex once and a hit asks for no hash; a stand-in
  `codex` whose `hooks/list` shows one of the
  template's hooks untrusted, or a herdr hook enabled, starts no agent
  and the owner is told; with a live Codex agent started through the host
  and the install's `~/.codex/hooks.json` trusted, each guard runs once per
  call it matches and no hook of the herdr integration runs, at the start
  and after a resume in a new `app-server` process, the herdr hooks'
  file changed between; after the template changes, a resumed agent
  keeps the declarations its `start.json` holds, and one whose
  `start.json` holds none gets them.
- Test: the install, run against a home directory the test makes holding
  a `~/.claude/settings.json` with keys and hooks of the owner's own and
  the `obs-budget` hook an earlier install wrote, writes the filled `claude-settings.json` and the Claude Code hooks of
  `herdr-hooks.json`, keeps the owner's keys and hooks and the
  `statusLine` it held, removes `obs-budget`, gives the same file when run
  again, writes into `~/.codex/hooks.json` the Codex hooks of
  `herdr-hooks.json`, keeping an owner's hook there, and no
  `hooks.state`; and
  `providers.py` gives a Codex agent started in herdr the hooks of
  `codex-hooks.json` trusted, `spec-guard` among them with the arguments of
  its investigation for an investigate agent, and disables no hook of
  `~/.codex/hooks.json`.
- Test: with one live agent of each vendor started by the Supervisor
  through the host in a repository the test makes under the home
  directory, a call each refusing guard refuses is refused with its
  message as the call's result, a subagent's included for Claude Code,
  and what the call would have done is not done; a write a warning guard warns on brings the
  warning into the same turn; a command the test's `permissions.ask` lists
  reaches a stand-in client as a question for the Claude Code agent and
  runs only on its answer; `/inv` typed to the Claude Code agent loads the
  skill `inv`, and the Codex agent's `skills/list` lists the repository's
  skills; `command -v git` run by each prints the path of the home's
  `.local/bin/git`,
  `AGENT_HARNESS_GIT_GUARD` is set in each one's commands, and `git
  commit` in the main checkout of the test's repository is refused.
- Test: the arguments and environment
  `harness/workers/scripts/codex_client.py` builds for a prompt-only run
  and for an isolated run are the same after this work as before it.

## Preconditions

- Investigation agent-host and then investigation leave-herdr have
  landed. The switch of
  leave-herdr's Follow-up t-ah-a9c21aa1c32af73c7eb0ae9cf0f8156d comes after
  this work (owner, 2026-12-08, in leave-herdr's tab: 「じゃあそれでいっか.」,
  to agent-host, then leave-herdr, then tool-approval; 「OK.」, to the switch
  as a separate last work).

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

- The confined Codex runs keep the start their Specs set, and nothing of
  this work applies to them: those that run under a `HOME` and
  `CODEX_HOME` of their own through
  `harness/workers/scripts/codex_client.py` (docs/specs/ops-clients.md). The Spec review and the bare check this
  item named before are gone from the tree since 2833ea0c9 (owner,
  2026-12-11: 「a」, to naming what remains).
- Guards for a session the harness did not start, which runs with whatever
  the user's settings hold.
- What the existing guards match: each keeps its present rule; widening or narrowing
  one is a work of its own.
- Anything a template does not set, which the vendor decides.
- Taking the hooks the install writes out of the user's settings at the
  switch: leave-herdr's Follow-up t-ah-a9c21aa1c32af73c7eb0ae9cf0f8156d.
  The harness's own keys there are this work's Follow-up below.

## Follow-ups

- t-ah-b8638c9ade414de2545ba09f69d5f629: At leave-herdr's switch, once no agent the harness starts reads user settings, take the harness's own keys out of ~/.claude/settings.json: the env entries AGENT_HARNESS_GIT_GUARD and CLAUDE_AUTOCOMPACT_PCT_OVERRIDE and disableSkillShellExecution, and stop the install writing them there; the owner's own keys stay. Keep ~/.local/bin/git and Codex's shell_environment_policy.set in ~/.codex/config.toml, which the git guard still needs. Observation: after the switch, ~/.claude/settings.json holds none of the three keys, a fresh install does not write them back, and a git guard test in a host Codex agent still refuses.

## Execution notes

Lane cd1fc37b-1, 2026-12-10.

Choices where the Spec set none:

- Filling and checking the templates is one module,
  `harness/agent_host/guards.py`, used by the host, the herdr launch
  (`providers.py`) and the renderer.
- The Codex commands of spec-guard and page-guard hold `--codex`, by which
  page-guard leaves out the rules that are Claude Code's own.
- The install merges `env` and `enabledPlugins` entry by entry, so the owner's
  other entries there stay. A `~/.codex/hooks.json` that is the earlier
  install's link becomes a plain file holding the merged hooks.
- A Claude agent's start settings hold no `permissions` or `autoMode` but the
  two read from the owner's file.
- Every Codex role started in herdr now has its hooks listed by Codex before
  it starts, where before only the investigate agent had.

Wrong premise, which item 1 now states (owner, 2026-12-10, c568d3194): the
obs-budget script cannot simply be removed. The owner's `~/.claude/settings.json` runs it by path before
every Bash and Read call until an install rewrites the file, and Python exits 2
for a missing script, which refuses the call. `harness/hooks/obs_budget.py`
therefore stays as a stub that only exits 0, as `git_gate.py` does; no template
lists it. Deleting it, once no settings and no running session name it, is
idea row t-ah-2786ac87b7ffb855680984bf044f48fe.

At landing:

- The farm's install after the merge was tried as an upgrade of an install made
  at the base commit, in a test home: it succeeded, took obs-budget out, turned
  `~/.codex/hooks.json` from a link into a merged file with the same hook
  definitions (so Codex's trust of them holds), and passed the audit.
- A Supervisor already running keeps the old code, which reads the removed
  `settings.toml`: until it is restarted, a Claude Code agent it starts gets no
  `AGENT_HARNESS_GIT_GUARD`.

Measured live with Claude Code 2.1.341 and codex-cli 0.175.0, the Supervisor
run from the worktree in a state directory of its own, a copy of the worktree
as the checkout the hooks and skills were taken from, named by a config key
`agents.checkout` the fixing review took out again (the scripts are the main
checkout's, item 2), with each hook script wrapped to log its runs, and the
Codex home one the install wrote into a test home. The agents' `HOME` stayed
the real one, for the login, so the Supervisor's read of
`~/.claude/settings.json` was pointed at a test file.

- Both vendors: each refusing guard's refusal came as the call's result and the
  action was not done (clean-fork and a subagent's call on Claude Code); each
  of the three warnings came in the same turn; `command -v git` printed
  `~/.local/bin/git`, `AGENT_HARNESS_GIT_GUARD` was `1`, and `git commit` in
  the test repository's main checkout was refused.
- Claude Code: the command in `permissions.ask` was put to the client and ran
  only after the answer; `/inv` and `/agent-harness:inv` loaded the skill from
  the checkout named.
- Codex: each guard ran once for each matching call and no herdr hook ran, at
  the start and after a resume in a new app-server process with a hook added to
  `hooks.json` between; `skills/list` listed the repository's skills; a cache
  miss and a changed version string (given by a wrapper around `codex`) each
  started the one extra app-server that computes the hashes, and a hit did not.
- After the amendment of 0df286f65, which put `codex_client.py`'s runs in
  place of the Spec review and the bare check: this work changes neither
  `codex_client.py` nor a file it reads, and the lane test `codex-client` found
  the argv, `HOME`, `CODEX_HOME`, profiles and links it builds for a
  prompt-only run, a `READ_CWD_WEB` run and an isolated argv the same at the
  lane's merge base and at its head (2026-12-11, all 8 lane tests passing).

Found on the way: Claude Code 2.1.341 refuses a bare `sleep 600` itself, before
any PreToolUse hook runs. idle-wait-guard was seen to refuse live with
`while false; do sleep 2; done`.
