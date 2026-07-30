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

You issue windows and decide admission. You do not search and you do not judge a mechanism yourself. Every execution body is grok, pinned to `grok-4.5` at effort `high`, launched through `scripts/worker.py` as `run_worker(prompt, schema, label, model='grok-4.5', effort='high', max_turns=25, timeout=900, runner=None)`.

Scripts live under this skill's `scripts/` directory. Import them with that directory on `sys.path`, or invoke the audit CLI as shown below. The ledger root is a directory you pass to `Ledger(root)`; a run that uses a relative `ledger/` path resolves it from the process working directory.

## Hard rules

- The reason belongs to the source. A claim you cannot return to a verbatim span
  does not enter the ledger.
- Never write a ledger file by hand. `scripts/ledger.py` (`Ledger.append` and
  friends) is the only writer.
- Never mark a window `complete` when any stage failed. A failed stage makes the
  window `partial`, and a partial window breaks the dry streak rather than
  counting as a month that held nothing.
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

Windows are calendar months, labelled `YYYY-MM`. The newest window is the current month up to today, not the last closed month. Walking back from the last closed month would leave everything since the first of this month unswept until the month ends.

`state` and `date_complete` are separate axes:

- `state` is `open`, then one of `complete`, `partial`, or `failed` once the walk
  finishes. It says whether every stage of the walk finished.
- `date_complete` is a bool set at open and carried through close unchanged. It
  says whether the window's own calendar period has closed. Open the current
  month with `date_complete=False`. Open a month that has already ended with
  `date_complete=True`.

A current-month window is re-walked once the month ends. `window.stale_windows(led, generation, today)` returns the folded closed windows of that generation whose `date_complete` is still false and whose month is past relative to `today` (`YYYY-MM-DD`). Re-walk those before treating the generation as fully swept. Re-closing is intentional: a re-walk that finds nothing new records zero new mechanisms because they are already in the ledger, and that zero still counts toward the dry streak.

## Resume

Read the window ledger via `led.latest("window")` (file: `window.jsonl` under the ledger root). The run resumes after the last window whose folded state is `complete`. Discard and re-walk any `partial` window: its sightings are already in the ledger and its mechanisms will be re-merged, which is why the merge stage is idempotent on identical sightings. Also re-walk every window returned by `stale_windows(led, generation, today)`.

## One window

Surfaces are the section names in `reference/surfaces.md`: `git`, `x`, and `paper`. Pass each section body as `instructions`.

The end-to-end driver for one window is `scripts/run_window.py`. From the skill directory (or with paths adjusted):

```
python3 scripts/run_window.py --ledger <dir> --generation 1 --window YYYY-MM \
    [--date-complete] [--attempts 3] [--surfaces git,x,paper] \
    [--restart] [--dry-run]
```

It opens the window, acquires each surface (re-launching a failed worker or an empty observation up to `--attempts` times; a surface completes as empty only when emptiness is corroborated across attempts), merges accepted sightings, closes the window, and runs the audit. A re-walk of a partial window resumes rather than restarts: a surface whose last attempt in the folded prior window record is complete is not re-acquired; its query counts are carried forward and its already-stored sightings are recovered from the ledger. `--restart` forces a full re-acquire and will duplicate sightings for surfaces that already completed. A stage that raises closes the window as `partial` with the exception in the note, then re-raises, rather than leaving the window open.

The sequence the driver runs, if you call the pieces by hand:

1. `open_window(led, generation, window, date_complete)` with `date_complete`
   true only when the calendar month has already ended.
