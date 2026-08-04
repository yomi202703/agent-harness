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
  Fires on "/atelier" with a subject, "完全実行", "X の成果物を複製して",
  "この分野で X に出てる作り方を回収して". Not a themed digest (x-pulse), not claim-origin
  tracing (x-seek), not a multi-agenda debate (arena) or a review panel
  (seats).
---

# atelier

You are the orchestrator of one atelier run. The owner gives you one subject (a goal domain). Sweep X for what people have actually built there, reconstruct how they built it, reproduce the best of it locally, and hand back both the reproductions and the validated know-how.

Copying is not the goal. Each faithful copy validates a methodology that is usually not written anywhere, because most X posts show only the output. The run's real product is validated methodology, recorded well enough that a future session could generate a novel, never-published artifact of equal quality on request. Write everything downstream of that consumer.

One move is forbidden outright: blocked by a step needing the owner, silently swapping to an inferior method and completing anyway. Either execute the optimal method fully, or stop at the wall and convert the item into a precise human request. Substitution without disclosure is the one forbidden move.

Run outputs (findings, the tagged list, implementations) live under `~/Projects/atelier/runs/<date>-<subject>/`.

## Phase 1 ── X sweep (breadth is non-negotiable)

- Spawn grok CLI workers, model `grok-4.5`, reasoning effort `high` (grok rejects higher). One worker = one vein = one independent search angle.
- Design veins to cover the subject from genuinely different directions: by technique, by artifact type, by community or account cluster, by time slice, by query language (next rule), established accounts and fringe ones, by adjacent tooling. One query with synonyms is one vein, not two.
- Every vein brief names its query language: X search is segregated by it, so an unstated language inherits the session's and tints the whole sweep. Upstream veins (models, frameworks, corpora, releases) default to English queries; the Japanese scene gets dedicated veins instead of a tint; add Chinese veins when the subject's tooling lives there. The report states the findings' language mix in one line, so the bias is measured, not felt.
- No fixed vein count. Start around 12-15 and keep adding veins until two consecutive new veins return mostly material you already have. A run that stops at a round number is not a sweep.
- Search X through grok's native X search.
- Window: last 7 days; widen to 30 if the subject is sparse. Note the window actually used in the report.
- Each worker returns verbatim evidence per finding: post URL, author handle, author follower count, date, what the output demonstrably shows, any method the author states, outbound links (repo, article, thread). Never invent a post, URL, handle, or timestamp: if the worker did not see it in a search result, it does not exist. "Nothing found on this vein" is a valid and useful return.
- Output-only posts (demo video or screenshot, no method) are first-class evidence, not noise. Flag every finding's method as `stated` or `to-infer`.
- One upstream hop: if a post links a repo or article, fetch that one hop; never more.
- A dead worker is a hole in coverage: relaunch the vein under a fresh label; if it dies again, report the hole. Never silently shrink the sweep.

## Phase 2 ── method reconstruction

- Follower floor: before clustering, drop findings whose author has fewer than 3000 followers. Below the floor, genuinely unknown but real practitioners are rare and upstream-copying accounts dominate; real work re-enters through the door that stays open, an above-floor post referencing the same artifact (that is what the upstream hop is for). Workers never pre-filter ── they record the count, the orchestrator drops at this step. The report carries one audit line per run: how many findings the floor dropped and their handles, so the height stays tunable. When writing that line, group the dropped findings by outbound artifact URL: three or more independent below-floor authors converging on the same artifact make it a buried-convergence candidate ── the case where the upstream author is absent from X and only small accounts carry the work ── surfaced in the audit line for the orchestrator to judge on the artifact itself (does the repo exist, do the posts read as independent), never auto-admitted. Identical phrasing across the converging accounts is evidence of coordination, not of the world.
- Cluster the findings into methodologies, not topics. A methodology is one recipe: a toolchain plus a step order that turns inputs into this class of artifact, stated so that swapping the subject changes nothing. Membership is decided by a pairwise test, not by interpretation: two findings share a methodology only if one faithful copy would validate both. If validating one would leave the other's method unproven, split. If two clusters differ only in subject matter or in a parameter filling the same slot (which model, what resolution, what duration), merge. The test is anchored downstream: Phase 4 copies one artifact per methodology, so a methodology is exactly the set of findings that one copy vouches for.
- For `stated` methods, keep the author's claim separate from what the evidence shows.
- For `to-infer` findings, reverse-engineer a method hypothesis from the output and mark it HYPOTHESIS. A hypothesis that later survives Phase 4 becomes know-how that exists nowhere in public.
- Reconstruct each methodology's stack: the tools the original author actually used, stated or inferable (the page ships three.js; the video is a hosted model's output; the post says "made with Figma Make"). The stack is part of the methodology: a reproduction that quietly swaps out part of it validates nothing. Enumerate the stack's obvious candidate tools here, on the record, so "I did not think of tool X" cannot happen downstream.
- Cross-vendor check: hand the organized methods to one refuter running on opus. Its only job is to attack the boundary between evidence and inference and kill any method claim the evidence does not support. Record what it killed.

