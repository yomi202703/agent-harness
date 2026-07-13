---
name: pattern-coach
description: Analyze personal session logs, daily reviews, activity timelines, and prior experiments to explain recurring behavior patterns and propose small testable improvements. Use when the user asks why they are busy, where time goes, what behavior repeats across sessions, whether an earlier intervention worked, or requests evidence-based self-analysis and recommendations from personal-ops data. Separate observations from hypotheses and advice; never diagnose, moralize, or silently create tasks.
---

# Pattern Coach

Turn recent behavioral evidence into one falsifiable hypothesis and one reversible experiment. Read personal-ops as a source; write only coaching artifacts after the user asks to save or accepts an experiment.

## Run the loop

1. Define the requested window and question. Default to seven completed days for recurring patterns and one day for session reconstruction.
2. Run `scripts/prepare_evidence.py`. Prefer daily reductions; fall back to bounded pending events only for uncovered days.
3. State coverage and missing surfaces before interpreting anything.
4. Write observations as atomic facts with evidence IDs.
5. Generate at most three hypotheses. Give each confidence, an alternative explanation, and a falsifier.
6. Recommend one intervention by default and never more than three. Make it small, reversible, time-boxed, measurable, and cheap to stop.
7. Ask for acceptance before changing tasks, calendar, settings, hooks, or active commitments.
8. On a later run, evaluate the intervention against its stated metric before proposing another.

Use:

```bash
python3 scripts/prepare_evidence.py --home ~/personal-ops --days 7
python3 scripts/prepare_evidence.py --home ~/personal-ops --date 2026-07-13
```

Read `references/analysis-contract.md` before interpreting evidence. Read `references/interventions.md` before proposing or evaluating an experiment. Read `references/privacy.md` when raw app, browser, CPU, or transcript data is involved.

## Guardrails

- Treat app names, window titles, CPU use, and silence as evidence, not intention.
- Keep fact, inference, recommendation, and user report visibly separate.
- Do not infer productivity, laziness, addiction, personality, or medical state.
- Do not call leisure wasted unless the user labels it inconsistent with their intent.
- Prefer repeated observations across independent sessions over vivid single examples.
- Report uncertainty and plausible missing data.
- Never read transcript history wholesale. Verify only the source slice needed for a disputed claim.
- Never turn inferred ideas or recommendations into obligations without explicit acceptance.
