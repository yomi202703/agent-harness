# 2026-07-22 blind-sweep: reject_clean scans authored prose, not injected paths

## Context

`observation_dag.reject_clean` reserves the word "clean" for finalization: no
catalog/report/synthesis payload may carry it. It enforced this by serializing the
whole payload and applying `\bclean\b`. But a catalog payload carries every
inventory path (`scanned`, the plan's lane and skip file lists, occurrence paths),
so any repo that vendors a file whose path holds the word tripped it. In
agent-harness the two `setuptools/_distutils/command/clean.py` files under the
matlab-editor and claude-desktop venvs (`.` is a `\b`) made `blind_sweep.py`
unable to record a catalog at all. The block was found 2026-07-21 by the first
broad run to reach step 0.5, and hit again on the 2026-07-22 broad run (rika-chan
aftercare of the arxiv closed line). The guard, whose whole identity is
fail-closed, was refusing on data instead of judging a verdict.

## Decision

Scan authored fields only, excluded by POSITION, never by content.

`reject_clean(payload, where)` now walks the payload through `_authored_text` and
yields only authored strings: `_PATH_KEYS = {scanned, unassigned, path,
claimed_files}` are skipped, a plan lane yields its NAME but not its file list,
and `skipped`/`failed_files` yield their reason VALUES but not their path KEYS.
So a file literally named `clean`, or a vendored `.../command/clean.py`, is never
yielded, while an authored "clean" in an id, evidence, a skip/failure reason, a
lane name, a finding, or a class label is still yielded and fails.

A first attempt blanked inventory paths from the serialized blob with
`str.replace`. Review caught that this is a value-based substring strip: a file
whose whole path is the bare word `clean` would delete every `clean` from the
blob, including an authored verdict beside it -- trading the false-positive for a
false-negative in a fail-closed guard. Rejected in favour of the field-based walk,
which cannot cancel authored text. The bare-`clean` case is pinned by a test.

## Consequence

- `blind_sweep.py` records a catalog on this repo again; confirmed live on the
  agent-harness snapshot that was blocked.
- `class_closure` reuses the same guard; the field-based scan also removes a
  latent false-positive there (the zero-check payload's full-inventory `scanned`).
- Erring stays one-directional: a path field forgotten in `_PATH_KEYS` would be
  scanned (an over-refusal, the safe side), never admitted.
- Tests: `CleanPathTest` pins a vendored `clean.py` and a bare `clean` file
  (records with no authored "clean", refuses when one sits in a skip reason).
  Mutation-checked: the substring-strip version and a disabled guard each fail a
  test. 73 blind-sweep + 179 full tests. Commit `34378fd`.

The full blind-sweep re-run in correct order (0.5 before C0) is now unblocked and
is the remaining follow-up (docs/TODO.md).
