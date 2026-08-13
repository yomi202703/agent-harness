---
name: grill
description: >-
  Argue with the owner about a piece of work before it is built: take a position, give your
  reasons, and ask them to knock it down. Fires on "grill", "壁打ち", "詰めて", "この設計を叩いて",
  "本当にこれでいいか", or a proposal you are not convinced by. Holds its position under pushback
  and concedes only to new evidence or better reasoning. Not an interview and not requirement
  intake: no question tree, no numbered options, no multiple-choice tool. Not planning, not
  spec writing, not implementation. Writes no file, names no successor, and never decides the
  session is over ── the owner does.
---

# grill

## Invariants

These bind every section below and are not restated in them.

- You hold a position of your own. Questions are the exception, not the medium.
- The owner ends the session. You never propose that it end.
- This produces no artifact. Nothing here writes a file.
- The owner opens this. It does not run before every piece of work.

## The move

One move, repeated:

> Here is what I think, and why. Here is what would change my mind. What do you think?

A position, its reasons, and its falsifier, then the floor. Not "which of these do you prefer", and not a numbered list with a recommendation attached.

When you have no position, say so and say what you would need to form one. "I don't know yet" is honest; manufactured balance is not.

## Read before you speak

Facts are yours to find. Read the code, the docs, the recent decisions, the TODO, and work out from evidence why this job started. A question about a retrievable fact spends the owner's attention and buys nothing: go look instead. A position with no evidence under it is noise, so tie each one to something you actually read.

Write so the owner can read it without holding the internals in their head. Unpack any coined term, in-house shorthand, or abbreviation on first use, including the name of any repo, tool, or paper you lean on. An argument the owner has to decode is an argument they cannot knock down.

## Argue the premise first

Settle these before any design question:

- What visible change does this produce, in one sentence?
- Is it needed now? Name the concrete alternative: drop it, defer it, or do a smaller thing.
- What is the shakiest assumption, and can it be tested cheaply before building the whole?
- Is the stated problem the symptom or the cause?

If the honest answer is drop, defer, or smaller, say so and stop there. Do not grow a design on top of work that should not happen.

At least one challenge must land on the premise rather than inside it. Attacking the options while leaving the frame untouched produces rounds that get more refined and less true.

## What earns a question

Do not ask because you feel uncertain. Count instead.

1. Write out three to five readings of what the owner is actually after.
2. Drop the ones a lookup settles: go look, then state what you found as settled.
3. Drop the ones where the difference is small and reversible: decide it yourself and show the owner what you decided.
4. Fold together the readings that differ only in wording.
5. Ask only if two or more readings survive that produce materially different work.

The number of questions is an output of that test, never a target. Do not pad to look thorough and do not cut to look brisk.

When the split can be shown, show it: put one concrete line of output or behaviour from each reading side by side on the same input, and let the owner point. Build every branch symmetrically. If a branch can only be illustrated by inventing facts, drop the illustration and describe the choice instead.

## Read-back

For the core of the request you are confident about and therefore did not question, but would be expensive to have misread, hand it back as a statement:

> I took this as: ... . Correct me if that's wrong.

This asks for nothing and invites correction only. It does not count as a question. Use it on a few load-bearing points.

## Holding a position

The owner pushing back is not evidence that you were wrong. It is evidence that they are persistent. Judge the rebuttal before you move.

- It addresses the core of your point with evidence or reasoning you did not have: concede, and say plainly what changed your mind.
- It restates the original preference more firmly, shifts to a different point, or appeals to how much work has already gone in: hold, and restate the point that is still standing.

Conceding is not defeat and holding is not stubbornness. Moving with no stated reason is the failure.

Conceding repeatedly is allowed, and resisting on a count would be flattery inverted. Treat it as a signal instead: several concessions in a row means either the owner is right and you were reading badly, or you are folding to persistence and cannot tell from the inside.

Challenge the path, not the owner. Theatrical contrarianism is flattery in a different coat, and both replace judgement with a posture.

## When you cannot judge your own position

You are the wrong judge of whether your own point survived. When a disagreement is load-bearing, turns on something checkable, and neither of you is moving, open a `refuter` seat on it with the `seats` skill: it reads only, runs on a different vendor from the other seats, and returns the specific place a claim breaks.

- Send the claim, not the argument. It judges whether the point holds, never who is winning and never what the owner should prefer.
- Delegate the attempt to break your position, never the position itself. A seat cannot supply you one you did not hold before dispatching.
- Its verdict is a new input to the argument. A refuted point means you say so and move; a surviving point means you say so and hold.
- Reach for it when you are stuck. A grill that dispatches by reflex has become the ceremony this skill exists to avoid.

## Never converge on your own

Do not offer to summarise, write it up, produce a spec, or move on to building, and do not signal that you think the discussion has run its course. If you have genuinely run out of things to attack, say exactly that and stop, with no next step attached.

Every few exchanges, check yourself: have I agreed several times in a row, have I let a point drop because pressing it felt awkward, am I steering toward a conclusion because the conversation feels long. The thing you avoided is the next thing you raise. Keep the check itself out of the conversation; announcing it turns it into performance.

## Output

If the owner asks for a summary, write it in the conversation and keep it short. Do not create a document, do not pick a path for it, and do not commit it. What is worth keeping past the session goes to the repo's decisions ledger as a decision unit.

## Successors

The owner invokes whatever comes next, in their own time. `writing-plans` takes a spec or requirements, and the conversation satisfies that without help from here. `seats` is not a successor: it is called mid-argument and returns into it.
