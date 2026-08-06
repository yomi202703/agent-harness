---
name: harness-graph
description: >-
  Take one idea through to a submitted deliverable against an acceptance target the executor cannot move.
  Use when the user wants a piece of work carried from ideation to a finished, reviewable result with the requirement frozen up front, or names harness-graph, the execution graph, or graph engineering.
---

<!-- maintainers: the design this encodes lives at ~/harness/harness-graph/runs/v0-gate/spec.md, and the owner rulings behind it at ~/harness/harness-graph/.parallel-ideation/harness-graph-01/facts.md. Read both before widening this skill into a runner. -->

# harness-graph

Carry one piece of work from an idea to something the owner can adopt or return, with the requirement frozen before anyone starts building, so the executor cannot move the target it is measured against.

The seven stages run in order. Stages 5 and 7 are the owner's; the rest are yours.

```structure
┌ the shape
│
├─ 1  ideate            parallel-ideation, or a single ideation skill for small work
│      → synthesis
│
├─ 2  freeze the target a different agent, given the synthesis and nothing else
│      → acceptance     committed. from here it is read-only to everyone
│
├─ 3  plan              written against a target that can no longer move
│      → plan
│
├─ 4  critique          seats on the synthesis, then seats on the plan
│      → findings + the questions seats could not settle
│
├─ 5  ● owner           reads, criticises, asks back, approves or sends back
│
├─ 6  build and check   execute, check against acceptance, repeat. no owner present
│      │                        ├─→ needs acceptance changed ─→ escalate to owner
│      │                        └─→ third return of one criterion ─→ escalate to owner
│      ↓
└─ 7  ● owner           receives the finished thing, adopts it or returns it
```

## Invariants

These hold in every stage and are not restated below.

- `acceptance.md` is read-only from the moment it is committed at stage 2 until the owner returns the work at stage 7. No stage edits it, under any justification.
- Two paths are frozen: the synthesis and `acceptance.md`. That is the whole of it; no stage declares a scope to a mechanism, because there is no mechanism.
- Stage 6 runs with no owner present. Anything it can resolve itself never reaches the owner.

## What this is not

It is not an engine, a scheduler, or a state machine, and building one is out of scope. Stage 6's loop is what an agent already does when it has a plan and a checkable target; the contribution is the frozen target and the escape hatch's rule. Every other stage is an existing skill invoked in order.

## 1. Ideate

Run `parallel-ideation` when the work is worth several ideation skills disagreeing about it. For smaller work one ideation skill is enough, and for work whose shape is already settled this stage is the owner stating the subject in a paragraph.

The output is a synthesis: what to build, what was contested, and what is still open. It is the only thing stage 2 is allowed to see.

## 2. Freeze the target

This stage is the reason the skill exists. Run all five steps.

1. Start a fresh worker to write the acceptance criteria. It must be neither the agent that will write the plan nor the one coordinating the run, because an author who already knows how they intend to build something writes criteria that describe that build.
2. Give that worker the synthesis and nothing else: not the plan, which does not exist yet, not your ideas about how to build it, not this conversation.
3. Its output is `acceptance.md`: the criteria the finished work must satisfy, each one either a command with an expected exit code, or prose a reader judges and which is marked as judged. Mixed is fine. Mark every prose row, because a criterion nobody can tell has been met is one the executor will decide it met.
4. Have it name the two frozen paths in the same file.
5. Commit `acceptance.md` before anything is planned or built. The commit is what makes a later edit visible, and nothing else in this skill enforces the freeze.

## 3. Plan

Write the plan against criteria that can no longer move.

Draw the skeleton first, as nodes and lines with no prose, and settle the shape with the owner before filling it in.

A criterion the plan cannot satisfy is the run's first escalation, and it goes to the owner at stage 5. Rewrite the plan, or escalate; leave the criterion alone.

## 4. Critique

Run `seats` twice: once over the synthesis, once over the plan and acceptance together. Readonly, findings only. Choose the seats for the question in front of this run rather than from a fixed list, and give at least one seat no list of your own suspicions, because a reader handed your list measures the list rather than the document.

Critique runs here rather than after stage 5, so that the owner's attention goes to what a machine could not find and so that the critique is not reduced to checking the owner's markup.

Sort what comes back into two piles. Settle the findings you can. The findings that need a decision only the owner can make become stage 5's question batch.

Where `graphify` is available, run it here as one input: its `surprises` and `questions` output is a structural inconsistency report and it crosses code and documents. It cannot judge whether an implementation satisfies a written criterion, so it is one reader among several rather than the check itself.

## 5. Owner

The owner reads the artifacts, criticises them, asks questions back, and approves or sends the work back. Treat it as a conversation, not a checkbox and not an asynchronous file review.

Ask through the host's structured question tool. Deduplicate across seats first, and carry at most one blocking question per seat into a batch, so a batch is never larger than the panel. Run many small rounds: a run that closes in fewer rounds than one of its own ideation skills would have taken alone is a degraded run, and saying so at close is part of the close.

Where `graphify` is available, build the graph once after approval and before stage 6, so stage 6 queries it rather than rebuilding it every iteration.

## 6. Build and check

Execute the plan, check the result against every acceptance criterion, repeat. Show the owner nothing partial.

Route each failure the check finds, by the first row that matches.

| condition | route |
| --- | --- |
| fixing it would require changing a frozen path | escalate to the owner |
| this criterion has already come back three times | escalate to the owner |
| fixable by changing the plan or the implementation | back into the loop, silently |

The third row carries the stage: an inconsistency the loop can resolve is resolved here. The first is the one thing the loop cannot do, since the target it is measured against is not its to move. The second is a runaway backstop rather than a judgement.

Where rework size can be measured rather than guessed, `graphify affected <target>` returns what a change reaches, and a failure with a large reach may escalate even though the loop could fix it. Log the reach of every failure, including the ones routed back into the loop, and leave the threshold to be set later from that distribution by someone who did not run it.

Record which row fired for every escalation. A run whose escalations are mostly the first row is a measurement that stage 2's criteria were thin, rather than a broken loop.

## 7. Submit

The submission goes to the owner, not to a branch or a merge. The owner receives the finished thing, adopts it, or returns it.

A returned submission re-enters at the stage owning what the return names. A return saying the acceptance was wrong re-enters at stage 2, and the new acceptance is committed again. A return saying the build does not match the acceptance re-enters at stage 6.

## Out of scope

- Building a runner, a scheduler, or any state machine to perform these stages.
- A declaration layer in which stages declare their scopes to a mechanism.
- Choosing the ideation roster, which belongs to `parallel-ideation` and to the owner.
- Choosing or ranking seats, which belongs to `seats`.
- Setting the rework threshold from anything other than a measured distribution.

## Cross-references

- Stage 1: `parallel-ideation`.
- Stage 4: `seats`.
- Stages 4 and 6, structural inconsistency and rework reach: `graphify`, when the host has it.
