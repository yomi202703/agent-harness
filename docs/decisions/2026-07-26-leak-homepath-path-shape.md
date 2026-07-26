# 2026-07-26 leak_scan HOMEPATH: path-shape classifier replaces lookbehind

## What happened

The 2026-07-25 absolute-root pass (`_ROOTED` negative lookbehind) stopped relative
fixture FPs (`$case_dir/home/config`) but structurally could not separate two
shapes that both have a word character immediately before `/home`:

- must fire: `-I/home/<name>` (compiler flag glued to an absolute home path)
- must stay clean: `$case_dir/home/config` / `foo/home/bar`

The lookbehind sees one character. In both shapes that character is a word
character, so no setting of a single-character rule can split them.

### The token-level rule, and the two measurements that refuted it

Before this design was chosen, a token-level rule was implemented independently:
treat the run of characters back to the nearest token boundary as the prefix, and
fire when that prefix is empty or looks like a flag. An independent adversarial
probe ran it against the acceptance corpus and it failed in both directions.
Exact strings, expected versus observed:

1. Closers read as token boundaries, so shell expansion became a rooted path.

   | Input | Expected | Observed under the token rule |
   | --- | --- | --- |
   | `$(pwd)/home/x` | CLEAN | HIT |
   | `${TMPDIR}/home/x` | CLEAN | HIT |

   `)` and `}` end a token, so the rule read the character after them as the
   start of a rooted path. These are precisely the fixture false positives the
   2026-07-25 pass had been written to remove, so the token rule bought the
   glued flags back by reintroducing the noise of the round before it.

2. The suppression that fixes case 1's sibling kills a case that must fire.

   | Input | Expected | Token rule without bare-word suppression | Token rule with it |
   | --- | --- | --- | --- |
   | `foo/home/bar` | CLEAN | HIT | CLEAN |
   | `cd/home/<n>` | HIT | HIT | CLEAN |

   `foo/home/bar` needs bare-word suppression (a preceding bare word means
   mid-path). `cd/home/<n>` is character-for-character the same shape: a bare
   word, a slash, `home`. Nothing local distinguishes a command name from a path
   component, so the two move together. Recovering one loses the other.

That is a proven conflict, not a tuning knob. It is recorded here because the
cheapest wrong move a later round can make is to re-derive the token rule from
first principles and rediscover both measurements the expensive way.

### Outside prior art does not pin this boundary either

A separate corroboration pass read the mainstream scanners' shipped rule sets,
plus a four-part deep read of leak-detection rule design (keyhog, secretgate,
hol-guard, screenscrub / pyveil). Finding: no mainstream scanner treats absolute
home paths as a detection category at all, and gitleaks carries `/Users/` and
`/home/` on its *allowlist* side, as secret false positives to be suppressed.
The pyveil reading is a further negative for the lookbehind approach specifically.

The one transferable lead is santhreal/keyhog: a post-match path-shape classifier
over prefix classes (`/`, `./`, `../`, drive letter, `://`), forced on them by
Rust regex having no lookbehind at all. That is the mechanism adopted here.

## Category decision

HOMEPATH remains a purpose-built PII/hygiene detector for this gate. The
corroboration finding above is evidence about industry shape, not proof the
category should die here: this repo already depends on it to stop real absolute
homes and to stop teaching `--no-verify` on fixture noise. Shipping a better
rootedness test is in scope; deleting the category is a captain decision and was
not taken.

## Design

keyhog's move, with inverted polarity:

```
line
  -> unanchored HOME match (/Users/|/home/|X:\Users\)
  -> name filter (HOME_OK, charset)
  -> _home_is_rooted(line, start, kind)   # path-shape class
  -> hit or drop
```

Departures from keyhog, named:

- Polarity: keyhog rejects path-shaped *secrets*; we fire on rooted *homes*.
- The flag-glue class is ours, not in keyhog: token-boundary `-[A-Za-z0-9._]+`
  immediately before `/home` or `/Users`.
- An angle-placeholder class was tried and withdrawn in review round 1 (below).
  `>` is an ordinary introducer, so both a doc placeholder tail and a real path
  wrapped in markup fire.
- `://` is not a special case here; URL `/home/` after a host word stays clean
  already, because the host's last letter is a mid-path word char.

## What changed

In `skills/leak-check/leak_scan.sh`:

