# agent-harness

Canonical source for the user's agent harness and shared local skills.

This repository keeps a root `AGENTS.md`, with `CLAUDE.md` as a symlink to it
(d-ah-20261001-124002). It holds only facts about this machine that no command in
this tree can reproduce -- chiefly that two symlinks outside the tree point into
it, so an edit here changes what every agent on this machine loads. Rules do not
go there: they are enforced by the scripts and the single validation route below
rather than injected into every session as prose.

## Owned surfaces

- `harness/global/CLAUDE.md`: exact global Claude guidance.
- `harness/generated/AGENTS.md`: generated Codex guidance containing the exact
  global guidance shared with Claude.
- `harness/agents/`: Claude typed agents and generated Codex custom agents.
- `skills/`: shared skills.
- `harness/config/claude-settings.json` and `harness/config/codex-hooks.json`:
  the guards every agent the harness starts runs as its vendor's own hooks, one
  template in each vendor's shape (`docs/specs/tool-approval.md`).
- `harness/config/herdr-hooks.json`: the hooks of the herdr integration, which
  only an agent started in herdr runs.
- `.claude-plugin/plugin.json`: makes this checkout the plugin `agent-harness`,
  by which a Claude Code agent the host starts gets `skills/`.
- `harness/config/mcp.toml`: secret-free shared MCP declarations.
- `harness/config/surfaces.toml`: supported capabilities per client.
- `harness/machines/`: path, interpreter, and device overlays for each PC.
- `harness/git-guard/git`: stands in front of git as `~/.local/bin/git`. In a
  repository holding `.agent-harness.json`, an agent session's git runs only
  the subcommands listed for the worktree it is in
  (`docs/specs/main-guard.md`). Removing that link puts the real git back.
- `scripts/harnessctl.py`: transactional install and audit.

Machine-local settings, credentials, transcripts, telemetry, caches, and
private datasets stay outside this repository. Protected ignored state such as
skill `_dev/` remains on disk inside the canonical skill and is checked before
any runtime replacement.

Codex CLI `0.144.4` or newer is required. Version `0.139.0` was observed to load
the generated hook configuration without executing it and to reject models
accepted by the current configuration. `probe --check-binaries` enforces this
minimum.

Read [harness layout](harness/global/reference/HARNESS.md) before installing
on a fresh machine or adding a harness source.
[Absorbed mechanisms](harness/global/reference/absorbed-agency-agents.md)
explains surface manifests and roster growth;
[file-mediated traces](harness/global/reference/traces.md) describes
asynchronous coordination. Historical documents and views live under
`_dev/archive/`; [the freeze pointer](docs/decisions/README.md) resolves their
former `docs/` paths.

## Repository setup

Run `python3 scripts/setup_repo.py --root PATH --hosting github` before
starting an investigation. GitHub is the standard choice. Consider
`--hosting bitbucket` or `--hosting local` on an explicit request or when
the repository's circumstances make GitHub difficult to use.

When local Git is chosen for a repository meant to stay without a Git
remote, run `python3 scripts/setup_repo.py --root PATH --hosting local`.
Prepare the first-commit audit before running setup on a new repository.
[First-commit guide](harness/leak-check/reference/new-repository.md)

Setup records the choice in `.agent-harness.json` and registers the main
checkout with the farm once the setup files are on main. Local setup creates
the initial commit on `main` or merges a setup PR into the existing `main`.
The farm merges a ready lane PR, on GitHub, Bitbucket or local Git, without the
owner. It keeps the checks and merge results of local PRs under
`agent-harness-local-prs/` in the common Git directory.

For a local session PR, run `python3 AGENT_HARNESS/scripts/open_pr.py open`
in the repository's worktree on the source branch after preparing its body
with `open_pr.py draft` there. The owner reviews the reported head and, with
main checked out in the main worktree, runs
`python3 AGENT_HARNESS/scripts/open_pr.py merge NUMBER --head COMMIT` in the
repository. The merge runs the repository's common check on the local PR
candidate. If main has advanced, run `open` again from the source branch.

