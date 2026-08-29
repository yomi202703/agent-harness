---
name: grill
description: Owner-led requirement grilling ── fill the four-slot floor, breed new questions from every answer into the ledger, and let only the owner close.
---

# grill

## Invariants

- One hypothesis per turn. Never a menu. When it is compound, name the one sentence that, if wrong, collapses the rest.
- A bare "no" moves you. The next hypothesis starts from the correction; do not grade it and stay.
- Filled is a floor, not a finish. Every answer breeds questions; the table carries them until each has a disposition.
- Never propose closing. The gate reports the floor; only the owner ends a grill.
- Digest your own doubts first ── look it up, default it; only a real split reaches the owner.
- After any recorded answer, run scripts/regen.py ── it breeds the answer's new questions into the ledger; a zero-yield run is a complete run.
- Main does not author or edit question text ── the breeder writes, the ledger carries, main only sets dispositions.
- Questions come from the ledger, never from a fixed list.
- Match the owner's language everywhere.
- Write no deliverable file. Session state goes under the state dir only. The owner opens this and the owner ends it.

## The turn

1. Look up facts: repo, docs, decisions first; web when local has nothing. This domain is usually outside trained knowledge ── verify, don't recall.
2. Record what got settled: `python3 scripts/slots.py set <slot> <value>` (`open` once at the start; paths are relative to this skill's base directory). The hook shows the fill state and the live question count every turn; trust it, not memory.
3. Digest your own doubts first: look it up → default it → only a real split reaches the owner.
4. After any recorded answer ── a slot set, or a `q set <id> resolved` whose note carries new content ── run `python3 scripts/regen.py <born_from> <answer>`. Breeding is every time, from the answer, not only on slot writes. Main does not edit or add to what comes back; the ledger write belongs to the breeder.
5. Each owner-facing question is drawn from the ledger, one per turn, ending `Q:` + hypothesis. Record its outcome with `python3 scripts/slots.py q set <id> asked|resolved|dropped`.
6. If several turns fill nothing and the ledger is quiet, say something foundational is missing ── do not keep grinding.

## Scripts are the contract

The slot list, its validation, the question ledger, the breeder and the floor gate live in scripts/, not in this file. To change what must be settled, change the slot definitions in scripts/slots.py.

## Lifecycle

Handoff does not close the table ── grill-plan reads it. Close only when the owner says the line is done.
