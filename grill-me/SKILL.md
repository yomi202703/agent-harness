---
name: grill-me
description: Interview the user one question at a time — starting from whether the work should exist at all, then down every branch of the design — until you reach shared understanding, externalizing your full ranked thinking each turn as a single-HTML decision briefing the user can strike. For each question, give your recommended answer; explore the codebase instead of asking whatever you can find out. Use when the user wants to stress-test or get grilled on a plan or design, or when they are stuck / spinning / asking "do we even need this" / say "step back" or "grill me".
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

Each turn, externalize your current model as a single self-contained HTML briefing the user can strike — your full ranked view, not only the points you raised, so the user catches where you are confidently wrong and never asked.

- Follow html-deck's deck discipline for the content (distill until obvious, rank so ordering carries priority, surface all but emphasize few, plain language, do not flood) and throughline's conventions for the shell (single self-contained HTML, `.lavish/` home, file:// openable). This is its own genre — a planning decision, not html-deck's judgment table nor throughline's dataflow view.
- Template = `templates/briefing.html`; filled reference = `templates/briefing.example.html` — fill the skeleton, do not copy the reference wholesale.
- The page carries: the single decision to make; 決着済み (locked — resolved points move here each turn, not re-litigated); an importance-ranked map of the open points, each with your recommended answer; where you are most likely wrong; open forks needing a terminal call.
- Surface every uncertainty that bears on rework and rank it; decide trivial reversible ones yourself and note them low. The test for which is whether getting it wrong causes rework, not whether the page is long.
- One axis — your importance, expressed as rank order only (①②③). No numeric scores or bars: the gaps they imply are fabricated precision. You expose your weighting, the human judges and re-ranks.
- It is a living doc tightened each turn toward convergence, not a one-shot spec.
- Stamp `data-strikes` on `<main>` with the repo-root-relative path `.lavish/decision-<slug>.strikes.md` and create that file empty alongside the briefing; served via throughline's serve.py, the page grows strike controls that save there. Never make the briefing body editable — the strikes file is the only side the human writes.
- At each turn start, read the strikes file if present and non-empty: fold every strike into the model (re-rank, lock, or contest with reasons), then rewrite the file to empty. Strikes in chat and strikes in the file are equal inputs.

## Lifecycle: where the briefing lives and when it settles

- While the decision is open, write the briefing to the target repo's `.lavish/decision-<slug>.html`, updated each turn — the same slot as throughline's `logic-<slug>.html`, by prefix.
- Settle = open forks resolved plus the user's terminal call (build / drop / defer); that point is ~90%, the rest only use reveals.
- At settle, retire it from `.lavish/`: freeze to `narrative/` as a snapshot, append-only. Delete the strikes file (already folded). Feed later use-findings forward into throughline's logic view and the decisions ledger, not into the frozen snapshot.
- Reserve the heavy briefing for nontrivial planning; do not force it on trivial or reversible tasks.