1. HOME regex is unanchored again (`/Users/`, `/home/`, Windows `X:\Users\`).
2. A post-match classifier `_home_is_rooted` decides whether each match is a
   rooted absolute home path by classifying the whole left shape:
   - FIRE: line start; introducers (`>` and `<` among them, so redirects fire);
     flag glued at a token boundary *inside* the line (`-I/home`,
     `-isystem/home`); diff markers `+`/`-` after only whitespace (so indented
     diffs fire); Windows drive at a token boundary (strict absolute).
   - CLEAN: mid-path word; `./` `../` `~` `$` `%` `\` `)` `]` `}`; globs
     (`*` and `**` both); line-leading `-<word>` (diff-removed relative path).
3. Windows branch requires a token boundary before the drive letter (closes the
   unanchored gap where `prefixX:\Users\...` read `X` as a drive).

The mechanism is: classify path shape, do not inspect only the single character
before the match.

## Gaps and status

| Gap | Status |
| --- | --- |
| flag-glued `-I/home/<n>` in-line | CLOSED |
| indented diff markers | CLOSED |
| `>` placeholder gap without killing redirects | WITHDRAWN in review round 1 - counted 誤爆 instead (it also silenced real paths in markup) |
| unanchored Windows drive | CLOSED |
| `cd/home/<n>` bare-word conflict | HONEST RESIDUAL FN (same shape as `foo/home/bar`) |
| `-I/home/<n>` in diff marker position (indent, or a quote that is itself in marker position) | HONEST RESIDUAL FN - indistinguishable from a diff-removed `foo/home/bar` |
| quoted in-line flags (`gcc "-I/home/<n>"`, `CC="-I/home/<n>"`) | CLOSED in review round 3 (FN this branch introduced in round 2) |
| extended-length `\\?\C:\Users\<n>` | CLOSED in review round 2 (regression this branch introduced, now shape-classified) |
| `\\?\UNC\...\Users\<n>` | OUT OF SCOPE - no drive letter, never matched on base either |
| name capture keeps its trailing delimiter (`/home/<n>:`, `/etc/passwd` lines) | PRE-EXISTING HOLE, documented not closed |

## Honest residual

`cd/home/<n>`, `pushd/home/<n>`, `source/home/<n>` stay clean. They have the
same path shape as `foo/home/bar`. Recovering them requires either a command
allowlist or the refuted token rule. Both sides are pinned in
`tests/test_leak_scan_homepath.py` so a later round cannot "fix" the residual
by reintroducing the refuted FPs.

Flag not at token start (`word-I/home/<n>`) also stays dark, and so does a flag
in diff marker position (`-I/home/<n>` after nothing but indent, or an indented
quote / `>` quote) - see the revisions below.

The name charset keeps the delimiter that follows the name, so `/home/<n>:` and
a whole `/etc/passwd` line read clean. Pre-existing on base 566d2c7, pinned in
the corpus and recorded in the SKILL.md 穴 ledger rather than closed: fixing it
on the name side would start reading punctuated tails as usernames.

## Revision within this pass (review round 1)

Two classes shipped in the first cut were withdrawn after review, both on the
same principle: in a fail-on-hit gate a loud false positive beats a silent false
negative.

1. Angle-placeholder suppression is REMOVED. Suppressing any contiguous
   `<word>` before the path is indistinguishable from markup wrapping a real
   absolute path, so `<li>/home/<n>` and `Set <var>/home/<n> as root` went
   silently clean in `.md` / `.html`, which are scanned as text. There is no
   local discriminator, and an HTML tag-name allowlist is not one, so the class
   fires again and the doc-placeholder side is counted in the SKILL.md 誤爆
   ledger instead. `>` is simply an introducer now; redirects were never at risk.
   (A closing tag glued to the name - `<code>/home/<n></code>` - stays clean for
   an unrelated, pre-existing reason: the name charset swallows `</code>`.)
2. `_home_flag_glued` no longer reads a `-` in column 0 as an option flag. It
   made the gate asymmetric: `foo/home/bar` with a leading `-` fired while the
   identical `+` mirror and the bare form stayed clean, which is exactly the
   diff/fixture noise this detector exists to remove. A column-0 `-` is a diff
   marker as often as a flag and nothing local separates them, so it classifies
   like its `+` mirror. Cost: a genuine column-0 `-I/home/<n>` is an honest
   residual FN, pinned in the corpus.

## Revision within this pass (review round 2)

Round 1's flag fix only covered column 0, which left the same `+`/`-` asymmetry
alive in every other diff context: a space-indented `-` in front of
`foo/home/bar` fired while the `+` twin stayed clean, and the same split held
for tab indent, `"..."` quoting, `>` quoting, and a marker standing in front of
the twin's own marker. Patching each context separately would have left the class
alive at the next depth, so the position itself is now a single named concept:

- `_home_marker_position(line, i)` answers "does `line[i]` sit where a diff
  marker sits" (only indent, or an indented quote / `>` quote behind it). Both
  the bare-marker branch and the flag-glue branch call it, so a `-` and a `+`
  in the same spot cannot classify differently. This also removed the duplicate
  marker walk that the two branches carried separately, and subsumes the
  column-0 special case (column 0 is just the shallowest marker position).
- Cost, unchanged in kind from round 1 and now stated at its true width: a
  genuine `-I/home/<n>` in marker position at any indent or quote depth is an
  honest residual FN. In-line flag glue (`gcc -I/home/<n>`, `CFLAGS+=-I/home`)
  is untouched and still fires.

Also in this round:

- The Windows branch understands extended-length and device namespace prefixes.
  Round 1 closed the mid-word drive FP by rejecting any `\` before the drive,
  which took `\\?\C:\Users\<n>` and `\\.\C:\Users\<n>` down with it - those
  fired on base 566d2c7 and went clean, a regression this branch introduced. The
  classifier now walks the separator/selector run back to a token boundary, so
  `\\?\C:\Users\<n>` fires and `share\C:\Users\<n>` and `prefixX:\Users\<n>`
  stay clean. Shape, not an enumerated prefix string.
  (`\\?\UNC\server\share\Users\<n>` was checked and is NOT part of this: it
  carries no drive letter, so the HOME pattern never matched it, on base either.
  Catching UNC shares would be a new detection class, not a regression fix.)
- The dead introducer branch collapsed into the single fail-closed return.

## Revision within this pass (review round 3)

Sharing one predicate across two branches inverted its fail-safe in the branch
that consumes it in the CLEAN direction. `_home_marker_position` accepted a
quote or backtick anywhere behind the candidate, so every quoted in-line flag
went silent: `gcc "-I/home/<n>"`, `gcc '-I/home/<n>'`, `["-I/home/<n>"]`,
`CC="-I/home/<n>"` and `run(["cc","-isystem/home/<n>"])` all read clean while
their unquoted twins fired. `CC="-I/home/<n>"` is the sharpest case, because the
assignment class is pinned to fire. Two changes, one per branch:

- `_home_marker_position` now requires the quote / `>` to itself be in marker
  position (recursively: indent or line start behind it), which is what its
  docstring always claimed. A quote mid-line is an ordinary token boundary, so
  the quoted flags fire again while an indented or line-start quoted diff
  (`"-/home/<n>"`, `> -/home/<n>"`) keeps its marker meaning.
