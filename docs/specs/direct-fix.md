# direct-fix: a TODO row made from main's instruction runs the lane flow without an investigation or an Acceptance, once the owner adopts it

## Scope

### The owner's words (verbatim, round 1)

「direct-fix 小さな修正は lane と Spec を通さず、main が指示を渡すだけで書く worker が動く仕組みを、herdr-ops のコマンドとして作る。worktree を切り、worker を起動し、テストと証拠を確かめ、ブランチを出すまでを 1 つのコマンドにする。main に入れるのは私。」

### The owner's words (verbatim, round 2)

「direct-fix 修正の方向性を変更します.herdr-ops のコマンドではなく、TODO の row の route として作る。main の指示文だけで row を作り、lane と同じ流れ（worktree、writer、reviewer、外の検査、Acceptance、PR）で動かす。省くのは spec-bare-check だけ。テストは lane と同じものを走らせる。」

### The owner's words (verbatim, round 3)

「direct-fix 1 テストは全般いらない。direct-fix の row では Acceptance を走らせない。終わったかどうかは reviewer と外の検査で決める。 2 direct-fix の row も、Spec の採用は私がする。 3 指示は docs/specs/NAME.md に置いてよい。lane の流れは Spec を読むので、置き場所を分けない。書くのは main ではなくスクリプトで、spec_guard はそのまま残す。 4 小さいかどうかは人か main が主観で決める。スクリプトでは断らない。」

### The owner's words (verbatim, round 4)

