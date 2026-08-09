# Task agent design

Built through `agent-forge`. This is the first build the skill has driven.

## 1. Purpose

**What should stop happening: noticing a deadline only after it has passed.**

That is the completion condition. "Manages my tasks" is not — it names a
means, and a means cannot be judged. Every criterion in §8 is written against
the sentence above.

A second purpose arrived later in the conversation and is deliberately kept
subordinate: the store is also where undated work accumulates. It is
subordinate because it cannot be judged the same way — undated work has no
moment it is late for. §5.4 gives it its own mechanism rather than folding it
into the nudge.

## 2. Decomposition

One agent. Capture, nudge, and review are one agent's three firing paths, not
three agents, because they share one store and one channel and splitting them
would put a synchronisation problem between them for no gain.

## 3. Runtime

OpenClaw, `/opt/homebrew/bin/openclaw`, version `2026.7.2-beta.5 (ee929db)`.

**OpenClaw has no entry in the agent-forge dictionary.** Every fact in §4 was
read off this machine during the design conversation and is recorded here with
the command that produced it. It is `local-primary` in the sense that the
surface was observed directly, but it has not been through the dictionary's
own gate. Filing an `runtimes/openclaw.md` entry is a deliverable of this
build (§10).

The runtime is **beta**. Treat every flag named here as observed-once until a
test asserts it.

## 4. Verified surface

Read during the design conversation. Command in parentheses.

### 4.1 cron is live

`openclaw cron status` returns `enabled: true`, `storage: sqlite`, store at
`~/.openclaw/state/openclaw.sqlite`, `jobs: 1`, and a `nextWakeAtMs`. The one
existing job is `heartbeat:main`, every 30m, agent `main`, delivery
`not requested` (`openclaw cron list`) — no collision with this build.

### 4.2 A cron job cannot wait for a human

`--expect-final` is documented as "Wait for final response (**agent**)"
(`openclaw cron add --help`). There is no flag that blocks a run on inbound
human input.

What exists instead: `--session <main|isolated>` and `--session-key <key>`
(e.g. `agent:my-agent:my-session`). A reply typed in Discord arrives as a
separate inbound invocation; routing it to the same session key is what makes
it continue the same conversation.

**Consequence for §5.3:** the owner's chosen behaviour — "send, wait for the
reply, update in place" — is preserved *as experience* and is **not** one
invocation. It is two invocations sharing a session key. Any part of the plan
that assumes a single blocking run is wrong.

### 4.3 Tools are declared per agent, in config

`openclaw agents add` accepts only `--workspace`, `--agent-dir`, `--bind`,
`--model`, `--non-interactive`, `--json`. There is no `--tools` flag.

The receiving key exists in the config schema (`openclaw config schema`):

- `agents.entries.<id>.tools` — the per-agent list
- `agents.entries.<id>.tools.sandbox.tools`
- `channels.discord.guilds.tools`, `channels.discord.guilds.channels.tools` —
  tools may also be narrowed per Discord guild and per channel

So a `tools` declaration has somewhere to land. This was checked because
`patterns/surface-translation-drop` predicts the opposite failure; see §9.

### 4.4 No chat channel is configured

`openclaw channels list` → "no configured chat channels". In the installable
catalogue (`--all`), Discord is `installed, not configured, disabled`;
iMessage, Signal, Slack and Telegram are `not installed`.

**This blocks all end-to-end verification.** See §11.

### 4.5 Stores that already exist, and why none is used

`openclaw skills list` reports 114 skills, 81 ready.

| skill | state | why not used |
|---|---|---|
| `apple-reminders` | disabled | needs `remindctl`, which is absent (`command -v remindctl`) |
| `things-mac` | disabled | Things 3 is not installed |
| `notion` | ready | "Ready" means only that `ntn` and `curl` exist (`openclaw skills info notion`). `NOTION_API_TOKEN` was **not** verified — a green marker that observes no effect |
| `taskflow` | ready | OpenClaw's own job coordination, not personal work |

OpenClaw's native memory is `MEMORY.md` / `DREAMS.md` with `memory promote`
ranking candidates and appending the top ones (`openclaw memory --help`). **A
store whose retention is ranked cannot carry deadlines** — an item that loses
the ranking is exactly the item that then goes unnoticed. Not used.