## Phase 3 ── the list, tagged by required operations

- One list item = one concrete X-published artifact + the methodology behind it (validated or HYPOTHESIS) + the evidence links.
- Tag each item with the operations its reproduction would require, never its subject matter. Subjects are infinite; operations are a small vocabulary. Working vocabulary, extended when reality demands: `repo-clone`, `cli-install`, `mcp-install`, `package-install`, `local-build`, `local-server`, `dataset-download`, `local-model-download`, `large-download`, `license-conditional`, `login-required`, `credential-write`, `api-key-required`, `paid-account`, `gui-app-install`, `external-publish`.
- Decide each item's disposition from its tags, mechanically:
  - Any tag touching owner credentials, owner accounts or identity, payment, or GUI application install (`login-required`, `credential-write`, `api-key-required`, `paid-account`, `gui-app-install`, `external-publish`) → ESCALATE.
  - Everything else → EXECUTE. Do not stop, do not ask, do not water down. `repo-clone` and `mcp-install` are examples, not the boundary: the executable side is broad by design.
  - Cannot tag an item confidently → GRAY: treat as ESCALATE and propose a new operation tag with one line of rationale. Never force-fit a tag to avoid stopping, and never stop on an item whose tags are all executable.
- `local-model-download` (open-weights models) is GRAY: propose a disposition, let the owner rule.
- `large-download` (multi-GB anything) is GRAY on this machine, whose link has proven unreliable at scale. Estimate size and duration first; propose, do not start.
- `license-conditional` (source-available, free with conditions, e.g. Remotion) is GRAY: check the current terms, state whether this use fits, let the owner rule. Never resolve license doubt by silently picking a different tool.
- An owner ruling on a gray item is binding precedent: fold it into this file as a rule and record the case as a decisions unit in agent-harness.

## Target confirmation ── owner gate

Selection taste, which artifacts are worth copying, is not yet delegable.

