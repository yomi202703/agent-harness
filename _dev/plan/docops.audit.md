# docops audit trail

Plan: `_dev/plan/docops.md`. Rounds ledger (primary source for the raw findings
and dispositions): `~/.claude/seats-rounds/docops-ca3876d1/`.
Seats: `coldread`, `assumption`, `attacker`, `citation`. Runtime: `codex`
(`SEATS_DEFAULT_RUNTIME`). Briefs:
`<scratchpad>/docops-briefs/{coldread,assumption,attacker,citation}.md`.

## Before the seats: input gate and frame doubt

`gate.py` passed with 0 live questions. Reaching that took one rewrite of
`done_criteria`: `slots.py set` refused the value with

```
unverified proper nouns … .claude/settings.json, report/knowledge.md,
AGENTS.md, settings.json, decisions_gate.py, sources.md, knowledge.md
```

so it was recorded with `set --ask`, which bred q32–q38 (one per unsaid name).
Each was resolved by citing the owner's own tracked file that names the thing —
for example q34 by the owner's global `CLAUDE.md`, which names 「the repository
root `AGENTS.md`」 as the always-loaded knowledge role. No name entered the frame
on this session's authority.

`frame_doubt.py diff` returned non-zero. Eight names diverged; seven of them
carry no information, because the seat's own result recorded `looked_at: []` —
it reconstructed the frame without opening a file, so every file name in the
live table is necessarily live-only. The one substantive divergence was scope:
the seat reconstructed the round as continuing until all eight repos are
migrated, where the live table completes at one. That went to the owner as a
single hypothesis and was confirmed (`said #8`): this round finishes when
MSprimary is done, and the other seven are only read at, by the read-only sweep
in Phase 6. `frame_doubt.py` has no `dispose` subcommand, so this paragraph and
`said #8` are the disposition.

## Self-audit before the seats

Three real gaps, all fixed before the first dispatch:

- **done_criteria (6) had no check.** The item asks that every applicable item of
  the global `md`'s repository tree be present, and no phase observed it. Fixed
  by adding `skills/docops/scripts/check_tree.py` to Phase 2 — a separate
  program from `check_repo.py`, reporting each tree item `present` / `absent` /
  `not-required` — and running it in Phase 5's Validation.
- **Phase 1's decision unit was unvalidated.** The phase writes a unit and never
  checked it. `python3 scripts/check_decision_records.py` added to its
  Validation.
- **Phase 3 ran a test absent from its Targets.** `tests/test_pre_commit_gate.py`
  is not modified by the phase but must keep passing, so it is now listed there
  as `keep:` rather than appearing only inside a command.

Two shape checks that passed: `phases.py check` → `phases=6 problems=0`; every
phase under the 200-line cap (52 / 75 / 65 / 72 / 94 / 61). The placeholder scan
found nothing. The pipeline-into-grep scan (self-audit item 5) found one hit,
in the Global Constraints sentence that states the rule — not in a Validation.

## Round 1

```
seats-rounds docops-ca3876d1 round 1: 37 findings (coldread=9, assumption=9,
attacker=10, citation=9), 37 folded
```

Every one was true. Nothing was refuted, and nothing went to the owner: the two
places a design choice appeared — where MSprimary's commit gate should be wired,
and whether the two retired scripts move or die — each had only one option that
survives the frame, so neither is a split for the owner to settle.

The five that changed the plan's shape rather than its wording:

- **The commit gate never reached MSprimary at all** (`r1-coldread-1`,
  `r1-assumption-0`, `r1-citation-4`, `r1-citation-5`). The plan's route was to
  teach `skills/leak-check/hooks/pre-commit` to chain to a repo-local hook, because
  MSprimary's `core.hooksPath` names that hook. Reading the config in every repo
  showed MSprimary points at it by **absolute path into agent-harness**, not
  repo-relative as the plan's table said, and that MSprimary has neither
  `scripts/git-hooks/` nor `.git/hooks/pre-commit` — so nothing repo-local runs
  there and done_criteria (2) had no implementation. Phase 3 now repoints
  MSprimary's local `core.hooksPath` at the dispatcher, whose step 1 is the same
  leak-check hook it runs today, so its present behaviour is preserved and the new
  step 3 is the gate. The old value goes into the phase's receipt before the write,
  because this is the one part of the plan git cannot revert.