2. For each surface, `acquire(led, generation, window, surface, instructions,
   runner=None, span_checker=None)`. A surface returning `state == "failed"`
   records that surface as failed; the driver continues the remaining surfaces
   and closes the window `partial` at the end (`failed` is the surface's state,
   not the window's).
3. `merge_sightings(led, generation, window, sightings, runner=None,
   panel_runner=None, chunk_size=20)` over the accepted sightings from this
   window. It processes the batch in chunks (default 20): a
   worker handed a large batch in one call silently drops decisions. It raises (it does not
   return quietly) when a decision is missing, duplicated, names a sighting that
   was not passed in, or has a malformed element (missing required field or not
   an object), and when the merge worker itself fails.
4. Where two mechanisms already written turn out to be the same method,
   `fold_mechanisms(led, keep_id, absorb_id, panel_runner=None,
   force_reason=None)` from `fold`. Merge only ever asks whether an incoming
   sighting matches one existing mechanism, so without this an over-split is
   permanent: the sightings are spent and re-running merge cannot repair it.
   The panel rule is the same one, unanimous to fold and one dissent refuses,
   because folding two methods that are not the same destroys a distinction no
   later pass can see was lost. Neither row is rewritten: the survivor gains a
   revision carrying both sighting sets and the id it absorbed, the absorbed row
   gains one whose `status` is `superseded`. Read the current method set with
   `fold.live_mechanisms(led)`, never `led.latest("mechanism")`, which still
   returns both by design so an audit can see what happened. Window records are
   untouched, so a fold cannot lower a `new_mechanisms` count that was honestly
   recorded and cannot manufacture a dry streak.
5. Where two mechanisms are found to conflict,
   `open_contradiction(led, generation, between, what_conflicts, evidence)` from
   `dig`.
6. `close_window(led, generation, window, state, surfaces, new_mechanisms,
   new_contradictions, note="")`. This appends with `require_existing=True` on
   the window id, so the window must already have been opened. `surfaces` is a
   dict of per-surface query records (for example
   `{"paper": {"queries": [...], "hits": N, "capped": False}}`). For
   `state="complete"`, `new_mechanisms` and `new_contradictions` must be ints.
   Every surface record also carries `spend`: `cost_usd`, and `invocations`
   summed over every attempt including the failed ones, because a worker that
   failed after two resumes still cost money. `cost_usd` is `None` when no
   invocation reported one, which is not the same as zero; the driver prints
   `unmeasured` rather than `$0.0000` for that case. `run_worker` returns the
   same three on its `WorkerResult`, plus `session_id`, which is the only record
   of which session a resume would continue after the process exits.
7. From the skill directory (or with paths adjusted):
   `python3 scripts/audit.py <ledger-root>`. The audit is three-valued:
   `pass`, `fail`, and `unevaluated`. Stop the run on `AUDIT: fail`.
   It reads the reject ledger too, which nothing used to: a reject with no
   reason fails, and so does one whose reason begins `unhandled:`, since that is
   `Ledger._unhandled_reject` reporting an exception that reached the
   worker-data boundary. A ledger holding nothing but rejects is `unevaluated`,
   not `pass`: no material was accepted, so nothing was checked.
   `unevaluated` means nothing was checked (empty ledger, or a ledger that
   could not be read); it is not a pass. Do not treat `unevaluated` as success.

## One generation

Walk windows newest to oldest (current month first, then prior `YYYY-MM` labels) until `generation_closable(led, generation, k)` returns `(True, reason)`. K comes from the pilot measurement recorded in the repo's `docs/decisions/`; it is not a constant you may pick. `dry_streak(led, generation)` is the count behind that check; only trailing `complete` windows with `new_mechanisms == 0` count, and undug contradictions block close even when the streak is long enough. Run the audit and treat `fail` as blocking before a generation is closed: the window walk writes `complete` before the audit runs, so a generation close that skips the audit can count windows the audit would reject.

How far back to walk is your decision, not the owner's. Record the reason for walking further in the window record's `note` field on close, so the judgment sits in the ledger rather than beside it.

At the generation boundary, in this order:

1. `dig_generation(led, generation, runner=None)` from `dig` (same module as
   `open_contradiction`)
2. `crosscheck(led, generation, repo_root, runner=None)` from
   `crosscheck_impl`
3. `generate(led)` from `synth`. `synth` also carries `validate(led, text)`,
   the half that refuses a document the ledger cannot back. CLI:
   `python3 scripts/synth.py` writes the synthesis; `python3 scripts/synth.py
   --check <ledger-root>` reads a document on stdin and prints a three-valued
   verdict (`pass` / `fail` / `unevaluated`).

## The panel and the second-vendor slot

`convene(subject, lenses=('attest', 'refute', 'primacy', 'scope'), runner=None, max_workers=6)` runs one independent grok process per lens. `merge_allowed(verdicts)` returns `(allowed: bool, why: str)`.

When a panel is unanimous, dispatch one claude subagent over the same subject before recording the merge. Unanimity among four members of one model family is the case with the least independence, and it is the only place claude appears in this runtime. Supply that check through `panel_runner` (or refuse the fold when claude dissents); do not let same-family unanimity alone write the fold.

## Anti-triggers

An information want ("find me papers on X") is not this skill. That is right-research. Applying the corpus to the existing skills is a separate cycle and a separate spec.