`openclaw commitments` infers follow-ups and exposes only `list` and
`dismiss` — no create, no due date, no completion. It overlaps in subject and
not in function. This build does not read or write it; if both end up running,
they are two ledgers and the owner should be told.

### 4.6 Prior art

Searched **after** the design was drafted, at the owner's instruction. The
order was wrong and it cost a parameter; see §13.2.

**ClawHub** (`openclaw skills search`, the installed CLI querying the real
registry — first-party and verified):

| skill | what it already does |
|---|---|
| `@skyan/openclaw-reminder` | one-shot reminders via OpenClaw cron, specified in natural language **over Discord** — nearly this design |
| `@agenticio/todo` | tasks, projects, reminders, commitments, follow-ups, next actions |
| `@jdrhyne/todo-tracker` | cross-session TODO, **fires on heartbeat** to nudge stale items |
| `@lstpsche/todo-management` | per-workspace SQLite todo store |
| `@homeofe/openclaw-todo` | plugin over a markdown `TODO.md` |

**The convergence that changed §5.3.** `@reed1898/reminder`,
`@godferylindsay/godfery-reminder`, `@kirkraman/jx-reminder` and
`@fresh3/taizi-reminder` are independent implementations that all capture
natural language, save to the workspace, and notify on **24h / 1h / 10m
offsets**. Four authors reaching the same shape is worth more than the
controller's unevidenced `LEAD_DAYS = 3`.

**GitHub** (via authenticated `gh`, star counts as read on 2026-08-10):
`openclaw/openclaw` (385,666), `VoltAgent/awesome-openclaw-skills` (51,846),
`hesamsheikh/awesome-openclaw-usecases` (31,669), `garrytan/gbrain` (28,056),
`openclaw/clawhub` (9,278).

From `gbrain`, a production deployment running 66 cron jobs:

- a **signal detector runs on every inbound message** and captures
  time-sensitive todos automatically. This build captures explicitly instead
  (§5.2). That choice is now an informed one rather than an uninformed one.
- **cron-driven prep runs overnight** ("prep tomorrow's tasks"), so the
  morning delivery serves a prepared artifact rather than computing at send
  time. Not adopted here — the due computation is cheap — but it is the known
  answer if the daily job ever gets slow.
- its README documents **hourly cron sync timing out** in production, with
  flags and a recommended pattern. This spec had no timeout policy at all
  before that was read. Fixed in §5.3.

**A source that does not exist.** A web search returned
`github.com/openclaw/skills` with a plausible title and file path. It is a
**404 by two independent routes** — authenticated `gh api` and unauthenticated
fetch. Nothing from it is used here. Recorded because the failure mode is
citing a search result whose existence was never checked; the correct repo is
`openclaw/clawhub`.

### 4.7 The skill this build sits on

`@ivangdavila/task-list` — "Run a conversational task list with Inbox, Today,
Upcoming, recurring tasks, waiting items, projects, and review loops that stay
trustworthy." Read from `clawhub.ai/ivangdavila/task-list` **without
installing it**, which is cheaper than the isolate-and-inspect the owner
authorised and leaves no third-party code on disk to decide about later.

Its author ships a coherent family — `productivity`, `calendar-planner`,
`time-management`, `habits`, `deep-work` — and `productivity`'s description
delegates the day-to-day list to `task-list` by name, so the boundary is the
author's, not this build's guess.

**Storage** is `~/task-list/`, eight markdown files: `memory.md`, `inbox.md`,
`tasks.md`, `projects.md`, `areas.md`, `recurring.md`, `waiting.md`,
`log.md`.

**The finding that decided the build.** Quoting the skill:

> "No automated reminders ship with this skill."

It relies on reviews the human starts — daily triage, weekly reset. **The one
thing it deliberately does not do is the one thing this build exists for.**
The boundary between what to take and what to write is therefore evidence, not
a judgement call.

**Taken from it, because it is right and this spec was wrong:**

- *"Never block raw capture on missing metadata."* Ambiguous items go to Inbox
  rather than being refused. This spec originally refused an item until a due
  date was given; the owner overturned that, and the prior art agrees with the
  owner.
- *"No silent merging, invented deadlines, or auto-completion."* An invented
  default deadline was offered as an option during the conversation and
  rejected. Named here so it cannot come back as a convenience.
- **due, start and snooze are three separate dates**, each changing visibility
  differently. This spec had `due` and `snoozed_until` and no `start`.
