# 2026-07-20: Scope stream to capture, review, attention, and investigation

## Context

Third decision in one day on the same skill, and the one that should have come
first. After retiring pattern-coach and consolidating stream's references, the
owner asked whether stream's features were needed at all: walling could route to
`grill`, and anything repo-scoped could route to that repository.

Seven days of real usage in `~/personal-ops` (built 2026-07-13) answered it
better than the design argument:

| route | evidence |
|---|---|
| Capture | 24 ideas, but 13 arrived in a single 07-19 session |
| Wall | 7 capsules have a substantive `STATUS.md`; 17 are bare seeds |
| Promote | 2 projects |
| Decide | 4 decision records, 2 of which are about building stream itself |
| Investigate | 1 |
| Scheduled review | 6 daily reviews across 7 days |

Twenty-four in, two out. The conversational routes had thin usage and real
substitutes. The automated collection layer ran near-daily and has no substitute
anywhere in the harness.

The diagnosis: stream was two things fused. A conversational skill competing
with `grill` and with per-repository governance, and a telemetry daemon
(`hook_collect` -> `daily_review` -> `attention_events` -> `prepare_evidence`)
that no other component provides.

## Decision

Keep the daemon and the inbox. Drop the conversational routes.

Routes retained: Capture, Recall, Investigate, Review, Scheduled review, Weekly
review, Attention feed.

Routes removed: Wall, Promote, Resume, Execute, Decide. SKILL.md gains a "Hand
off instead of shaping" section naming where each goes - walling and design
questions to `grill`, and repo-scoped tasks, plans, status, and decisions to
that repository's own four-role governance docs. `integrations.md` gains the
explicit chain: stream (seed) -> grill (shape) -> plan (phases) -> repo TODO ->
repo STATUS -> repo decisions, where each arrow is a handoff, not a copy.

Storage and CLI are deliberately not deleted. `idea set`, `idea promote`,
`task`, and `decision` remain callable so the 2 existing projects, 4 decision
records, and promoted ideas stay maintainable and the indexes stay rebuildable.
SKILL.md states they are not routes. `schema.md` marks `20-work/`,
`10-ideas/promoted/`, and capsule-scoped `decisions/` as legacy roots: readable,
indexable, no new writes.

## Consequence

The seed's life is now: captured here, shaped in grill, executed in a repo. When
a seed acquires a home it leaves, and stream does not follow it downstream.

Process note worth keeping. This session spent two full rounds improving a skill
before asking whether half of it should exist, and the usage data that settled
it took one command against the data root. When a component is being polished,
check whether it is used before deciding how it should be shaped. The owner
asked the scope question twice before it landed.

Open risk: Capture now has no in-skill exit. If seeds accumulate without
reaching grill, the inbox becomes a write-only pile and the remaining
conversational route is also unjustified. The 17 bare seeds already present are
the baseline; if that number only grows, revisit whether capture earns its
place or whether the daemon should stand alone.