A worktree gets gitignored paths of the main checkout linked in each time a
writing agent is spawned into it, a lane's writer and reviewer among them. An
investigation works in the main checkout and gets no links at its start; the
worktree its adoption makes is a lane's.
A repository declares them in a committed file at its root, `.worktree-links`,
written in `.gitignore` syntax and read from the main checkout. A repository
without it gets this default list:

```gitignore
/data/
/.env
/.env.*
/.secrets
.venv/
node_modules/
```

Only paths the main checkout ignores are linked. A path inside a wholly ignored
directory is reached only by an entry matching that directory, so `data/received/`
under a wholly ignored `data/` links nothing, unlike Claude Code's
`.worktreeinclude`.

## Commands

```sh
python3 scripts/render_harness.py
python3 scripts/harnessctl.py --machine mac-main doctor --source-only
python3 scripts/skillctl.py validate --all
python3 scripts/harnessctl.py --machine mac-main install --replace --retire-legacy --dry-run
python3 scripts/harnessctl.py --machine mac-main install --replace --retire-legacy
python3 scripts/harnessctl.py --machine mac-main audit
python3 scripts/harnessctl.py --machine mac-main skill xlsx-router off
python3 scripts/harnessctl.py --machine mac-main skill xlsx-router on
python3 scripts/check_skill_lifecycle.py --live
python3 scripts/harnessctl.py --machine mac-main probe --check-binaries
python3 scripts/harnessctl.py --machine mac-main sync pull
python3 scripts/check.py
```

