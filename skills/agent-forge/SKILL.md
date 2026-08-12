---
name: agent-forge
description: Design and build a new skill, agent, or hook through a structured conversation, then verify it fires and completes. Use when the owner wants to create a new agent, skill, or hook, or wants an existing one's triggering description improved. Not for editing the body of an existing agent, not for one-off prompts that will not be saved, and not for choosing between agent frameworks in the abstract.
---

# agent-forge

Build an agent by holding the design conversation, emitting one spec, and
verifying the result fires and completes.

This does not replace `superpowers:brainstorming`. It runs inside that
conversation and supplies what a general design conversation does not know
about agents: which questions to ask, what the runtimes currently do, and what
counts as a form.

## Before anything: find out where it already lives

Run this before the slots and before the dictionary. Everything below
elaborates a frame; nothing below attacks one. A wrong frame gets elaborated
precisely — the task-agent spec was written end to end and the search
afterwards invalidated six of its decisions.

Two stages, one hop.

**Route.** Ask X where the topic lives, not what was posted about it.

```
grok -p "Use X to answer a routing question, not a content question.
Topic: <topic>. Which specific venues, marketplaces, registries or communities
do the people who actually DO this congregate in? Name at most 3, each as:
venue | why you believe it (what you saw on X) | URL. Include non-English
venues if that is where the activity is. If X does not show you enough,
reply exactly: UNKNOWN" -m grok-4.5 --effort low
```

**Then go there.** Stage 2's sources are whatever stage 1 named — derived, not
fixed. ClawHub (`openclaw skills search`) and GitHub (authenticated `gh`) are
stage-2 answers that happen to be pre-known for this machine's usual domain,
not the list to start from. Do not route onward from a venue to another venue.

Three rules keep the answer honest.

- **Reach every venue by a route that does not pass through the router.** A
  venue list reads as authoritative and cannot be falsified by reading it
  harder. Fetch the site; query the registry.
- **Check X citations.** `x.com` refuses a direct fetch with HTTP 402;
  `curl -sSL "https://publish.twitter.com/oembed?url=<status URL>"` returns
  author, text and date unauthenticated. Unconfirmed posts ground nothing —
  a web search once returned `github.com/openclaw/skills`, a 404 by two routes.
- **`UNKNOWN` stays cheap to say.** X over-represents what is discussed on X,
  so the failure is a confident wrong venue, not an empty answer. An
  unreachable venue is reported as unreachable, and a source that never ran is
  listed as not run — grok's balance is a weekly quota reset Saturday, so a
  mid-week 402 is expected (`d-ah-20260810-016`) and makes stage 1 a hole
  rather than a shorter source list.

Hand back a source table and a one-line-per-decision list of what this changed.
A run that changes nothing says so and is a success; inventing a finding to
justify the step is how this becomes noise. The recency window is an argument
with a default of about two months, never a constant.

This is the outward half. `Reading the existing surface` below is the inward
half, and neither substitutes for the other.

## Before proposing a form

Read `reference/INDEX.md`, then the entries it points at. Do not propose a form
without doing this.

An entry whose `provenance` is `third-party` is background reading. Only
`local-primary` and `vendor-doc` may ground a decision.

An entry with `verify_locally: true` names a surface that exists on this
machine. Confirm the fact against the machine even when the entry is inside its
`stale_after`, and correct the entry on the spot when it disagrees. The two
surfaces that change fastest are the two that are cheapest to check.

When the dictionary has nothing on the point, say so in the conversation: "this
is not in the dictionary, unverified". Do not fill the gap silently.

When reading the dictionary changes what you were about to propose, write one
`dict_used:` line into the spec naming the entry and what it changed, and
increment the `dict_used` column of that build's row in `reference/builds.md`.
Reading alone does not count.

A pattern at `status: observed` is never stated as fact. Present it with the
count: "observed twice, not established".

## Order of questions

Ask one at a time.

First, decomposition: is this one agent or several? Fixing this after the slots
are filled means every answer rests on an untested assumption.

Then the slots.

| # | Question | What it fixes |
|---|---|---|
| 0 | What should end? | purpose |
| 1a | What triggers it? | form |
| 1b | Where does the owner meet it? | entry point and conversational surface |
| 2 | When does it fire, and when does it stay silent? | description |
| 3 | What ends the loop? | stopping condition |
| 4a | What may it act on? | `tools` |
| 4b | What does it lean on? | `skills` |
| 5 | What survives across turns? | memory and context |
| 6 | Who judges success, and how? | success criteria |
| 7 | What is withheld? | lane boundaries, only when fanning out |
| 8 | When does it go stale? | `stale_after`, only when it holds external facts |

Slots 7 and 8 are conditional. Asking a question that does not apply produces
an answer that is not true.

