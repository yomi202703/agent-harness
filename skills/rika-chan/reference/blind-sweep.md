# blind-sweep pass (parallel read-only observation)

Default on every broad run (owner may skip it explicitly); on a narrow run only when the owner names `blind sweep` or `cleanup-audit`. The run's job is a verdict, not partial evidence: the whole cycle (init → catalog → lanes → synthesize → close → finalize) reaches a `finalize` verdict BEFORE C0 and any mutation pass, and main edits nothing under the target in between (the snapshot guard makes any such edit a dead run). Main is the only controller; lanes are read-only researchers. A cycle that cannot reach a verdict blocks the run ── see below.

## Contract (owned by the primitives, not this doc)
`scripts/blind_sweep.py` is a thin CLI over `evidence_state` / `observation_dag` / `class_closure`. Every refusal comes from the primitives; do not work around one ── a refusal is a finding about the run. State lives outside the target (`~/.local/state/agent-harness/blind-sweep/<run-id>/`); never under the target worktree or its git directory.

## Procedure
1. Init: `blind_sweep.py init <root> <run-id> <target>`. The target is the run's observation center: the handed subtree, or the worktree root when the handed path is the repository root. The search radius (the owning repository) is where later passes grep, while the target stays the center. The snapshot freezes tracked and untracked files; a snapshot failure means the tree is being written ── stop and say so. Between init and the run's end, main edits nothing under the target ── not even this skill's own docs; the snapshot guard turns that edit into a dead run.
2. Stale catalog first: dispatch one read-only researcher (sonnet, typed `researcher`) over the FULL inventory to list stale references ── paths, ids, imports, links that point at things that do not exist. It writes `entries.json`; main derives the axis plan from the repo skeleton (group files into 2-4 lanes; every remaining file either lane-assigned or skipped with a reason) and records `catalog entries.json plan.json`. The primitive computes the four-way disclosure; a file you forgot is `unassigned` and will block synthesis ── fix the plan, not the contract.
3. Lanes: dispatch one researcher per lane in parallel (sonnet; read-only; no Agent tool). Each receives its exact file list, the catalog hash, and the catalog entries, and writes `report.json` (claimed_files / catalog_hash / findings with per-occurrence evidence / an assessment of EVERY catalog entry / failed_files with reasons). State the path convention in every lane prompt: all paths target-relative, exactly as the inventory spells them, line numbers inside evidence never in the path ── the primitive refuses any other spelling. Record each with `report`. A refused report goes back to its own lane to renormalize; main never edits lane evidence.
4. Adjudicate in main: reopen the cited files yourself ── researcher summaries are candidates, not evidence. Then record `synthesize classes.json`: every occurrence into exactly one promoted or dismissed class, every implicated entry routed once. A refused synthesis (or an `unassigned`/`failed` file that blocks it) does NOT end the run as an acceptable partial: it is a non-verdict close and blocks the run (see below), unless the owner explicitly skipped blind-sweep.
5. Close what can close: for a promoted class whose defect is already absent (or that main fixed AFTER this run in the normal passes ── then it closes in the NEXT run, not this one), run its full-inventory `zero-check`; failures raise and persist nothing. No promoted classes → `vacuous-check`. Then `close resolutions.json`: fixed needs its passing check; present/preserve stay open with a reason.
6. Verdict: `finalize` is the only producer of the global verdict and the run's completion condition (reaching it is the pass). It refuses while classes are open or the target moved ── it verifies against the frozen snapshot, so any target edit between init and finalize forfeits the verdict. On a target changed since a prior run, `recheck prior_paths.json` first: prior dismissals must be re-covered.
7. Return surface: coverage (included / skipped / failed / unassigned), findings and classes with statuses, lane failures, zero-check results, open classes, and the global verdict or the named reason there is none. Local words only below finalization; the primitives reject the word clean anywhere else.

## The run completes only at a verdict
Not DONE until `finalize` returns a verdict. Four non-verdict closes, all blocking the run as must-fix (sole exemption: an explicit owner skip):

1. catalog refused by a primitive.
2. synthesis refused.
3. an `unassigned`/`failed` file that blocks synthesis.
4. the target changed before `finalize` (it demands a `recheck`).

Blocking, not continuing, is the point: the 2026-07-21/22 `reject_clean` block recurred because earlier runs closed partial and moved on. A blocked run returns the blocker as headline and stops there ── it does not slide into C0 and the mutation passes on unobserved ground.

## Bootstrap exception
When the only way to clear a blocker is to edit the target (a primitive fix like `reject_clean`, a file a lane needs), editing forfeits this run's `finalize` ── a verdict this run is impossible by construction. That one case is normal: fix it, and the next run (clean, before any edit) reaches the verdict. Return `blocked(bootstrap): <blocker> ── fixed/to fix, verdict next run`. The gate fired and forced the fix; do not dress it as a clean.

## Serial fallback
No parallelism available ── run the same lanes serially in main with the same file contracts. The evidence shape does not change; only the wall clock does.
