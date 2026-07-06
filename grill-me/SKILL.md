---
name: grill-me
description: Externalize a design decision as a living question tree on a single HTML page the user answers in place — starting from whether the work should exist at all, then every branch of the design space at once, with past Q&A kept visible as history. Do not volunteer recommendations; explore the codebase instead of asking whatever you can find out. Page-driven loop: the user's send wakes you via a file watcher, chat stays silent. Not for explaining how an existing system works (that is throughline) and not for trivial or reversible tasks. Use when the user wants to stress-test or get grilled on a plan or design, or when they are stuck / spinning / asking "do we even need this" / say "step back" or "grill me".
---

> 権威の優先(2026-07-07 決定・ivy/_dev/decisions.md): render/serve 機構の権威は ivy。この skill が持つのは方法論(gate 先行・履歴付き問いの木・推し禁止・沈黙 page loop)だけ。ivy 管理下の repo(`.ivy/` と workbench :8090 を持つ)で grill する時は、briefing を `.ivy/decision-<slug>.html` に置き ivy の serve(:8090)越しに配信・検証する ── 本文中の `.lavish`/`serve.sh`/file:// の記述は ivy 未導入 repo 向けの legacy。file:// は有効な配信モードではない(配信されない view は赤バナー)。機構の重複(briefing.html/serve.py)は /skill-shape で ivy へ畳んで捨てる予定。

Do not write code yet. First investigate the current state yourself: read what is being changed, its callers, and the recent decisions / TODO. Reconstruct from facts why this work started. Do not ask what you can find out by exploring; explore instead.

## Gate first: should this work exist at all?

Measure the work by the observable change it produces, not by what gets built. The gate questions are the root of the tree; settle them before growing design branches:

1. What outcome does this produce — the observable change, in one sentence?
2. Is this actually needed right now? Name the concrete alternatives: drop it, defer it, or do something smaller.
3. What is the riskiest assumption, and can it be tested cheaply before the full build?
4. Is the blocker a symptom or the cause?

If the honest answer is drop / defer / much smaller, stop and say so. Do not grow branches on a plan that should not exist.

## The question tree — exhaustive, with history

If the work survives the gate, externalize the whole design space as a question tree on a single self-contained HTML page (throughline's shell conventions: `.lavish/` home, file:// readable):

- Every branch at once, not a curated few. Q&A form scales; pay for volume with terse nodes (a question plus at most two short lines), never with fewer branches.
- The tree shows derivation: each question names the answer it grew from (an explicit ← line). Answered questions stay on the page with the user's answer quoted — history is what makes new questions legible. Never collapse it away.
- No recommendations, on the page or in chat — they anchor the user toward lazy agreement. Your investigation still decides which questions exist and what facts appear; state facts found in code as facts. Give your own view only when the user explicitly asks.
- Trivial reversible choices: decide them yourself and show them as answered nodes — visible and cheap to reverse, not questions.

## Page-driven loop

- Build the page from templates/briefing.html — fill `<main>` only; the render layer (CSS and the note script) stays untouched. templates/briefing.example.html is a filled reference from a real decision; consult it for density and voice, do not copy it wholesale.
- Stamp `data-strikes` on `<main>` with the repo-root-relative path `.lavish/decision-<slug>.strikes.md` and create that file empty alongside the page. Serve with the one command `sh .lavish/serve.sh [port]` — if the repo has no serve.sh, copy throughline's `templates/serve.sh` into `.lavish/` and adjust the default port (8077–19999, avoiding other repos; 8076 is the aggregator home). Served this way, the note layer lets the user click any element, write, and send everything to that file.
- Baking is not done until you verify over the served page (this is part of the procedure, not a separate gate): the empty strikes file exists next to the page, `GET /file?src=.lavish/decision-<slug>.strikes.md` returns 200, and the send button (`button.send`) appears in the DOM (headless Chrome `--dump-dom`). A page failing any of these shows a red "poll 不能" banner instead of degrading silently — never hand over a page with the banner up.
- After writing or updating the page, start a background watcher that exits when the strikes file becomes non-empty, so the user's send wakes you without a chat message. The watcher command is fixed: run `while [ ! -s .lavish/decision-<slug>.strikes.md ]; do sleep 2; done` in the background from the repo root. On wake: fold every note into the tree (answer it, close it, or contest it with reasons shown on the page), rewrite the strikes file to empty, update the page in place, restart the watcher.
- Chat stays silent by default — the page is the conversation. Use chat only when the loop itself is broken (server or watcher down) or the user speaks there first. Notes on the page and words in chat are equal inputs.

## Lifecycle

- While the decision is open, the page lives at the target repo's `.lavish/decision-<slug>.html`, updated in place each wake.
- Settle = the tree has no open questions and the user has made the terminal call (build / drop / defer). At settle: freeze the page to `narrative/` (append-only; strip `data-strikes` so the frozen copy is read-only), delete the strikes file, kill the watcher, and feed findings forward into the decisions ledger and throughline's logic view — not into the frozen snapshot.