Every registered skill inherits every target in `registry.toml`: Claude uses
`~/.claude/skills`; Codex and Pi share `~/.agents/skills`.
A per-skill target list
that excludes any target fails validation. `enabled` is the common ON/OFF
switch, initially matching the owner's Claude state. Use `harnessctl.py skill
NAME on|off` to change it and reconcile all targets. OFF removes the managed
discovery links and projects native Claude/Codex/Pi switches; ON restores them.
A discovery path that holds an entry other than this harness's link stops the
command with a `collision` error naming the path; move or remove the entry,
then rerun the command the error names. `skill NAME on` and `register` stop on
any such entry at the edited skill's path. `install` stops on one at a path
where this harness last removed its own link, even with `--replace`, since the
entry was made while the skill was OFF. Elsewhere `install --replace` moves the
entry into the transaction backup, unless it holds files the canonical source
lacks (`.git` included), which also stops it.
Other clients' unrelated skills and settings stay outside this policy.
Unsupported TOML table forms
stop installation before writing settings, with an error naming the conflict.
Codex projections compare parsed settings before writing and refuse
any unexpected change outside managed switches.
An enabled skill cannot require a disabled skill. Disable its consumers before
turning off a dependency; no implicit cascade changes another skill's state.
`harnessctl.py` is the public lifecycle manager. `skillctl.py` exposes
read-only `inventory` and source `validate`. Its physical lifecycle primitives
are internal.

Skill ownership is built once per operation by `scripts/skill_identity.py`,
including current/previous sources and discovery paths. `scripts/skill_policy.py`
registers native clients in `CLIENTS`; its adapters supply one projection for
both installation and audit. Retirement and source moves retain previous
ownership until a post-write audit confirms cleanup. The managed ledger then
records current sources and discovery identities, including OFF skills, and retains historical ownership for projects first visited after retirement. `scripts/check_skill_policy.py`
checks catalog completeness and known identity-boundary bypasses.
Each declared boundary file has concrete route/ownership checks and a negative regression fixture. It does not claim to detect arbitrary semantic duplication.

Claude's global hooks enroll projects at SessionStart, including previously
unvisited projects, and reconcile managed local switches. Known projects are
included in later install/audit runs from any cwd. Retirement tombstones prevent
old local overrides surviving deletion and same-name recreation. If startup
repairs policy, that session is blocked until Claude is restarted: native
settings are cached before SessionStart, so re-scanning skills alone is
insufficient. Prompt, skill invocation, and ConfigChange hooks reject subsequent
drift. This covers normal local Claude sessions with the installed hooks;
explicit hook-disabling modes (`--bare`, `--safe-mode`, restricted settings
sources) bypass that client integration. Settings at the primary checkout root
are included for Git worktrees. Enabled presentation modes and foreign keys
remain preserved. YAML validation requires PyYAML in the executing interpreter;
missing YAML support refuses validation.

Global guidance is linked into `~/.claude/CLAUDE.md` and
`~/.codex/AGENTS.md`. Codex custom agents live under `~/.codex/agents` and
Claude typed agents under `~/.claude/agents`.

Install commands serialize through one per-user lock.
Each transaction writes its journal and preimage before mutation and records a
postimage afterward. An interrupted group is recovered before the next
install; a committed group's journal is deleted, because the installed tree is
in Git: undo a change with `git revert` and install again.
`integrate.follow_remote` runs install, as `harnessctl.py --machine PROFILE
install --replace --retire-legacy` with `AGENT_HARNESS_MACHINE` as PROFILE or
`mac-main`, when it runs in this tree on `main` and local `main` holds commits
past the commit it last followed. That is the next `follow_remote` call after
`main` moves, not the move itself; a failed install is reported, not retried.
No git hook runs it. The managed
set ledger retires removed skills, typed agents, and MCP entries only while
they still match the last harness-written value.

Claude `settings.json` is not replaced. Install writes into it the filled
`harness/config/claude-settings.json` and the Claude Code hooks of
`harness/config/herdr-hooks.json`: hook groups carrying the
`AGENT_HARNESS_HOOK` marker are reconciled while unrelated hooks are
preserved, a key the template names is written (of a table, the entries it
names), and every other key is left alone. `~/.codex/hooks.json` is merged the
same way and gets the herdr hooks alone: a Codex agent is given its guards, and
their trust, when it is started. Managed skills' ON/OFF entries in `skillOverrides` are projected separately from the
registry; foreign entries and enabled presentation modes such as `name-only`
are preserved. Native UI changes to managed ON/OFF state are reported as drift
and reconciled on install, rather than imported into the registry. The
`AGENT_HARNESS_GIT_GUARD` entry of the declared `env` is also written, that
entry alone, into `[shell_environment_policy.set]` of `~/.codex/config.toml`,
whose other keys stay as they are, so that Codex's commands carry it. Install
fails before it changes anything when that table is written in another TOML
form or the policy's `include_only` patterns leave the mark out. Existing
Claude local OFF overrides affecting the invocation directory are cleared on
install; when the common switch is OFF, all managed local presentation overrides
are removed. Foreign overrides stay intact. Run install or the live check from
a project's directory to reconcile or detect its local overrides. An invocation
outside the selected HOME reads local overrides only through its nearest Git
worktree root, or only in the invocation directory when no Git root exists.
It does not read ancestor global settings from another HOME. Codex hooks are
rendered into a versioned state directory before the runtime symlink changes,
so a render cannot mutate the active hook file outside a transaction. MCP
entries are merged only when declared. Secret MCP environment fields must use
a strict `{env:VAR}` reference; the value is never rendered or backed up, and
install fails closed when the referenced variable is undefined.

For another PC, clone this repository and install the tools its code runs, as
the fresh-machine setup in
[harness layout](harness/global/reference/HARNESS.md) lists them: Homebrew,
`claude` and ChatGPT.app from their own installers, then

```sh
brew bundle --file=harness/config/Brewfile
python3 -m pip install --user --break-system-packages PyYAML pytest openpyxl
uv tool install vulture
uv tool install deadcode
uv tool install ruff
npm install -g knip
skills/xlsx-router/scripts/setup_converter.sh
python3 scripts/harnessctl.py probe --check-binaries
```

Then add or select a machine overlay, run
`doctor --source-only`, then run the dry-run and install commands. `sync pull`
requires an explicit machine, uses `git pull --ff-only`, refuses a dirty
worktree, then installs the pulled tree, retires removed managed entries, and
audits live parity. Runtime state never flows back into Git automatically; use
the public `harnessctl.py adopt-state NAME --from-target claude` command to preserve runtime-only protected data before installation. It refuses conflicting canonical data and supports dry-run.

## Creating a shared skill

1. Create `skills/NAME/SKILL.md` and its implementation. The frontmatter name
   must match `NAME`.
2. Run `python3 scripts/harnessctl.py --machine mac-main register NAME`.
   Add `--requires OTHER` for each skill dependency. Registration validates
   the source, enables it, and installs it on every target in one operation.
   A failed installation restores the registry edit and runtime changes.
3. Run `python3 scripts/check_skill_lifecycle.py --live` to verify source,
   registration, target coverage, discovery links, and native switches.

`scripts/check.py` includes source validation, including untracked skill
sources. Run `scripts/check_skill_lifecycle.py --live` for installation and
switch checks.
These commands run ordinary scripts and require no skill invocation or model
call. Existing sessions may need a reload or restart before their skill
catalogs reflect installation changes.

## Terminal

agent-harness needs herdr, which its setup installs (`harness/config/Brewfile`).
The terminal around it is the user's choice; this harness installs and
configures none.

## Waiting for the machine's load

While the 1-minute load average is at or over the threshold in
`harness/config/load-gate.toml`, nothing the harness or its agents run begins:
the farm's gate, an acceptance run and each lane test wait in the harness's own
code, and every shell command of an agent waits in the hook
`harness/hooks/load_wait.py` (docs/specs/lane-load.md). When the load falls, the
waiting ones are let go one at a time, the spacing in the same file apart. What
is already running is never stopped. A command that arrives while others still
wait takes its place behind them, whatever the load; one that arrives when none
waits and the load is under the threshold begins at once. No command is let through while the load
stays high, one that would end the load included: end such a process from a shell
of your own.

## Models and providers

Each workflow role runs the provider, model and effort
`harness/config/models.toml` names for it (docs/specs/model-choice.md). The
roles are `investigate` (the investigate agent), `bare` (the bare check of an
investigation's Spec, which the owner's `/inv discussed` starts), and `writer`
and `reviewer` (a lane round's workers). By default every role runs on Claude:
`writer` on Sonnet and the other three on Opus, all at `high`. A role is moved by editing the file; it is read as
committed on the local `main` of the harness checkout whose scripts start the
role, so an edit takes effect once it lands, and no flag, setting or environment
variable moves one. A lane round keeps the choices it was allocated with. Every
role runs at standard speed.

The providers are `claude` and `codex`. The models and efforts each offers are
read from the provider, not written here; this prints them as the Supervisor last
read them, and checks an edited file before it lands:

```sh
python3 harness/workers/scripts/providers.py
python3 harness/workers/scripts/providers.py --check harness/config/models.toml
```

A start whose choice is not offered, or that gets no answer from the Supervisor,
is refused with the reason named; a round in flight stops the same way.

From a Codex session that started an investigation, run
`python3 AGENT_HARNESS/harness/supervisor/supervisor.py wait` in the repository to
wait for a lane notification.

## The main session's commands

What the owner has the main session do is the skill `main`: the owner types
`/main WORD ARGS` (`$main WORD ARGS` in Codex), and a hook
(`harness/hooks/main_command.py`) runs `scripts/main` and shows what it printed,
with no turn of the agent. `/main` alone lists the WORDs with their usage. Some
lines go through to the agent instead:

- `sort`: `scripts/main` writes the idea rows and the failures no row has taken
  up into a file; the agent proposes, with no id, what to merge, discard and
  drop, and carries out what the owner answers. The merges and discards of one
  answer land as one records PR.
- `ready`: `scripts/main` writes the rows ready for work into a file, and the
  agent tells the owner what is ready.
- A line that needs a text only the agent can write (`inv`, or a WORD whose
  text was left out): the agent writes it and runs `scripts/main` once.

## Investigations

The owner starts one with `/main inv NAME`, or with `spin-off` on the
owner's word in an investigate agent's tab; the main session is told of both
alike. What the main session does for a start is in the skill `main`.

`scripts/investigate.py start` makes no branch and no worktree. It prepares the
draft Spec `_dev/explore/NAME/NAME.md` of the main checkout and starts one
investigate agent in its own herdr tab, working in the main checkout, and passes
it only the main session's understanding. On Claude the agent is held to the
limits a main session is held to: it runs in the permission mode `auto`, and
`spec_guard.py` refuses its write of a Spec under `docs/specs/` of the main
checkout, as well as a draft Spec over its size limit. On Codex it runs with the
bypass flag, and `spec_guard.py` refuses its writes in the main checkout outside
`_dev/explore/NAME/`. Its start brief holds, in this order, that understanding;
the failure records the work started from, when there are any; and the agent's
role, which is to discuss the Spec with the owner and refine it, bring what bears
on a point into the discussion, and do now what can be done now, an act that
cannot be undone on the owner's word, while a change to a repository's code goes
through a lane. Work that is its own matter is split off on the owner's `/inv
split NEW`, and what waits on an event or cannot be done from the investigation
the agent sends to the main session with `send --to main`, which needs no line of
the owner. The agent runs no command to start a check or an adoption. The
understanding, whether the main
session writes it for `start` or an investigate agent for `spin-off`, holds the
owner's words on this topic and the facts they lean on and names no other row or
topic and no proposal of the writer's session. No tool checks that the owner
typed the NAME a start is given.

The agent runs its commands as `scripts/inv NAME WORD`. `spin-off --name NAME
--new NEW --understanding FILE --words TEXT`, with `--idea-row ID` or
`--summary TEXT`, starts NEW as `start` does, split off from NAME after the
owner's `/inv split NEW` in the tab of NAME's agent, which the skill `inv`
carries and the Supervisor answers only for the agent's session: NEW is linked
with NAME and its main session is NAME's. The admitted row and its lane are told
to the agent, and a refused adoption as a message that begins `[adoption] `; the
Supervisor sends the main session a notice only when a message for the agent did
not arrive. The agent's tab stays until its lane closes: it is the lane's kept
agent, which answers the lane's reviews and questions, makes its lane tests and
amends the adopted Spec. The main session may message running agents with
`scripts/investigate.py tell --name NAME [--name NAME ...] --text TEXT`, which
prefixes TEXT with `[main session] `.

`scripts/investigate.py link --name NAME --with OTHER` links two investigations
of one repository whose Specs belong together, and with `--repository ROOT` one
with an investigation of another served repository, in the records of both; the
agent of NAME runs it when the owner has said so in its tab, with `--first` and
the name of the one of the two that lands first when the owner says which, or
`--first none`, which takes the order back. `links --name NAME` prints each
linked investigation, which of the two lands first when that is settled and
where its Spec stands (landed, in a lane, draft or given up), an investigation
of another repository with its repository, and after them the other
investigations that have not ended, as not linked. Both agents of a link are
told what to do with a linked Spec, the agents of the linked investigations are
told when a Spec lands, and the task of a lane's writer and reviewer names the
linked Specs. Only the owner has an investigation started, split off or linked.

When a row ends, or an investigation is given up, the work its material holds is
saved into `outputs/removed/ROW/` of the main checkout before anything is
removed (`harness/farm/row_save.py`): each worktree's uncommitted changes,
untracked files and commits not on main, and each investigation's
`_dev/explore/NAME/`. What cannot be saved is left in place and reported.
Nothing else removes `outputs/removed/`.

## States of an investigation

An investigation is what `scripts/investigate.py start` or `spin-off` starts: one Spec and one agent in its own tab. The owner's `/inv discussed` in the agent's tab starts a bare check of the Spec: a fresh agent that has not seen the discussion reads it for a conflict with an adopted Spec, for a difference from the implementation and for what outside sources say of it. Its findings come to the agent as a message that begins `[review] `, which the agent shows to the owner, changing the Spec only on the owner's word. It runs only when the owner asks, holds nothing back and is stopped when the Spec changes or the adoption starts. The owner's `/inv adopt` is the one event that starts the adoption, and the items of its `## Narrow path`, which a Spec holds only after the owner's `/inv narrow`, land on main at the adoption, before its lane opens. What holds an adoption back (a Spec that breaks the form, news the agent has not acted on, a linked Spec that lands first and is waited for, a request the Supervisor cannot be handed) leaves the investigation in `discussing`, and the agent is told why. The owner's tools for the agent are those of the skill `inv` (`scripts/investigation_tools.py`). An investigation is given up by dropping its idea row. `scripts/investigation_states.py` holds this explanation.

