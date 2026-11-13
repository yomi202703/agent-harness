# doc-roles-3 audit trail

One entry per round. The `count` line is copied verbatim from
`python3 skills/seats/scripts/rounds.py count --state ~/.claude/seats-rounds/doc-roles-3-1ad09732`.
Nothing here goes into the plan itself.

## Round 1 ── 2026-09-29, seats coldread / assumption / attacker / citation, runtime codex

```
seats-rounds doc-roles-3-1ad09732 round 1: 37 findings (coldread=10, assumption=8, attacker=9, citation=10), 36 folded — NOT ZERO. DO NOT STOP
```

36 folded, 1 declined, 0 refuted. Four of the 36 were escalated to the owner first and folded
only after they ruled.

**Escalated and ruled by the owner, 2026-09-29**

- The pointer form (`r1-coldread-0`, `r1-assumption-0`). The draft had widened the pointer to
  two forms, which contradicted the `constraint` slot's `1形式だけ`. Measured before asking:
  the language policy's own decision exists only in the frozen prose ledger
  (`_dev/archive/decisions/2026-07-17-english-unification.md`); every unit under
  `docs/decisions/units/` was searched and none decides it, so under one form the two language
  bullets had no pointer that exists. Owner chose the one form. Phase 3 now writes a second
  decisions unit for the language policy and points at it.
- The source count (`r1-coldread-7`, `r1-attacker-2`). Measured: `docs/TODO.md` holds 24
  bullets in `HEAD` and 30 in the working tree, six appended the same day by another session's
  audit, plus one untracked decisions unit (`d-ah-20260929-215049.md`) from the same session.
  The frame's `24` and `343` are both stale by that one cause. Owner chose to count at
  execution. Phase 2 now takes `SRC` at its start and every count is `SRC`-relative.

**Declined**

- `r1-coldread-5`: naming the split item's deleted half in the commit message is one line
  beyond what `done_criteria` (4) requires, which asks only for the three. Risk accepted: a
  commit message one line longer than the frame's floor. The fix would remove the only
  git-greppable record of the fourth deletion. Reopens if the frame gains a rule that a commit
  message names nothing beyond what it requires, or if the extra name breaks a log grep.

**What changed in the draft**

- Global Constraints: one pointer form restored, with the rule that a phase keeping a
  prose-only decision writes a unit for it rather than widening the form. The oldest record is
  now correctly named as the oldest *unit-form* record.
- Phase 1: token checks capture the output and test the exit separately; `P1-LEDGER-BASE-OK`
  added, because the frame's "existing check is exit 0" is a before-state and Phase 1 is the
  last phase that runs before anything writes to the ledger.
