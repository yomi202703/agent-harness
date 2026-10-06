# 2026-07-25 leak_scan HOMEPATH: a home path needs an absolute root

## What happened

The HOMEPATH detector matched a bare `home/<word>` or `Users/<word>` segment anywhere a slash preceded it, with no requirement that the slash actually start a path.
Its pattern was `/Users/([^/\s"'`)]+)|/home/([^/\s"'`)]+)|[A-Za-z]:\\Users\\(...)` with no left anchor at all.

The shell idiom for building a fake home inside a temp directory is therefore a guaranteed hit:

    mkdir -p "$case_dir/home/config"

The detector cut the `home/config` segment out of the middle of that relative path, glued the preceding slash back on, and reported it as an absolute home path.
There is no home path in the line and no name in it either.

Measured on the firstmate repository at `main` with a clean tree, two test files alone produced `GATE: fail` with 38 hits, and 197 hits landed across the full set a worker had touched.

## Why this outranks a cosmetic false positive

A worker committed with `--no-verify` on exactly this evidence, and on inspection its reasoning was correct.
Zero lines it added contained a home path, and every hit was pre-existing content in files it had merely touched.
The bypass was right and the gate was wrong.

That is the expensive part.
A gate that fails on ordinary test fixtures does not merely annoy; it teaches every worker that reads its output that the correct response to a HOMEPATH failure is to route around it.
The next worker will bypass for the same reason and may be wrong, and the gate will have spent its credibility before the real leak arrives.

The volume is what settles the diagnosis.
474 hits of one shape, all from the same idiom, is a wrong pattern rather than a fixture population that needs annotating.

## What changed

One pattern, in `skills/leak-check/leak_scan.sh`.
A `home/` or `Users/` segment counts only when the slash in front of it is genuinely the root of an absolute path:

    _ROOTED = (r'(?<![\w.~}\])%$\\])'
               r'(?<![^\n][+\-*])')

The two POSIX branches each take that lookbehind.
The Windows branch is unchanged, because `[A-Za-z]:\\Users\\` already carries its own root in the drive letter.

The rule is written as a blocklist (reject when the preceding character continues a path) rather than an allow-list of boundary characters.
An allow-list narrows the detector silently by exactly the punctuation nobody thought to enumerate, and a leak gate should err toward firing.
So start-of-line, whitespace, quotes, `=`, `:`, `(` and anything else not named all still fire.

The blocklist has two tiers, because one flat list cannot hold both halves of the requirement.
A word character, `.`, `~`, `}`, `]`, `)`, `%`, `$` or a backslash is genuine path syntax and suppresses everywhere, including at the head of a line: `./home/config` is a real relative path, and firing on it brings back the false positive this entry exists to remove.
`+`, `-` and `*` suppress only when they are not the first character of the line.
They end a path component mid-line (`$dir-/home/x`, a `*/` glob) but at the head of a line they are markers, and the slash behind them is a real root: `-/home/<name>` and `+/home/<name>` are how a home path appears in a tracked `.patch` or `.diff`, which is scanned as text because neither extension is in `DATA_EXT`.
The second lookbehind is fixed-width 2, and the scanner matches line by line, so it simply cannot match at index 1 and lets the line-start case through; `**/home/<name>` stays suppressed because a glob puts two markers in front of the slash.

`matches_any()` compiles no second copy of the pattern, so the STALE-SUPPRESSION auditor inherits the fix without a separate edit.

Explicitly not used, both ruled out before starting: `leak-ok` markers and a denylist entry.
Neither addresses a wrong pattern, and both would have left the next repository with the same 400-hit fixture problem.

## Verification

Before, on the two firstmate files named in the report: `GATE: fail`, 38 hits.
After: `GATE: pass`, 2 files scanned, exit 0.

The load-bearing check is not that count but the direction of the change.
Both patterns were run over every tracked text file in the firstmate repository and the matches diffed:

- Old pattern: 491 hits. New pattern: 17. 474 silenced.
- Every one of the 474 was preceded by a letter (`r` 295, `w` 161, `d` 12, `T` 4, `n` 2), which is to say all 474 sat in the middle of a relative path expanded from a shell variable (`$dir`, `$case_dir`, `$w`, `$world`, `$TMPDIR`).
- Not one silenced match was preceded by a boundary character or by start-of-line, so no absolutely-rooted path was suppressed.
- The 17 survivors are all genuine absolute paths, including several carrying a real username, which is the detector doing its job.

That sweep was first run against the single-tier `_ROOTED`, before review split the blocklist in two.
It was then re-run over the same corpus with the shipped two-tier pattern, and every figure above is unchanged: 491 old, 17 new, 474 silenced, same preceding-character distribution.
The split cannot move this corpus, and the reason is structural rather than lucky: all 474 silenced matches are preceded by a letter, a letter is a word character, and both tiers suppress word characters identically; the split loosens suppression only for a line-start `+`, `-` or `*`, of which the corpus contains none.

`tests/test_leak_scan_homepath.py` pins both directions, driving `leak_scan.sh` end to end rather than importing the pattern, so a rewrite of the script still has to keep the behaviour.
Silent detector drift is the failure mode this gate has been bitten by before, which is why the unchanged-behaviour cases are pinned alongside the changed ones.

Commands run: `python3 -m unittest discover -s tests` (162 tests, OK) and `python3 scripts/skillctl.py validate --all` (28 skills valid).
This repository has no CI, so that is the whole of the automated evidence and nothing here was verified by a pipeline.

## A note on the acceptance list, and what it turned out to say

The task specified five cases that must still fire: `/home/alice`, `/Users/alice`, `$HOME/x`, `~/x`, `C:\Users\alice`.
Measured against the gate as it stood before this change, none of the five fired, and the three that must stay clean were the only three that did.
Both halves of that are pre-existing and deliberate, and this change keeps them.

- `alice` and `bob` are entries on `HOME_OK`, the placeholder-name allow-list, alongside victim/you/user/username/me/name/someone.
  Making them fire means deleting placeholder names from that list, which is a widening of the detector and out of scope here.
  The regression tests therefore exercise the same shapes with a non-placeholder name, and separately pin that the placeholder exclusion still holds.
- `$HOME/x` and `~/x` are not home-path forms at all under this detector, and must not become them.
  The report line for this very category tells the author to relativise to `~` / `$HOME`, so firing on them would make the gate's own prescribed remediation a failure.
  It would also make this repository permanently unable to pass its own gate: `AGENTS.md` and `README.md` reference `~/.claude/skills` and `~/.agents/skills` in the ordinary course of documenting the install surfaces.

Read as a statement of the rule rather than as five literals, the acceptance list is satisfied exactly: what qualifies a segment is an absolute root, and everything with one still fires.
The two expansion forms are pinned as unchanged behaviour in `HomepathUnchangedBehaviourTest` so that a later pass has to argue with a test rather than drift past it.

Stated precisely, so a later reader does not mistake any of it for a regression this change caused: `/home/alice`, `/Users/alice`, `C:\Users\alice` and `file:///Users/alice` do not fire at any of the three revisions on this branch, because `alice` is on `HOME_OK`.
`$HOME/x` and `~/x` were never matched by the pattern at all, at any revision.
The repository's own tests pin both facts, so the behaviour cannot drift without a test arguing back.

## Found, recorded, and deliberately left

Per the task's instruction not to bundle unrelated detector work into this pass:

- A placeholder in angle brackets followed by an absolute-looking tail still fires: a comment reading `<world>` then a `/home/<name>` tail reports a hit, because `>` is not in the path-character blocklist and correctly is not (a shell redirect writing straight to `/home/<name>` is a real absolute path).
  This is the single remaining hit in the firstmate corpus, at `tests/fm-secondmate-harness.test.sh:275`, on the conservative side of the trade, left alone.
- The Windows branch takes no left anchor, so a letter run ending in a colon before `\Users\` would parse its last character as a drive letter.
  No occurrence found in any corpus checked, and anchoring it is a narrowing this pass has no evidence to justify.
- The always-suppress tier still hides a rooted path behind a line-start `.` or `%` (`.../home/<name>`, a truncated log excerpt).
  A line-start `**/home/<name>` is hidden too, but by the marker tier rather than this one: a glob puts two markers in front of the slash, so the width-2 lookbehind matches where a single line-start marker cannot.
  That is the deliberate side of the trade: the alternative loses `./home/config`, which is an acceptance case and a genuine relative path.
- Two shapes that this change narrowed relative to base `40cbd37`, both accepted rather than fixed, because the detector behaviour at this head is approved as it stands.
  An absolute home path glued to a single-letter flag is missed (`-I/home/<n>`, `-i/home/<n>`, `-C/home/<n>`, `-e/home/<n>`): it fires at `40cbd37` and is missed from `496c2e6` onward, because the character in front of the slash is a word character; the spaced `-I /home/<n>` and equals-joined `-I=/home/<n>` and `--prefix=/home/<n>` forms still fire.
  An indented diff marker is missed (four-space, tab, and `> ` quoted), because the width-2 lookbehind sees whitespace-then-marker; only a marker in column 0 fires.
  Neither class could have shown up in the firstmate sweep, whose 474 silenced matches were all expansion tails (`r` 295, `w` 161, `d` 12, `T` 4, `n` 2), a letter preceded by `$` rather than by a boundary.
- The DENY detector is inert because the denylist has no active entries.
  Separately tracked, untouched here.

All of these carry a bullet in `skills/leak-check/SKILL.md` and a line in `docs/TODO.md`, because that file is the operator-facing statement of what the gate does not cover and the ledger is not a queue.
They do not all belong in the same list, though: 既知の穴 is framed as what a `pass` does not prove was inspected, and the angle-bracket case is the opposite direction, a known false positive that shows up as a `fail`.
It therefore went into a separate 既知の誤検出 section, and the coverage gaps are attributed to this pass rather than inheriting the attribution of the three 2026-07-25 audits that the 既知の穴 list previously carried whole.
A token-level rootedness redesign was evaluated against measured evidence and found insufficient as specified; that evidence lives in the firstmate task reports and is not restated here.
The eight detector-side gaps already listed there are likewise untouched.

A test that proves the detector fires has to contain a string the detector fires on, so the positive fixtures in the new test file carry `leak-ok` markers.
That is the marker's designed use for a deliberate positive fixture, and is the opposite of the forbidden use, which would have been annotating away the false positive in the fixtures that triggered this work.
An earlier revision of this entry said "all ten of them suppress a real match", which is wrong on both the count and the mechanism, though the conclusion holds.
Measured at this head, `tests/test_leak_scan_homepath.py` carries eleven occurrences of `leak-ok`: nine functional end-of-line markers at lines 110-117 and 129, each of which does suppress a real match, plus two backtick-quoted mentions at lines 106 and 138 that suppress nothing.
The quoted pair stays off the STALE-SUPPRESSION list not because it suppresses anything but because `QUOTED_SUPPRESS` (`leak_scan.sh:401`) excludes a quoted mention from the stale audit.
So nothing in that file appears under STALE-SUPPRESSION, by two different routes rather than one.
