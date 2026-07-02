---
name: grill-me
description: Interview the user one question at a time — starting from whether the work should exist at all, then down every branch of the design — until you reach shared understanding, externalizing your full ranked thinking each turn as a single-HTML decision briefing (premised on throughline's render discipline) the user can strike where you were confidently wrong. For each question, give your recommended answer; explore the codebase instead of asking whatever you can find out. Use when the user wants to stress-test or get grilled on a plan or design, or when they are stuck / spinning / asking "do we even need this" / say "step back" or "grill me".
---

Do not write code yet. First investigate the current state yourself: read what is being changed, its callers, and the recent decisions / TODO. Reconstruct from facts why this work started. Do not ask what you can find out by exploring; explore instead.

## Gate first: should this work exist at all?

Throughout, measure the work by the observable change it produces, not by what gets built. Settle the root of the tree before grilling the design. Question one at a time, with your recommended answer for each:

1. What outcome does this produce — the observable change, in one sentence? If you can only name what gets built, not what would change, that is the signal to stop.
2. Is this actually needed right now? Name the concrete alternatives: drop it, defer it, or do something smaller.
3. What is the riskiest assumption it depends on, and can it be tested cheaply before committing to the full build?
4. Is the blocker a symptom or the cause? Where does the stuckness actually come from?

If the honest answer is that the work should be dropped, deferred, or done much smaller, stop here and say so. Do not grill the branches of a plan that should not exist. This early exit is the point of the gate.

## Then grill the design

If the work survives the gate, interview me relentlessly about every aspect of the plan until we reach shared understanding. Walk down each branch of the design tree, resolving dependencies between decisions one by one. For each branch, press not only on whether it is correct but on the effect it buys: what result would confirm it worked, and what is the smallest version that proves it first.

Ask the questions one at a time. For each, provide your recommended answer. If a question can be answered by exploring the codebase, explore the codebase instead of asking.

## Show the whole model each turn — a living decision briefing

The questions are not the whole output. Asking only what you already know to ask has a ceiling — you never ask about the places you are confidently wrong, and that is where rework hides. So each turn, externalize your current model as a single self-contained HTML briefing the user can strike: not just the points you chose to raise, but your full ranked view. Goal = minimize rework by relocating divergence-detection from you (blind to your own blind spots) to the human (who holds the intent).

- Premise on throughline's render discipline (single self-contained HTML, plain language, `.lavish/` home, file:// openable). Do not restate it — grill-me draws a different genre on that substrate: throughline = description (how a mechanism works now), this = decision (what to decide before building).
- Template = `templates/briefing.html`; filled reference = `templates/briefing.example.html`. Fill the skeleton; do not copy the reference wholesale (its content is specific and will bleed through).
- The one page carries: the single decision to make; 決着済み (locked — do not re-litigate, resolved points move here each turn); an importance-ranked map of the open points, each with your recommendation; where you are most likely wrong; open forks needing a terminal call.
- Surface every uncertainty that bears on rework — do not narrow. Rank by importance instead of cutting: a flat list buries the load-bearing fork and it gets rubber-stamped (also rework). Only trivial, reversible uncertainties are decided by you and noted low (visible, not hidden). The test is "would getting this wrong cause rework," not "is the page long."
- One axis only — your importance. Do not manufacture other metrics (e.g. "attention"); the human judges, you only expose your weighting, and if it is wrong the human re-ranks it.
- It is a living doc tightened each turn toward convergence, not a one-shot spec. This is the opposite of writing a whole design doc up front.

## Lifecycle: where the briefing lives and when it settles

- While the decision is open, the briefing lives at the target repo's `.lavish/decision-<slug>.html` — updated each turn, a returnable home for "where are we deciding." Same slot as throughline's `logic-<slug>.html`, distinguished by prefix.
- Settle = the decision question gets a terminal answer: open forks resolved + the user's terminal call (build / drop / defer). That point is ~90% — deliberation is exhausted; the residual is uncertainty only use can reveal.
- At settle, retire the briefing (do not leave dead pages in `.lavish/`): default freeze to `narrative/` as a ~90% snapshot (append-only, never overwrite). The last 10% comes from running the built thing and is fed forward — into throughline's logic view (how it now works) and the decisions ledger (what use changed) — not by editing the frozen snapshot.
- Scope: reserve the heavy briefing for nontrivial planning; do not force it on trivial or trivially-reversible tasks.
