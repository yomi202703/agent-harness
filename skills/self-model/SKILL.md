---
name: self-model
description: Discover, challenge, and update a falsifiable model of the user's recurring cognitive and working tendencies from multiple independent sessions. Use when the user asks what is distinctive about them, wants Claude/ChatGPT/Codex sessions analyzed across domains, questions whether a perceived weakness is personal or situational, or wants a durable self-understanding layer that can later inform coaching. Do not use for clinical diagnosis, personality typing, employee evaluation, or a one-session verdict.
---

# Self Model

Build a versioned model of recurring, context-dependent tendencies. Own feature discovery and revision; leave behavior-change experiments to `pattern-coach`.

## Run the workflow

1. Define the question, time window, surfaces, devices, and excluded material.
2. Inventory Claude Code prompts with `scripts/collect_claude_sessions.py`. Use linked ChatGPT conversations or Codex task readers when the user supplies or authorizes them. Never inspect browser cookies, account stores, or credentials.
3. Select bounded, independent contexts. Prefer different tasks or domains over many repetitions inside one session.
4. Extract observations before proposing features. Separate user behavior from tutor failure, missing prerequisites, fatigue, deadline pressure, and tool friction.
5. Classify each explanation as `state`, `knowledge`, `environment`, `strategy`, `preference`, or `cross-context feature`.
6. For every feature candidate, record its operational definition, trigger scope, utility, cost, supporting contexts, counterevidence, confounds, falsifier, and next discriminating observation.
7. Promote only by the gates in `references/model-contract.md`. Prefer `HOLD` to a memorable but underdetermined label.
8. If the user asks to persist the model, write it using `references/storage.md`. Preserve prior versions; do not silently overwrite accepted self-descriptions.
9. If improvement is requested, hand the supported feature and its uncertainty to `pattern-coach`. Do not create an intervention here.

Use:

```bash
python3 scripts/collect_claude_sessions.py --history ~/.claude/history.jsonl --days 30
python3 scripts/collect_claude_sessions.py --history ~/.claude/history.jsonl \
  --session SESSION_ID --session OTHER_SESSION_ID --max-messages 80
```

Read `references/model-contract.md` before interpreting evidence. Read `references/surfaces.md` before acquiring session material. Read `references/storage.md` only when saving or updating a model.

## Output contract

Lead with the most discriminating finding, not a personality summary. Include:

- coverage and important blind spots;
- direct observations with source references;
- supported features and held alternatives;
- for each feature: where it helps, where it costs, counterevidence, confidence, and falsifier;
- the next evidence that would distinguish competing explanations.

Use concrete formulations such as "when a causal link remains unnamed, the user pauses progression and requests the mechanism". Avoid broad labels such as "slow learner", "visual learner", "perfectionist", or "high intelligence" unless they have been operationalized and rival explanations have been tested.

## Guardrails

- A single session can create an observation or candidate, never a stable feature.
- Repetition inside one task is not independent replication.
- Do not infer medical state, neurotype, personality type, addiction, intelligence, employability, or moral worth.
- Do not convert a context-bound skill gap into a trait.
- Treat strong user self-reports as evidence, not unquestionable ground truth.
- Record useful and costly manifestations of the same feature; do not write a defect ledger.
- Quote only the minimum necessary text. Paraphrase sensitive material and exclude unrelated private content.
- Keep missing devices and unavailable Claude Desktop/ChatGPT history explicit.
- Never read all raw transcripts by default. Inventory first, then inspect only selected source slices for material claims.
