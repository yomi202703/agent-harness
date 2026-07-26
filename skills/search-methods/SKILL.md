---
name: search-methods
description: >-
  Distil a search-methodology corpus by walking monthly windows across GitHub, X
  and papers until a whole generation adds nothing new, then generate one
  synthesis from the ledger. Runs grok workers for acquisition, merge, the
  panel and the crosscheck; the main loop issues windows and decides admission.
  Fires when the owner asks to run, resume, or close a search-methods
  generation. Not a search skill: it collects methods, it does not answer
  research wants. For that use right-research.
---

# search-methods

You issue windows and decide admission. You do not search and you do not judge
a mechanism yourself. Every execution body is grok, pinned to `grok-4.5` at
effort `high`, launched through `scripts/worker.py` as
`run_worker(prompt, schema, label, model='grok-4.5', effort='high',
max_turns=25, timeout=900, runner=None)`.

Scripts live under this skill's `scripts/` directory. Import them with that
directory on `sys.path`, or invoke the audit CLI as shown below. The ledger root
is a directory you pass to `Ledger(root)`; a run that uses a relative
`ledger/` path resolves it from the process working directory.

## Hard rules

- The reason belongs to the source. A claim you cannot return to a verbatim span
  does not enter the ledger.
- Never write a ledger file by hand. `scripts/ledger.py` (`Ledger.append` and
  friends) is the only writer.
- Never mark a window `complete` when any stage failed. A failed stage makes the
  window `partial`, and a partial window is invisible to the saturation counter.
- Never delete a record. Lower its status by appending a revision.
- Merging two mechanisms needs a unanimous panel. One dissent keeps them apart.
  That rule is enforced in code by `panel.merge_allowed(verdicts)`, not by a
  prompt: an empty verdict list is not unanimity; a member with `ok` false
  counts as a dissent; a `same` value that is not a real `bool` counts as a
  dissent.
- Every worker schema must carry a non-empty `required` list of strings.
  `run_worker` floors the returned payload on those keys; a schema that demands
  nothing gives that floor nothing to check.

## Windows

Windows are calendar months, labelled `YYYY-MM`. The newest window is the
CURRENT month up to today, not the last closed month. Walking back from the last
closed month would leave everything since the first of this month unswept until
the month ends.

`state` and `date_complete` are separate axes:

- `state` is `open`, then one of `complete`, `partial`, or `failed` once the walk
  finishes. It says whether every stage of the walk finished.
- `date_complete` is a bool set at open and carried through close unchanged. It
  says whether the window's own calendar period has closed. Open the current
  month with `date_complete=False`. Open a month that has already ended with
  `date_complete=True`.

A current-month window is re-walked once the month ends.
`window.stale_windows(led, generation, today)` returns the folded closed windows
of that generation whose `date_complete` is still false and whose month is past
relative to `today` (`YYYY-MM-DD`). Re-walk those before treating the generation
as fully swept. Re-closing is intentional: a re-walk that finds nothing new
records zero new mechanisms because they are already in the ledger, and that
zero still counts toward the dry streak.

## Resume

Read the window ledger via `led.latest("window")` (file: `window.jsonl` under
the ledger root). The run resumes after the last window whose folded state is
`complete`. Discard and re-walk any `partial` window: its sightings are already
in the ledger and its mechanisms will be re-merged, which is why the merge stage
is idempotent on identical sightings. Also re-walk every window returned by
`stale_windows(led, generation, today)`.

## One window

Surfaces are the section names in `reference/surfaces.md`: `git`, `x`, and
`paper`. Pass each section body as `instructions`.

1. `open_window(led, generation, window, date_complete)` with `date_complete`
   true only when the calendar month has already ended.
2. For each surface, `acquire(led, generation, window, surface, instructions,
   runner=None, span_checker=None)`. Any surface returning `state == "failed"`
   makes the window `partial`; call `close_window` with that state and stop the
   window there.
3. `merge_sightings(led, generation, window, sightings, runner=None,
   panel_runner=None)` over the accepted sightings from this window. It raises
   (it does not return quietly) when a decision is missing, duplicated, or names
   a sighting that was not passed in, and when the merge worker itself fails.
4. Where two mechanisms are found to conflict,
   `open_contradiction(led, generation, between, what_conflicts, evidence)`.
5. `close_window(led, generation, window, state, surfaces, new_mechanisms,
   new_contradictions, note="")`. This appends with `require_existing=True` on
   the window id, so the window must already have been opened. `surfaces` is a
   dict of per-surface query records (for example
   `{"paper": {"queries": [...], "hits": N, "capped": False}}`). For
   `state="complete"`, `new_mechanisms` and `new_contradictions` must be ints.
6. From the skill directory (or with paths adjusted):
   `python3 scripts/audit.py <ledger-root>`. Stop the run on `AUDIT: fail`.

## One generation

Walk windows newest to oldest (current month first, then prior `YYYY-MM` labels)
until `generation_closable(led, generation, k)` returns `(True, reason)`. K
comes from the pilot measurement in `_dev/decisions.md`; it is not a constant
you may pick. `dry_streak(led, generation)` is the count behind that check;
only trailing `complete` windows with `new_mechanisms == 0` count, and undug
contradictions block close even when the streak is long enough.

How far back to walk is your decision, not the owner's. Record the reason for
walking further in the window record's `note` field on close, so the judgment
sits in the ledger rather than beside it.

At the generation boundary, in this order:

1. `dig_generation(led, generation, runner=None)`
2. `crosscheck(led, generation, repo_root, runner=None)` from
   `crosscheck_impl`
3. `generate(led)` from `synth`

## The panel and the second-vendor slot

`convene(subject, lenses=('attest', 'refute', 'primacy', 'scope'), runner=None,
max_workers=6)` runs one independent grok process per lens.
`merge_allowed(verdicts)` returns `(allowed: bool, why: str)`.

When a panel is unanimous, dispatch one claude subagent over the same subject
before recording the merge. Unanimity among four members of one model family is
the case with the least independence, and it is the only place claude appears in
this runtime. Supply that check through `panel_runner` (or refuse the fold when
claude dissents); do not let same-family unanimity alone write the fold.

## Anti-triggers

An information want ("find me papers on X") is not this skill. That is
right-research. Applying the corpus to the existing skills is a separate cycle
and a separate spec.