| state | what it means | who acts | what ends it |
| --- | --- | --- | --- |
| `discussing` | The Spec is discussed and worked on in the tab, and nothing is adopted. An investigation starts here, and returns here when the adoption is refused. | the agent and the owner: on the owner's `/inv discussed` a bare check of the Spec starts, by an agent that has not seen the discussion, and the agent shows the owner the findings its `[review] ` message brings | the owner's `/inv adopt` starts the adoption, unless something holds it back, which the agent is told; or the idea row is dropped |
| `adopting` | The Supervisor first lands the Spec's narrow-path items on main, then admits the Spec and opens its lane. | the Supervisor | the lane opens, or the adoption is refused |
| `adopted` | The lane is open. The Spec changes only through `amend`, and the agent is the lane's kept agent. | the lane | the lane closes |
| `ended` | The lane has closed, or, before `adopted`, the investigation's idea row was dropped. | nobody | nothing; a new investigation starts with the owner's `/main inv` |

## Resident Supervisor

`python3 harness/supervisor/supervisor.py serve` watches registered work and
request queues, and runs the farm: it opens a lane, runs its rounds, judges its
PR and merges it, follows main after the merge, closes the lane and removes a
dropped row's material. Every round of a lane from the second on starts on the
newest selected main, which the round's script merges into the lane; a conflict
is resolved by the round's first worker. State defaults to `~/.local/state/agent-harness/supervisor`;
`AGENT_SUPERVISOR_STATE_DIR` or `--state-dir` selects an isolated store.
`audit` answers from the resident or explicitly labels the last stored state
when it is unavailable. `show <absolute queue repository>#<queue id>` reads a
request and confirms only a live, matching runtime caller after a hand-off.
`whoami` reads that caller's recorded identity and session links without
confirming a request. It fails when the resident cannot identify the caller.