- **Recurrence exists** (`recurring.md`). This spec had none at all — a plain
  omission, and recurring deadlines are the common case for exactly the work
  that gets missed.
- **`waiting.md`** for delegated or blocked work, which a single `state` field
  does not express.
- Explicit confirmation before destructive changes, and plain-language
  statements of what changed.
- Its stated invariant, worth copying verbatim into the nudge layer: *"The
  same task should land in the same view every time given the same fields."*

**Not taken.** Its storage is markdown read conversationally. §5.1 exists to
keep model variance out of the due computation, so the nudge layer must not
ask a model what is due.

**Resolution.** The cron command parses only the date fields it needs, out of
`tasks.md` and `recurring.md`, with a **strict parser that fails the job on
any line it cannot parse**. A format change upstream then produces a loud
failure rather than a quiet omission. Silence must only ever mean "nothing is
due".

**Checked, and it came back the unhelpful way.** The skill states: *"Memory
lives in `~/task-list/`. If the user wants continuity and `~/task-list/` does
not exist, run `setup.md`."* The path is **hardcoded in the home directory**
with no per-agent or per-workspace scoping. `~/task-list/` does not exist on
this machine yet.

Two consequences:

1. **The store is machine-wide, not per-agent.** Any agent that can see the
   `task-list` skill writes the same eight files — including the default agent
   `main`, which the security audit reports as a permissive tool-policy
   context. "The agent is the only writer" (§5.6) is therefore a **convention,
   not an isolation guarantee**, and the spec must not lean on it. Scoping the
   install with `--agent` (§11.2) keeps the *instructions* out of `main`; it
   does not fence the directory.
2. It lives in `$HOME`, outside this repository. It is personal data and is
   never committed.

**Still unknown: the date syntax.** The public page documents neither a field
format nor a machine-readable schema; it defers to a `recurrence-and-waiting.md`
inside the skill. **The strict parser of §5.6 cannot be specified until that
file is read.** The plan's first task is therefore discovery — install, read
the format, write the parser against what is actually there — and not
implementation. A parser written against a guessed format is the silent-miss
failure this build exists to prevent, arriving through the door marked
"reasonable assumption".

## 5. Design

One agent, three firing paths, two cron jobs.

```
[capture]   Discord inbound  ->  write to store
                                 ask for a due date; "none" is a valid answer

[nudge]     cron, daily      ->  command computes what is due (deterministic)
                             ->  agent writes the nudge
                             ->  Discord
                                 nothing due  ->  send nothing at all

[review]    cron, weekly     ->  present undated items
                             ->  "set a date" / "drop" accepted in the thread

[update]    Discord inbound  ->  done / snooze / set date -> rewrite store
[pull]      Discord inbound  ->  "what do I have?" -> return the backlog
```

### 5.1 The due computation is not the agent's

"What is due" is a clock question with a right answer, so a shell command
computes it and hands the agent a closed list. The agent chooses wording and
ordering only.

This is the single most load-bearing choice in the design: the purpose is that
nothing is missed, and a missed item must not be reachable through model
variance.

### 5.2 Capture

An inbound message addressed to the agent creates an item **immediately**.
Capture is never blocked on a missing field (§4.7). The agent may then ask for
a due date, and **`none` is a valid answer**.

**Observed, and not what this spec first said.** An undated item does not go
to `inbox.md`. On a live capture (2026-08-10) it went to `tasks.md` with
`Bucket = Anytime`, and `inbox.md` was left empty with a prose note saying
both captures were clear enough to clarify immediately. `inbox.md` holds only
what is still *unclear*. The undated backlog is therefore
`Bucket ∈ {Anytime, Someday}` **plus** whatever is genuinely in `inbox.md`,
and anything that looks in only one place misses most of it.

The distinction is not pedantic. "Ask, and accept none" still puts a question
between the owner and the thought. "Capture, then ask" does not, and the
moment most likely to lose something is the one where the owner is mid-
sentence about something else.

