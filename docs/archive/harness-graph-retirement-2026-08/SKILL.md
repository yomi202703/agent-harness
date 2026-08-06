---
name: harness-graph
description: >-
  Take one idea through to a submitted deliverable against an acceptance target the executor cannot move.
  Use when the user wants a piece of work carried from ideation to a finished, reviewable result with the requirement frozen up front, or names harness-graph, the execution graph, or graph engineering.
---

<!-- maintainers: this skill is the convention, not an engine. It was going to be a repository at
~/harness/harness-graph and was cut down to one file on 2026-08-03, because counting what already
existed left exactly one missing piece and that piece was a rule rather than a system. The design
it encodes lives at ~/harness/harness-graph/runs/v0-gate/spec.md and the owner rulings behind it at
~/harness/harness-graph/.parallel-ideation/harness-graph-01/facts.md (F1 to F30). Do not turn this
back into a repository without reading why it stopped being one. -->

# harness-graph

Carry one piece of work from an idea to something the owner can adopt or return, with the
requirement frozen before anyone starts building, so the executor cannot quietly move the target
it is being measured against.

The seven stages below run in order. Three of them belong to the owner and the rest do not.

```structure
┌ the shape
│
├─ 1  ideate            parallel-ideation, or a single ideation skill for small work
│      → synthesis
│
├─ 2  freeze the target a DIFFERENT agent, given the synthesis and nothing else
│      → acceptance     committed. from here it is read-only to everyone
│
├─ 3  plan              written against a target that can no longer move
│      → plan
│
├─ 4  critique          seats on the synthesis, then seats on the plan
│      → findings + the questions seats could not settle
│
├─ 5  ● OWNER           reads, criticises, asks back, approves or sends back
│
├─ 6  build and check   execute, check against acceptance, repeat. UNATTENDED
│      │                        ├─→ needs acceptance changed ─→ escalate to owner
│      │                        └─→ third return of one criterion ─→ escalate to owner
│      ↓
└─ 7  ● OWNER           receives the finished thing, adopts it or returns it
```

## What this is not

It is not an engine, a scheduler, or a state machine, and building one is out of scope. Stage 6's
loop is what an agent already does when it has a plan and a checkable target; this skill's whole
contribution is that the target is frozen and that the escape hatch has a rule. Everything else is
existing skills invoked in order.

There is no declaration layer here: no node declares its read and write scope to a mechanism,
because there is no mechanism. Stage 2 names two frozen files and that is the whole of it.

## 1. Ideate

Run `parallel-ideation` when the work is worth several ideation skills disagreeing about it.
For smaller work one ideation skill is enough, and for work whose shape is already settled this
stage is the owner stating the subject in a paragraph.

The output is a synthesis: what to build, what was contested, and what is still open. It is the
only thing stage 2 is allowed to see.

## 2. Freeze the target

This stage is the reason the skill exists. Do not shorten it.

1. The acceptance criteria are written by an agent that is NOT the one that will write the plan
   and NOT the one coordinating the run. Start a fresh worker for it.
2. That worker is given the synthesis and nothing else. Not the plan, which does not exist yet.
   Not your ideas about how to build it. Not this conversation.
3. Its output is `acceptance.md`: the criteria the finished work must satisfy, each one either a
   command with an expected exit code, or prose a reader judges and which is marked as judged.
   Mixed is fine. Unmarked prose is not, because a criterion nobody can tell has been met is a
   criterion the executor will decide it met.
4. It also names what is frozen: `acceptance.md` itself, and the synthesis. Two paths, written
   down, not a facility.
5. Commit `acceptance.md` before anything is planned or built. The commit is what makes a later
   edit visible; nothing else in this skill enforces the freeze and nothing else needs to.

Why a different author: whoever tunes a target must not also be measured against it. An author
who already knows how they intend to build something writes criteria that describe that build.
This is the same rule that governs thresholds and test sets, applied to requirements.

## 3. Plan

Now write the plan, against criteria that can no longer move.