Slots 1a and 1b are separate because a trigger is not a surface. 1a's three
answers — fires unasked, named only, on an event — all describe what starts a
turn, and all quietly assume the owner is already in a session. 1b is the
owner's side of the boundary: how material gets **in**, and where they talk to
it. Ask it in both directions and ask what is left when the primary channel is
unavailable. The task-agent build lost this twice in one conversation, and both
times the owner had to supply it: いつ、タスクを貯めるんだ? and
そいつどうやって起動するんだ.

Slots 4a and 4b are separate because they fail in opposite directions. `tools`
is fail-closed: a list resolving to zero refuses to start. `skills` is
fail-open: the agent starts, answers, and is missing only its procedure.

## Reading the existing surface

Read the descriptions of the installed skills and agents before writing a new
one. A collision found here is cheap; the same collision found during trigger
evaluation is not.

When this reading starts to cost real time, build a description-only index
under `reference/` and stop opening the bodies — then record that as a pattern
instance.

## Choosing a form

Offer two or three forms with their trade-offs. Do not return a lookup table:
a table hides that "fires without being asked" is both the benefit and the
failure mode.

The first axis is who invokes it.

| Invocation | Form |
|---|---|
| It should happen without being asked | skill (fires on description; `/name` also works) |
| Only when named | agent (main dispatches it; naming is the only route) |
| On an event | hook (check the event against `harness/config/surfaces.toml`) |

Capability questions — does it need to run on grok, does it need an isolated
context, is it always on — narrow the choice afterwards. A form that fits the
capability but is never invoked does nothing.

## House rules are not questions

Four-role docs, ai-tone, leak-check, the single-installer invariant, and
Japanese for owner-facing documents are this repository's rules. Read them from
the repository and apply them. Ask only about what the repository cannot answer.

## Two habits to interrupt

An answer of the form "N of them" gets one follow-up. A count is a stopping
condition; it is not a completion condition.

An utterance that fits no slot is recorded verbatim in the spec as
`unslotted:`. Three of the same kind is grounds for proposing a new slot.

## Reviewing the spec before anything is built

The spec is the only thing downstream reads, and the judge sees only its
success criteria. Ambiguity there becomes leniency in scoring. Check seven
things and fix them in place.

1. Can the success criteria be judged without looking at the artifact's body?
2. Does the description say when the artifact stays silent, not only when it fires?
3. Does `tools` resolve to something? A list resolving to zero refuses to start.
4. **For every check this build leans on, name what would make it fail.** A
   check that cannot fail is not a check. A declared `skills:` with no way to
   observe that it loaded is one case of this and not the only one: a readiness
   marker that only tests whether a binary exists, a job whose status stays
   `ok` while delivery failed, a missing file skipped instead of raised. The
   cure is local — `scripts/check_decision_records.py` refuses to report a pass
   when it validated nothing, and says so.
5. Is each criterion evaluated on the artifact **as deployed** — its
   interpreter, its path, its scheduler — or on a convenient equivalent? A
   suite that passes under the developer's shell says nothing about the one
   `sh -lc` resolves for a cron job.
6. If the artifact is copied to where it runs, what detects the copy going
   stale? "Nothing" is an allowed answer; leaving it unasked is not.
7. Is one third of the success criteria held out, where the repair loop cannot reach it?

## Filing back

Append this build's row when the spec is agreed, before anything is built. All
six columns are required:

```
python3 scripts/ledger.py append reference/builds.md \
  --date <ISO> --artifact <name> --form skill|agent|hook \
  --trigger pending --completion pending --dict-used 0
``` `dict_used` starts at 0 and is incremented
in place as the dictionary changes a proposal.

Then run `python3 scripts/ledger.py falsified`. It answers the question this
whole package is a bet on: if builds keep happening and `dict_used` stays at
zero, the dictionary is not earning its keep and should be folded rather than
grown. Read the answer; do not skip it because it is inconvenient.

Write to the dictionary once, at the end of a build, after verification. Two
**new** entries at most.

- A fact about a runtime that was learned or overturned goes to `runtimes/`.
- A problem that was hit and fixed goes to `patterns/`: append one instance and
  increment `n`.

Appending an instance to a pattern that already exists is not a new entry and
is **not capped**. It is bookkeeping on a count that already earned its place,
and the cap exists to stop the shelf filling with organised mistakes, not to
stop a number being right. A build that hit the same pattern six times must be
able to record six — otherwise the count that decides `observed` →
`established` can never move, and the cap silently discards the strongest
evidence a build produces.

When more than two *new* things were learned, take the two most likely to
change the next build's decisions and leave the rest in that build's `_dev/`
record.
Nowhere else writes to the dictionary. Continuous writing is how a knowledge
base fills with mistakes that are organised and permanent.

Promotion from `observed` to `established` is never automatic. `n` moves only
here.

## Health

Paths here are relative to this package's own root -- the directory holding
this file -- except `harness/` paths, which are relative to the repository.

Run `python3 scripts/lint.py reference --today <ISO date>` before seeding a new
entry and after filing back. A finding is a defect in the dictionary; fix the
entry, not the check.
