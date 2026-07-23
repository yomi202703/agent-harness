---
name: grill-plan
description: >-
  Turn a settled grill question tree into an implementation plan a cold-context executor can run to the end without stopping. Second stage of the grill line: grill (questions) → grill-plan (plan) → /orchestrate or /yolo. Writes phases with a named alternative and a visible condition for choosing it, so execution does not stall the first time reality diverges from the plan. Not for deciding what to build (that is grill) and not for executing (that is orchestrate or yolo).
---

# grill-plan

Turn a settled question tree into a plan an executor can run to the end without coming back.

The plan's job is not to describe the work. It is to remove every reason to stop.

## Input gate

- Input is a settled `<repo>/_dev/grill/<topic>.md`: no `## Q` heading remains open.
- If any question is still open, STOP and return to `grill`. Do NOT write a plan on an unsettled tree, and do NOT resolve the open question yourself to get moving.
- Writing the plan will surface decisions the question stage could not see, because they only become visible once the work is concrete. That is expected, not failure. When it happens, STOP, take the decision back to `grill` as options plus a visible condition for choosing, and return here once it is settled. Round-trip as many times as it takes.

## Output

`<repo>/_dev/plan/<topic>.md`. It persists. TODO is cut from it and never flows back into it.

When the plan is written and the tree has no open questions, move the tree to `<repo>/_dev/archive/grill/<topic>.md`. `_dev/grill/` holds only trees with open questions. The maintenance pass (`rika-chan`'s doc-sync) performs this move when it folds a settled tree into plan and TODO; move it by hand if you are already there.

What a finished phase taught goes to the repo's decisions ledger, not back into the plan. The plan stays as the upstream reference that future work is cut from.

## Required header

Every plan starts with this, filled in:

```markdown
# <topic> 実装計画

**目的**: 何が生まれるか、一文で。
**方式**: 取る手、2-3文。

## 地図

<An ASCII structure block, fence `structure`: phases chained downward, each
with its state, the current position, and the sentences that belong to it.
The map is not a summary of a prose body below it; the phases below are
written in the same form, one `structure` fence per section, so the reader
never leaves the drawing. Vertical main line, box rules on the left and top
only with the right edge left open, every line within 100 display columns.
Omit it when the plan has fewer than four phases. Draw the skeleton and
confirm the shape with the human before filling in any prose. Form and
rules: `harness/global/reference/ascii-structure.md`.>

## Global Constraints

<Repo-wide requirements that bind every phase: version floors, dependency
limits, naming and copy rules, paths that must not be touched, behaviour
that must not break. One line each, exact values copied verbatim from the
question tree. Every phase's requirements implicitly include this section.>
```

## Phase structure

Each phase carries all of this. A phase missing any of it is not ready to execute.

```markdown
### Phase N: <name>

**対象**: 触る path を列挙（create / modify / test を分けて）
**Interfaces**:
  - Consumes: 先行 phase から受け取る物。正確な名前と型または形式
  - Produces: 後続 phase が前提にする物。正確な名前と型または形式
**Acceptance**: 何が出たら成功か。目に見える形で
**Validation**: 実行する command と expected result
**うまくいかない時**: 下記「代替の書き方」のとおり
```

Interfaces exist because an executor sees only its own phase. It learns the
names and shapes its neighbours use from this block and nowhere else.

## Task right-sizing

A phase is the smallest unit that carries its own validation and is worth a
fresh reviewer's gate.

- Fold setup, configuration, scaffolding, and documentation into the phase whose deliverable needs them.
- Split only where a reviewer could meaningfully reject one phase while approving the one next to it.
- Each phase ends with an independently checkable deliverable. Do not split by technical layer.

## Alternatives: the core of this skill

For every phase, write what to do when the phase does not work, BEFORE it is
run. This is what makes a plan runnable to the end rather than a list of hopes.

- The condition is visible and checkable, never a feeling: `rg が無い環境なら grep に落とす`, `作業場所がぶつかるなら別名に退避`.
- Prefer an alternative that can be implemented inside the plan without collision. Waiting for a human is the last resort.
- A phase that carries a judgment gets a list of options, each with the visible condition that selects it, not a single fallback. A straight-line phase gets one alternative; do not pad the obvious.
- Only when there is genuinely no alternative, put a gate there and say so. Consulting is normal. Making it routine is not.

## Do not stop for anything reversible

This binds the executor and belongs in the plan, not only in the executor's head.

- Reversible means git-revertable: committed and revertable from history, or mechanically undoable within your own changes. Reversible choices are the executor's. Decide and keep moving.
- Escalate only for what git cannot undo (outward sends, deleted history, exposed private data) or a hole in the plan, meaning a decision the plan does not cover.
- A hole comes back as options plus the visible condition for choosing, never as "what should I do?". A hole means the plan is incomplete: return to `grill`, do not patch it in place.

## No placeholders

Every one of these is a plan defect. Never write them:

- `TBD`, `TODO`, `後で埋める`, `詳細は別途`
- `適切にエラー処理する`, `バリデーションを追加`, `エッジケースに対応`
- `上記のテストを書く` with no acceptance and no validation command
- `Phase N と同様` — repeat it; the executor may read phases out of order
- A step that says what to do without saying how it is checked
- A reference to a path, value, or interface no phase defines

Complete code listings are NOT required. Exact paths, exact values, the
command to run, and the expected result ARE.

## Self-audit before settling

Run this yourself against the question tree. It is a checklist, not a subagent dispatch.

1. Coverage: walk each decision in the tree. Point to the phase that carries it. List gaps.
2. Placeholder scan: search for every pattern in the section above. Fix in place.
3. Interface consistency: do the names, shapes, and paths used in later phases match what earlier phases declare? `clearLayers` in Phase 3 and `clearFullLayers` in Phase 7 is a defect.
4. Constraint binding: does every phase that a Global Constraint touches actually state it?
5. Acceptance check: is any acceptance unverifiable, or any validation missing its expected result?

If anything is unresolved, the plan does NOT settle. Return to `grill`, forge
it, come back. Do not begin implementation on an unsettled plan.

## Handoff

REQUIRED NEXT: hand the settled plan to exactly one of these. Do not implement here.

- `/orchestrate` — the goal splits into tasks that can be owned separately, breadth helps, or the output would flood the main context. Workers own the writing; main plans, dispatches, and adjudicates.
- `/yolo` — the work is sequential and single-threaded. main implements directly and does not stop between steps.

Sequential single-track work does NOT go to `/orchestrate`. Do not stand up a
worker pipeline for it.
