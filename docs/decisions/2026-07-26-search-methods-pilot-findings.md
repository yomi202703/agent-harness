# 2026-07-26 ── what the search-methods pilot found, including the premise reproducing itself

## What this records

The `search-methods` runner was built and then driven end to end against the live
CLI on the current month's window, three surfaces, several times.
Every defect below came from those runs rather than from review, and none of them
could have come from a unit test, because each one needed a real worker on a real
surface to appear.

The design and the tracked rationale are
`docs/decisions/2026-07-26-search-methods-corpus.md`; the implementation plan is
`_dev/plan/search-methods-impl.md`, which is untracked because `_dev/` is
gitignored.

## The finding that matters most

The third run walked the same window the first run had walked.
Every surface returned a well formed payload.
Every surface was recorded `complete`.
The window closed `complete`.
The audit returned `pass`.

It had found nothing at all.

`git` and `paper` had each run zero queries. `x` had run three and reported zero
hits. Hours earlier the same window had yielded 76 sightings from 39 queries,
with `paper` alone reporting 63028 hits across 18 queries.

So a run that searched nothing was indistinguishable from a window that held
nothing, and it passed every gate the runner had. That is the owner's stated
pain, reproduced inside the tool built to measure it, which is worth stating
plainly rather than filing as one defect among several.

The reason it survived is precise. Every gate checked the shape of the answer.
The payload carried the required keys, so the worker floor passed it. The
sightings list was empty, which is a legal result. The window state machine was
told the surface completed, so `complete` was correct given its input. Nothing
in the chain asked whether any work had happened.

The fix does not add a heuristic. The worker is already required to report the
queries it ran, so an empty list is the worker's own statement that it searched
nothing, not an inference from thin evidence. An acquisition whose payload
carries no queries is therefore `failed`, which sends it back through the retry
loop and, if it never searches, makes the window `partial` and invisible to the
saturation counter. A payload with at least one query and no sightings stays
`complete`, because a search that ran and found nothing is a different fact from
a search that never ran, and collapsing those two is the whole failure.

## The other defects the runs produced

The envelope's `text` field arrived holding the same schema-constrained object
repeated and concatenated, which no unit test had imagined. The parser now
decodes the first balanced object rather than trying to parse the whole field.
First rather than last: the repeats are the model restating one answer, and the
first is the one it committed to.

Acquisition exhausted `max_turns` at 25. That stage searches, reads and quotes,
so it now passes 60. The other stages stay cheap.

Nine of forty one paper spans verified as `mismatch`, and the checker was right
each time: the worker read the full text and cited the abstract page, where the
span does not appear. The instruction was fixed rather than the checker, because
a citation should name the URL whose own text carries the quote.

Re-walking a partial window re-acquired the surfaces that had already succeeded
and would have written 76 sightings a second time under fresh ids. A re-walk now
resumes: a surface whose last recorded attempt is `complete` is reused from the
ledger, and the reuse is printed and recorded rather than silent.

The merge stage was handed 121 sightings in one call and the worker returned
decisions for 45 of them. The guard requiring one decision per sighting caught it
and stopped the run, which is the guard working. Merge now processes the batch in
chunks of 20, carrying the growing mechanism set between chunks so a later
sighting can attach to a mechanism an earlier chunk opened.

That failure aborted the run before the window was closed, leaving it `open`
forever. The window ledger is the resume authority, so a stage that raises now
closes the window `partial` with the reason in its note, then re-raises.

## What the runs also established, positively

The three-valued discipline held under real conditions. On the first run the
`git` surface failed all three attempts while `x` and `paper` succeeded, and the
window closed `partial` rather than reporting an empty `git`. A partial window is
invisible to the saturation counter, so nothing about that failure could have
been read later as evidence that the month was exhausted.

The evidence the successful surfaces produced was real. Of 76 sightings, 32
verified verbatim against their sources, 9 mismatched for the citation reason
above, and 35 were `unfetchable`, which is the correct and expected verdict for
every X post because X cannot be read back.

`stopReason` in the measured envelope paid for itself immediately: the first
`git` failures reported `Cancelled`, which is what made them diagnosable at a
glance rather than by re-running.

## Standing consequence

Two rules come out of this and apply beyond this skill.

A gate that inspects the shape of a result does not know whether the work
happened. Where a worker can report what it did, that report is the thing to gate
on, and it is evidence rather than inference.

An end to end run earns its cost. Five of the six defects here sat behind
implementations that passed spec review, code review, adversarial refutation, and
a full unit suite. They appeared in the first twenty minutes of real running.