- The bare-marker branch no longer asks that predicate at all. Its real question
  was never "is this a diff marker" but "is this `-` the tail of a word": a
  marker glued straight to the root leaves the path rooted whatever the marker
  is, and only `foo-/home/bar` is genuinely mid-token. Asking the narrowed
  marker predicate there would have traded the quoted-flag FN for a new one -
  `echo "-/home/<n>"` and its `+` twin, both real absolute paths, would have
  gone silent. Fixing one silent miss by opening another is not a fix in a
  fail-on-hit gate, so each branch now asks its own question and both stay
  fail-closed.

`+`/`-` symmetry is unaffected: the flag branch still classifies both through
the shared marker predicate, and the bare-marker branch treats them identically.
Line-start `` `-I/home/<n>` `` remains clean, in the same residual class as the
column-0 form.

## Revision within this pass (review round 4)

Two residuals of the marker-position work, both in the direction the gate's bias
already picks:

- The bare-marker branch still carried the indent-skipping walk it inherited
  from `_home_marker_position`, which contradicted the question it had just been
  given: it skipped the whitespace run and then judged the character *before*
  it, so a space-separated marker in front of `foo/home/bar` or of `/home/<n>`
  read as mid-token even though a
  marker with whitespace directly behind it is token-initial and therefore the
  tail of no word. `cp -- -/home/<n> .` only fired because the character past
  its space happened to be another `-`. The branch now tests the single
  character immediately behind, which is both the simplification and the fix,
  and makes the code say what its comment says. `+` and `-` move together, so
  the symmetry is untouched.
- `_home_marker_position` was tail-recursive, one frame per quote behind the
  candidate. Measured against the shipped function: 900 leading quotes returns,
  1200 raises `RecursionError` - which aborts the whole scan mid-file instead of
  producing a verdict, so a contrived input turns a fail-on-hit gate into no
  gate at all. Converted to iteration; no behaviour change.