- **The chain the plan proposed was an infinite loop** (`r1-assumption-2`).
  `scripts/git-hooks/pre-commit` line 52 is `sh "$leak_hook" || exit 1` with
  `$leak_hook` resolved to `$top/skills/leak-check/hooks/pre-commit`, so chaining
  that hook back to `<top>/scripts/git-hooks/pre-commit` makes agent-harness's own
  commit gate call itself without bound. The change is dropped entirely and the
  hook is now a `keep:` target.
- **Phase 1's acceptance baseline was unobservable** (`r1-assumption-8`,
  `r1-attacker-0`, `r1-citation-3`). `check_always_loaded.py` line 111 `continue`s
  after recording a file-size violation — the comment says the size check runs
  before decoding on purpose — so `report/knowledge.md` at 35,086 bytes emits one
  size violation and **no** pointer diagnostics. The plan expected a pointer count
  from that file. Acceptance moved to `report/owner-rulings.md` (21,243 bytes,
  under the cap): 35 pointer violations today, 21 after the grammar lands, asserted
  by a command.
- **The two retired scripts cannot move** (`r1-coldread-0`, `r1-coldread-6`,
  `r1-assumption-6`). `decisions_index.py:18` is
  `ROOT = Path(__file__).resolve().parents[2]` with `report/` literals at 19–20, and
  `decisions_gate.py` imports from it at lines 83 and 173, so the pair cannot be
  split or relocated. Both belong to the role being retired and the prose ledger
  they serve is frozen, so Phase 5 deletes them and the retirement unit records it.
  This also dissolved the ordering hazard `r1-coldread-6` named: Phase 5 now
  removes the `.claude/settings.json` hook entry **before** deleting the executable
  it points at, stated in that order, so no `Edit|Write` in MSprimary breaks
  mid-phase.
- **Every count in the plan was already stale** (`r1-attacker-3`,
  `r1-citation-6`). The draft asserted `UNITS 58 RELATIONS 16`. Re-measured 40
  minutes later the same directories held 67 units and 21 relation records, 14 of
  the units created that day, and the `report/` reference inventory had moved from
  22 files to 39. A lossless migration would have failed the check. Phase 4 now
  records the ledger listing before the move and diffs it against the listing after
  — conservation, not a number — and a new Global Constraint forbids asserting any
  count this plan measured.

Two mechanical defects in the Validation blocks, both of the kind that passes
while the thing it checks is broken:

- `xargs -a` (`r1-attacker-7`). BSD `xargs` answers `xargs: invalid option -- a`
  and exits 1, and the following `test ! -s` turned that failure into a pass —
  the exact masking the Global Constraints already forbade one line above. Replaced
  with `grep -l ... $(cat file)`, and the constraint now names BSD `xargs` and
  `grep -E` explicitly.
- Directory bleed (`r1-attacker-8`). Phase 5 left the shell in MSprimary and Phase
  6's first command was a bare `unittest` for a module in agent-harness. Every
  Validation block in all six phases now opens with its own `cd`, and a Global
  Constraint states the rule.

Four criteria were described but unobserved, and each gained a command:
done_criteria (4) the `decisions_gate` entry (`r1-coldread-3`), done_criteria (3)
the two trigger lines and the retirement unit (`r1-coldread-2`), done_criteria (1)
that `report/` is gone rather than copied (`r1-attacker-4`, `r1-attacker-5`), and
done_criteria (5) that each fleet run names its own repository's path
(`r1-coldread-4`, `r1-attacker-9`). The last also turned the deliberate violation
into two captured receipt files instead of a terminal reading.

One finding asked the plan to do **less**, and it was right (`r1-coldread-8`): the
draft required a `docs/TODO.jsonl` row for the lost 2-gram rediscovery guard. No
frame sentence asks for that work, and a queue row asserts future work this round
is not authorised to commit to. The accepted loss stays in the Phase 5 decision
unit with the two conditions that reopen it, which is where a decision belongs.

