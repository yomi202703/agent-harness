# Delegated execution

## 2026-07-15

`orchestrate` is the general delegate-first loop. Main owns requirements,
tasking, decisions, evidence checks, acceptance, and integration; workers own
implementation and fixes, with fresh review before acceptance.

`yolo` is the continuous executor for an already approved plan. It keeps the
same implementer-reviewer separation while running tasks without routine
owner check-ins. Its imported Superpowers contract and local adaptations remain
traceable through the pinned upstream reference and license inside the skill.

Both skills are canonical packages in this repository and are exposed to
Claude and Codex from the same source. Neither depends on the retired Ivy ADE
runtime.

## 2026-07-15 (yolo retired into orchestrate)

The split above gave `yolo` its own skill. It was `obra/superpowers`
Subagent-Driven Development, imported nearly whole: its own reference said the
local version preserved the upstream execution and review loop, and the five
local changes did not touch it. One real run measured what that costs. Eleven
subagents, about 112 minutes of agent wall time, for fifteen files and 511
lines. The first task changed two lines and took 13.6 minutes.

The delay was not the delegation. It was the contract. A cold worker pays to
arrive, so a two-line task carrying an 800-word brief plus a 140-line
implementer template spends its time meeting the bar rather than doing the
work. `orchestrate` already had a six-item dispatch contract, and already had
continuous execution, parallel dispatch for independent tasks, worktree
isolation only for conflicting writers, and workers writing their own briefs.
The requirement `yolo` was imported to satisfy was already met here. What the
import added was serial writers and a file-artifact ceremony, both of them the
cost, and one thing worth keeping.

That one thing is now `Accept and review loop` step 7. Step 6 has main check
the combined diff, but main dispatched every task and carries the accumulated
context, so it is not an independent read. A per-task reviewer sees one brief
and one task diff, so a contradiction across the branch is structurally
invisible to it. On the measured run, all three Important findings came from
the final whole-branch reviewer and none from the per-task ones, and its block
was that a branch about ledgers misstating mechanism had shipped a fresh false
mechanism claim in the file it created. No other stage could have seen that.

The Iron Law stays. The owner's reason for it is context economics rather than
the upstream premise that a writer cannot judge their own work: main
implementing fills main with implementation detail, which shortens its life as
the verifier and raises rework. Speed comes from the new contract-weight rule
instead, which splits on whether a task contains a design judgment rather than
on line count. The measured run supports the split: the task that reversed the
plan needed the long brief, and the two-line task needed forty words.

`yolo` remains the owner's word for "run the agreed plan to the end without
asking", and now routes here. Removing a skill from the registry leaves its
symlinks behind in both surfaces; `--retire-legacy` covers only the retired
Codex location, so the two links were removed by hand.

## 2026-07-17 (yolo re-split as a permission skill; the loop narrows to breadth)

The deferred measurement resolved by use: the owner ran `orchestrate` on real
work several times and found it very slow. No instrumented numbers this time;
the qualitative verdict was decisive, and the structural account matches the
07-15 measurement: a cold worker pays to arrive, the review chain is serial,
and on sequential single-owner work nothing amortizes those costs. The 07-15
fix (contract weight) removed the per-dispatch excess but kept sequential and
single tasks inside the delegation loop, and that is where the remaining cost
lived.

Two changes, grilled with the owner (tree frozen at
`skills/orchestrate/_dev/archive/grill/reshape.md`, plan at
`skills/orchestrate/_dev/plan/reshape.md`):

- `yolo` is its own skill again, but not the Superpowers import: a thin
  permission mode (main implements directly, no confirmation stops, halt only
  on irreversible actions or plan holes, end with an e2e check and a faithful
  report). The sources verdict on `obra/superpowers` stands: nothing of the
  import returned. The routing sentence above ("`yolo` ... now routes here")
  is superseded.
- The loop narrowed to what delegation is for: breadth, parallel-effective
  independent implementation, and noisy-output work. The forced delegation of
  sequential/single tasks was deleted. Within the loop the Iron Law still
  holds (main does not implement worker scope; the 07-15 context-economics
  rationale is untouched): what changed is which work enters the loop at all.
  Review weight now scales with the task: a fully-specified mechanical task
  accepts on main's diff check without a fresh reviewer.

The TODO Deferred item "measure what orchestrate costs on a real run" closed
into this entry: its trigger (orchestrate runs on real work) fired.
