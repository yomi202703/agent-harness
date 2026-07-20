---
name: stream
description: Capture a rough thought that has no home yet, synthesize incremental Codex or Claude session logs into daily reviews, surface which sessions need the human right now, and run time-bounded investigations that explain recurring behavior and propose one reversible experiment. Use for phrases such as "remember this", "I might want to do this", "what did I do today", "what needs me right now", "why am I so busy", "where does my time go", and "did that experiment work". Japanese trigger examples include "思いついた", "やりたいかも", "覚えておいて", "今日何をやった", and "なんでこんなに忙しいのか". Do not use for walling or design questions, which belong to grill, and do not use for tasks, plans, status, or decisions scoped to a repository, which belong to that repository's own governance docs.
---

# stream

Catch what has nowhere else to live, and turn session telemetry into a readable day. Shaping and execution belong elsewhere; hand off early rather than growing a second home for them.

## Route the request

- Capture: preserve the user's original wording as an idea seed with its source reference. Do not add dates, priority, or a completion condition. Return the idea ID and one sentence of confirmation; do not interrogate the user or manufacture a task.
- Recall: read existing capsules to answer "what did I think about X". `idea show` and the root `INDEX.md` are read paths; use them freely.
- Investigate: open a time-bounded question over collected evidence. Default to seven completed days for a recurring pattern and one day for session reconstruction. State coverage, then observations with evidence IDs, then at most three hypotheses, then one proposed experiment. Evaluate an active experiment against its declared metric before proposing another. Follow `references/investigation.md`.
- Review: read only new ingress shards for the requested day. Surface candidate ideas, work evidence, decisions, open loops, and the next entry point. Do not score productivity.
- Scheduled review: `daily_review.py run` compiles pending ingress through yesterday into a validated daily projection. It never captures or promotes ideas and never creates tasks. See `references/ingestion.md` for the projections it must populate.
- Weekly review: read seven daily summaries and current indexes, never raw transcripts. Identify promotions, abandoned or repeated ideas, stale next actions, decision conflicts, and recurring friction.
- Attention feed: `attention_events.py feed [date]` prints a live, per-session view of what needs the human now, computed deterministically from lifecycle events with no model call. Two lists: BLOCKED (a session waiting on an unresolved permission prompt) and FINISHED (a long unattended run that went quiet). It reads the same telemetry as `report` but surfaces the current moment rather than a next-day aggregate; tune with `--min-work-min`, `--idle-gap-min`, `--finished-window-min`.

Use `scripts/personal_ops.py`. The data root defaults to `~/personal-ops`; override with `PERSONAL_OPS_HOME` or `--home`.

## Hand off instead of shaping

A seed leaves stream the moment it has a home. Do not wall it, promote it, or record its decisions here.

- Walling, design questions, and the implementation plan: `grill`. When a captured idea is ready to be shaped, name the idea ID and switch.
- Tasks, plans, STATUS, and decisions scoped to a repository: that repository's own governance docs, per the four-role convention. stream never becomes a second writer for them.
- Cross-repo commitments with no owning repository: say so plainly and let the user choose a home. Do not default to creating one here.

`10-ideas/promoted/`, `20-work/`, and capsule-scoped `decisions/` hold real records from before this split. They stay readable and rebuildable; nothing new is written to them. `references/integrations.md` holds the full ownership chain.

## Read budget

For ordinary work, read:

1. root `INDEX.md`;
2. one matching capsule's `FRAME.md`, `STATUS.md`, and `NEXT.md`;
3. at most five active decisions from `decisions/INDEX.md` when a legacy capsule is in play.

Do not scan `history/`, old reviews, routed ingress, or raw transcripts unless the user requests an audit or a source reference must be verified. See `references/ingestion.md`.

## Core commands

```bash
python3 scripts/personal_ops.py init
python3 scripts/personal_ops.py idea capture "rough thought" --source "session:abc"
python3 scripts/personal_ops.py idea show I-...
python3 scripts/personal_ops.py investigation create --question "Why is free time disappearing?" --hypothesis "Parallel agent supervision adds human work" --days 7
python3 scripts/prepare_evidence.py --home ~/personal-ops --days 7
python3 scripts/attention_events.py --ops-home ~/personal-ops report <YYYY-MM-DD>
python3 scripts/attention_events.py --ops-home ~/personal-ops feed <YYYY-MM-DD>
python3 scripts/daily_review.py run --home ~/personal-ops
python3 scripts/install_automation.py status
python3 scripts/personal_ops.py index
```

`idea set`, `idea promote`, `task`, and `decision` remain in the CLI so existing records stay maintainable and the indexes stay rebuildable. They are not routes: do not reach for them to shape or execute new work.

Read `references/schema.md` before changing storage shape. Read `references/ingestion.md` before changing review compilation or reading raw sources. Read `references/integrations.md` before linking grill, plan, or repo artifacts. Read `references/investigation.md` before interpreting behavioral evidence or proposing an experiment. Lifecycle-hook and LaunchAgent installation lives in the package `SETUP.md`, not here.

## Invariants

- Keep seeds distinct from commitments. A seed that acquires a commitment leaves for grill or a repository.
- Preserve original wording and source references.
- Keep append-only history separate from mutable current projections.
- Let each fact type have one owner: idea, plan, TODO, status, and decision are not interchangeable, and stream owns only the first.
- Treat generated indexes and views as rebuildable, never canonical.
- Keep hook work deterministic and fast; never invoke an LLM from a lifecycle hook.
- Let the scheduled reviewer invoke the model only on bounded pending deltas. Validate its structure and source references before routing ingress or replacing a valid review.
- Restrict scheduled-review writes to `30-reviews/daily` and `00-inbox/routed/reviewed`; candidate ideas remain review text until the user explicitly captures them.
- Never mutate external grill, plan, TODO, STATUS, or decisions through an adapter.
- Keep raw attention telemetry outside the personal-ops root. Sync only allowlisted normalized metadata.
- Treat evidence reports as observations. Never infer productivity, cognitive load, work purpose, or causality from lifecycle counts alone, and never infer laziness, addiction, personality, or medical state at all. Do not call leisure wasted unless the user labels it inconsistent with their own intent.
- Never turn an inferred idea or a recommendation into an obligation without explicit acceptance.
- Keep an investigation's evidence, hypothesis, and experiment inside its own capsule. It never writes a task, and an unevaluated active experiment blocks proposing the next one.