The remaining nine were corrections of wording, citation or declared interface:
`--no-staged-only` undeclared on the wrapper (`r1-assumption-1`); the
`.env.example` expectation printed for a reader rather than asserted
(`r1-attacker-2`); `check_tree.py`'s conditional-item semantics contradicting what
Phase 5 consumed from them (`r1-coldread-5`, `r1-assumption-5`, `r1-attacker-6`);
the skip rule written per run instead of per check (`r1-assumption-4`); Phase 5's
Interfaces not declaring its Phase 2 dependency (`r1-assumption-7`); the frozen
ledger's 222 headings of which 221 are dated (`r1-citation-1`); the rika-chan TODO
row cited as 11 instead of 2 (`r1-citation-0`); `owner-rulings.md` claimed to
exceed `FILE_CAP` when it is 21,243 against a 32,768 cap (`r1-citation-7`); and
`build_bpmn.py`'s inventory given as 7 `knowledge.md` references when it is 5, of
11 `report/` occurrences that are 10 evidence pointers plus one metadata string
(`r1-citation-8`).

`r1-citation-7` deserves its own line, because it was a false rationale for a
settled decision rather than a wrong number. The plan justified splitting
`owner-rulings.md` by the byte cap. It is under that cap. The real reason is the
owner's word (`said #9`) plus the file's own line 3 declaring itself always-loaded
material, and the fact that merging both split files into a 4,384-byte `AGENTS.md`
would put 60,713 bytes in a file read every session. The decision did not change;
the sentence that carried it did.

## Round 2

```
seats-rounds docops-ca3876d1 round 2: 20 findings (coldread=4, assumption=3,
attacker=10, citation=3), 20 folded
```

Again all true, again none refuted. Round 2's value is that it audited the **fixes**,
and half of what it found was round 1's fold done badly — which is the argument for
keeping the same seats rather than replacing them.

Two findings replaced a design with a simpler one:

- **Only three repos carry a local `core.hooksPath`** (`r2-citation-1`,
  `r2-citation-2`). Round 1's table said five were local and `xlsx-jsf` unset.
  Reading `config --local --get` and `config --get` separately in all nine repos:
  the local override exists only in `agent-harness`, `MSprimary` and `TDF`; the
  other six — `exsource-shelf`, `ivy`, `lab_akatsuki_pipeline`, `trawl`, `vault`,
  `xlsx-jsf` — inherit `~/harness/agent-harness/scripts/git-hooks-global` from
  `--global`. So the dispatcher is already the machine's default and MSprimary is
  one of two repos opting out of it. Phase 3 became a **removal**,
  `git config --local --unset core.hooksPath`, instead of a rewrite: no second copy
  of the path is stored to drift. That also dissolved the representation trap the
  same seat named — `git config` returns the tilde unexpanded, so a comparison
  against `$HOME/…` would have failed against a correctly configured repo. The
  Validation now compares the effective value against `config --global --get`.
- **The `docs/reference/` fallback contradicted its own check** (`r2-coldread-2`,
  `r2-assumption-2`, `r2-attacker-5`). Phase 5 offered flat
  `docs/reference-knowledge.md` names if `docs/reference/` collided, and the new
  Validation asserted the trigger lines name `docs/reference/` — so taking the
  documented fallback would fail the check it was offered as a way around. It was
  also unnecessary: MSprimary has no `docs/` at all until Phase 4 creates it. The
  alternative is removed rather than the check weakened.

One finding was a blocker nothing else had noticed:

- **MSprimary's `.gitignore` is allow-list, and `scripts/` and `tests/` are
  ignored** (`r2-coldread-1`). Line 10 is `/*`, and
  `git check-ignore -v scripts/repoint_decisions.py docs/TODO.jsonl tests/x.py`
  reports all three ignored by `.gitignore:10:/*`. The plan changed only line 24's
  `!/report/` to `!/docs/`, so every file Phase 4 and Phase 5 create under
  `scripts/` or `tests/` would have been unstageable. The `.gitignore` edit is now
  the first action of Phase 4, before any file is created, and adds `!/scripts/` and
  `!/tests/`. A fallback says to add the missing `!/<dir>/` line rather than reach
  for `git add -f`, which stages one file and leaves the next broken.

The rest were round 1's folds, wrong:

- **I replaced hard-coded numbers with differently hard-coded numbers**
  (`r2-attacker-0`, `r2-attacker-1`, `r2-attacker-2`, `r2-assumption-1`). Round 1
  removed `UNITS 58 RELATIONS 16` and then pinned `21` pointer violations, `2` live
  diagnostics and `['.env.example']` — every one of them measured in a live tree
  that other sessions edit. And the last was already false: agent-harness has no
  `data/` either, which the plan declares unconditional. The fix is the rule
  grill-plan already states and I had not applied: an exact expected value is
  asserted against a `tempfile` fixture in a test module; a live run asserts only a
  property. Phases 1 and 2 now pin nothing measured live.
- **Shell was still doing the judging** (`r2-attacker-7`, `r2-attacker-6`).
  Replacing `xargs -a` with `grep -l … $(cat list) > hits; test ! -s hits` changed
  the spelling of the defect, not the defect: that form still passes when `grep`
  cannot read its input, because an empty output file and a failed run look
  identical from outside. And `test "$(wc -l < f)" = "1"` fails on BSD `wc`, which
  prints `       1`. Phase 2 gained a Target — `skills/docops/scripts/verify_migration.py`,
  with its own test module — that takes `--absent`, `--no-literal` with `--scope`
  and `--json-valid` and raises on a git failure; Phases 4 and 5 call it instead of
  writing shell.
- **The conservation check could not pass a correct migration** (`r2-attacker-4`,
  `r2-attacker-3`). `report/decisions.md` and `report/decisions-index.md` sit
  *outside* `report/decisions/` and move *into* `docs/decisions/`, so the symmetric
  `diff` would fail on success; and `git ls-files … | sed | sort > f` reports
  `sort`'s status, which the seat reproduced as exit 0 with an empty file after git
  failed. It is now one program using `subprocess.run(check=True)`, comparing
  directionally with exactly those two files as the permitted additions.
- **The receipts proved nothing** (`r2-coldread-3`, `r2-attacker-9`). Round 1
  captured both commits' output and never their exit status, so a cleared commit
  that failed for an unrelated reason printed something and passed `test -s`. Each
  attempt now writes output *and* exit status, and the assertion is
  `int(refused-rc) != 0`, `AGENTS.md` in the refused output, `int(cleared-rc) == 0`.
- **The fleet check sampled instead of asserting** (`r2-attacker-8`). Seven parsed
  path/status pairs said nothing about tracebacks or foreign roots. The sweep is now
  `skills/docops/scripts/sweep_fleet.py`, recording argv, exit, stdout and stderr
  per repo into one JSON and asserting nothing itself; Phase 6 asserts all three
  properties over all seven rows, plus that at least one row carries a diagnostic so
  the prefix property is exercised.
- **Phase 6's fallback still carried the pre-fold rule** (`r2-coldread-0`,
  `r2-assumption-0`), contradicting Phase 2's revised per-check contract. It now
  says check 1 alone is skipped when `AGENTS.md` is absent.

One count correction: `r2-citation-0` found that one of the 21 dated bullets in
`owner-rulings.md` already carries `（→decisions 2026-08-28 …）`, which Phase 1's
form 3 accepts, so the residue is **20**. Both phases say 20 now, and
`repoint_decisions.py` is specified to skip a bullet already carrying an accepted
form — but the number is no longer asserted anywhere, which is the point.

## Round 3

12 findings (coldread 3, assumption 3, attacker 4, citation 2), landed
2026-09-30T12:12:02Z in `r3/`. All 12 verified against primary sources before any
fold; none was refutable; all 12 `folded`. The 12 name 6 distinct defects, and 4 of
the 6 are defects in my own round-2 folds — the same pattern round 2 showed for
round 1, at half the volume: 37 → 20 → 12.

**The scope-group collapse** (`r3-coldread-0`, `r3-assumption-1`, `r3-attacker-1`).
The worst finding of the audit so far. `verify_migration.py` was declared with
`--no-literal <string> --scope <pathspec>…` and Phase 5 calls it with two groups,
the second of which names a single *positive* pathspec. Nothing in the contract said
how repetitions bind, and git's pathspec semantics make the permissive reading
catastrophic. Measured in MSprimary:

    git grep -l -F 'report/' -- ':!:_dev/plan' ':!:_dev/archive'            → 32 files
    …the same, plus '.claude/settings.json'                                 →  1 file

