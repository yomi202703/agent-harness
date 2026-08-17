# Third-party code

`vendor/natural-japanese/` is coji's `natural-japanese`, redistributed unmodified.

- Source: https://github.com/coji/natural-japanese
- Path: repository root (the whole tree, `git archive HEAD`)
- Commit: `0f1cc1c5a4e2aa7590598c88a15c213a60d9545a`
- Fetched: 2026-08-17
- License: MIT, `vendor/natural-japanese/LICENSE`
- Modifications: **none**

Byte-identity was verified against the upstream git object hashes rather than by
re-reading the files this repository just wrote: every blob in `ls-tree -r HEAD`
was re-hashed from the vendored copy as `sha1("blob <len>\0" + bytes)` and
compared to the sha upstream recorded. 100 blobs, 0 mismatches.

Check both directions. The first pass here checked only that upstream's files are
present and unchanged, which is half the property ── it cannot see a file that is
here and not upstream. One appeared within the hour: running the vendored
`lint.py` made Python write `scripts/__pycache__/textcore.cpython-313.pyc` beside
the source, and the one-directional check stayed green through it. `leak-check`
caught it as an unscanned binary. The current figure, 100 upstream blobs against
100 local files with no extras, is the two-directional one.

`harness/ai-tone/scripts/deep.py` now runs the donor with
`PYTHONDONTWRITEBYTECODE=1`, and `tests/test_deep.py` asserts both that no
`__pycache__` exists under `vendor/` and that the environment variable is still
set. Anything else that executes code in here needs the same.

Nothing in this repository patches the vendored copy. The whole upstream tree is
here, including `corpus/` and `evals/`, because the corpus is the evidence behind
the thresholds in `lint.py` ── dropping it would leave the detectors without the
measurements that set their constants.

Two callers depend on this tree and both sit outside `vendor/`:

- `SKILL.md` beside this file, which routes the writing side to the vendored
  `skills/natural-japanese/SKILL.md`.
- `harness/ai-tone/scripts/deep.py`, which runs the vendored `lint.py` and maps
  its findings into ai-tone's flag schema.

If a change to the vendored tree ever becomes unavoidable, record it here file by
file, and re-read `docs/decisions/units/d-ah-20260809-001.md` first: the
`skillctl` exemption that lets this package carry a nested `SKILL.md` was granted
on the strength of byte-identity, and ending byte-identity removes its reason.
