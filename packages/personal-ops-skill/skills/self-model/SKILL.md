---
name: self-model
description: Discover, challenge, and update a falsifiable model of the user's recurring cognitive and working tendencies from independent Claude Code and ChatGPT sessions. Use for automatic prompt analysis, weekly self-model compilation, questions about what is distinctive about the user, cross-domain session analysis, or testing whether a perceived weakness is personal or situational. Do not use for clinical diagnosis, personality typing, employee evaluation, or a one-session verdict.
---

# Self Model

Build a versioned model of recurring, context-dependent tendencies. Own feature discovery and revision, and stop there: this skill does not design behaviour-change experiments.

## Run the workflow

1. Define the question, time window, surfaces, devices, and excluded material.
2. Inventory Claude Code prompts with `scripts/collect_claude_sessions.py`. Use linked ChatGPT conversations or Codex task readers when the user supplies or authorizes them, under the privacy boundary in `references/surfaces.md`.
3. Select bounded, independent contexts. Prefer different tasks or domains over many repetitions inside one session.
4. Extract observations before proposing features. Separate user behavior from tutor failure, missing prerequisites, fatigue, deadline pressure, and tool friction.
5. Classify each explanation as `state`, `knowledge`, `environment`, `strategy`, `preference`, or `cross-context feature`.
6. For every feature candidate, record its operational definition, trigger scope, utility, cost, supporting contexts, counterevidence, confounds, falsifier, and next discriminating observation.
7. Promote only by the gates in `references/model-contract.md`. Prefer `HOLD` to a memorable but underdetermined label.
8. If the user asks to persist the model, write it using `references/storage.md`. Preserve prior versions; do not silently overwrite accepted self-descriptions.
9. If improvement is requested, report the supported feature, its uncertainty, and the next observation that would discriminate. Do not design an intervention: naming what the evidence supports is where this skill ends.

Use:

```bash
python3 scripts/collect_claude_sessions.py --history ~/.claude/history.jsonl --days 30
python3 scripts/collect_claude_sessions.py --history ~/.claude/history.jsonl \
  --session SESSION_ID --session OTHER_SESSION_ID --max-messages 80
python3 scripts/self_model_automation.py --date 2026-07-13 daily
python3 scripts/self_model_automation.py --date 2026-07-13 weekly
```

## Automatic compiler

Keep raw Claude Code and ChatGPT prompts device-local. Extract bounded daily observations with source references, then compile seven days of observations against the current feature ledger. Apply the evidence gates deterministically before writing `CURRENT.md`; archive every replaced version. A prompt timestamp is not attention or continuous work.

Install the macOS collector and schedules with `scripts/install_automation.py install`. Claude Code reads `~/.claude/history.jsonl`. ChatGPT capture requires loading the generated unpacked extension once in a Chromium-compatible browser; after that, user-authored messages are posted only to the loopback collector, and assistant messages are out of scope.

Daily extraction may create observations only. The weekly compiler may update features, but `PROVISIONAL` requires two independent contexts plus alternatives, and `SUPPORTED` requires three contexts, counterevidence, and a falsifier. Report the weekly diff once at the next Claude Code `SessionStart`; do not require routine approval.

Read `references/model-contract.md` before interpreting evidence. Read `references/surfaces.md` before acquiring session material. Read `references/storage.md` before saving, updating, or automating a model.

## Output contract

Lead with the most discriminating finding, not a personality summary. Include:

- coverage and important blind spots;
- direct observations with source references;
- supported features and held alternatives;
- for each feature: where it helps, where it costs, counterevidence, confidence, and falsifier;
- the next evidence that would distinguish competing explanations.

Write a feature as an observable if-then, not a label. Concrete: "when a causal link remains unnamed, the user pauses progression and requests the mechanism". Not concrete: "slow learner", "visual learner", "perfectionist", "high intelligence". A label is admissible only once it has been operationalized into that if-then form and rival explanations have been tested.

## Guardrails

The privacy boundary in `references/surfaces.md` holds across every step above; these are the inference limits on top of it.

- A single session can create an observation or candidate, never a stable feature.
- Repetition inside one task is not independent replication.
- Do not infer medical state, neurotype, personality type, addiction, intelligence, employability, or moral worth.
- Do not convert a context-bound skill gap into a trait.
- Treat strong user self-reports as evidence, not unquestionable ground truth.
- Record useful and costly manifestations of the same feature; do not write a defect ledger.
- Quote only the minimum necessary text. Paraphrase sensitive material and exclude unrelated private content.
- Keep missing devices and unavailable Claude Desktop/ChatGPT history explicit.
- Never read all raw transcripts by default. Inventory first, then inspect only selected source slices for material claims.