So a program accumulating scopes globally would inspect one file, exit 0, and
certify done_criteria (1) with 32 tracked files still naming `report/`. Folded as a
contract in Phase 2's Interfaces: each `--no-literal` opens an independent group,
every `--scope` binds to the group preceding it, a `--scope` with no preceding
`--no-literal` exits 2, and each group runs its own `git grep`. The 32-vs-1
measurement is written into the plan as the reason the sentence exists.
`tests/test_docops_verify_migration.py` gains the fixture that fails under global
accumulation, and Phase 5's Consumes records that its first Validation line is
correct only under group independence.

**The vacuous pointer assertion** (`r3-attacker-0`, `r3-citation-1`). Reproduced
exactly, against the unmodified checker:

    python3 scripts/check_always_loaded.py \
      --decisions-root ~/Projects/MSprimary/report/decisions \
      ~/Projects/MSprimary/report/owner-rulings.md
    → exit 1, 35 violation lines, and the assertion's regex for all three accepted
      pointer forms matches 0 of them

The assertion passed before a single line of the new grammar had been written. The
cause is structural: the diagnostic is `bullet first 40 characters '…' has 0
decision unit pointers` (`_preview`, line 129), and a pointer sits at the *end* of a
bullet, so the no-false-positive property was asserted against a string in which the
pointer cannot appear. Folded by making the output decidable rather than by
re-implementing the grammar inside the Validation: `check_always_loaded.py` gains
`--json`, printing `violations[]` of `{path, rule, bullet}` with the whole bullet.
The stderr messages are untouched, so `scripts/check.py`,
`scripts/git-hooks/pre-commit` and the three decision units naming this script read
what they read today; `check_doc_script_gate.py`'s `ScriptRule` over this file
forbids the cap numbers in the *documents*, not a flag in the script. The Validation
now also asserts that some reported bullet exceeds 40 characters, so a future
truncation of that field fails the check instead of quietly restoring the vacuum.

**The fleet assertion judged the wrong things** (`r3-coldread-1`, `r3-attacker-3`).
It read only `stdout`, so a foreign-root diagnostic on `stderr` passed it, and its
closing `any(...)` let six of seven rows go unobserved. The frame settles it:
done_criteria (5) reads 「7件すべてが crash せず exit 0/1/2 を返してその repo 自身の
path を名指す」 — every one of the seven, not one of them. Folded structurally: the
judging becomes `sweep_fleet.py --check <json> --expect-rows <n>`, a second mode of a
Target with its own tests, judging both streams and requiring every row to name its
own root. That is reachable for all seven only because `check_repo.py` takes on a new
producer obligation — it names the root it inspected on the first line of stdout on
*every* run, passing, skipped or failing — so a clean repo satisfies the criterion
rather than making it unreachable. `--expect-rows` is given on the command line
rather than counted from the file, so a sweep that recorded fewer repos than it was
handed cannot pass. This removed the longest inline assertion in the plan, which is
also the one two seats attacked.

**The fallback asked for an action Phase 3 no longer performs** (`r3-coldread-2`,
`r3-assumption-2`). My round-2 fold changed Phase 3 to `git config --local --unset
core.hooksPath`, and Phase 6's "When it does not work" still told the executor to
check that `config --local core.hooksPath` "reads the dispatcher, which is Phase 3's
one config write". With the override gone, `--local --get` exits non-zero. Rewritten
to assert that `--local --get` *fails*, that `config --get` equals `config --global
--get`, and that the opt-in condition exists — plus the explicit instruction that
re-adding a local value is not the repair, because a second copy of the dispatcher
path is the drift Phase 3 removed.

**The tilde inside a comma-separated argument** (`r3-attacker-2`). A `~` expands only
at the start of a word, so `--repos ~/a,~/b` expands the first and leaves the six
after each comma literal; `sweep_fleet.py` would report seven repositories it could
not find. Folded twice: the sweep line passes one quoted `$HOME`-based argument, and
a Global Constraint states the rule beside the other BSD shell traps so no later
Validation reintroduces it.

