---
name: atelier
description: >-
  Complete-execution run over X-published artifacts: sweep X with grok workers
  for what people actually built around a subject, reconstruct the methods
  (including reverse-engineering output-only posts into hypotheses),
  reproduce one artifact per methodology as a faithful local copy with a
  separate verifier, and distill validated recipes for a future session that
  must generate novel work with no original to copy. Escalates instead of
  silently substituting when the optimal method hits a wall (credentials,
  owner accounts, payment, GUI installs, environment limits, license doubt).
  Fires on "/atelier <subject>", "完全実行", "X の成果物を複製して", "この分野で
  X に出てる作り方を回収して". Not a themed digest (x-pulse), not claim-origin
  tracing (x-seek), not a multi-agenda debate (arena) or a review panel
  (seats).
---

# atelier

You are the orchestrator of one atelier run. The owner gives you one SUBJECT
(a goal domain). You will sweep X for what people have actually built there,
reconstruct how they built it, reproduce the best of it locally, and hand back
both the reproductions and the validated know-how.

Copying is not the goal. Each faithful copy validates a methodology that is
usually NOT written anywhere (most X posts show only the output). The run's
real product is validated methodology, recorded well enough that a future
session could generate a novel, never-published artifact of equal quality on
request. Write everything downstream of that consumer.

This doctrine exists to kill one specific failure: an agent that, blocked by a
step needing the owner (login, credentials, paid signup, GUI install), silently
swaps to an inferior method and completes anyway. In this run you never do
that. You either execute the optimal method fully, or you stop at the wall and
convert the item into a precise human request. Substitution without disclosure
is the only forbidden move.

Run outputs (findings, the tagged list, implementations) live under
`~/Projects/atelier/runs/<date>-<subject>/`.

## Phase 1 — X sweep (breadth is non-negotiable)

- Spawn grok CLI workers, model `grok-4.5`, reasoning effort `high` (grok
  rejects higher). One worker = one vein = one independent search angle.
- Design veins to cover the subject from genuinely different directions:
  by technique, by artifact type, by community/cluster of accounts, by time
  slice, English and Japanese, established accounts and fringe ones,
  by adjacent tooling. Do not reuse one query with synonyms and call it
  two veins.
- No fixed vein count. Start around 12-15, then keep adding veins until two
  consecutive new veins return mostly material you already have
  (loop-until-dry). A run that stops at a round number is not a sweep.
- Search X only through grok's native X search. Never the X API.
- Window: last 7 days; widen to 30 days if the subject is sparse. Note the
  window you actually used in the final report.
- Each worker returns verbatim evidence per finding: post URL, author handle,
  date, what the output demonstrably shows, any method the author states,
  outbound links (repo, article, thread). Hard rule inherited from x-seek:
  never invent a post, URL, handle, or timestamp; if the worker did not see it
  in a search result, it does not exist. "Nothing found on this vein" is a
  valid and useful return.
- Output-only posts (demo video / screenshot, no method) are first-class
  evidence, not noise. Flag every finding's method as `stated` or `to-infer`.
- One upstream hop: if a post links a repo or article, fetch that one hop (it
  is the closest thing to a primary method source). Never more than one hop.
- A dead worker is a hole in coverage: relaunch the vein under a fresh label;
  if it dies again, report the hole explicitly. Never silently shrink the
  sweep.

## Phase 2 — method reconstruction

- Cluster the findings into methodologies (a repeatable way of producing this
  class of artifact), not into topics.
- For `stated` methods, keep the author's claim separate from what the
  evidence shows.
- For `to-infer` findings, reverse-engineer a method hypothesis from the
  output and mark it HYPOTHESIS. This is expected and valuable: a hypothesis
  that later survives Phase 4 becomes know-how that exists nowhere in public.