Draw the skeleton first, as nodes and lines with no prose, and settle the shape before filling it
in. A whole document written onto the wrong shape is the expensive mistake at this stage.

If the plan cannot satisfy a criterion, that is not a reason to edit the criterion. It is the
first escalation this run has produced, and it goes to the owner at stage 5.

## 4. Critique

Run `seats` twice: once over the synthesis, once over the plan and acceptance together. Readonly,
findings only. Choose the seats for the question actually in front of the run rather than from a
fixed list, and give at least one seat no list of your own suspicions, because a reader handed
your list measures the list rather than the document.

Critique comes BEFORE the owner, not after. Two reasons, and the second is the load-bearing one:
the owner's attention should not be spent on defects a machine finds, and an owner who reads
first produces a markup that the critique then degenerates into checking.

Sort what comes back into two piles. Findings you can settle yourself, settle. Findings that
require a decision only the owner can make become the question batch for stage 5.

If `graphify` is available, run it here as one input to the critique: its `surprises` and
`questions` output is a structural inconsistency report, and it crosses code and documents. It
cannot tell you whether an implementation satisfies a written criterion, so it is one reader
among several and never the check itself.

## 5. Owner

The owner reads the artifacts, criticises them, asks questions back, and approves or sends the
work back. This is not a checkbox and not an asynchronous file review.

Ask through the host's structured question tool. Deduplicate across seats before the owner sees
anything, and carry at most one blocking question per seat into a batch, so a batch is never
larger than the panel. Many small rounds, not one dump: a run that closes in fewer rounds than
one of its own ideation skills would have taken alone is a degraded run, and saying so at close
is part of the close.

If `graphify` is available, build the graph once here, after approval and before stage 6, so that
stage 6 can query it rather than rebuilding it every iteration.

## 6. Build and check, unattended

Execute the plan, then check the result against every acceptance criterion, then repeat. The
owner is not present for this stage and is not asked to look at partial work.

Each failure the check finds is routed, and there are only three routes.

| condition | route |
| --- | --- |
| fixable by changing the plan or the implementation | back into the loop. Do not tell the owner |
| fixing it would require changing a frozen path | escalate to the owner |
| this same criterion has already come back three times | escalate to the owner |

The first route is the point of the whole stage: an inconsistency the loop can resolve must never
reach the owner. The second is the one thing the loop genuinely cannot do, because the target it
is measured against is not its to move. The third is a runaway backstop, not a judgement.

Where rework size can be measured rather than guessed - `graphify affected <target>` returns the
set of things a change reaches - a failure whose reach is large may also escalate even though the
loop could fix it, on the ground that stopping is cheaper than burning the rework. Do not invent a
threshold for this. Log the reach of every failure, including the ones that route back into the
loop, and let the threshold be set later from the distribution by someone who did not run it.

Record every escalation with which of the three routes fired. A run where most escalations are of
the second kind is not a broken loop; it is a measurement that stage 2's criteria were thin.

## 7. Submit

The submission goes to the owner, not to a branch or a merge. The owner receives the finished
thing, adopts it, or returns it.

A returned submission re-enters at the stage that owns what the return names. A return saying the
acceptance was wrong re-enters at stage 2, and the new acceptance is committed again. A return
saying the build does not match the acceptance re-enters at stage 6.

## Out of scope

- Building a runner, a scheduler, or any state machine to perform these stages.
- A declaration layer in which stages declare their scopes to a mechanism.
- Choosing the ideation roster, which belongs to `parallel-ideation` and to the owner.
- Choosing or ranking seats, which belongs to `seats`.
- Setting the rework threshold from anything other than a measured distribution.
- Editing acceptance during stages 3 through 6, under any justification.

## Cross-references

- Stage 1: `parallel-ideation`.
- Stage 4: `seats`.
- Stages 4 and 6, structural inconsistency and rework reach: `graphify`, when the host has it.
- The rulings this skill encodes: `~/harness/harness-graph/.parallel-ideation/harness-graph-01/facts.md`.