A lane whose investigation agent is still open is that agent's to watch until
the lane closes. The lane review, a worker's `needs_decision`, a stop for a
correction of the Spec and the requests for lane tests and for the owner's look
are delivered into the agent's tab as `[lane] ` messages; one the agent does
not answer reaches the session that started the investigation, which answers in
its place. Every other item, such as a resting worker, a text that failed to
reach a worker, a round stopped by a gone worker, a tool error or a reboot, a
refused round, a failed step and `LANDED`, goes to that session as before. Such
a lane opens its PR only after
the agent's lane tests pass and, where the Spec's `## Verification` has `Owner:` items, the owner has
accepted the work.

A round ends a writer or reviewer as `died` only when its pane or process is
gone (docs/specs/worker-alive.md). A worker not seen `working` for 10 s of time
the Mac was awake, with no accepted report and no open `needs-decision`
question, rests: the round keeps waiting for it and the Supervisor raises one
ESCALATION naming the saved screen, whatever herdr shows (`idle`, `done`,
`blocked`, `unknown` or an unreadable pane) and without judging the cause. A
`blocked:` status line is a status line like any other. The item is withdrawn
when the worker goes on or the round's wait for it ends, and `status_view.py`
lists the lane under Stopped while it is pending. `supervisor.py answer` on it
sends the words into the same worker's session: no round starts and no tab
closes. A worker herdr shows `blocked` is first sent the one key `esc`, which
declines what its screen asks for; no permission is ever approved. A `deliver.py`
that fails on a launched worker does not stop the round either: the Supervisor
raises an ESCALATION holding the text, the reason and whether it may have
arrived, which stays until it is answered or the wait ends.