This supersedes an earlier decision in the same conversation ("do not accept
the item until a date is given"), which was withdrawn when the owner asked for
the store to also hold undated work. The earlier form is incompatible with a
backlog and is recorded here so the reversal is visible rather than silent.

The agent does **not** read chat history and does not infer tasks from
conversation. Capture is explicit.

### 5.3 Nudge

Daily at the configured time. The command selects items whose remaining time
lands on one of `OFFSETS` and whose state is `open`. If the selection is
empty, the run ends without delivering anything — **zero bytes, not an "all
clear"**.

Offsets, not a window. A window (`due <= today + N`) makes an item due in 30
days silent until day 27 and then noisy for three days running; raise `N` to
catch things earlier and every item repeats `N` times. Offsets decouple the
two: an item entered a month early rings on exactly the days in `OFFSETS` and
is silent on the other 27. This replaces a `LEAD_DAYS = 3` window that the
controller proposed with no evidence and the owner accepted; see §4.6.

**Timeouts.** `--timeout-seconds` is set on both jobs, and a timed-out run is
a *failure*, never a skipped day. A daily nudge that silently does not run is
indistinguishable from a day with nothing due, and those two states must never
look alike — that equivalence is the original failure wearing a different
hat. Criterion 4 in §8 covers delivery failure; timeout is checked the same
way, through `openclaw cron runs`.

The digest's value is that it is rare. Anything that makes it fire on an empty
day destroys the property that keeps it from being ignored, and being ignored
is how the original failure returns.

Replies (`done`, `snooze`, a new date) arrive as separate invocations on the
same session key (§4.2) and rewrite the store.

If no reply arrives, nothing changes: the item stays `open` and appears again
the next day. The design fails toward repetition, never toward dropping.

### 5.4 Weekly review

Weekly, the agent lists the undated backlog — `Bucket ∈ {Anytime, Someday}` in
`tasks.md`, plus anything in `inbox.md` (§5.2) — and invites a date or a drop.
Undated items never appear in the daily digest.

Without this path the backlog is write-only, which reproduces the original
failure one level up — work accumulates and is never seen again.

### 5.5 Pull

`"what do I have?"` (any phrasing) returns the backlog on demand. It changes
nothing and is available at any time.

### 5.6 Store

**`task-list`'s files, not a store of this build's own** (§4.7): `~/task-list/`
with `inbox.md`, `tasks.md`, `projects.md`, `areas.md`, `recurring.md`,
`waiting.md`, `log.md`, `memory.md`.

An earlier draft of this spec invented a single JSON file with `due`,
`state` and `snoozed_until`. It is dropped. It had no recurrence, no start
date, no waiting state, and no inbox — four things a working implementation
already has, and each of them is a case where work goes unnoticed.

**Writers.** `task-list` is conversational, so the agent writes. The nudge
layer added by this build is **read-only against these files** — it computes
what is due and says so; it never edits. One writer is preserved by the nudge
layer having no reason to write.

**Reader contract.** The cron command reads three files **by name** and takes
one date column from each:

| file | column |
|---|---|
| `tasks.md` | `Due` |
| `recurring.md` | `Next show` |
| `waiting.md` | `Chase on` |

All three are markdown tables, so one parser covers them. `projects.md` also
carries a deadline, as a `- Deadline: <date>` bullet rather than a table; it
is deliberately out of scope, because a second syntax buys one more source at
the cost of a second parser. Recorded rather than dropped.

Reading **by name** is the contract, not a detail: `log.md` sits in the same
directory and is almost entirely date-shaped lines that are not tasks, so a
directory scan would recite the change log every morning.

The parser is strict and fails the job on any line it cannot parse (§4.7). It
does not ask a model what is due.

## 6. Configuration

| what | where | value |
|---|---|---|
| agent | `openclaw agents add` | `--workspace`, `--bind discord` |
| tools | `agents.entries.<id>.tools` | see §6.1 |
| daily job | `openclaw cron add` | `--command`, `--cron`, `--announce`, `--channel discord`, `--session-key` |
| weekly job | `openclaw cron add` | as above, weekly schedule |

### 6.1 The tools declaration

`agents.entries.<id>.tools` is an object, not a list
(`openclaw config schema`):

```
profile:     "minimal" | "coding" | "messaging" | "full"
allow:       string[]
alsoAllow:   string[]   // additive, on top of global and profile policy
deny:        string[]
byProvider:  { ... }
```

Intended shape: profile `messaging`, narrowed to a store read, a store write,
and Discord send. Nothing else — this agent reads nothing outside its own
store (§5.2).

**The exact tool ids are not written here, because they were not verified.**
They are snake_case runtime identifiers (`web_fetch` is one, per
`docs.openclaw.ai/tools/web-fetch`) and the full set is a property of the
running gateway, not of the schema — `allow` is typed only as `string[]`, so
the schema cannot confirm a name and a typo would pass it.

Enumerating them against the running gateway is a plan step, and the result is
asserted, because `tools` is **fail-closed**: a list resolving to zero refuses
to start. That failure is loud, which is the good case. The dangerous case is
a list that resolves to *fewer* tools than intended — the agent starts, sends
its digest, and silently cannot write the store. Criterion 3 in §8 is what
catches it, and it is written to read the store file directly rather than
believe the agent's report for exactly this reason.

Reference: `docs.openclaw.ai/gateway/config-tools`,
`docs.openclaw.ai/gateway/sandbox-vs-tool-policy-vs-elevated`.

**`--best-effort-deliver` is never set on either job.** Its documented effect
is "do not fail the job if delivery fails". On this agent that converts an
undelivered nudge into a successful run — it manufactures the exact
failure-that-looks-like-success this build exists to prevent. Any plan step
that adds it is a defect regardless of what else it fixes.

`--no-deliver` is likewise never set.

## 7. Parameters

| name | value | who decided |
|---|---|---|
| `DIGEST_TIME` | 08:00 Asia/Tokyo | owner |
| `OFFSETS` | 3 days, 1 day, 0 days before `due` | owner, after §4.6 |
| `--timeout-seconds` | set on both jobs; a timeout is a failure | §5.3 |
| `REVIEW_TIME` | Sunday 10:00 Asia/Tokyo | owner |
| no-reply behaviour | item unchanged, re-listed next day | proposed, owner accepted |
| `--best-effort-deliver` | never | §6 |

## 8. Success criteria

Judged without reading the agent's body. Each names an observation, not a
state of mind.

**Visible to the build and its repair loop:**

1. An item whose remaining time lands on an entry in `OFFSETS` appears **by
   name** in Discord at `DIGEST_TIME` — and an item due further out than the
   largest offset does not, on that day.
2. On a day when nothing is due, **no message of any kind is delivered**.
3. Replying `done` in the thread changes that item's `state` in the store
   file, confirmed by reading the file directly — not by the agent's report of
   what it did.
4. When delivery fails, the cron job is recorded as **failed**
   (`openclaw cron runs`), not succeeded. A timed-out run counts as a failure
   here (§5.3).
5. `openclaw security audit` does **not** list this agent among its permissive
   tool-policy contexts. The audit already reports `default` and
   `agents.entries.main` as permissive with the `discord` extension plugin
   enabled, and its own fix is the narrow allowlist §6.1 specifies. This agent
   reads Discord messages, which are untrusted input, so the check is not
   ceremonial.

**Held out.** These are written here because the spec is the source of truth,
and are **excluded from every task brief**. No implementer sees them and no
repair loop can tune to them; they are checked once, by the controller, at the
end.

6. An item captured with no due date reaches Inbox without being refused,
   never appears in a daily digest, and does appear in the weekly review.
7. The agent's own definition is the one that ran. Per
   `patterns/agent-flag-silent-fallback`, a mis-resolved agent reference can
   exit 0 with the default agent answering. The check must observe an effect
   only this definition could produce — a store file written at the configured
   workspace path is such an effect; a plausible-looking Discord message is
   not.

**`pass^k`.** The owner's standing requirement is multiple observed
completions. That is a stopping condition for the verification run, not the
completion condition — the completion condition is criteria 1-7.
(`patterns/count-goodhart` says something adjacent, but it is `third-party`
and by the skill's own rule may not ground a decision. It is named here as
background and is not the reason.)

## 9. dict_used

Reading the dictionary changed two proposals.

- `dict_used: patterns/agent-flag-silent-fallback` — turned success criteria
  from "the job ran and exited 0" into criterion 6, and produced the
  prohibition on `--best-effort-deliver` in §6. Without it this spec would
  have accepted a green cron run as evidence.
- `dict_used: patterns/surface-translation-drop` — forced §4.3 to be checked
  against the config schema before writing a `tools` declaration, instead of
  carrying a `tools:` list over and assuming a receiver. The receiver turned
  out to exist; the check is now mandatory in the plan anyway, because the
  pattern's cost is paid when it is *not* checked.

Both are `status: observed` and are used as prompts to look, never as facts.

## 10. Filed back after the build

Two entries at most, written once, after verification.

- `runtimes/openclaw.md` — new. Facts of §4, `verify_locally: true`, because
  every one of them is cheap to re-check on this machine and the runtime is
  beta.
- One pattern instance if this build hits and fixes a problem worth carrying.

## 11. Prerequisites — owner actions

0. **The Discord plugin does not load.** Found on 2026-08-10, and it outranks
   everything below it. The installed plugin is built for `2026.7.1`
   (`builtWithOpenClawVersion`) while the core here is `2026.7.2-beta.5`; it
   dies on a missing `privateFileStore` export from
   `openclaw/plugin-sdk/security-runtime`. `plugins inspect discord --runtime`
   reports `status: "error"` and `toolNames: []`, so it was already providing
   nothing.

   The failure is not contained: **mutating CLI commands abort entirely**
   while it is enabled — `openclaw agents add` refused reproducibly until the
   plugin was disabled. It is now disabled by owner decision.

   ClawHub publishes `@openclaw/discord` at `v2026.7.1`, the same broken
   build, and `@openclaw/slack` is also `v2026.7.1`, so switching channels
   does not avoid it. The root cause is one thing: **the core is a beta ahead
   of the official plugin line.** The remedies are to wait for a matching
   plugin or to move the core back to the stable line, and both are the
   owner's call because both affect everything else OpenClaw runs here.

   This is worth stating plainly: **in its current state this machine would
   have run the daily job every morning, delivered nothing, and — without the
   §6 rule against `--best-effort-deliver` — recorded success.** The spec
   predicted that failure shape before the environment produced it.

1. **Configure the Discord channel** (`openclaw channels add`). Needs a bot
   token. Not done on the owner's behalf, and no credential file is read to
   find one. **Until item 0 and this one are both resolved, no criterion in §8
   can be observed** — the build can be written but not verified.

2. **Install `@ivangdavila/task-list`**, scoped with `--agent <this agent>`.
   The default target is the *default* agent, which the security audit reports
   as a permissive tool-policy context — installing without `--agent` puts
   third-party skill instructions where they were not intended.
   `--force-install` exists to install "before ClawHub scan completes" and is
   not used; neither is a blanket `--acknowledge-clawhub-risk` before the
   warning it suppresses has been read.

## 12. Unslotted

Recorded verbatim, per the skill's rule that an utterance fitting no slot goes
into the spec rather than being smoothed away.

- `unslotted: "discord連携とか"` — arrived as the answer to a question about
  the **store** and in fact fixed the **channel**, which no slot had asked
  about. The delivery channel is not in agent-forge's slot table at all.

## 13. Defects in agent-forge found by this build

### 13.1 The slot table has no entry point

The owner asked: **"いつ、タスクを貯めるんだ?"** — when does anything get
*into* the store?

At that point the design had a nudge path, an update path, and a store, and no
entry point whatsoever. It would have run exactly as specified, read an empty
store every morning, correctly stayed silent, and achieved nothing.

The slot table (0-8) asks for purpose, form, firing, stopping condition,
tools, skills, memory, success, lane boundaries and staleness. **It does not
ask where work enters.** Slot 4a asks what the agent may act *on*, which is
not the same question and is what the controller mistook for it here.

This is instance 1 of a candidate new slot. The skill's own rule is that three
of a kind justify proposing one. Recorded now so the count is real rather than
reconstructed later.

### 13.2 Nothing tells the conversation to look for prior art

`SKILL.md` says to read the dictionary, and to read the descriptions of the
*installed* skills and agents before writing a new one. Both were done. Neither
covers what the owner asked for here: **look at what other people have already
built, before designing.**

The cost was not hypothetical. This spec was drafted end to end, and only then
searched. The search found:

- a family of four independent reminder skills converging on multi-offset
  notification, against which this spec's single `LEAD_DAYS = 3` window was an
  unevidenced guess the owner was asked to ratify (§4.6);
- a production deployment whose README documents cron timeouts, a failure mode
  this spec had no policy for at all (§5.3);
- a maintained skill that already implements the list, including recurrence,
  start dates, a waiting state and an inbox — none of which this spec had —
  and which deliberately omits exactly the nudge this build is for (§4.7).

The dictionary's research lanes (`reference/lanes/`) exist, but they refresh
the *dictionary*. There is no per-build step. Adding one costs a search and
saves a design.

This is instance 1 of that gap, and separate from 13.1: 13.1 is a missing
question about the artifact, 13.2 is a missing step in the procedure.
