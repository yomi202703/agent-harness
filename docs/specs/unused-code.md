# unused-code

## Scope

The `deadcode` skill is retired. Unused code is looked for by the fixing
reviewer of each lane round, the agent that reads the lane's whole change and
fixes it before the lane's PR opens. The scan that hands that reviewer
candidates stays and becomes part of the harness.

### The owner's words

- 2026-12-01: 「deadcodeに関してはskillを廃止しどっかで検出するみたいなideaにしておこうか。常設、というかどっかで.」
- 2026-12-04: 「deadcodeのskillを廃止するってのは１つ確実にあるんですが。skillではなく,
  agentharnessのデフォルト機能にしてたとえばpre pr時にざっと検査するみたいな.」 (items 1 and 2)
- 2026-12-04: 「頼むことがないし、あと誤検知も多いし使いづらいから結局agent使いまくって総当たりする方が確実でもある」
  (item 3)
- 2026-12-04: 「1a 2a」: 1a keeps the scan in the lane review as an aid to the
  agent's own search (item 2), and 2a removes the unused code M3 and M4 name
  (items 6 and 7).
- 2026-12-04, asked whether the reviewer's brief says that a detector did not
  run: 「a」, it does (item 8).

### What is there today

- M1: since 2026-11-14 (bfd94665b, `docs/specs/code-audit.md`)
  `harness/workers/scripts/deliver.py --reviewer` calls `branch_candidates` in
  `harness/workers/scripts/_common.py`. It loads
  `skills/deadcode/scripts/deadcode.py`, scans the base and the branch, each
  whole, and `candidates_text` writes into the reviewer's brief the candidates
  the branch has and the base has not. `REVIEW_RULE` in the same file asks the
  reviewer for code nothing reaches, whether or not the scan names it.
- M2: of seven commits after 2026-11-15 whose messages say they remove unused
  code, the scan named nothing the commit removed in five, one constant in
  one, and 19 places in 482c9dc33, which deletes 261 lines a removed feature
  had left (measured 2026-12-04 by scanning each commit and its parent).
- M3: 15 imports nothing uses, in `tests/test_harnessctl.py`,
  `tests/test_skill_lifecycle.py`, `tests/test_status_view.py` and
  `tests/test_supervisor_whoami.py`: every F401 that
  `ruff check --isolated --select F401 tests` reports (2026-12-04).
- M4: five files under `skills/xlsx-router/converter/src/` that no file
  imports: `utils/clamp.ts`, `handler/charts/ooTypes.ts`,
  `handler/charts/types/seriesEx/Series.ts`,
  `handler/charts/types/seriesEx/index.ts` and
  `handler/drawings/readShapeStyle.ts`. With them and the lines of item 7
  removed in a clone, the converter's typecheck, build and `npm test` passed
  and Knip reported no unused file (2026-12-04).
- M5: run on 2026-12-04, `branch_candidates` returns 216 candidates for base
  ebc78ad02 and branch ad97ff7d0, from Vulture, deadcode, Knip and the
  literal-reference finder, and 19 for base 482c9dc33 and branch
  482c9dc33^, its parent, from Vulture, deadcode and Ruff. Between them every
  detector names some.
- M6: a detector that is not installed or fails adds no candidates and stops
  nothing, and the brief does not say so. On 2026-12-04 no detector was missing
  or failed on the main checkouts of agent-harness, MSprimary, TDF,
  sonylife/demo and ivy; Knip had no `package.json` to read in MSprimary, TDF
  and sonylife/demo.

### The finished behaviour

1. `skills/deadcode/` holds no tracked file. `SKILL.md`, `reference/`, `_dev/`
   and `scripts/script_ownership.json` are removed, and no file or link stands
   at the old path for a caller of it. `registry.toml` has no
   `[skills.deadcode]` table and `SPEC_SKILLS` in
   `scripts/non_grill_inventory.py` does not name `deadcode`.
2. The scan is `harness/workers/scripts/unused_code.py`, and
   `branch_candidates` uses it there. The move changes neither which detectors
   run, with which options, nor which candidates `branch_candidates` finds for
   two commits: in the lane, the old and the new code find the same candidates
   for both pairs of M5. `candidates_text` names the new path. When the scan is
   made, that a Git failure in it refuses the delivery with
   `deadcode_scan_failed`, and what `REVIEW_RULE` asks, do not change.