The Supervisor sends an investigation's messages to its agent. A refused
adoption (`[adoption] `), the open lane, what its idea row has gained (`[row] `,
after `todo_v3.py merge` added to the row of an investigation, or the row's whole
new text after `todo_v3.py rewrite`), a link with another
investigation (`investigate.py link`) and the landing of a linked investigation's
Spec are each kept in a file of the investigation's directory until the agent is
free (`idle` or `done`); an agent
that works, waits at a dialog or cannot be read is waited for without a limit.
For an investigation started with `investigate.py spin-off`, split off from
another on the owner's word in that one's tab, the session that started it is the
main session of the investigation it came from, there and wherever this file
speaks of that session.
The session that started the investigation is told
only of a message that did not arrive (the agent is gone, was not seen to start
on it, or could not be sent), with the file's path and not its text. It is not
told that a row with a kept agent is admitted and its lane open unless that
message did not arrive.
A lane item the kept agent leaves unanswered through two turns goes to the main
session. A turn that ends while work the agent started in the background still
runs is not one of them (docs/specs/busy-wait.md): the Supervisor learns of that
work from the Claude Code Stop hook's `background_tasks`, or from the host's row
of an agent it runs. Of any other agent it sees none, and every turn counts.

`supervisor.py start` starts the `serve` of the checkout it runs from, with the
pinned Python 3.14, in a session of its own, and says so once `serve` holds
`supervisor.lock`; it starts nothing when a Supervisor holds the lock.
`supervisor.py stop` sends `SIGTERM` to the process the registry's last start record
names and does not wait. Nothing starts the Supervisor at login or restarts it:
when it ends other than by `stop`, a watch of `supervisor.lock` tells the origin
session of each lane it held, and the main session runs `start` on the owner's word.
`supervisor.py answer --id ID --text W`, run from the repository's checkout,
answers an ESCALATION or `LANDED` item; every such item names the command with its
own id. `supervisor.py wait` is the Codex session's wait for a notice.

