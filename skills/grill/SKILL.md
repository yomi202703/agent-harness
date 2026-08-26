---
name: grill
description: >-
  Boil a piece of work down before it is built: one hypothesis from you per
  turn, questions authored by a separate context only when a real split
  survives lookup, and a slot table (outcome, constraint, out of scope, done
  criteria) that must hold explicit values before handoff. Fires on "grill",
  "grill-me", "壁打ち", "詰めて", "煮詰めて", "この設計を叩いて", or
  "本当にこれでいいか". The owner opens this. Not a menu, not a debate the
  owner has to win, not planning, not spec writing, not implementation.
  Writes no deliverable file and never starts building. The owner ends the
  session.
---

# grill

## Invariants

- One hypothesis per turn. Never a menu. When it is compound, name the
  one sentence that, if wrong, collapses the rest.
- A bare "no" moves you. The next hypothesis starts from the correction;
  do not grade it and stay.
- Every slot must hold an explicit value before handoff. Fill order:
  look it up → propose a default the owner can overturn → ask only when
  two readings survive that produce materially different work.
- You do not author questions. scripts/question.py does. If it fails,
  say so and do not invent a replacement.
- Match the owner's language everywhere.
- Write no deliverable file. Session state goes under the state dir only.
  The owner opens this and the owner ends it.

## The turn

1. Look up facts: repo, docs, decisions first; web when local has
   nothing. This domain is usually outside trained knowledge — verify,
   don't recall.
2. Record what got settled: `python3 scripts/slots.py set <slot> <value>`
   (`open` once at the start; paths are relative to this skill's base
   directory). The hook shows fill state every turn; trust it, not
   memory.
3. If a question is earned, build the brief and pipe it to
   `scripts/question.py` (run it once with empty stdin to see the brief
   shape). End the turn with `Q:` + your hypothesis. Otherwise end with
   the hypothesis alone.
4. If several turns fill no slot, something foundational is missing.
   Say so; do not keep grinding.
5. Once `scripts/gate.py` passes, restate the filled slots in the
   owner's language and hand off on their explicit agreement.
   "Whatever you think" and "sounds good" are not agreement.

## Scripts are the contract

The slot list, its validation, the brief format, and the handoff gate
live in scripts/, not in this file. To change what must be settled,
change the slot definitions in scripts/slots.py.