3. `harness/workers/scripts/unused_code.py` holds only what
   the reviewer's brief needs (items 2 and 8). The command line of `deadcode.py`, with its
   `scan`, `baseline`, `verify` and `report` commands, is removed with the code
   only it reaches, the coverage report and the choice of units and of a
   confidence threshold among it.
4. `README.md`, whose commands switch the `deadcode` skill off and on, names in
   that place a skill that is still registered. No other `.md` file outside
   `docs/specs/`, `_dev/` and `skills/deadcode/` describes the skill. The lines
   in `README.md`, `harness/global/reference/HARNESS.md`,
   `harness/config/Brewfile` and `scripts/harnessctl.py` that install or look
   for `vulture`, `deadcode`, `ruff` and `knip` stay, because the scan runs
   these tools.
5. A decision unit, actor owner, records that the skill and its commands are
   retired and that the lane review is the one place unused code is looked for,
   with the designs under `### Alternatives considered` as rejected.
6. The imports of M3 are removed.
7. The files of M4 are removed, with the commented-out lines that name them: the
   import and the two calls of `readShapeStyle` in
   `handler/drawings/readGraphicContent.ts`, and the export of
   `./seriesEx/index.ts` in `handler/charts/types/index.ts`.
8. When a detector is not installed or fails on the base or on the branch, the
   reviewer's brief names it after the candidates or `none`, with the commit,
   base or branch, it did not run on and the reason the scan has for it. The
   review goes on with the candidates of the others. A detector that has no file
   to read is not named.

The installed links `~/.claude/skills/deadcode` and `~/.agents/skills/deadcode`
are removed by the `scripts/harnessctl.py install` that `follow_remote` in
`harness/farm/integrate.py` runs when the main checkout follows main after the
merge, as for every skill that leaves `registry.toml`.

The common check runs no lane review, so the comparison of item 2 is what shows
that the scan still works after the move. In use, each reviewer's brief shows
whether the scan worked: it holds the candidates or `none`, and the detectors
that did not run (item 8).

### Alternatives considered

- A check in `scripts/check.py` that fails on unused code: outside
  `skills/xlsx-router/`, the candidates added between 2026-11-15 and 2026-12-04
  were all in use (functions called by a built name, pytest fixtures, attributes
  a library reads, a module imported without its suffix), so it would need a
  list of exemptions.
- A periodic scan of the whole tree: someone would read nearly the same false
  candidates each time.
- No scan, the reviewer's own search alone: what a large removal leaves, as in
  482c9dc33 (M2), is easier to miss.
- The scan kept as a command run by hand: the owner does not ask for one.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing. What the Spec rests on is not an
  example: a real path, observed output, the owner's words, the id of a record.

## Non-goals

- No check on the route of `scripts/check.py` looks for unused code, and
  nothing scans a repository periodically.
- A change that reaches main without a lane is not scanned.
- The other candidates a scan of the whole tree names today, among them the
  converter's exports used only in their own file and its development
  dependencies, are left as they are.

## Execution notes

- The scan keeps `--version` out: it only filled the removed report's version
  field. A detector with no file to read is skipped before its installation is
  looked at, so a missing tool with nothing to read is not named.
- A detector that did not run on the base gives no candidates that rest on it
  alone (item 8, "the candidates of the others"). The code before this change
  listed such a detector's findings on the branch as added, M6 notwithstanding
  (f-ah-20261204-130432).
- M5 compared on 2026-12-04: old and new `branch_candidates` give the same 216
  and 19 candidates (path, line, symbol, unit, detectors, level, first evidence
  line) in the same order, with every detector run.
- Converter, in a copy with item 7's removals: `npm ci`, typecheck, build,
  `npm test`, lint and `knip --include files` pass.
- Decision unit: d-ah-20261204-130433.
- After landing, `skills/xlsx-router/scripts/setup_converter.sh` has to run on a
  checkout with a built converter: the edited sources are newer than its bundle,
  which `xlsx_artifact.sh` refuses.