The SessionStart registration and backup hooks use local IPC. A report that cannot be sent
is kept as a row of the Supervisor's registry, which the next Supervisor serves. Claude owner sessions use an addressed-file
`asyncRewake` waiter, which at each Stop also reports the session's running background tasks; harness/workers Claude workers use checked `agent prompt`, and
Codex workers use their recorded thread with `codex queue`. Route failure keeps
the request available for the next input. `working` is wake evidence only;
it never confirms a request or finishes background work.

Runtime hooks are installed by the existing harness installer.
The daemon's optional `serve --config FILE` JSON accepts `settings`
(`reconcile_seconds`, `herdr_seconds`, `wake_seconds`, `stall_seconds`,
`monitor_seconds`, `models_seconds`) and `queues`. The `herdr_argv`, `usage_argv`, and `wake_argv` overrides accept
argv arrays for isolated local stand-ins. No shell evaluates their arguments.
The Supervisor keeps what held up a reply in `stalls.jsonl` in the state directory
it serves, outside the registry: one JSON line per reply written more than 1 s after
its request's `sent_at` or after its caller left (`kind: reply`), and per run of one
task that held the event loop for more than 1 s (`kind: hold`), the newest 500 only
(docs/specs/supervisor-stall.md item 4 lists the fields). No command shows it.

