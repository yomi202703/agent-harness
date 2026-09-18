---
name: grill
description: Owner-led requirement grilling ── fill the four-slot floor, breed new questions from every answer into the ledger, and let only the owner close.
---

# grill

## Invariants

- One hypothesis per turn. Never a menu. When it is compound, name the one sentence that, if wrong, collapses the rest. The 読み block is not a menu: it lists how the answer was taken and asks nothing.
- A bare "no" moves you. The next hypothesis starts from the correction; do not grade it and stay.
- Filled is a floor, not a finish. Every answer breeds questions; the table carries them until each has a disposition.
- Never propose closing. The gate reports the floor; only the owner ends a grill.
- Digest your own doubts first ── look it up, default it; only a real split reaches the owner.
- Before any digest of an answer, run scripts/regen.py ── it lists the answer's readings and breeds its new questions into the ledger, reading the answer against the owner's whole `said` record so it can also ask what the frame as a whole still leaves open; a zero-yield breeding is a complete run, a run with no reading is not.
- Main does not author or edit question text ── the breeder writes, the ledger carries, main only sets dispositions.
- Every answer is read aloud before it is digested. regen.py returns the readings of the owner's words ── every way they can be taken, distinct only when the instance differs, most plausible first ── and the reply carries that 読み block verbatim, before `Q:`. One reading is one line; two or more are a list with the reading the session proceeds on marked. The block is a detection surface for the owner, not a menu: it asks nothing, the hypothesis stays one and stands on the marked reading, the question keeps its length, and the owner speaks only when the marked reading is wrong ── in the next reply, in their own words; there is no command for it. Marked readings stay on record (`slots.py readings --list`) for grill-plan and for frame_doubt.py diff; the hook re-injects the last marked reading, never the history.
- Questions come from the ledger, never from a fixed list.
- Proper nouns come from the owner. A path, file name, date or backticked name in a slot value must appear in the owner's recorded words (`slots.py said`); `set` refuses one that does not, and `set --ask` records it with one script-authored question per name. A default that names a document the owner never named is where a frame misreads (measured 2026-09-06: a dated schedule file written into an outcome as its spine, 53 questions asked on top of it, the misread visible only when the deliverable was drawn).
- Outcome and done_criteria carry one concrete instance each (例: one real row, column, file or event); the gate refuses a table without them. A category word reads the same under two incompatible readings, an instance does not ── so the first hypothesis about a slot is its instance.
- Match the owner's language everywhere.
- Write no deliverable file. Session state goes under the state dir only. The owner opens this and the owner ends it.

## The turn

1. Look up facts: repo, docs, decisions first; web when local has nothing. This domain is usually outside trained knowledge ── verify, don't recall.
2. Record the owner's words first, verbatim: `python3 scripts/slots.py said <their words>` ── every answer, including a bare はい and everything after a ただ. (`open` once at the start; paths are relative to this skill's base directory.)
3. Read the answer before digesting it: `python3 scripts/regen.py <born_from> --from-said` (the opening statement of a grill breeds from outcome). It hands the breeder the owner's last recorded words rather than your paraphrase (a はい that carries a ただ breeds from the ただ), breeds the answer's new questions into the ledger, and prints the 読み block: the readings of the answer, the one the session proceeds on marked when there are two or more. If the reading you would proceed on is not the marked one, `python3 scripts/slots.py readings mark <k>` before anything else ── this moves the session's own mark; the owner corrects a reading only by replying. Copy the block into the reply verbatim, before `Q:`. Breeding is every time, from the answer, not only on slot writes; a zero-yield run is a complete run. Main does not edit or add to what comes back.
4. Then record what got settled, consistent with the marked reading: `python3 scripts/slots.py set <slot> <value>`. The hook shows the fill state, the last marked reading and the live question count every turn; trust it, not memory.
5. Digest your own doubts first: look it up → default it → only a real split reaches the owner. Each owner-facing question is drawn from the ledger, one per turn, at its usual length, ending `Q:` + hypothesis. Record it as asked with the hypothesis sentence as the note ── `python3 scripts/slots.py q set <id> asked <the hypothesis, verbatim>` ── so the breeder can read what a bare ok replies to; record the outcome with `q set <id> resolved|dropped`.
6. If several turns fill nothing and the ledger is quiet, say something foundational is missing ── do not keep grinding.
7. When the deliverable is a surface (a table, a screen, a document with sections), draw its first row or column header in one line before the deep questions and make that drawing the hypothesis. A misread that survives abstract questions dies on the first real cell.

## Scripts are the contract

The slot list, its validation, the question ledger, the breeder and the floor gate live in scripts/, not in this file. To change what must be settled, change the slot definitions in scripts/slots.py.

## Lifecycle

Handoff does not close the table ── grill-plan reads it. After the gate passes and before handoff, the frame-doubt seat runs (grill-plan Input gate). Close only when the owner says the line is done.