「direct-fix 1 いらない。以前の row の Acceptance は direct-fix の lane では走らせない。 2 テストを書かないので、direct-fix の lane は fix: の決まりから外す。 3 指示からファイル名を拾うのはやめる。触ってよい範囲は glob で自動で決める（全部。ただし contracts/** と docs/specs/** は除く）。ファイル名のない指示も断らない。」

### The owner's words (verbatim, round 5)

「direct-fix 1 範囲は ふつうの lane と同じ外し方にそろえる。全部。ただし contracts/** と docs/specs/** と、ふつうの lane が持たないものは除く。 2 direct-fix の lane は、main の作業場所が汚れていても開く。 3 それでよい。」

### What rounds 2 to 5 withdraw

Round 5 widens round 4's exclusions. Besides `contracts/**` and
`docs/specs/**`, a direct-fix lane is also barred from what ownership
derivation never gives an ordinary lane, and from `registry.toml`, which an
ordinary lane may not change unless it owns it. Round 5 also withdraws the
halt on a dirty main checkout for a direct-fix lane. Round 5's 「それでよい」
accepts that a direct-fix lane writes no Execution notes, and that
reconciliation adds its note on main after landing.

Round 4 withdraws three things that followed from deriving the lane from
the instruction. Owned paths are no longer derived from file names in the
instruction, and an instruction naming no file is no longer refused. Earlier
rows' Acceptance no longer runs for a direct-fix lane. The `fix:` rule of
check (f) no longer applies to a direct-fix lane.

Round 3 withdraws round 2's 「Acceptance」 and 「テストは lane と同じものを走らせる」:
a direct-fix row runs no Acceptance, and no `--acceptance` is passed with
the instruction. Round 3 also withdraws "main's instruction alone" as
adoption: the row is made only when the owner adopts the Spec.

Round 2 replaces round 1's herdr-ops command. Nothing is added to
`skills/herdr-ops/`: no `direct_fix.py`, no new `NEXT` code. `spawn.py --write`
keeps refusing a writer outside a farm lane with `farm_lane_required`
(`skills/herdr-ops/scripts/_common.py`), and d-ah-20261015-132529 is unchanged,
because a direct-fix row runs in an ordinary farm lane that the controller
opens. Landing stays the owner's act, as round 1's 「main に入れるのは私」 and
the existing landing route already require.

### Now

- **A row needs a Spec, and a new Spec needs an investigation.** A row's
  fields are fixed in `scripts/todo_v3.py` (`FIELDS`, `OPTIONAL_FIELDS`:
  `session`, `hold`, `owner_words`, `owner_date`). No row has a route field.
  Every row except an `idea` row names a Spec under `docs/specs/`.
  `todo_v3.py admit` takes a Spec file that already exists in the main
  checkout. For a new, unheld row it calls `completed_investigation`, which
  refuses unless `_dev/explore/NAME/status.json` has `state` `completed`. It
  also refuses empty `--owner-words`. It then writes derived Owned paths,
  allocates the row, writes one decision unit (`actor=owner`,
  `basis=<owner words>`, `kind=spec`), commits the queue, Spec and unit
  together ("Admit PATH as ID"), and, without `--hold`, triggers
  `harness/farm/controller.py run`.
- **Only scripts write a Spec in the main checkout.**
  `harness/hooks/spec_guard.py` refuses a session's Write, Edit, MultiEdit or
  shell write onto `docs/specs/*.md` there. A write from inside Python passes,
  and that is how `investigate.py` and `admit` write a Spec. The owner's rule
  is quoted there: 「そしてspecをmainが書くことを禁止するスクリプトを用意するべきだ。」.
- **A headerless text can already become a Spec.** `execution_header` in
  `todo_v3.py` keeps a reply that has no execution headings as `## Scope`
  without paraphrase (its level-two headings demoted), adds derived
  `## Owned paths` and an `## Acceptance` taken from `--acceptance`, and keeps
  the original under `## Source text` (`docs/specs/todo-v3.md` section 2.2).
  When the text names no repository file, derivation fails and admission is
  refused.
- **The lane flow after admission.** The controller does the following for
  an admitted row:
  - It takes the first ready row of the caller's session (`todo_v3.py ready`).
  - It applies the start check: a placeholder Acceptance, or an Acceptance
    path that is missing at HEAD and not named in Scope, is escalated
    instead of started.
  - It writes and commits `contracts/L.toml` from `todo_v3.py contract`.
  - It opens the lane worktree with `harness/farm/open_lane.py`.
  - It drives `skills/herdr-ops/scripts/round.py`.

  `round.py` spawns the writer in loop round 1 and a fixing reviewer of the
  other family in every round. It then runs the read-only outside check
  (`outside_check.py`, both families), and runs the row's Acceptance through
  `todo_v3.py acceptance --row` on the same commit. On a clean exit 0 it
  queues a LANDING request. The controller then makes the receipt with
  `harness/verify/run.sh` and runs `integrate.sh --check-only`, which also
  runs the Acceptance of earlier overlapping rows. Readiness pushes
  `lane/<lane>` and opens a PR (`docs/specs/inv-pr-landing6.md` item 5). The
  owner lands with two typed commands. Reconciliation DONE runs the
  Acceptance again on main.
- **Where Acceptance is required or run today.**
  - `read_spec` in `scripts/todo_v3.py` refuses a Spec whose `## Acceptance`
    is missing or empty, or whose command fails `command_argv`.
  - The controller's `start_check` in `harness/farm/controller.py` reads the
    row's Acceptance with `acceptance_command`.
  - `contract_for` writes one `[[acceptance]]` entry, `spec-acceptance`,
    whose command is `python3 scripts/todo_v3.py acceptance --row ID`.
  - `harness/farm/contract.py` refuses a contract with an empty acceptance
    list ("a contract with nothing to pass certifies nothing"), and check (d)
    of `harness/farm/integrate.py` needs a receipt for each entry.
  - `todo_v3.py acceptance --row` first checks that the lane changed its Spec
    only in Execution notes (`notes_only_issue`), then runs the Spec command
    through `run_acceptance`.
  - `round.py`'s `judge` counts a round done only when the acceptance passed.
    A legacy row with no acceptance command already counts as passed with
    nothing run (`(0, "")`).
  - Reconciliation DONE calls `run_acceptance` again.
- **Adoption is the owner's `/adopt NAME`.** `skills/adopt/SKILL.md` runs
  `todo_v3.py admit --investigation NAME --transcript PATH`. `adoption_words`
  takes the owner's latest human `/adopt NAME` from the transcript. The CLI
  refuses `--transcript` without `--investigation`.
- **A fix commit must carry a test change.** Check (f) of `integrate.py`
  (`harness/farm/fixgate.py`) refuses a `fix:` commit that changes no file
  under the contract's `test_paths`. `contract_for` writes no `test_paths`,
  so `harness/farm/contract.py` uses its default `tests/**`,
  `**/test_*.py` and `**/*_test.py`.
- **Earlier rows' Acceptance runs in four places.**
  `earlier_acceptance` in `harness/farm/integrate.py` selects the
  Acceptance entries of rows landed after the lane's base that changed the
  same files. Its callers are:
  - `integrate.sh --check-only`, which the controller's landing preparation
    and its `recheck` of a landing lane run;
  - the local landing (`land_once`);
  - the PR candidate (`pr_candidate`);
  - the rejoin round of `skills/herdr-ops/scripts/round.py`, whose
    `rejoin_acceptance` records them, and whose `acceptance` stage runs them
    after the row's own command.

  A failing earlier entry, like a merge conflict, makes
  `--check-only` exit 5. The controller then sends the lane back with
  `--rejoin-main`.
- **Only forbidden paths refuse a change.** `check_scope` in
  `harness/farm/scope.py` refuses only a path matching `forbidden_paths`;
  owned paths no longer limit a lane (owner, 2026-10-29, quoted there).
  `contract_for` writes `owned_paths` as the Spec's Owned paths plus the
  Spec itself, adding `docs/failures/f-*.md` when not already matched. It
  writes `forbidden_paths` as `contracts/**`, plus `registry.toml` unless an
  owned glob matches it. A migrated v2 Spec already owns `**`
  (`migration_spec`). `check_open` in `harness/farm/spec.py` refuses to open
  a lane whose contract's `owned_paths`, `forbidden_paths` or acceptance
  differ from what `contract_for` generates.
- **What an ordinary lane never owns.** `ownership_excluded` in
  `scripts/todo_v3.py` keeps out of every derived ownership list a path under
  `docs/decisions/`, `contracts/` or `_dev/plan/`, a path inside a directory
  named `archive`, `archives` or `_archive` (compared in lower case), and
  `docs/TODO.jsonl` and `docs/TODO.done.jsonl`. Globs in
  `harness/farm/scope.py` match case-sensitively and support `[...]`
  classes.
- **A dirty owned file in main halts the lane's opening.** Check (b) of
  `harness/farm/collision_check.py` halts `open_lane.py` when a file shown by
  `git status --porcelain --untracked-files=all` in the main checkout matches
  the new lane's owned paths. Overlap with another open lane only warns.
- **The Spec bare check is not built yet.** `docs/specs/spec-bare-check.md`
  (row `t-ah-20261107-163346`, open) adds a bare check to `/investigate`
  rounds and makes `completed_investigation` refuse a round whose `bare` is
  `failed`. Today `completed_investigation` checks only `state`.
- **What happened without a route.** `docs/failures/f-ah-20261107-173530.md`
  records the failure. The session spawned a worker without `--write` in a
  separate worktree to get round `farm_lane_required`. That worker wrote and
  committed `d5381a505`, and the owner merged it to main.

### Finished behaviour

1. **The route.** A row may carry the optional field `route` with the single
   value `"direct-fix"`. `todo_v3.py` adds it to `OPTIONAL_FIELDS`.
   Validation refuses any other value, and refuses `route` on an `idea` row.
   A row without `route` behaves exactly as now.
2. **A direct-fix Spec.** A Spec is a direct-fix Spec when its first line is
   `# direct-fix NAME` and NAME is its file stem. `read_spec` requires a
   nonempty `## Scope` for it and refuses it if it has an `## Acceptance`
   heading. Its `## Owned paths` must be exactly the one bullet `` - `**` ``
   (round 4: 「全部」), and any other list is refused. Every other Spec
   keeps the three required headings. Validation refuses a row whose `route`
   is `direct-fix` while its Spec is not a direct-fix Spec, and the reverse.
3. **Writing the Spec from main's instruction.** Add the command
   `python3 scripts/todo_v3.py direct-fix --name NAME --instruction FILE
   [--root PATH]`. FILE holds main's instruction text. The command:
   - refuses when `docs/specs/NAME.md` already exists or a row already names
     it, and refuses an empty instruction;
   - reads no file names from the instruction and runs no ownership
     derivation. An instruction naming no repository file is accepted
     (round 4: 「指示からファイル名を拾うのはやめる」 and
     「ファイル名のない指示も断らない」);
   - refuses nothing for being too large: no limit on file count or paths
     (round 3: 「スクリプトでは断らない」);
   - writes `docs/specs/NAME.md` from inside Python. It holds the title line
     `# direct-fix NAME`, then `## Scope` with the instruction as
     `reply_scope` keeps a headerless reply (its level-two headings demoted,
     no paraphrase), then `## Owned paths` with the single bullet
     `` - `**` ``, then `## Source text` with the instruction byte for byte.
     It has no Acceptance;
   - makes no row, no decision unit and no commit. It prints the Spec path
     and states that the row is made when the owner types `/adopt NAME`.

   The Spec is written by the script, not by a session tool, so
   `harness/hooks/spec_guard.py` is unchanged and still refuses a
   hand-written Spec (round 3: 「spec_guard はそのまま残す」).
4. **The owner's adoption makes the row.** Add `--direct-fix NAME` to
   `todo_v3.py admit`. `skills/adopt/SKILL.md` runs
   `python3 scripts/todo_v3.py admit --direct-fix NAME --adopt-args TEXT`,
   TEXT being the arguments of the owner's `/adopt` as typed, when
   the owner's `/adopt NAME` names a direct-fix Spec rather than an
   investigation. With `--direct-fix NAME`, `admit`:
   - takes `docs/specs/NAME.md`, and refuses unless it is a direct-fix Spec;
   - refuses `--investigation`, `--acceptance` and `--row`;
   - calls no `completed_investigation`;
   - takes `/adopt TEXT` as the admission decision's basis, and refuses when
     TEXT's first word is not NAME; no tool reads a transcript to check that
     the owner typed it (docs/specs/discard-words.md item 6);
   - runs no ownership derivation and no hand-written-bullet check, and
     leaves the Owned paths `` - `**` `` as they are;
   - otherwise admits as for any new row: an id is allocated and the row is
     published with `route: "direct-fix"` and `session`. One decision unit records
     `actor=owner`, `basis=<the /adopt words>` and `kind=spec`. Queue, Spec
     and unit are committed in one commit, with the subject
     "Admit docs/specs/NAME.md as ID (direct-fix)". The controller is
     triggered unless `--hold` is given;
   - restores everything on any refusal or failure, as `admit` does now.

   Readmitting an admitted direct-fix row derives nothing: its Owned paths
   stay `` - `**` ``, and no Acceptance is added.
5. **The lane flow with no Acceptance.** A direct-fix row goes through
   the same lane steps as any row: the contract, the `open_lane.py`
   worktree, the writer, the fixing reviewer, both outside checks in
   `skills/herdr-ops/scripts/round.py`, the LANDING request, the PR, the
   owner's two landing commands and reconciliation. Its Acceptance is never
   run, because it has none. Whether the row is finished is decided by the
   reviewer and the outside checks (round 3: 「終わったかどうかは reviewer と外の検査で決める」):
   - the controller's `start_check` returns no failure for a direct-fix row
     and reads no Acceptance;
   - `contract_for` writes the same single `spec-acceptance` entry as for any
     row. So `harness/farm/contract.py`, the receipt that
     `harness/verify/run.sh` makes and check (d) of
     `harness/farm/integrate.py` do not change;
   - for a direct-fix row, `contract_for` writes `forbidden_paths` as exactly
     these globs, in this order (round 5: 「ただし contracts/** と
     docs/specs/** と、ふつうの lane が持たないものは除く」):
     `contracts/**`, `docs/specs/**`, `docs/decisions/**`, `_dev/plan/**`,
     `docs/TODO.jsonl`, `docs/TODO.done.jsonl`, `registry.toml`,
     `**/[Aa][Rr][Cc][Hh][Ii][Vv][Ee]/**`,
     `**/[Aa][Rr][Cc][Hh][Ii][Vv][Ee][Ss]/**` and
     `**/_[Aa][Rr][Cc][Hh][Ii][Vv][Ee]/**`. The archive globs are written
     with two-case classes because `ownership_excluded` compares those
     directory names in lower case and farm globs are case-sensitive.
     `owned_paths` is computed as for any row, so it is `**` and the Spec
     path. Check (c) of `integrate.py` therefore refuses any change to a path
     these globs match, including the lane's own Spec and its Execution notes;
   - a direct-fix lane writes no Execution notes. Reconciliation still writes
     its note (round 5: 「それでよい」), now as a field of the row's state
     record in the lane's record commit on its PR, before the merge, and
     nothing is committed on main after landing
     (`docs/specs/local-main-pr-only.md` items 4 and 6);
   - `open_lane.py` runs no check (b) for a lane whose contract binds a
     direct-fix row, so no dirty or untracked file in the main checkout halts
     its opening (round 5: 「direct-fix の lane は、main の作業場所が汚れていても開く」).
     Checks (a), (c) and (d), the registry and `--independent-of` checks and
     the base check still run for it. For a lane of any other row, check (b)
     halts as now;
   - `earlier_acceptance` selects no entry when the lane's contract binds a
     direct-fix row (round 4: 「以前の row の Acceptance は direct-fix の lane
     では走らせない」). So `--check-only`, the local landing, the PR
     candidate and a rejoin round run no earlier row's Acceptance for it. A
     merge conflict with main still exits 5 and sends the lane back with
     `--rejoin-main`, as now;
   - `gather_issues` in `integrate.py` skips check (f) when the lane's
     contract binds a direct-fix row (round 4: 「direct-fix の lane は fix:
     の決まりから外す」). Checks (a) to (e) still apply.
     `harness/farm/fixgate.py` does not change;
   - a later lane of another row that changes files a direct-fix lane
     changed still selects that lane's `spec-acceptance` entry as an earlier
     entry. That entry runs `todo_v3.py acceptance --row ID` for the
     direct-fix row, which runs no command and exits 0;
   - for a direct-fix row, `todo_v3.py acceptance --row ID` still runs the
     notes-only check. It runs no Spec command, prints
     `ID: direct-fix row; no Acceptance` and exits 0. `run_acceptance` skips
     the command of each direct-fix row it is given, and runs the
     Acceptance of a carried next step that is not direct-fix, as now;
   - the round is done, as `judge` decides now, when the reviewer leaves no
     open item, both families' outside checks found nothing on the judged
     commit, and the worktree is clean. `round.py` needs no change for this;
   - reconciliation DONE runs no Acceptance for a direct-fix row;
   - `worker_brief` for a direct-fix row says that the row has no
     Acceptance and needs no test (round 3: 「テストは全般いらない」), and
     that the fixing reviewer and the outside checks judge completion. It
     also says that no path matched by the lane's `forbidden_paths` may be
     changed, Execution notes included. It does not tell the worker to run
     Acceptance or to write Execution notes.
6. **No investigation, so no bare check.** A direct-fix row is admitted with
   no investigation. So no `/investigate` round and no Spec bare check of
   `docs/specs/spec-bare-check.md` ever runs for it, and no `status.json`
   is read for it.
7. **Unchanged.** `admit` without `--direct-fix` keeps every refusal it has
   now. For a row without `route`, `contract_for`, `earlier_acceptance`,
   check (f) and ownership derivation behave as now. `idea` rows,
   `spawn.py`, `farm_lane_required`, `harness/hooks/spec_guard.py`,
   `harness/farm/integrate.sh`, `harness/farm/fixgate.py`,
   `harness/farm/scope.py` and the owner's landing commands do not change.
8. **Documentation.**
   - `docs/specs/todo-v3.md` section 3.2 lists `route` in the row field
     table. Section 3.9 names `todo_v3.py direct-fix` followed by the
     owner's `/adopt NAME` as the way a row is made from main's instruction
     without an investigation.
   - `docs/specs/spec-writing.md` states that a direct-fix Spec has Scope,
     the fixed Owned paths `` - `**` `` that no derivation writes, and no
     Acceptance.
   - `skills/adopt/SKILL.md` gives the `--direct-fix` command.
9. Create `tests/test_todo_direct_fix.py`, recorded in `tests/EVIDENCE.jsonl`
   as the repository's test rule requires. In a clone with no hooks, as
   `tests/test_todo_idea.py` makes one, it shows:
   - `direct-fix` writes `docs/specs/NAME.md` with the title
     `# direct-fix NAME`, the instruction in Scope and Source text, Owned
     paths `` - `**` `` and no Acceptance. It makes no row, unit or commit;
   - an existing Spec and an empty instruction are each refused, with
     `docs/specs/` unchanged. An instruction naming no repository file, and
     one naming many files, are both accepted, and both get Owned paths
     `` - `**` ``;
   - `admit --direct-fix NAME --adopt-args NAME` works with no `_dev/explore/NAME/status.json`. It keeps the Owned
     paths `` - `**` `` and commits queue, Spec and an `actor=owner` unit in
     one commit. The row has `route` `direct-fix` and status `open`;
   - `admit --direct-fix` is refused with `--adopt-args` not starting with
     NAME, for a Spec that is not a direct-fix Spec, and with `--acceptance`. Each
     refusal leaves the queue, the Spec and `docs/decisions/units/`
     unchanged;
   - `validate` refuses `route` with another value, `route` on an `idea` row,
     a mismatch between `route` and the Spec kind, an `## Acceptance`
     in a direct-fix Spec, and a direct-fix Spec whose Owned paths are not
     exactly `` - `**` ``;
   - for a direct-fix row, `acceptance --row` exits 0 without running any
     command, still refuses a Spec edit outside Execution notes, and
     `brief --row` asks the worker neither to run Acceptance nor to write
     Execution notes;
   - `contract --row` writes the single `spec-acceptance` entry and exactly
     the ten `forbidden_paths` of item 5, and `harness/farm/contract.py` loads
     it. With those globs, `check_scope` refuses `docs/TODO.jsonl`,
     `docs/decisions/units/x.json`, `_dev/plan/x.md`, `registry.toml` and
     `docs/Archive/x.md`, and passes `scripts/x.py`;
   - in a repository with a landed overlapping row, `earlier_acceptance`
     returns no entry for a direct-fix lane and the entries as now for an
     ordinary lane;
   - a direct-fix lane whose `fix:` commit changes no test file has no (f)
     issue in `gather_issues`, while an ordinary lane still has one;
   - `open_lane.py` opens a direct-fix lane while `scripts/x.py` is
     modified and `notes.txt` is untracked in main, and still halts an
     ordinary lane that owns a dirty file;
   - `admit` of a new unheld Spec without `--investigation` or
     `--direct-fix` is still refused.

## Owned paths

- `.gitignore`
- `README.md`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage4-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-120320.md`
- `docs/failures/f-ah-20261005-153841.md`
- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-145435.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132722.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261021-194815.md`
- `docs/failures/f-ah-20261023-010012.md`
- `docs/failures/f-ah-20261023-012150.md`
- `docs/failures/f-ah-20261023-012151.md`
- `docs/failures/f-ah-20261023-020448.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-035125.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-015334.md`
- `docs/failures/f-ah-20261024-032428.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261024-150249.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193839.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-184744.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-021734.md`
- `docs/failures/f-ah-20261026-030330.md`
- `docs/failures/f-ah-20261026-030544.md`
- `docs/failures/f-ah-20261026-033534.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-125736.md`
- `docs/failures/f-ah-20261026-130034.md`
- `docs/failures/f-ah-20261026-130149.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-150752.md`
- `docs/failures/f-ah-20261026-200529.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-030049.md`
- `docs/failures/f-ah-20261027-031836.md`
- `docs/failures/f-ah-20261027-180736.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-020241.md`
- `docs/failures/f-ah-20261028-025721.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-031544.md`
- `docs/failures/f-ah-20261028-031622.md`
- `docs/failures/f-ah-20261028-031940.md`
- `docs/failures/f-ah-20261028-033905.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261028-194516.md`
- `docs/failures/f-ah-20261028-205112.md`
- `docs/failures/f-ah-20261028-205649.md`
- `docs/failures/f-ah-20261028-222449.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261029-150830.md`
- `docs/failures/f-ah-20261030-040950.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261103-231805.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-003132.md`
- `docs/failures/f-ah-20261104-154927.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/failures/f-ah-20261104-183223.md`
- `docs/failures/f-ah-20261104-184845.md`
- `docs/failures/f-ah-20261104-200327.md`
- `docs/failures/f-ah-20261104-203317.md`
- `docs/failures/f-ah-20261104-204419.md`
- `docs/failures/f-ah-20261105-125945.md`
- `docs/failures/f-ah-20261105-135632.md`
- `docs/failures/f-ah-20261105-142423.md`
- `docs/failures/f-ah-20261105-150445.md`
- `docs/failures/f-ah-20261105-190804.md`
- `docs/failures/f-ah-20261105-201323.md`
- `docs/failures/f-ah-20261106-011112.md`
- `docs/failures/f-ah-20261106-011152.md`
- `docs/failures/f-ah-20261106-011251.md`
- `docs/failures/f-ah-20261106-182753.md`
- `docs/failures/f-ah-20261106-183115.md`
- `docs/failures/f-ah-20261107-023547.md`
- `docs/failures/f-ah-20261107-033653.md`
- `docs/failures/f-ah-20261107-162041.md`
- `docs/failures/f-ah-20261107-162233.md`
- `docs/failures/f-ah-20261107-164040.md`
- `docs/failures/f-ah-20261107-164310.md`
- `docs/failures/f-ah-20261107-170353.md`
- `docs/failures/f-ah-20261107-170449.md`
- `docs/failures/f-ah-20261107-170912.md`
- `docs/failures/f-ah-20261107-173530.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-uncertain-after-click.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-review-roles.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-commands.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261001-233739.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261014-163314.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-122804.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/t-ah-20261017-032330.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/attest.py`
- `harness/farm/close_lane.py`
- `harness/farm/collision_check.py`
- `harness/farm/contract.py`
- `harness/farm/controller.py`
- `harness/farm/fixgate.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/receipts.py`
- `harness/farm/registry.py`
- `harness/farm/scope.py`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/faults.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/absorbed-agency-agents.md`
- `harness/hooks/exec_guard.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `harness/verify/run.sh`
- `registry.toml`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/harnessctl.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/seams.py`
- `scripts/setup_repo.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/contract-0.9.0.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_run_state.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_delegation.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/measure.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/pin_check.py`
- `skills/herdr-ops/scripts/review_summary.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/opencode-ops/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_evidence_guards.py`
- `tests/test_failure_guards.py`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_skillctl.py`
- `tests/test_todo_direct_fix.py`
- `tests/test_todo_idea.py`

## Acceptance

`python3 -m pytest -q -p no:cacheprovider tests/test_todo_direct_fix.py`
