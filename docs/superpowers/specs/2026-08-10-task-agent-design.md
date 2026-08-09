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

An inbound message addressed to the agent creates an item. The agent asks for
a due date. **`none` is a valid answer** and files the item as backlog.

This supersedes an earlier decision in the same conversation ("do not accept
the item until a date is given"), which was withdrawn when the owner asked for
the store to also hold undated work. The earlier form is incompatible with a
backlog and is recorded here so the reversal is visible rather than silent.

The agent does **not** read chat history and does not infer tasks from
conversation. Capture is explicit.

### 5.3 Nudge

Daily at the configured time. The command selects items with
`due <= today + LEAD_DAYS` and state `open`. If the selection is empty, the
run ends without delivering anything — **zero bytes, not an "all clear"**.

The digest's value is that it is rare. Anything that makes it fire on an empty
day destroys the property that keeps it from being ignored, and being ignored
is how the original failure returns.

Replies (`done`, `snooze`, a new date) arrive as separate invocations on the
same session key (§4.2) and rewrite the store.

If no reply arrives, nothing changes: the item stays `open` and appears again
the next day. The design fails toward repetition, never toward dropping.

### 5.4 Weekly review

Weekly, the agent lists items with `due == null` and invites a date or a drop.
Undated items never appear in the daily digest.

Without this path the backlog is write-only, which reproduces the original
failure one level up — work accumulates and is never seen again.

### 5.5 Pull

`"what do I have?"` (any phrasing) returns the backlog on demand. It changes
nothing and is available at any time.

### 5.6 Store

One structured file in the agent's workspace. **The agent is the only
writer**, which removes the write-conflict question entirely.

```json
{
  "items": [
    {
      "id": "2026-08-10-0001",
      "title": "invoice to Acme",
      "created": "2026-08-10T09:12:00+09:00",
      "due": "2026-08-14",
      "state": "open",
      "snoozed_until": null
    }
  ]
}
```

`due: null` is the backlog class. There is no second file and no second
class-marker: the class is a consequence of the field, so the two cannot
disagree.

`state` is one of `open`, `done`, `dropped`.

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
| `LEAD_DAYS` | 3 | proposed, owner accepted |
| `REVIEW_TIME` | Sunday 10:00 Asia/Tokyo | owner |
| no-reply behaviour | item unchanged, re-listed next day | proposed, owner accepted |
| `--best-effort-deliver` | never | §6 |

## 8. Success criteria

Judged without reading the agent's body. Each names an observation, not a
state of mind.

**Visible to the build and its repair loop:**

1. An item due inside `LEAD_DAYS` appears **by name** in Discord at
   `DIGEST_TIME`.
2. On a day when nothing is due, **no message of any kind is delivered**.
3. Replying `done` in the thread changes that item's `state` in the store
   file, confirmed by reading the file directly — not by the agent's report of
   what it did.
4. When delivery fails, the cron job is recorded as **failed**
   (`openclaw cron runs`), not succeeded.

**Held out.** These are written here because the spec is the source of truth,
and are **excluded from every task brief**. No implementer sees them and no
repair loop can tune to them; they are checked once, by the controller, at the
end.

5. An item captured with no due date is stored with `due: null`, never appears
   in a daily digest, and does appear in the weekly review.
6. The agent's own definition is the one that ran. Per
   `patterns/agent-flag-silent-fallback`, a mis-resolved agent reference can
   exit 0 with the default agent answering. The check must observe an effect
   only this definition could produce — a store file written at the configured
   workspace path is such an effect; a plausible-looking Discord message is
   not.

**`pass^k`.** The owner's standing requirement is multiple observed
completions. That is a stopping condition for the verification run, not the
completion condition — the completion condition is criteria 1-6.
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

1. **Configure the Discord channel** (`openclaw channels add`). Needs a bot
   token. Not done on the owner's behalf, and no credential file is read to
   find one. **Until this exists, no criterion in §8 can be observed** — the
   build can be written but not verified.

## 12. Unslotted

Recorded verbatim, per the skill's rule that an utterance fitting no slot goes
into the spec rather than being smoothed away.

- `unslotted: "discord連携とか"` — arrived as the answer to a question about
  the **store** and in fact fixed the **channel**, which no slot had asked
  about. The delivery channel is not in agent-forge's slot table at all.

## 13. A defect in agent-forge found by this build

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
