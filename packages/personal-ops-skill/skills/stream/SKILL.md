---
name: stream
description: Capture rough ideas without prematurely taskifying them, continue exploratory walling across sessions, promote shaped commitments into projects and next actions, manage personal and external repo tasks without dual writes, record target-scoped current decisions with auditable history, and synthesize incremental Codex or Claude logs into daily reviews. Use for phrases such as "remember this", "I might want to do this", "wall this with me", "turn this into a task", "what am I working on", "resume the idea", "what did I do today", and for maintaining cross-device idea, task, decision, or review state. Japanese trigger examples include "思いついた", "やりたいかも", "覚えておいて", "壁打ち", "タスクにして", and "今日何をやった".
---

# stream

Turn an unstructured thought into durable context, then into a commitment only when the user chooses. Treat daily analysis as an input route, not as the product.

## Route the request

- Capture: preserve the user's original wording as an idea seed. Do not add dates, priority, or a completion condition.
- Wall: read the idea capsule and continue the conversation. Update `STATUS.md`, `NEXT.md`, `QUESTIONS.md`, or `BRANCHES.md` only after the shape materially changes.
- Promote: create a project only when outcome, done condition, and next action are expressible.
- Execute: manage personal tasks locally. Mirror repo-owned tasks read-only; never make personal-ops a second writer for repo `TODO.md`.
- Decide: write the current rule under a stable target. Preserve the old rule in history and regenerate the target index.
- Review: read only new ingress shards for the requested day. Surface candidate ideas, work evidence, decisions, open loops, and the next entry point. Do not score productivity.
- Scheduled review: `daily_review.py run` compiles pending ingress through yesterday into a validated daily projection. It never captures or promotes ideas and never creates tasks.
- Attention feed: `attention_events.py feed [date]` prints a live, per-session view of what needs the human now, computed deterministically from lifecycle events with no model call. Two lists: BLOCKED (a session waiting on an unresolved permission prompt) and FINISHED (a long unattended run that went quiet). It reads the same telemetry as `report` but surfaces the current moment rather than a next-day aggregate; tune with `--min-work-min`, `--idle-gap-min`, `--finished-window-min`.

Use `scripts/personal_ops.py`. The data root defaults to `~/personal-ops`; override with `PERSONAL_OPS_HOME` or `--home`.

## Read budget

For ordinary work, read:

1. root `INDEX.md`;
2. one matching capsule's `FRAME.md`, `STATUS.md`, and `NEXT.md`;
3. its `QUESTIONS.md` or task record when relevant;
4. at most five active decisions from `decisions/INDEX.md`.

Do not scan `history/`, old reviews, routed ingress, or raw transcripts unless the user requests an audit or a source reference must be verified. See `references/ingestion.md`.

## Core commands

```bash
python3 scripts/personal_ops.py init
python3 scripts/personal_ops.py idea capture "rough thought" --source "session:abc"
python3 scripts/personal_ops.py idea show I-...
python3 scripts/personal_ops.py idea set I-... --status "current shape" --next "question to explore"
python3 scripts/personal_ops.py idea promote I-... --outcome "observable result" --done-when "closure condition" --next "first action"
python3 scripts/personal_ops.py task add --project P-... --action "next action" --done-when "observable completion"
python3 scripts/personal_ops.py decision set --scope I-... --target capture.implicit --decision "Keep inferred captures as candidates" --why "Do not create obligations silently"
python3 scripts/personal_ops.py investigation create --question "Why is free time disappearing?" --hypothesis "Parallel agent supervision adds human work" --days 7
python3 scripts/attention_events.py --ops-home ~/personal-ops report <YYYY-MM-DD>
python3 scripts/attention_events.py --ops-home ~/personal-ops feed <YYYY-MM-DD>
python3 scripts/daily_review.py run --home ~/personal-ops
python3 scripts/install_automation.py status
python3 scripts/personal_ops.py index
```

Read `references/schema.md` before changing storage shape or decision semantics. Read `references/workflows.md` for walling, promotion, resume, and review behavior. Read `references/integrations.md` before linking grill, plan, or repo tasks. Read `references/hooks.md` before installing lifecycle collection.

## Invariants

- Keep seeds distinct from commitments.
- Preserve original wording and source references.
- Use stable subject targets, not dates, as decision paths.
- Keep append-only history separate from mutable current projections.
- Let each fact type have one owner: idea, plan, TODO, status, and decision are not interchangeable.
- Treat generated indexes and views as rebuildable, never canonical.
- Keep hook work deterministic and fast; never invoke an LLM from a lifecycle hook.
- Let the scheduled reviewer invoke the model only on bounded pending deltas. Validate its structure and source references before routing ingress or replacing a valid review.
- Restrict scheduled-review writes to `30-reviews/daily` and `00-inbox/routed/reviewed`; candidate ideas remain review text until the user explicitly captures or promotes them.
- Never mutate external grill, plan, TODO, STATUS, or decisions through an adapter.
- Keep raw attention telemetry outside the personal-ops root. Sync only allowlisted normalized metadata.
- Treat evidence reports as observations. Never infer productivity, cognitive load, work purpose, or causality from lifecycle counts alone.