- Phase 2: counts derived from `SRC`; `P2-SPLIT-OK`, `P2-DROPPED-OK`, `P2-COMMIT-A/B/C` added;
  `P2-SCOPE-OK` reads the phase's own commit file list instead of a whole-tree `git status`,
  which this tree cannot support (fifteen paths of another session's uncommitted work);
  a non-execution canary test added; the `<this phase's parent commit>` placeholder replaced.
- Phase 3: `harness/generated/AGENTS.md` promoted from an alternative to a declared Target;
  a second decisions unit added; `check_doc_roles.py`'s three-valued exit contract stated in
  Produces; `P3-GREP-OK` greps the whole file; `P3-UNIT-OK` and `P3-LANG-UNIT-OK` assert a
  phrase instead of a file count; a new detail-file section states the three TODO rules no
  check can observe (lower `p` first, order within one `p`, a finished item is deleted).
- Phase 4: Consumes lists all four commands with their exit contracts and both tokens;
  `grep -cE` for the alternation, because BSD grep reads `\|` as a literal; the unit
  assertion is a phrase, not a threshold of 344 the ledger already meets.
- Citations: `said#35` corrected, the two bare-`OK` rulings now cited by the grill question
  they resolved (#99, #101) rather than by a number, readings #26/#27/#28 restated, and
  `render_harness.py` cited as lines 149-152 and 179.

Phase line counts after the round: 78 / 138 / 171 / 74, all inside the 200-line cap.

## Round 2

Count line, verbatim:

```
seats-rounds doc-roles-3-1ad09732 round 2: 27 findings (coldread=6, assumption=6, attacker=5, citation=10), 27 folded
```

27 findings, 27 folded, 0 refuted, 0 declined. The 27 collapse to 13 distinct defects: the
four seats overlapped on six of them, which is what a resumed generation reading the same diff
is expected to do.

**One escalation.** citation-1, citation-3 and attacker-0 all landed on the same hole, from
three directions: Phase 2 planned a single commit that deletes `docs/TODO.md`, and a delete
commit records its diff against `HEAD`. Measured before asking: `HEAD` holds 24 bullets, the
working tree 30, and the file is dirty — six bullets another session appended on 2026-09-29.
Under the single-commit form those six never enter history and are unrecoverable, and `src`
read from the deletion diff is 24 where a correct conversion writes 27 rows, so `P2-COUNT-OK`
fails on correct execution. Two survivable options were put to the owner with the measurement
attached: commit the working-tree file as it stands before converting, or refuse to start while
the file is dirty. Owner ruling, 2026-09-29: **commit it first.** Phase 2 now makes two
commits — a preserving commit staging `docs/TODO.md` exactly as the tree holds it, with a
message saying it commits another session's additions unchanged, then the converting commit.
`src` reads `HEAD~1:docs/TODO.md`, which is that preserved blob, and `P2-PRESERVE-OK` asserts
the preserving commit touched that one path.

**The other twelve, all folded.**

- The round-1 owner ruling on the pointer form had been folded into Global Constraints but not
  into Phase 1: rules 3 and 4 still accepted a prose-ledger filename, so the script implemented
  the form the ruling rejected (assumption-0, citation-0).
- The `done`-not-executed test could not fail. Its canary asserted an unchanged mtime after a
  `done` of `test ! -e <canary>`, which neither reads nor writes its target. The `done` is now
  `python3 -c "open('<canary>','w')"`, the canary is not created beforehand, and the assertion
  is its absence (coldread-0, citation-2).
- `P3-GREP-OK` was anchored on `docs/`, while `harness/global/CLAUDE.md` lines 26 and 31-34
  spell the retired roles bare. The regex counted zero with every one of those lines still
  there. `check_doc_roles.py` gains Rule 4 over the `docs/` block of the repository-shape tree,
  because Rule 1 anchors on `-\s+` and cannot reach a box-drawing line (coldread-4, attacker-3).
- `SRC - <deletions>` was a placeholder, and it contradicted the `SRC - 3` in Produces,
  Acceptance and Validation. The commit message now carries one `dropped: ` line per deletion
  and the Validation derives the count from them (assumption-1, citation-4).
- Three checks could pass on a failure: `[ -z "$(git show …)" ]` on a git error,
  `! grep -qE …` on an unreadable file, and `P4-WIRED-OK` on a comment that merely names a
  checker. All three now test what they meant to test; `P4-WIRED-OK` reads the route's own
  `CHECK <argv>` output, which only an executed command can produce (attacker-1, -2, -4).
- `git stash && python3 scripts/check.py` as a diagnosis would have taken other sessions'
  uncommitted work with it and never restored it. Removed; the plan now says it must not be
  used here (citation-9).
- `git reset --soft HEAD~1` leaves the out-of-scope paths staged, so the replacement commit
  carries them too. Now `--mixed`, one commit only (citation-6).
- The concurrent-edit condition `git diff --stat -- docs/TODO.md` is true in every case in this
  tree. Now a `git hash-object` comparison (coldread-2, citation-5).
- The render-staleness alternative told the executor to stage whatever `--check` names, against
  the Target-only staging constraint. Bounded to the one declared path; any other is a hole
  (coldread-5, assumption-3, citation-8).
- Three interface statements were incomplete: the exit-2 case named one of two checked files
  (coldread-3, assumption-2, citation-7), Phase 4's Consumes said "the two rewritten documents"
  without paths (assumption-4), and Phase 4 asserted one of the two unit phrases it declared
  (assumption-5). All three now name what they promise.
- The fallback for a missing exclusion tested only the first of four (coldread-1).

Phase line counts after the round: 80 / 185 / 190 / 85, all inside the 200-line cap. Phase 3 at
190 is the one to watch: a round-3 fold that grows it splits the phase or moves detail to a
Target.

## Round 3

```
seats-rounds doc-roles-3-1ad09732 round 3: 17 findings (coldread=3, assumption=4, attacker=4, citation=6), 16 folded
```

17 findings, 16 folded and 1 refuted. They collapse to nine distinct defects; three of them
were found by three or four seats each, which is why the raw count is nearly double.

The four-seat findings, both on the same kind of defect ── a sentence that says one thing where
the command says another:

- **`P2-PRESERVE-OK` was conditional in prose and unconditional in the shell** (coldread-1,
  assumption-1, attacker-0, citation-1). Round 2's owner ruling added a clean-file branch that
  makes no preserving commit, and the note said the token is "skipped, not failed" there ──
  while the command tested `HEAD~1`'s file list unconditionally and the Expected list still
  required the token. A validation a reader has to interpret is not decidable. Folded as a
  content assertion that holds in both branches: the converting commit records
  `source-blob: <sha>`, the hash of `docs/TODO.md` as the conversion read it, and the check is
  `git rev-parse HEAD~1:docs/TODO.md` against that line. It is also strictly stronger than what
  it replaced ── a preserving commit holding stale text now fails.
- **The pre-existing-red diagnosis was not runnable** (coldread-2, assumption-3, attacker-3,
  citation-5). It carried two placeholders (`<first commit of Phase 1>`, `<that script>`) and
  handed the executor `git show`, which prints a file and runs nothing. Folded: the base commit
  is derived from the first commit that adds `scripts/check_always_loaded.py`, a file that did
  not exist before Phase 1, then `^`; a worktree is added at it, the failing command runs there,
  and the worktree is removed.
- **The decisions root was described at two levels at once** (coldread-0, assumption-0,
  citation-0). Phase 1 said the walk looks for `docs/decisions/units` *or* `report/decisions`
  and rule 4 hard-coded `docs/decisions/units/`. Measured in `scripts/new_decision.py:67`:
  `LEDGER_DIRS` is `("docs/decisions", "report/decisions", "decisions")` and `find_root` returns
  the directory holding `units/` and `relations/` ── a root, never a units directory. Folded:
  the walk discovers that root, `--decisions-root` takes one, and rule 4 reads `<root>/units/`.

The six single-seat folds: `P4-WIRED-OK` counted three matching lines where one checker wired
twice and another missing would pass, now one test per name; the concurrent-edit alternative
re-converted without amending an already-made preserving commit, which would have left `HEAD~1`
preserving text the conversion never read; the dropped-exclusion alternative edited the
Validation only, leaving Acceptance and the Expected list requiring all three deletions; Phase
3's success fixture still said "all three rules" after round 2 added a fourth; and Phase 4's
Consumes omitted `harness/generated/AGENTS.md`, which the route's own `render_harness.py
--check` reads.

**The one refutation, and the first of the audit.** attacker-1 held that `P3-GREP-OK` reaches
`archive/` and `reference/` only through their current comments, so keeping either entry with
reworded prose passes the check. True of that grep read alone ── and false of the phase, whose
Validation is the deciding unit: `check_doc_roles.py` rule 4 rejects an entry *named*
`archive/` or `reference/` inside the `docs/` tree block whatever its comment says,
`P3-ROLES-OK` asserts the checker exits 0, and the test module covers rule 4 firing on the tree
block and passing on `_dev/archive/`. Widening the grep would restate rule 4 in a form that has
no tests. The seat is told the two things that would reopen it: rule 4 losing either name, or
`P3-ROLES-OK` leaving the Validation.

Phase line counts after the round: 86 / 197 / 191 / 93, all inside the 200-line cap. Phase 2 at
197 is now the one to watch, having taken the largest share of this round's folds; a round-4
fold that grows it splits the phase or moves detail to a Target.

## Round 4

```
seats-rounds doc-roles-3-1ad09732 round 4: 10 findings (coldread=1, assumption=2, attacker=3,
citation=4), 10 folded — NOT ZERO. DO NOT STOP
```

Ten findings, six distinct defects, all folded, none refuted. Three of the six were raised by
three seats each.

**The plan told its own executor to edit the plan** (assumption-0, attacker-0, citation-2). Round
3's fold on the already-removed-exclusion alternative said that the item's `P2-COMMIT-*` line is
dropped "from the Validation, from the Expected list beside it and from the Acceptance sentence
... all three in one edit". `_dev/plan/doc-roles-3.md` is not a Phase 2 Target, and grill-exec
holds the plan read-only to its executor. Folded by derivation rather than by permission: the
three hardcoded `P2-COMMIT-A/B/C` greps become one `P2-COMMIT-OK` that reads the preserved source
blob first, so an item another session had already removed satisfies the token with no `dropped: `
line and no edit to this document. The alternative now says the document is not edited.

**The pre-existing-red fallback used a fixed worktree path** (coldread-0, attacker-2, citation-3).
`/tmp/roles-base` left behind by an interrupted run is a stale worktree registration that
`git worktree add` refuses, so the diagnosis stops before it runs `C`. Now `wt=$(mktemp -d)/base`.

**Acceptance claimed a scope nothing checked** (citation-1). Round 3 replaced the preserving
commit's `--name-only` check with a content check against `source-blob: `, which was strictly
stronger about *what* was preserved and silent about *how much*, while Acceptance still said
"neither commit touches a path outside this phase's Targets". The preserving commit now carries a
fixed subject, `preserve docs/TODO.md before conversion`, and `P2-PRESCOPE-OK` asserts the
one-path scope when `HEAD~1` carries that subject and passes when it does not.

Three single-seat folds: `[ "$del" -gt 0 ]` rejected the legitimate branch where another session
had already removed every excluded bullet (`SRC - 0` is then the right row count), so the floor is
dropped; `grep -qE "^CHECK .*scripts/$c\.py"` also matches a `CHECK ` line that ran
`scripts/check_todo.py.bak`, so each name is closed with `( |$)`; and "this phase makes exactly two
commits" contradicted round 2's clean-source branch, so it reads "at most two".

The two new assertions were run against four fixture repositories before being written in: both
commits present and clean, an extra path swept into the preserving commit, an exclusion already
performed by another session, and an empty repository. The empty-repository case caught a defect in
the first draft of both of them ── an absent `HEAD~1` made `P2-PRESCOPE-OK` and `P2-COMMIT-OK` print
on a tree where nothing had been done at all. Both are now gated on their own input being readable.

**On whether the repair is feeding the audit.** `d-ah-20260929-215049` proposes that a round whose
findings all stand on text the previous round's remedy added is a stop condition rather than a
count. Measured here against the per-round plan snapshots, by whether a finding's quoted text
appears in the previous round's snapshot: round 2, 24 of 27; round 3, 16 of 17; round 4, 8 of 10.
The ratio is 89%, 94% and 80% ── it is not falling and would have fired the proposed rule at round
2. The count is 24, 16, 8, halving each round. On this loop the ratio is not the signal and the
count is, which is evidence against the candidate rule as drafted.

Phase line counts after the round: 86 / 199 / 191 / 99. Phase 2 has one line of headroom. Any
round-5 fold that lands on it splits the phase; the split line is between the checker with its
tests and the conversion with its two commits, which a reviewer could reject independently.

## Round 5

```
seats-rounds doc-roles-3-1ad09732 round 5: 6 findings (coldread=1, assumption=1, attacker=2,
citation=2), 6 folded — NOT ZERO. DO NOT STOP
```

Six findings, four distinct defects, all folded. Three of the four landed on Phase 2, which had
one line of headroom, so **the phase was split**, as the previous round's entry said it would be.

**The split.** Old Phase 2 carried two deliverables a reviewer could accept or reject
independently: a checker with its tests, and a conversion with two commits. They are now Phase 2
(`scripts/check_todo.py`, `tests/test_check_todo.py`) and Phase 3 (`docs/TODO.jsonl`, the deletion
of `docs/TODO.md`). Old Phase 3 and Phase 4 became Phase 4 and Phase 5, and every token prefix and
cross-reference moved with them; `phases.py check` reports `phases=5 problems=0`. The split paid
for itself immediately beyond the budget: `P3-SCOPE-OK` now admits only `docs/TODO.jsonl` and
`docs/TODO.md`, because the two scripts are Phase 2's commit and are not restaged here, where the
unsplit phase had to allow all four paths in one commit.

**The scope token had a default-true branch** (coldread-0, attacker-0). Round 4's
`P2-PRESCOPE-OK` matched the preserving commit by its subject line and fell through to `true`
otherwise ── which the clean-source branch needs, and which also let a mistyped subject pass with
its scope unexamined. The subject test is gone. The converting commit now records
`preserving-commit: <sha>` or `preserving-commit: none`, and `P3-PRESCOPE-OK` requires the line to
exist, then either `none` or a sha that is both `HEAD~1` and a commit touching `docs/TODO.md`
alone. This is the `source-blob: ` technique again: the phase records what it did, and the check
reads that record rather than inferring it from a shape.

**A promised commit line nobody checked** (assumption-0, citation-1). The converting commit was
specified to carry a `split-dropped: ` line and no token read it. Folded into `P3-SPLIT-OK`.

**The split item's own alternative was unsatisfiable** (citation-0). The already-removed-exclusion
alternative named four greps, but its remedy covered only the three whole-item deletions; if the
fourth, split item was the one already gone, Acceptance and the split token still demanded its
front half in the JSON. `P3-SPLIT-OK` now reads the preserved source first and passes without the
JSON assertions where that item was not there to split.

**`P5-WIRED-OK` proved only the script name** (attacker-1). Measured: `scripts/check.py:22` prints
`CHECK ` followed by the whole argv, so the declared argument is on the line and can be required.
Each pattern now carries it.

Both new Phase 3 tokens were run against six fixture repositories and the `P5-WIRED-OK` patterns
against six route shapes before being written in. Every token printed only where it should: the
scope token stayed silent on an extra path swept into the preserving commit, on a sha that did not
name `HEAD~1` and on an absent line; the split token stayed silent on a missing `split-dropped: `
line; and the wiring token stayed silent on a `.bak` script, on a wrong argument to either
path-taking checker, on a missing checker, and on one checker wired twice while another was absent.

Findings per round: 37, 27, 17, 10, 6. Phase line counts after the split: 86 / 76 / 163 / 191 / 102,
the largest now Phase 4 at 191 with nine lines of headroom.

## Round 6

```
seats-rounds doc-roles-3-1ad09732 round 6: 7 findings (coldread=1, assumption=3, attacker=1,
citation=2), 7 folded — NOT ZERO. DO NOT STOP
```

Seven findings, three distinct defects, all folded. The count rose, 6 to 7, for the first time in
this loop: every one of the seven quotes text round 5 wrote, and three of them quote the phase the
split created.

**The fourth round on one token.** `P3-PRESCOPE-OK` ── the assertion that the preserving commit
staged `docs/TODO.md` and nothing else ── has now been raised in rounds 3, 4, 5 and 6. Rounds 3,
4 and 5 each patched its branch; this round removes the branch. Round 5's form read a
`preserving-commit: <sha>|none` line the converting commit wrote about itself, and `none`
bypassed every scope and identity check (coldread-0, assumption-1, citation-0). That line was the
executor's own word about its own scope, which is the one thing no command downstream can check.
It is deleted. The preserving commit is now made unconditionally with `--allow-empty`, so
`HEAD~1` is always this phase's preserving commit, and the token reads that commit's own file
list: `docs/TODO.md` alone, or nothing where there was nothing to preserve. Both readings are
observed, neither is reported.

The shape of the four rounds is worth keeping: each fix was correct about the defect it was shown
and each created the next one, because each was a patch on a branch that should not have existed.
The branch was mine ── the owner's round-2 ruling was to commit the file as it stands and then
convert, with no exception, and the clean-file exception was this session's addition on top of it.
Removing it is a return to the ruling, not a new design.

**The `split-dropped: ` line was required to name the half and the check took any line**
(assumption-0, citation-1). It now requires the half's opening words, the same phrase the JSON
assertion beside it uses.

**None of the three wiring patterns was end-anchored** (assumption-2, attacker-0), so
`harness/global/CLAUDE.md.bak`, `docs/TODO.jsonl.bak` and an argument handed to the no-argument
`check_doc_roles.py` all passed. Measured at `scripts/check.py:22` that a `CHECK ` line is the
whole argv and nothing more, so both ends can be anchored. `( |$)` is gone.

Ten fixtures were run before any of this was written in ── six repositories for the two Phase 3
tokens, four route shapes for the wiring token ── and every token printed only where it should.

Findings per round: 37, 27, 17, 10, 6, 7. Phase line counts: 86 / 76 / 164 / 191 / 104.

## Round 7

```
seats-rounds doc-roles-3-1ad09732 round 7: 4 findings (coldread=2, assumption=0, attacker=1,
citation=1), 4 folded — NOT ZERO. DO NOT STOP
```

Four findings, three distinct defects, all folded. **`assumption` returned zero** ── the first seat
in this loop to run out of doubts.

**The wiring token matched a suffix, not the command** (attacker-0), the sharpest finding of the
round: `CHECK /bin/echo scripts/check_todo.py docs/TODO.jsonl` satisfied it while running no
checker at all. Every round since 4 had tightened the tail of that pattern and none had looked at
its head. Replaced with `grep -qxF` against the whole line, the interpreter taken from the same
python that ran the route. Verified against the live route rather than reasoned about:
`python3 -c 'print(sys.executable)'` gives `/opt/homebrew/opt/python@3.14/bin/python3.14`, and
`scripts/check.py`'s first printed line is exactly `CHECK <that> scripts/render_harness.py
--check`. The regex escaping disappears with the regex, which is the second gain.

**The preserving commit's scope failure had no recovery** (coldread-0, citation-0). The converting
commit's did, and the two are not the same procedure: the preserving commit is `HEAD~1`, which
`git reset --mixed HEAD~1` does not reach. The alternative now resets two commits, restages
`docs/TODO.md` alone, remakes both, and says not to reset past `HEAD~2` because `HEAD~3` is Phase
2's own commit. citation-0 supplied the cause, which is worth more than the recovery: **the index
is shared**, so a path another session staged before this phase started is swept into a bare
`git commit`. The alternative therefore requires `git diff --cached --name-only` to list only that
commit's paths before each commit, and unstages a foreign path by name with `git restore --staged`
── never by resetting the whole index, which would discard what that session had staged.

**An eighth duplicate command satisfied Acceptance's "all seven commands"** (coldread-1). Folded as
`P5-NODUP-OK`, which refuses a route listing any command twice, and *not* as a count of seven: this
phase adds three commands to a route other sessions also edit, so a fixed total would fail on their
unrelated addition while proving nothing this phase owes. Acceptance no longer names a number.
Tested both ways ── an eighth duplicate fails the token, an unrelated new check passes.

Findings per round: 37, 27, 17, 10, 6, 7, 4. Phase line counts: 86 / 76 / 175 / 191 / 112.

## Round 8

```
seats-rounds doc-roles-3-1ad09732 round 8: 9 findings (coldread=2, assumption=3, attacker=2,
citation=2), 9 folded — NOT ZERO. DO NOT STOP
```

Nine findings, three distinct defects, all folded. `assumption`, which returned zero in round 7,
came back with three. Five of the nine are one defect, found by all four seats.

**A flat self-contradiction, written by this session in round 7.** The new recovery paragraph
prescribed `git reset --mixed HEAD~2` and then, four lines later, forbade resetting the whole
index because it would discard other sessions' staged work. `--mixed` *is* that reset. Four seats
said so; a fifth finding said the same of the older converting-commit recovery, which had carried
`--mixed` since before this round and which the new safeguard had just made wrong.

Folded at the cause, not at the recovery. **Both commits are now pathspec commits** ──
`git commit --allow-empty -- docs/TODO.md` and `git commit -- docs/TODO.jsonl docs/TODO.md` ──
which take those paths' working-tree state and ignore the rest of the index, so a foreign staged
path cannot be swept in at all. The recoveries use `git reset --soft`, which touches neither the
index nor the tree, and `--mixed` now appears in the plan only as the thing not to use.

Verified rather than argued. A fixture first *made* the mistake ── a bare `git commit` with two
foreign paths staged, which produced a preserving commit holding `docs/TODO.md`, `stray.txt` and
`their_file.txt` ── and then ran the recovery exactly as the plan writes it. Afterwards `HEAD~1`
held `docs/TODO.md` alone, `HEAD` held the two Targets, `P3-PRESCOPE-OK` and `P3-SCOPE-OK` both
printed, and both foreign paths were still staged and still in the tree. An earlier fixture
established the constraint that shaped the fix: `git commit -- <path>` refuses a path git does not
yet track, so `docs/TODO.jsonl` is added first and `docs/TODO.md`, already tracked, never is.

**Nothing held the route's existing commands** (assumption-2, attacker-1). The phase's own name is
"prove nothing else moved" and deleting one of the four original commands satisfied every token.
`P5-KEPT-OK` now requires all four as exact whole lines (`scripts/check.py:15-20`).

**"Each exactly once" was unasserted** (assumption-1, citation-1). Two invocations of one checker
under different arguments are two different lines, so `P5-NODUP-OK` could not see them and
`P5-WIRED-OK` still found the right one. `P5-ONCE-OK` requires each new checker's script name on
exactly one `CHECK ` line.

Findings per round: 37, 27, 17, 10, 6, 7, 4, 9. The two rises both followed a round in which this
session wrote new prose into the plan rather than deleting a branch from it.

Phase line counts: 86 / 76 / 181 / 191 / 123.

## Round 9

```
seats-rounds doc-roles-3-1ad09732 round 9: 3 findings (coldread=0, assumption=1, attacker=0, citation=2), 3 folded — NOT ZERO. DO NOT STOP
```

Three findings, three distinct defects, all folded. coldread and attacker returned nothing; the
two that did both landed on Phase 3's recovery prose, which round 8 had rewritten.

**The bare amend** (`citation`, Phase 3, "When it does not work"). Round 8 moved both of this
phase's commits to the pathspec form precisely so a shared index could not leak into them, and
left the stale-text re-do on `git commit --amend --no-edit`, which commits the whole index. The
same defect round 8 fixed, surviving one branch further down the same section. Folded at the same
place as the cause: the amend now carries its pathspec, and the paragraph says why it is not
optional. Fixture with a foreign path staged throughout: `git commit --amend --no-edit --
docs/TODO.md` took the fresh text, touched only `docs/TODO.md`, kept its subject, and left the
foreign path staged. The instruction to re-stage the file went with it — a pathspec commit stages
nothing, which is already what this phase says about its first commit.

**The restored file that is never removed again** (`citation`, Phase 3, `P3-PRESCOPE-OK`
recovery). `git checkout "$P" -- docs/TODO.md` puts the preserved text back so the preserving
commit can be remade, and nothing took it back out before the converting commit. Measured: the
remade converting commit then touched `docs/TODO.jsonl` alone and `docs/TODO.md` was still in
`HEAD`'s tree, so `P3-MD-GONE` failed and the recovery left the phase exactly as broken as
before. The delete is now its own named step between the two remakes, with the reason stated —
`git commit -- <paths>` takes each path's working-tree state, so a file that is present is
committed as present. Re-measured after the fix: the converting commit touches
`docs/TODO.jsonl docs/TODO.md`, the Markdown file is gone from tree and index, and the foreign
path is still staged.

**The unterminated script-name pattern** (`assumption`, Phase 5, `P5-ONCE-OK`). `grep -c "^CHECK
.*scripts/$s\.py"` matches any line that merely begins that way, so a route carrying
`CHECK <py> scripts/check_todo.py.bak docs/TODO.jsonl` counted two invocations of `check_todo`
and failed the token on a line that runs a different command. Terminated the pattern:
`grep -cE "^CHECK .*scripts/$s\.py( |\$)"`. On the same synthetic route each of the three now
counts 1. The escaped dollar inside double quotes is the portable spelling; checked under zsh,
`sh` and bash.

`phases.py check` → `phases=5 problems=0`. All five validation blocks pass `sh -n`. Phase line
counts: 86 / 76 / 188 / 191 / 122.

Findings per round: 37, 27, 17, 10, 6, 7, 4, 9, 3. Round 9's three all stood on text round 8 had
written, and two of the four seats returned nothing.

## Round 10 — wave 1 converged

```
seats-rounds doc-roles-3-1ad09732 round 10: 0 findings from all 4 seats (coldread=0, assumption=0, attacker=0, citation=0) — converged
```

Nothing folded, nothing refuted, nothing declined: the round moved the draft no further, which is
the skill's convergence condition. All four seats had been in dialogue with this draft since
round 1 and were sent round 9's three dispositions plus the diff; none of them found anything on
the result.

Findings per round: 37, 27, 17, 10, 6, 7, 4, 9, 3, 0. Two rises, rounds 5 and 8, each following a
round in which this session wrote new prose into the plan rather than deleting a branch from it;
the fall after round 8 came from folding at the cause instead of at the recovery, which deleted
prose rather than adding it.

Total across the wave: 120 findings raised, all dispositioned — 118 folded, 1 refuted, 1
declined. All but those two were defects this session had put in the draft. Final shape: 5 phases,
`phases=5 problems=0`, phase line counts 86 / 76 / 188 / 191 / 122, all five validation blocks
parsing under `sh -n`.

## Round 11 — the second wave (`outside`)

```
seats-rounds doc-roles-3-1ad09732 round 11: 0 findings from all 5 seats (outside=0, coldread=carried, assumption=carried, attacker=carried, citation=carried) — converged
```

The second wave asks what the world says about what the panel found. `outside` was added with
`rounds.py add-seat` and dispatched alone: `rounds.py run` carried the four wave-1 seats
untouched, because the plan had not moved since their last read.

Its brief was all 120 findings of wave 1, concatenated, with the seat names stripped and this
session's disposition notes stripped too, so the seat judged the material rather than the source
or the answer. It was told four seats produced them over ten rounds and that none of the 120 was
a hole. It was asked to return a finding only where a live source contradicts the panel's claim,
or where the claim is right but incomplete in a way a live source shows, and to carry on each
one a fetchable URL and the exact phrase on that page — which `verify.py` fetches and judges, so
a URL that does not resolve or does not say what the seat claimed is counted refuted. Named as
highest value, in order: git's documented behaviour for `commit -- <pathspec>`,
`commit --amend -- <pathspec>`, `commit --allow-empty`, `reset --soft`/`--mixed`,
`checkout <commit> -- <path>`, `worktree add` and `show --name-only --format=`; then BSD and GNU
`grep` differences; then `sh`/`zsh` word splitting.

It returned `findings: []`.

**What that zero is worth, stated plainly.** The owner's ChatGPT app was running without a debug
port and `ask.py` refuses to quit it, so the dispatch ran on the headless managed instances
`ask.py` grows for itself (ports 9336 and 9337). Those come up on the app's default model, and
the ledger records what the picker showed: `resolved_model: chatgpt:Instant`, one invocation,
no cost and no token count — the cost of this seat, which seats SKILL.md says is on the row
rather than hidden. `ask.py` reads the model picker but has no way to set it. So this zero is a
fast non-reasoning pass over 44,000 characters, and its own ledger shows it asserted nothing:
`url_resolves: 0` of 0 assertions. It is a zero, and it is weak evidence. Re-running it on a
reasoning model needs the owner's app quit and brought up with `ask.py up`, which is the owner's
act; this session did not take it.

Findings per round: 37, 27, 17, 10, 6, 7, 4, 9, 3, 0, 0.

## Round 11b — the same seat, re-run on a reasoning model

The owner ruled 「推論モデルで再試行する」. This session quit its own managed instances
(`ask.py down` → `{"stopped": [9336, 9337]}`), the owner quit their app, `ask.py up` brought it
back on CDP port 9334, and the picker settled on `極高`. The byte-identical brief from round 11
was re-dispatched. `rounds.py` was not used for it: the plan had not moved, so `carried_seats`
would have carried all five seats and dispatched nothing, and opening a round that ran no seat
would have put a false count in the ledger. This is round 11 re-run, not round 12.

`resolved_model: chatgpt:極高`, one invocation. The seat answered with three findings.

**The harness lost them and this session recovered them by hand.** The dispatch recorded
`ok: false`, `missing required keys: findings`, and the round landed as a hole. The cause is in
the reply, not the seat: it carried raw newlines inside JSON string literals, and its third
finding carried an unescaped `"` inside one. `chatgpt.py` has `escape_raw_controls` for exactly
the first defect, but `_parse_candidates` tries `last_balanced_object` on the *unrepaired* text
before the repaired strict parse and returns at the first route that yields — so the loose route
matched the one inner `assertion` object that happened to have no raw newline, and the real
answer was discarded. Measured: `extract_payload` on the recovered reply returns keys
`type, text, scope, symbol, relation, url, …`, the ten fields of an inner assertion. The reply
itself was read back off the still-open window through `ask.py`'s own `last_assistant_text`.
The three findings below are therefore this session's reading of a reply the harness did not
parse, not a landed seat result, and they are recorded that way.

- **r11b-outside-1 — declined.** On the Phase 3 amend branch. `git commit -- <pathspec>` takes
  the named paths' *working-tree* contents, so calling the pathspec a protection is incomplete:
  a concurrent edit to `docs/TODO.md` itself is still captured. The citation verifies verbatim on
  the cited page — git-commit(1), "Make a commit by taking the updated working tree contents of
  the paths specified on the command line, disregarding any contents that have been staged for
  other paths." Declined because the plan's sentence claims only what the pathspec does do ("it
  would fold another session's staged paths"), and the concurrent-write case on that same file is
  already guarded three lines above, by re-taking `H0=$(git hash-object docs/TODO.md)` and
  comparing before the delete is staged. Accepted risk: a write landing inside the window between
  that re-take and the amend. Reopen if a measurement shows that window is reachable, or if the
  H0 guard is ever removed.

- **r11b-outside-2 — folded.** On the `P3-PRESCOPE-OK` recovery. `git checkout "$P" -- docs/TODO.md`
  writes the index entry for that path as well as the working tree, in a paragraph whose whole
  argument is about not disturbing other sessions' staged work and which rejects `--mixed` for
  that reason. The seat's needle does not appear on the git-scm.com page it cited, so as an
  assertion it would have been counted refuted; the substance verifies on two other primary
  sources — git-checkout(1) as installed here (git 2.50.1): "When the `<tree-ish>` is given,
  overwrite both the index and the working tree with the contents at the `<tree-ish>`", and
  upstream master's `Documentation/git-checkout.adoc`, which words it "Replace the specified files
  and/or directories with the version from the given commit or tree and add them to the index".
  Measured on a fixture: a blob staged for `TODO.md` beforehand was replaced by the checkout,
  while a foreign staged path was left alone. Folded as three lines naming the index write and
  its scope, so the paragraph's argument is consistent with the command it gives.

- **r11b-outside-3 — folded.** On the `P5-ROUTE-OK` worktree fallback. `git worktree add` accepts
  an existing *empty* directory, so the plan's stated reason for `mktemp -d` — "a stale worktree
  registration that `git worktree add` refuses" — named the less likely of two mechanisms. Needle
  verified verbatim in git's own test suite, `t/t2400-worktree-add.sh:22`,
  `test_expect_success '"add" an existing empty worktree' '`, whose body is
  `mkdir existing_empty && git worktree add --detach existing_empty main`. Measured here on
  git 2.50.1: an existing empty directory succeeds; a non-empty one fails `already exists`; a
  registered path whose checkout is still on disk also fails `already exists`; a registered path
  whose directory was deleted fails `is a missing but already registered worktree`. The leftover
  of an interrupted run is the third case, not the one the plan named. Folded as both mechanisms,
  plus the sentence that emptiness is not the guard.

**Correction to this file.** The Round 4 through Round 10 entries printed their per-round
sequence starting at 27, omitting round 1's 37, and the Round 10 entry gave the wave total as 83
and said none was refuted or declined. Re-derived from `rounds.json`: 37, 27, 17, 10, 6, 7, 4, 9,
3, 0 — 120 findings, 118 folded, 1 refuted (r3-attacker-1), 1 declined. Every sequence and the
total have been corrected in place.

Two folds moved the plan, so wave 1's convergence no longer covers the current text and the four
carried seats un-carry. A proper `rounds.py` round follows.

## Rounds 12-15 — the folds from 11b, re-audited

Two folds from round 11b moved the plan, so wave 1's convergence no longer covered the text and
the four carried seats un-carried. `outside` was taken off the standing seat list first: it is a
second-wave seat that reads the panel's findings and not the plan, so a plan-diff round has no
brief for it, and `rounds.py` has `add-seat` with no remove. The edit is recorded in the state's
own log with the reason and a backup at `rounds.json.bak-before-r12`; its round 11 and 11b
results stay in the ledger.

Rounds 12, 13 and 14 were one finding each, all from `citation`, all on the one paragraph the
11b fold had rewritten, and each standing on the text the previous round's remedy had added.

- **r12-citation-0 — folded.** The 11b fold said the index write "its reach is this phase's own
  Target and no other session's staged work". Target membership is not ownership of a shared
  index entry, and the fixture cited in the same sentence showed a staged blob being replaced.
  Folded at the cause, not by rewording: the recovery now opens with a pre-check before anything
  is moved, and the paragraph says the foreign work that caused the recovery is inside `$P` and
  returns with it, so what the index write can lose is a post-accident restage.
- **r13-citation-0 — folded.** The pre-check was `git diff --cached` alone, which reads the index
  only, while the checkout also writes the working-tree file. Measured on a fixture reproducing
  the accident: clean gives absent and empty; an unstaged recreation gives present and empty, and
  the checkout did overwrite it; a staged-only recreation gives absent and `docs/TODO.md`.
  Neither half sees the other's case. Folded as a two-part check.
- **r14-citation-0 — folded.** `-e` follows the link, so a dangling symlink at `docs/TODO.md`
  passed. Measured: `-e` false, `-L` true, `--cached` empty, and the checkout replaced the
  symlink with a regular file. Folded by adding `[ ! -L docs/TODO.md ]` and one sentence saying
  why.

**The shape these three made, recorded because it is the stop condition this repo already
carries.** `docs/TODO.md` holds an open item (P2, seats + grill-plan) saying that a round whose
findings all stand on text the previous round added is to be reported as a stop condition rather
than counted, and that a fold adding lines to a phase already at the cap is considered for refute
or defer first. Rounds 12-14 were exactly the first pattern, and by round 14 Phase 3 stood at 199
lines against the 200 cap, so the cheap-fold route was one line from closing: the next fold there
would have forced a split or a move to a Target. Round 15 returned zero from all four seats
before that decision had to be taken. It is recorded here because the loop reached the edge of
that condition, not because it crossed it.

Round 15: 0 findings from all 4 seats — converged.

Findings per round: 37, 27, 17, 10, 6, 7, 4, 9, 3, 0, 0, 1, 1, 1, 0. Total 123 raised across
fifteen rounds, all dispositioned: 121 folded, 1 refuted, 1 declined. Plus the three findings of
round 11b, recovered by hand from a reply the harness failed to parse and dispositioned in that
entry: 2 folded, 1 declined. Final shape: 5 phases, `phases=5 problems=0`, phase line counts
86 / 76 / 199 / 191 / 124, all five validation blocks parsing under `sh -n`.

## Owner's reading of the closed loop, 2026-09-30

Presented at convergence. The owner is reading the plan before ruling on acceptance, so this
stage stays open. Two of the three side questions were ruled on:

- The one `declined` finding (a pathspec commit does not stop a concurrent write to the named
  path) stays declined. The accepted risk and the two conditions that reopen it are unchanged.
- The `chatgpt.py` parse defect found here is raised in `docs/TODO.md` as P1, with the trigger
  `next outside seat dispatch, or the next edit to skills/seats/scripts/chatgpt.py`. It is a
  seats defect, not a defect of this plan, and no phase touches that file.

## Execution correction, 2026-09-30 — the split guard

Found while executing Phase 3, before any commit was made. Another session had already split
the item beginning ``- P2: exsource `web-chatgpt` after the smoke``, keeping a third part (the
chase-pointer half) and dropping both halves this phase names. `P3-SPLIT-OK` gated its branch on
the item's **opening words**, which survived that rewrite, and then demanded `ensure_temporary`,
which did not: measured in this tree, the opening words return 1 and `ensure_temporary` returns
0. The token could therefore not print under any correct conversion.

The plan already states the governing rule for the other three excluded items — "every token
above reads the preserved source first, so an item the source no longer held satisfies its token"
— and the split token was the one place that rule was not implemented. The defect appeared twice,
the Validation guard (line 404) and the recovery bullet's visible condition (line 442), and both
were corrected: each now keys on `ensure_temporary`, the half this phase keeps, rather than on
the opening words. One explanatory sentence was added and then trimmed twice to hold Phase 3 at
200 lines, the plan's own cap; it was 199 before and is 200 now. All five Validation blocks still
pass `sh -n` and `phases.py check` still reports `phases=5 problems=0`.

Owner's ruling, 2026-09-30, presented as three options with the measurement above: 「検査式を一行
直す」. The two alternatives — restoring the deleted half into `docs/TODO.jsonl` from `HEAD`, and
running with the token knowingly not printing — were declined by that choice. The correction
changes no design: it makes one token consistent with the rule the plan already states.