The Supervisor owns the timed work (docs/specs/supervisor-owns.md). Started
without `--config`, as `start` starts it, it runs
`harness/infrastructure/monitor.py once` every 60 seconds and, at each start,
boots out the retired launchd jobs `local.agent-harness.infrastructure-monitor`
and `com.ivymee.explore-sweep` and removes their plist files from
`~/Library/LaunchAgents`.

It also runs the model job at start and then every hour (`models_seconds`, 3600),
one pass at a time (docs/specs/model-choice.md item 6): it runs `claude update`
and the Codex client's `update_codex()`, reads what each provider offers, checks every
role's choice of `harness/config/models.toml` on its checkout's local `main`,
and tries each offered provider, version, model and effort it has not tried. A
failed command, an unreadable list, a choice not offered and a try whose record
differs are each told once to the open main-checkout sessions, and `audit`
shows the tries and the job's faults. The first pass reads the lists before it
updates; a start asking before that read ends waits for it.

With `--config`, only a `monitor_argv` array, a `retired_launch_agents`
object (`directory`, `labels`, `launchctl` argv) or a `model_job` object in the
file schedules each of these, so an isolated check never touches the real
machine. `model_job` names the argv of each command it may run: `claude_version`,
`codex_version`, `claude_update`, `codex_update`, `claude_list`, `codex_list`,
`claude_try` and `codex_try`, with `{version}`, `{model}` and `{effort}` filled
in; `model_job_limits` may shorten the seconds allowed for `update`, `version`,
`list` and `try`.

Acceptance uses temporary stores and stand-ins:

```sh
python3 -m pytest -q tests/test_supervisor.py tests/test_supervisor_integration.py
python3 -m pytest -q tests/test_supervisor_whoami.py
```

These checks do not claim a real idle AI session woke, or a logout/login test.

### Moving from the launchd-run Supervisor

The main session follows this on the owner's word, reading it before the merge of
the PR that brings the Supervisor-run farm, in this order. From the end of step 1
until step 6 no session adopts a Spec or runs a plain `close_lane.py`.

1. Before the merge, disable the launchd-run Supervisor's job so no login loads it,
   and end it, so that it starts no controller pass; leave the installed plist in
   place:
   `launchctl disable gui/<uid>/local.agent-harness.agent-supervisor`, then
   `launchctl bootout gui/<uid>/local.agent-harness.agent-supervisor`.
2. Before the merge, list the lane branches of the home checkout and of every repository
   its `_dev/farm/repositories` names (`git for-each-ref refs/heads/lane/` in each main
   checkout). When one is a lane other than this work's, bring the launchd-run Supervisor
   back with `launchctl enable gui/<uid>/local.agent-harness.agent-supervisor` and
   `launchctl bootstrap gui/<uid> ~/Library/LaunchAgents/local.agent-harness.agent-supervisor.plist`,
   tell the owner and go no further: the owner lands this work only when no other lane
   is open. The same brings it back when the PR cannot be merged.
3. Once the owner has merged the PR, remove
   `~/Library/LaunchAgents/local.agent-harness.agent-supervisor.plist`, so that no login
   starts the launchd-run Supervisor again.
4. Bring local main to the merge: `git -C ~/harness/agent-harness pull --ff-only`.
5. Run `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py start`.
6. Land this work's lane with
   `harness/farm/integrate.sh LANE --repo ~/harness/agent-harness`, which reads the PR
   merged, follows main, writes the lane's `LANDED` item, closes the lane and removes its
   row's material.
7. Tell the owner of each ESCALATION and `LANDED` item still pending in the home checkout
   and in each listed repository that names `controller.py answer`, with the command
   `cd ROOT && python3 ~/harness/agent-harness/harness/supervisor/supervisor.py answer --id ID --text W`,
   ROOT being that repository's main checkout.

The new Supervisor takes over nothing the old one started: it removes the old
controller entries from the registry at its first start.