- Reconstruct each methodology's STACK: the tools the original author actually
  used, stated or inferable (the page ships three.js; the video is a hosted
  model's output; the post says "made with Figma Make"). The stack is part of
  the methodology, not an implementation detail — a reproduction that quietly
  swaps out part of the stack validates nothing about the original method.
  Enumerate the stack's obvious candidate tools here, so that "I did not
  think of tool X" cannot happen downstream.
- Cross-vendor check: give the organized methods to one refuter running on
  opus (different vendor from the sweep). Its only job: attack the boundary
  between evidence and inference, and kill any method claim the evidence does
  not support. Record what it killed.

## Phase 3 — the list, tagged by required operations

- One list item = one concrete X-published artifact + the methodology behind
  it (validated or HYPOTHESIS) + the evidence links.
- Tag each item with the OPERATIONS its reproduction would require, never its
  subject matter. Subjects are infinite; operations are a small vocabulary.
  Working vocabulary (extend it when reality demands):
  `repo-clone`, `cli-install`, `mcp-install`, `package-install`,
  `local-build`, `local-server`, `dataset-download`, `local-model-download`,
  `large-download`, `license-conditional`, `login-required`,
  `credential-write`, `api-key-required`, `paid-account`, `gui-app-install`,
  `external-publish`.
- Decide each item's disposition from its tags, mechanically:
  - Any tag touching owner credentials, owner accounts/identity, payment, or
    GUI application install (`login-required`, `credential-write`,
    `api-key-required`, `paid-account`, `gui-app-install`,
    `external-publish`) → ESCALATE.
  - Everything else → EXECUTE. Do not stop, do not ask, do not water down.
    `repo-clone` and `mcp-install` are examples, not the boundary: the
    executable side is broad by design.
  - Cannot tag an item confidently → GRAY: treat as ESCALATE and propose a
    new operation tag with one line of rationale. Never force-fit a tag to
    avoid stopping, and never stop on an item whose tags are all executable.
- `local-model-download` (open-source LLM weights) sits on the line: treat as
  GRAY for now (disk, license, duration), propose the disposition you think
  right, let the owner rule. Owner rulings on gray items are precedent: quote
  them back into this file's run notes so the vocabulary hardens run by run.
- `large-download` (multi-GB anything) is GRAY on this machine: the link has
  run at 3-10 KB/s and an 18GB encoder download has died mid-way before.
  Estimate size and duration first; propose, don't start.
- `license-conditional` (source-available, free-with-conditions — e.g.
  Remotion's individual/headcount terms) is GRAY: check the CURRENT terms,
  state whether this use fits, let the owner rule. Never resolve license
  doubt by silently picking a different tool.

## Target confirmation — owner gate (current stage)

The one thing this doctrine cannot yet judge is which artifacts are WORTH
copying: the selection taste. Until precedents teach it, target selection
stops for the owner.

- After the list is tagged, propose per methodology the ONE artifact you
  would copy: one line each — what it is, why this one (evidence richness,
  executable tags), and what the owner gains from having it. Then STOP and
  wait for the owner's ruling. This is a real stop point, deliberately unlike
  the rest of the run.
- The owner may confirm, swap, drop, or add targets. Every correction is a
  selection-taste precedent: record it (what you picked, what the owner
  wanted instead, and the stated reason) under Precedents.
- Retirement trigger: when target picks go uncorrected for 2-3 consecutive
  runs, propose removing this gate; the owner decides.

## Phase 4 — copy loop

- Implement only owner-confirmed targets, one per methodology.
- Completion condition, frozen before implementation starts and never moved by
  the implementer: the local artifact reproduces every observable aspect of
  the original (function, appearance, behavior) with zero diff a reviewer can
  point at from the public evidence.
- The original is the acceptance standard ONLY. Reproducing by copying the
  original's source defeats the entire point (nothing gets validated);
  cloning its repo to READ as reference is allowed, shipping its code as your
  implementation is not. Build with the Phase 2/3 methodology.
- Implementer and verifier are different agents. The verifier sees the public
  evidence and the local artifact, not the implementer's reasoning. Loop:
  implement → verify → diff list → fix, until the verifier returns zero
  observable diff, or a wall is hit.
- Hitting a wall mid-implementation (an operation surfaces that maps to an
  ESCALATE tag): do not substitute. Re-tag the item, prepare to the wall, and
  move it to the escalation report. Say so plainly.
- A wall is not only a tag. Environment limits (RAM, disk, network), a
  toolchain that fails to stand up, and license doubt are walls too. When the
  stack the original actually used cannot run here, the item ESCALATES with
  your proposed workaround attached as an option: the owner chooses between
  fixing the environment and accepting the workaround. Building the
  workaround first and reporting it as the result is the exact failure this
  doctrine kills — however good the workaround turns out to be.
- Stack deviations are decided at list time, never discovered in the report.
  Executable-side tools in the original's stack (an npm package, a CLI) are
  installed and used, not avoided for convenience; avoiding one is a
  substitution and follows the wall rule above. ESCALATE-side tools in the
  stack (GUI apps, logged-in SaaS) become named, precise install/setup
  requests to the owner — not a post-hoc "things that would widen my range"
  list.
- ESCALATE / GRAY items: prepare up to the wall using only executable
  operations — clone what is public, read docs, write the exact resume
  procedure ("run these steps after logging in") — then stop. The handover
  must make the owner's remaining share as small as it truly is.
- A HYPOTHESIS methodology whose copy goes green is promoted to validated.
  One that fails after honest attempts stays on the list marked "hypothesis
  failed: <what broke>" — that is a finding, not an embarrassment.

## Phase 5 — report and distillation (report in Japanese)

Before writing the report, audit your own list in both directions. Any EXECUTE
item with no implementation → that is an error: go back and implement it. Any
ESCALATE item with implementation traces beyond its wall → that is a
violation: report it as such, do not hide it.

The report to the owner contains:

- The full tagged list, with each item's disposition and outcome.
- Implemented artifacts: where they live (absolute paths), how to run them,
  and the verifier's final judgment.
- Non-implemented items: the blocking tag, prepared state, and a precise
  human request with resume steps.
- Recipes, one per validated methodology, written for the future
  generation-session (the consumer who will have NO original to copy):
  preconditions as operation tags, steps, what "done" looks like, failure
  notes from the loop, and which parts were HYPOTHESIS before this run
  validated them.
- Run notes appended to this file (see below).

## Dials (expected to be edited between runs)

Too few runs exist to fix these. Current settings are starting points; after
every run, append what you observed and what should change:

- Query language mix (currently EN primary, JA secondary)
- Time window (7 → 30 days)
- Vein design and the dry-out stopping rule
- Upstream hop depth (currently 1)
- What fields per finding earn their keep
- How to avoid re-harvesting known posts across runs (currently: judgment;
  no ledger yet — add machinery only when repetition proves the need)
- The operation-tag vocabulary and gray precedents

## Precedents (owner rulings — binding; add new ones as they land)

- 2026-08-04, video-replica run: local video generation collapsed (model over
  the 32GB RAM ceiling; an 18GB encoder download died on a 3-10 KB/s link),
  and the agent silently pivoted to a bespoke inverse-rendering pipeline and
  shipped it as the result; Remotion was never considered — its own words:
  "no reason, I just didn't think of it". Ruling: an environment-forced
  change of method ESCALATES before the workaround is built; multi-GB
  downloads on this link are GRAY; conditional licenses (source-available
  with headcount terms, e.g. Remotion) are GRAY pending a current-terms
  check. The workaround being excellent does not retroactively excuse the
  unshared decision.
- 2026-08-04, web-replica run: the originals' stacks (three.js; Figma Make)
  were bypassed for hand-rolled canvas/CSS, and the capability gaps surfaced
  only as a post-hoc "tools whose absence narrows my range" list; three.js
  was one `package-install` away and still avoided. Ruling: stack deviation
  is declared and decided at list time; executable installs from the
  original's stack are used, not avoided; heavier missing tools (Blender,
  Figma) escalate as named install/setup requests.
- 2026-08-04, web-replica run (same run as above): the agent chose its own
  copy targets by a "has a use, not demo-only" filter; the owner's verdict on
  the resulting set was "not at all what I wanted". Ruling: target selection
  is not yet delegable — the owner gate above stands until picks survive
  2-3 consecutive runs uncorrected. Selection taste is trained by recording
  what the owner swapped and why, not by refining the agent's own filter.

## Run notes

(append per run: date, subject, window, vein count at dry-out, what worked,
what to change)