Also documented, not changed: a single `*` is suppressed as a glob. The old
width-2 lookbehind could not match at index 1, so a line-leading `*/home/<n>`
used to fire; the classifier treats one and two stars alike, which is the
intended shape and is now stated as such in SKILL.md rather than as "unchanged".

## Fixture corpus (both directions)

`tests/test_leak_scan_homepath.py`, class `HomepathPathShapeTest` plus the prior
classes. Pins both sides of every claimed boundary, including every named case
from the two refuted rounds:

Must fire: in-line `-I/home`, `-i/home`, `-C/home`, `-e/home`, indented
`-/home`, tab `-/home`, `> -/home`, `echo >/home`, `cat </home`, markup-wrapped
`<li>/home/<n>`, spaced/equals flags, line-start diffs, assignments, `file://`,
Windows at boundary.

Must stay clean: `$case_dir/home/config`, `foo/home/bar`, `$(pwd)/home/x`,
`${TMPDIR}/home/x`, `cd/home/<n>`, `pushd/home`, `source/home`, a marker-position
`-` or `+` in front of `foo/home/bar` or `I/home/<n>` at every indent and quote
depth, `prefixX:\Users\...`, `share\C:\Users\...`, globs (`*` and `**`),
`./`, `~/`, `$PWD/`, `https://example.com/home/jdoe`, bare `)` `}` `]/home`,
`/home/<n>:/bin/bash` (documented name-charset hole).

## Measured before/after

### This repository tracked set (uncapped pure logic, `leak-ok` lines skipped)

| Rev | HOMEPATH hits |
| --- | ---: |
| BEFORE (lookbehind `_ROOTED`) | 0 |
| AFTER (path-shape) | 0 (after positive fixtures carry `leak-ok`) |

Status changes on this corpus: none on production paths. During development the
four bare diff-marker string literals in `tests/test_leak_scan_homepath.py`
newly fired under the classifier (quote + marker is intentional fire shape);
they received `leak-ok` like other deliberate positive fixtures. e2e `scan()`
still writes bare bodies without the comment, so the assertions keep firing.

### Hand probe (acceptance list, not tracked)

| Class | BEFORE | AFTER |
| --- | --- | --- |
| line-start / spaced / equals / redirect / assignment | HIT | HIT |
| in-line flag-glued `-I/-i/-C/-e` | miss | HIT |
| quoted in-line flag `gcc "-I/home/<n>"`, `CC="-I/home/<n>"` | HIT | HIT |
| `echo "-/home/<n>"` and its `+` twin | HIT | HIT |
| free-standing marker (space-separated `-` in front of `foo/home/bar` or `/home/<n>`) | miss | HIT (round 4) |
| indented / quoted diff markers | miss | HIT |
| markup-wrapped `<li>/home/<n>` | HIT | HIT (kept; see round 1 revision) |
| doc placeholder tail after `<word>` | HIT (FP) | HIT (FP, counted in 誤爆) |
| marker-position `-`/`+` in front of `foo/home/bar` | CLEAN | CLEAN (symmetric) |
| line-leading `-<word>/home` (diff-removed relative path) | HIT (FP) | CLEAN |
| extended-length `\\?\C:\Users\<n>\Documents` | HIT | HIT (restored in round 2) |
| `prefixX:\Users\jdoe` | HIT (FP) | CLEAN |
| `$(pwd)/home`, `${TMPDIR}/home`, `foo/home`, `cd/home` | CLEAN | CLEAN |

## Verification

Commands: `python3 -m unittest tests.test_leak_scan_homepath`,
`python3 -m unittest discover -s tests`,
`python3 scripts/skillctl.py validate --all`.

Evidence base for the design: two independent verification rounds run for this
branch (the token-rule probe and the mainstream-scanner corroboration, both
summarised inline above), a four-part deep read of leak-detection rule design,
and the repo's own artifacts - the `skills/leak-check/SKILL.md` known-gaps
ledger, `docs/decisions/2026-07-25-leak-homepath-absolute-root.md`,
`tests/test_leak_scan_homepath.py`, and the HOMEPATH block in
`skills/leak-check/leak_scan.sh`. The two external reports lived in a disposable
agent worktree pool, so their decisive findings are stated inline here with the
exact strings and verdicts rather than cited by a path that will dangle.

## Files touched

- `skills/leak-check/leak_scan.sh` - classifier
- `skills/leak-check/SKILL.md` - behaviour + known holes
- `tests/test_leak_scan_homepath.py` - corpus
- `docs/decisions/2026-07-26-leak-homepath-path-shape.md` - this entry
