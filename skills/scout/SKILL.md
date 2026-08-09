---
name: scout
description: >-
  Look before you design. Run this at the very start of any build — before brainstorming, before a
  spec, before agent-forge — to find out where the thing already lives and let that attack the plan.
  Stage 1 asks X where a topic's practitioners actually congregate; stage 2 goes to those venues.
  Use when starting something new, when about to write a spec, or when the owner asks whether
  someone has built this already. Not for finding material for an argument you are already having,
  and not a substitute for the design conversation itself.
---

# scout

You are about to design something. Do not. Find out where it already lives
first, then let what you find rewrite the plan.

The reason this is a separate step: brainstorming and `agent-forge` elaborate
the frame they are handed. Neither attacks it. A wrong frame gets elaborated
precisely — the task-agent spec of 2026-08-10 was written end to end, and the
search afterwards invalidated six of its decisions.

## Two stages, one hop

**Stage 1 — route.** Ask X where the topic lives. Not what was posted about it.

```
grok -p "Use X to answer a routing question, not a content question.
Topic: <topic>. Which specific venues, marketplaces, registries or communities
do the people who actually DO this congregate in? Name at most 3, each as:
venue | why you believe it (what you saw on X) | URL. Include non-English
venues if that is where the activity is. If X does not show you enough,
reply exactly: UNKNOWN" -m grok-4.5 --effort low
```

**Stage 2 — go there.** Search the venues stage 1 named. Their source list is
*derived*, never fixed. A fixed list finds only what you already knew to look
for — which is the same defect as a fixed question list, one level up.

Registries you already know (ClawHub via `openclaw skills search`, GitHub via
authenticated `gh`) are stage-2 answers that happen to be pre-known for one
domain. They are not this skill's sources. Use them when stage 1 names them or
when the topic is obviously theirs; do not start from them.

**Stop after one hop.** Do not route from a venue to another venue. More hops
is a research project, and being cheap enough to run before you are committed
is this skill's only advantage.

## Verify before anything grounds a decision

A venue list reads as authoritative and cannot be falsified by reading it
harder.

- **Reach every venue by a route that does not pass through the router.**
  Fetch the site, query the registry. A venue you only heard about stays a
  lead.
- **X citations are checkable, so check them.** `x.com` refuses a direct fetch
  with HTTP 402. `publish.twitter.com/oembed` returns author, text and date
  unauthenticated — follow the 301:
  ```
  curl -sSL "https://publish.twitter.com/oembed?url=<status URL>"
  ```
  An unconfirmed post is background reading and grounds nothing. The failure
  this prevents is on record: a web search once returned
  `github.com/openclaw/skills`, a 404 by two independent routes.

## Holes are named, never softened

- **`UNKNOWN` must stay cheap to say.** X over-represents what is discussed on
  X. A practice whose practitioners are elsewhere routes *badly and
  confidently* — the dangerous failure, not the likely one.
- **An unreachable venue is reported as unreachable.** Closed Discords, paid
  platforms and login walls are ordinary. Substituting a reachable venue makes
  "we looked everywhere" read identically to "one leg was dead".
- **A source that never ran is listed as not run.** Three sources finding
  nothing and four sources of which one died must not produce the same report.
- grok's Build balance is a weekly quota that resets Saturday, so a mid-week
  402 is expected (`d-ah-20260810-005`). When it fires, stage 1 is a hole and
  the run says so. Do not guess a source list and carry on.

## What you hand back

Not a document. Two things.

**A source table** — venue, how it was reached, whether it verified.

**A what-changed list** — one line per decision this altered. For the
task-agent build it would have read:

- `LEAD_DAYS = 3` withdrawn; four independent implementations converge on
  multi-offset notification
- cron timeout policy added; a production README documents the failure mode
- base changed from self-built to an existing skill

**A run that changes nothing says so and is a success.** Zero lines with a
populated source table is a valid result. Inventing a finding to justify the
step is the way this becomes noise.

## Scope of the recency window

An argument with a default, not a constant. About two months is a reasonable
default; the owner set exactly that for the task-agent build. Do not harden it
into a number the skill believes.

## Where this ends

At the design conversation. Hand over the two artefacts and stop — running the
design is `brainstorming`'s job, and choosing an agent's form is
`agent-forge`'s.