**The stale count in Rejected alternatives** (`r3-citation-0`). Re-measured with the
checker's own `_bullets`: `report/owner-rulings.md` has 51 bullets, 35 with no unit
id, 14 carrying `続N`, residue 21 — of which **one already carries an accepted
form-3 pointer** (`（→decisions 2026-08-28 PoC再開・ow…）`) and 20 carry a bare date;
none lacks a date entirely. So 20 are the mechanical rewrite, not 21. Phase 1's
Acceptance already said 20 and even flagged the earlier draft's error; only the
Rejected alternatives entry still said 21 and called all 21 mechanical. Corrected
there, with the already-pointered bullet named.

**The undeclared sweep schema** (`r3-assumption-0`). Phase 6 renders
`_dev/plan/docops-fleet-observations.md` from the sweep's JSON, so `--check` is not
its only reader and the schema is a real interface. Phase 2's Target now declares it
verbatim, one row per `--repos` entry in the order given.

After the folds: 915 lines, `phases=6 problems=0`, phases 95 / 157 / 109 / 113 / 164
/ 106 — all under the 200-line cap. Nine inline `python3 -c` bodies (one fewer than
round 2: Phase 6's longest became a program call), all parsed with `ast.parse`.
Placeholder scan: none.

## Round 4

3 findings (coldread=0, assumption=1, attacker=2, citation=0). Trajectory
37 → 20 → 12 → 3. coldread and citation both returned nothing: coverage against
the slot table and the quoted sources are settled. All 3 landed on two lines of
Phase 2, and **both defects were in round 3's folds** — the third round running
to the same pattern, at a quarter of the volume.

### The root-line obligation swallowed JSON mode

Round 3 added, to close the fleet criterion, that **every** run of
`check_repo.py` names the root it inspected on the first line of stdout. Written
unconditional, it covers `--json` — and this phase's own Validation runs
`json.load` over `check_repo.py --json` and `check_tree.py --json`. Reproduced
2026-09-30:

    json.load over "<root>\n{\"checks\": []}"
      -> JSONDecodeError: Expecting value: line 1 column 1 (char 0)

So the fold that made done_criteria (5) reachable made the phase that declares
it unrunnable. Folded: the first-line obligation is scoped to human mode, which
is the only mode Phase 6's sweep runs (`--root <path> --no-staged-only`), so the
criterion is still decided where it was; under `--json` the root is the object's
`root` key and no bare line is printed, stated for both programs. Two further
defects in the same Validation fell out of reading it again: `2>&1` merged
stderr into the file the next line parsed, which turned any diagnostic into a
`JSONDecodeError` and hid which of the two had happened, and nothing asserted
the `root` key at all. Both fixed.

### The sweep's line rule was negative, and agent-harness is not a row

Round 3 wrote `--check` to reject a line naming a path under **any other row's
root**. agent-harness is not one of the seven rows — and it is the tree the
three checks are invoked from, so the path a wrong implementation actually leaks
is `<agent-harness>/AGENTS.md`. A rule quantified over the seven rows cannot see
it: the row passes, and done_criteria (5) is certified over a sweep that never
looked at the foreign repo. The block one above it already stated the positive
thing — "every diagnostic line begins with the path inside `<root>`, never a
path inside agent-harness" — and the judging program simply did not enforce what
the contract said.

Folded positively: the row's first stdout line is its own root, and every
remaining non-empty line of either stream begins with a path under that same
root, with the reason recorded so it is not rewritten negatively later. Phase 6
restated the negative rule in prose; that was rewritten to match rather than
left contradicting Phase 2. A third fixture case goes into
`tests/test_docops_sweep_fleet.py` for the root-belonging-to-no-row case.

The positive rule created one collision, caught in the same pass: the
all-three-skipped notice is a line too, so it now begins with `<root>` like
every other line.

Plan after round 4: 940 lines, `phases=6 problems=0`, phases
95 / 180 / 109 / 113 / 164 / 108. Nine inline `python3 -c` bodies, all parsed
with `ast.parse`. Placeholder scan: none. Phase 2 at 180 is the one to watch —
one more fold of that size there is the split trigger, not a longer phase.

## Round 5

0 findings from all four seats (coldread=0, assumption=0, attacker=0,
citation=0) — converged. `rounds.py count` exits 0.

Wave 1 closed at 72 findings over four rounds, **every one folded**: 0 refuted,
0 declined, 0 escalated to the owner. That ratio is worth naming rather than
celebrating. The skill's own measurement across 17 loops is 96% folded, so a
panel being right is the normal case — but 100% is also the shape a shared wrong
premise leaves, because a premise the panel and the drafter hold in common is
one neither of them attacks. Wave 2 exists for exactly that, and it is the only
reason this loop does not end here.

Four rounds' arithmetic of where the findings came from: round 2 found that half
of round 1's folds were defective, round 3 that four of round 2's six were, and
round 4 that both of round 3's were. **Every round after the first spent most of
its budget on the previous round's repairs.** That is the argument for keeping a
generation in dialogue rather than seating fresh readers: a new reader does not
look at what the last one made the drafter write.

## Wave 2: outside

One seat, `outside`, runtime `chatgpt` (`chatgpt:最新/max`), material = all 72
wave-1 findings concatenated with the seat names stripped, four seats named as
their source, zero holes declared. It is the one doubt the panel cannot check:
whether the world agrees with what they found. Home-directory paths were
stripped before sending — the seat is withheld the tree and has `web` only, so
an absolute path buys it nothing and leaves the machine for no reason.

Result: **13 findings, all confirmations, zero contradictions.** `ok outside`,
no holes, `refuted 0`, `decid 1.00`, `unverifiable 0`. Nothing folded, because a
confirmation of a finding already folded asks for no change: it says the defect
was real, which is a verdict on the fold and not a new demand.

What the world confirmed, by plan premise:

| premise the plan rests on | source |
|---|---|
| BSD/macOS `xargs` has no `-a` | Apple `shell_cmds/xargs/xargs.c` |
| zsh `PIPE_FAIL` is off by default, so a pipeline reports its rightmost element | zsh Options |
| a semicolon list returns the last command's status, so a trailing `test` masks an earlier failure | POSIX Shell Command Language |
| `test -s` is a nonzero-size predicate only, and asserts nothing about the previous exit status | Bash Conditional Expressions |
| `grep` takes the slash in `docs/reference/` literally, so a hyphenated fallback path cannot match it | GNU grep manual |
| Apple's `wc` pads the line count to width 7, so a one-line count is not string-equal to `1` | Apple `text_cmds/wc/wc.c` |
| `git config` canonicalizes nothing without `--type`; `--type=path` is what expands a leading tilde | git-config |
| zsh expands a tilde only at the start of a word, so later tildes in one comma-separated argument stay literal | zsh Expansion |
| `json.load` requires one valid JSON document, so a root line ahead of the object fails | Python json |

**The limit of that verification, stated rather than glossed.** `url_resolves`
takes an optional `text` needle, and the seat omitted it on all 13 rows, which
the brief permitted. So `verify.py` established that all 13 URLs resolve — not
that each page carries the sentence claimed. The mapping from URL to premise in
the table above is this session's reading of the significance fields, not a
machine's. A later session that wants the stronger form re-runs the wave
demanding a single-word needle per row.

**Three holes before that result, and the diagnosis that was wrong twice.** The
first two dispatches failed as `missing required keys: findings`, and both times
the fix was written against that message: first the wrapper, then the newline
rule. Both were wrong about the cause. `chatgpt.py:250` prints
`json.dumps(payload)` in that error, and `payload` is what
`last_balanced_object()` returned after the reply failed to parse — not the raw
reply. `_decode_error`'s own docstring names the same trap from an earlier run
(r43): "the fallback returned the last finding on its own — reported as
`missing required keys: findings` over a reply whose findings array was right
there." The column arithmetic said so too: the reported `col 160` matched
neither the wrapper-present (121) nor the wrapper-absent (107) prefix.

The cause was found only by capturing a raw reply — `ask.py` directly, stdout to
a file — which parsed cleanly under the launcher's own `escape` repair into 8
findings with the wrapper and `looked_at` intact. Every needle carried a newline
copied from a documentation page's line wrap (`"static\n const char *optstr"`),
twice in the same place. The fix that worked was not a better instruction but a
narrower field: `text` must be ONE word, no spaces, which cannot carry a line
break or a stray quote. **The lesson is the one this audit kept teaching about
the plan: two rounds were spent repairing a diagnosis made from a summary
instead of from the primary source.**