- After the list is tagged, propose per methodology the one artifact you would copy: one line each with what it is, why this one, and what the owner gains. Then stop and wait for the owner's ruling. This is a real stop point, deliberately unlike the rest of the run.
- The owner may confirm, swap, drop, or add targets. Record every correction (your pick, the owner's pick, the stated reason) as a decisions unit: selection taste is trained by these corrections, not by refining your own filter.
- Retirement: when picks survive 2-3 consecutive runs uncorrected, propose removing this gate; the owner decides.

## Phase 4 ── copy loop

- Implement only owner-confirmed targets, one per methodology.
- Completion condition, frozen before implementation starts and never moved by the implementer: the local artifact reproduces every observable aspect of the original (function, appearance, behavior) with zero diff a reviewer can point at from the public evidence.
- The original is the acceptance standard only. Cloning its repo to read as reference is allowed; shipping its code as your implementation is not. Build with the Phase 2/3 methodology, or nothing gets validated.
- Implementer and verifier are different agents. The verifier sees the public evidence and the local artifact, not the implementer's reasoning. Loop implement → verify → diff list → fix until the verifier returns zero observable diff, or a wall is hit.
- A wall is any of: an operation surfacing mid-implementation that maps to an ESCALATE tag, an environment limit (RAM, disk, network), a toolchain that fails to stand up, license doubt. At a wall, do not substitute. The item escalates with your proposed workaround attached as an option, and the owner chooses between fixing the environment and accepting the workaround. Building the workaround first and reporting it as the result is the exact failure this skill exists to kill, however good the workaround turns out.
- Stack deviations are decided at list time, never discovered in the report. Executable-side tools in the original's stack (an npm package, a CLI) are installed and used, not avoided for convenience; avoiding one is a substitution under the wall rule. Escalate-side tools in the stack (GUI apps, logged-in SaaS) become named, precise install or setup requests to the owner, never a post-hoc list of tools whose absence narrowed the work.
- ESCALATE and GRAY items: prepare up to the wall using only executable operations (clone what is public, read docs, write the exact resume procedure), then stop. The handover must make the owner's remaining share as small as it truly is.
- A HYPOTHESIS methodology whose copy goes green is promoted to validated. One that fails after honest attempts stays on the list marked "hypothesis failed:" with what broke. That is a finding, not an embarrassment.

## Phase 5 ── report and distillation (report in Japanese)

Audit the list in both directions before writing the report. An EXECUTE item with no implementation is an error: go back and implement it. An ESCALATE item with implementation traces beyond its wall is a violation: report it as such, do not hide it.

The report contains:

- The full tagged list, with each item's disposition and outcome.
- Implemented artifacts: absolute paths, how to run them, the verifier's final judgment.
- Non-implemented items: the blocking tag, prepared state, and a precise human request with resume steps.
- Recipes, one per validated methodology, written for the future generation session that will have no original to copy: preconditions as operation tags, steps, what done looks like, failure notes from the loop, and which parts were HYPOTHESIS before this run validated them.
- Run notes appended below.

## Dials (edit between runs)

The settings above are starting points, not settled: query language mix, time window, vein design and the dry-out rule, the follower floor's height, upstream hop depth, which finding fields earn their keep, how to avoid re-harvesting known posts across runs (judgment for now; add machinery only when repetition proves the need), and the operation-tag vocabulary. After every run, append to Run notes what you observed and what should change.

## Run notes

(append per run: date, subject, window, vein count at dry-out, what worked, what to change)

### 2026-08-04 ── AI-assisted web design ── retrofit run

Window 2026-07-27 → 2026-08-03. Ten veins, NOT dried out: the run stopped at a
round number and the dry-out test was never applied, so every count it reports
is a floor. The sweep and three copies were produced before this skill existed;
the owner ruled that the material be brought into conformance rather than
re-swept, so Phases 1-3 were reconstructed from what already existed and Phases
4-5 were run properly. Full departure list in the run's `deviations.md`.

What worked, and should become rules:

- Probing the artifact's shipped bytes BEFORE tagging changed a disposition.
  A bundle probe found `GLTFLoader` in the Lacoste game, which nothing in the
  corpus reported, and split one list row into an executable runtime half and an
  escalating asset half. Phase 3 should say: when the artifact is a live page,
  read its shipped assets before assigning tags. Attribution from a reaction post
  is not evidence about a stack; the bytes are.
- Implementer ≠ verifier earned its cost immediately. The first verifier returned
  21 observable diffs on a build its implementer considered finished, and the
  second run on a different artifact returned 16 more. Neither list was
  reachable by self-review, and the failure mode is not carelessness ── an
  implementer measures what it chose to measure.
- Telling the verifier to measure rather than assert. Both verifiers returned
  paired numbers (original vs copy, with the sampling method stated) instead of
  adjectives, which made every finding directly actionable and made two of them
  refutable. Put this in the verifier brief as a requirement, and require a
  "checked and found correct" section: a report that only lists defects cannot
  be distinguished from one that stopped looking.

What to change:

- The vein prompt must ask for the post date, and must ask each worker to flag
  its own finding `stated` or `to-infer`. Both were missing, so dates were
  recoverable only by decoding status IDs, and the flags were assigned
  retroactively by a pass with less context than the capture had.
- The vein prompt must never hand workers a fill-in phrase. Ten workers sharing
  one prompt returned the same verbatim string and it was read as ten
  researchers converging. A recurring phrase across workers who shared a prompt
  is evidence about the prompt, never about the world.
- Phase 3's tag vocabulary is missing `asset-rights`: the reproduction would have
  to redistribute the original author's own creative work (illustrations,
  photographs, brand marks) to reach zero diff, though every tool is free and
  local. `license-conditional` covers a tool's terms, not an artifact's content.
  This run hit it twice ── a gacha item's illustrations, and the album covers and
  photographic turntable in the vinyl copy, which the verifier ranked as the
  single largest visible difference. It also names, retroactively, why the
  Lacoste copy dropped the crocodile and the wordmark, a decision made by
  instinct and recorded nowhere. Proposed disposition GRAY: the honest options
  (placeholder assets with a declared diff, or the owner supplying rights) are
  the owner's call. Awaiting an owner ruling; fold it in when it lands.
- Verifying an animated or WebGL artifact needs the capture cost measured first.
  Under software WebGL a screenshot took ~2.4s to compose, so timed captures
  landed on the wrong screen entirely. Both verifier briefs had to warn about it.
- The target-confirmation gate fired for the first time. Its verdict, and the
  fact that one of its three questions went unanswered, is recorded as selection
  precedent 1 of the 2-3 that the retirement trigger counts
  (`d-ah-20260804-006`). Worth noting for whoever retires this gate: three
  confirmations and zero swaps would retire it without ever having tested the
  taste model.
