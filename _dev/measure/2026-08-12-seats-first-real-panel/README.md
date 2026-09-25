# First real seats v2 panel — 2026-08-10

The first panel run through the v2 verifier against a real target rather than a
test fixture. Kept because it is the only corpus of live-seat assertions the
verifier has, and because every later change to the assertion language can be
regression-read against it without spending a run.

## The run

- Subject: `harness/hooks/exec_guard.py`, its tests, and its `hooks.toml` block.
  Question put to every seat: does the hook do what its own declaration says it
  does — no more and no less?
- Seats: `enumerate`, `citation`, `reach`, `attacker`, `execute` (5 inspection
  seats, `grok-4.7` at effort `high`). 5/5 landed, 0 holes.
- Mode: judgment (no `--answer-key`), so `answer_key_sha256` is null and no
  accuracy is claimed.
- Verification root: a detached worktree frozen at `5bb3c97`, cut before
  dispatch so no seat's verdict could turn into `unverifiable:tree_moved`.
- 221 findings. Cost $7.80 (input 169,395 / output 62,994 / cached 210,560;
  55.4% cache read, no seat near the 200K cliff).

## Files

- `seat-findings.json` — the five seats' `findings` and `looked_at`, in dispatch
  order. Everything else each seat file carried (`session_id`, `cost_usd`,
  `tokens`, `runtime`, absolute `path`) is runtime state and is not kept here.
- `briefs.json` — the briefs as dispatched, including the error in the common
  part: it describes `scope` as optional. It is not corrected, because the
  corpus is only readable against the briefs that produced it.

## Raw distribution

| verdict | n | share |
|---|---|---|
| held | 91 | 41.2% |
| refuted | 61 | 27.6% |
| malformed | 53 | 24.0% |
| interpretive (`assertion: null`) | 16 | 7.2% |
| unverifiable | 0 | 0% |

## What the refuted and malformed rows actually are

Read per cause, by replaying each assertion through `verify.verify_one` against
the same frozen root. 114 of the 205 checkable assertions did not hold; 6 of
those are a seat being wrong.

- **60 of 61 refutations** are `text_at` whose `text` spans several lines.
  `text_at` matches its needle as a substring of one line, and `line_end` widens
  the range searched rather than the unit matched, so a multi-line quote cannot
  hold at any line. Retried with each quote's first line verbatim at the same
  claimed line: **59 held**, 1 tripped `malformed:text_too_short` (`try:`). The
  locations were right.
- **50 of 53 malformed rows** sent `path` where the type requires `scope`
  (`symbol_present`, `symbol_absent`, `count_relation`). Renaming the field:
  26 held, 22 refuted, 1 `symbol_too_short`, 1 `unverifiable:search_error`.
  The remaining 3 glued `command_result` fields (`argv`, `expect_*`) onto a
  count or symbol type and carried no scope either.
- **17 of those 22 refutations** are counts that are correct when `pattern` is
  read as a regular expression. `rg_argv` passes `--fixed-strings`
  unconditionally, so `pattern` is a literal string; `match: "literal"` toggles
  `--word-regexp` off and nothing else. `count_relation` with
  `pattern: "re\\.compile\\("`, `== 7` is refuted at `match_count: 0`, and the
  same file has 7 matching lines when the pattern is read as written.

Genuinely wrong claims, all caught by the verifier and all real: one `text_at`
at the wrong line (`"powershell-encoded",` claimed at 47, which is the
`re.compile` line), four counts wrong as regexes, one `symbol_absent` for
`permissions.allow` which is present at `exec_guard.py:4`. **6 of 205 ≈ 2.9%.**

## Replaying it

```python
import json, sys, pathlib
sys.path.insert(0, "skills/seats/scripts")
import verify
ROOT = "<a checkout at 5bb3c97>"          # str, not pathlib.Path
for seat in json.loads(pathlib.Path("seat-findings.json").read_text()):
    for f in seat["findings"]:
        if f["assertion"] is None:
            continue
        print(verify.verify_one(f["assertion"], ROOT).verdict)
```

The root must be a `str`. `verify_one` with a `pathlib.Path` raises `TypeError`
out of `_scrub_root_from_text` on the rg-error path; `run_verification` never
hits it because it refuses a non-`str` root with `unverifiable:root_unresolved`.

## What this does not measure

The seats chose their own assertions, so they chose their own denominator, and
this is one run against one target. It says nothing about `--answer-key`'s
verifiable mode, which still has never run outside the test suite. It is one
data point against the spec's falsification condition (`refuted` totalling zero
across a 20-run window), not a resolution of it.
