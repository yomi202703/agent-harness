# Failure records live in one JSON file, each with a status

## Scope

### The owner's words (verbatim)

- 2026-10-29: 「失敗の記録（docs/failures）を md ではなく、JSON 1枚に構造的に記録するようにしたい。各 failure には status を設ける。ただの記録なのか、スクリプトで強制されて2度と起こらないものなのかを区別できるようにする。」
- 2026-10-29, answering whether the file is one JSON document or one line per
  record like `docs/TODO.jsonl`: 「todo.jsonのような感じ。」
- 2026-10-29, answering whether only a check or test counts as enforced:
  「はいテスト必須です。もし無理な可能性があるかもしれませんが、それはまあ問題が出た時に対応しましょう.」
- 2026-10-29, answering whether an enforced record can go back to recorded:
  「なるほど。それは確かにそうだ。戻る仕組みは必要かもしれませんね。ただそれはテストを消してはいけないという意味ではなく、テストが消えたのならこの問題が再現している可能性があるため再度確認しろ、という忠告をするべきですね。なので記録のみに戻すで十分だ。」
- 2026-10-29, answering whether other repositories are migrated: 「まずはagentharnessのみ」
- 2026-10-29, answering whether lane agents may append records: 「足す.」
- 2026-11-03, answering whether a missing check blocks until the record is set
  back, whether the file is `docs/failures/failures.jsonl`, and whether the
  non-test checks migrate as recorded: 「1 A。enforced の記録が指すものが消えたら、記録が recorded に戻されるまで check_failure_records.py を失敗にする。2 todo と同じで OK。3 enforced は、二度とその失敗が起こらないことを保証する仕組みがあればよく、止めるスクリプトでもよい。ただし「できる」ではなく、実際に試して防いだという記録が必須で、それがなければ recorded にする。その記録は「試した」と「防いだ」の 2 項目に分ける。まとめると、AI が一度に両方を書いてしまう可能性があるため。」
  This replaces the 2026-10-29 「テスト必須」: a stopping script also counts,
  and the trial record is required.
- 2026-11-03, answering whether `tried` and `prevented` are separated by
  commit order or by writer, what they contain, and whether the migration
  tries the nine reviewed checks: 「1 別の書き手にする。prevented は、仕組みを実際に走らせたスクリプトだけが書けるようにする。人や AI が prevented を直接書くことはできない。 2 tried は実行したコマンドとその時のコミット、prevented はスクリプトが記録した終了コードと出力。自由な文章にはしない。 3 移行では 9 件も recorded のまま移し、試すのは後の作業(failure-auto-resolve など)に任せる。」
  This replaces the separation by commit order: the two fields are separated
  by who writes them.
- 2026-11-03, defining the mechanisms and answering whether the exit code or
  the output decides prevented, how strictly a hand-written prevented is
  refused, and where the trial runs: 「enforced にする仕組みは 2 種類とする。1 つは、起こりかけたら止めるもの(フックやガードのスクリプト)。もう 1 つは、そもそも起こらないようにするもの(作りを直してテストで確かめる)。policy や env で対応したものは機械で証明できないので recorded のまま。 mutation テストのような、テスト全般の強さの確認は要らない。failure は見つけたら防ぐの繰り返しなので、その失敗を実際にもう一度起こして止まったという 1 件ごとの証明で足りる。 仕組みが失敗を止めたときは「protected <failure の id>」を出す。agent が理由を知りたければ、その id の記録を読むように促す。 止めるものは、tried で失敗の操作を実際に行い、仕組みが止めて protected <id> を出したら prevented になる。 起こらなくするものは、直す前のコミットで失敗が再現すること、失敗を防ぐテストを作ったこと、直した後のコミットでテストが通って protected <id> を出したこと、で prevented になる。 質問 1 は、終了コードではなく出力に protected <id> が出たかで判定する。 質問 2 は、try_failure.py が出力の protected <id> を確かめて書く方式でよい。check_failure_records.py は、check のファイルにその id が書かれていることも確かめる。 質問 3 は、tried.commit のきれいな checkout で走らせる。」
  This replaces the 2026-10-29 「テスト必須」 and the 2026-11-03 「止めるスクリプトでもよい」
  with the two kinds below, and decides prevented by the output, not the exit
  code.
- 2026-11-03, answering how a `fix` failure is shown to reproduce before the
  fix, who outputs `protected <id>`, and whether its wording is fixed: 「質問 1 は前者。tried.before のきれいな checkout に check のテストファイルだけを持ち込んで走らせ、protected <id> を出さずに失敗すれば再現したとみなす。直す前は赤、直した後は緑を同じテストで示す。再現用のコマンドを別に書かせると AI が書くものが増えるのでしない。直す前に無い部品を読み込んで落ちる場合も再現とみなしてよい。 質問 2 はテスト自身が出す。失敗が止まったことを確かめた場所で出す。try_failure.py が出すと証明にならないので出さない。 質問 3 は文言を固定する。「protected <id>: read docs/failures/failures.jsonl id <id> for the reason」の 1 つの形にする。」
- 2026-11-03, handing over an outside review of this Spec: 「Spec を外部(ChatGPT)に検証させたら以下の指摘が出た。全部を自分で検証し、当たっているものは直して Spec を組み直してほしい。外れているものは理由を書く。Spec 以上の機能は足さない。」
  The review's points, checked against the code: a hand-written `prevented`
  passed the validator; `tried.command` could print the marker without
  running the mechanism; a record holding `tried` before its trial fitted
  neither status; a Claude Code hook does not fire in a checkout, since it
  reads the tool call on stdin from Claude Code; pytest hides a passing
  test's output; two appends at the file's end conflict in a merge; the
  Acceptance did not compare the carried-over records, run `scripts/check.py`
  or check tracking, documents and collection; the marker was matched as a
  substring; nobody was named to remove `prevented`; the order of the two
  commits and the exit codes were not checked; and a mechanism whose stopping
  logic was removed while its file kept the id stayed `enforced`. All of these
  hold and are answered below. That a test or hook can confirm nothing and
  still print the marker also holds, and stays outside this work under the
  owner's 2026-11-03 ruling that one proof per failure is enough (Non-goals).
- 2026-11-03, answering whether re-running trials in the staged-change guard
  and on each validator run is an acceptable cost, and whether a guard that
  detects a repository state becomes `enforced` as a `fix` with a test:
  「質問 1 はそのコストを受け入れる。「手書きできない」は取り下げない。重くならないよう、fix の tried.command は <check>::<テスト名> でテストを 1 本に絞る形だけにする。 質問 2 はそれでよい。リポジトリの状態を見るガードは、テスト付きの fix として enforced にする。」
  This replaces the earlier allowance of a `fix` command naming the whole
  test file.
- 2026-11-03, answering whether a `<check>::<Class>::<test>` or a
  parametrized test still counts as one test: 「pytest が収集するテストケース(test item)を 1 件に制限する。」
  One test means one collected test item, not one written function.
- 2026-11-03, after admission refused the Acceptance: 「採用(admit)が「Acceptance cannot chain, pipe, redirect or background commands」で拒否された。Acceptance を spec-writing.md どおり実行可能なコマンド 1 本にしてほしい。中身の判定は変えない。」
  The Acceptance is one `python3 -c` invocation that runs `scripts/check.py`,
  the pytest file and `scripts/todo_v3.py validate` in the same order,
  stopping at the first that fails, and then makes the same checks as before.
- Earlier investigation `inv-failure-status` (2026-10-29): 「今はまだlane上のagentも書き込めるようにするべきではないか？と思っている.appendonlyで.　加えてそのようにきちんと実装するのであればmdではなくjsonの構造化が必須だ.TODO.jsonと同じ感じかな。」

### Now

- Each failure is its own markdown file `docs/failures/f-ah-YYYYMMDD-HHMMSS.md`
  holding the fields id, premise, source, broke, decision and provenance;
  221 such files exist at commit `574023176fc70f07a62f6b77aa27068439d834d7`. `scripts/new_decision.py failure` creates one file per
  record with O_EXCL, and `scripts/check_failure_records.py` validates the
  markdown form and refuses a staged change that rewrites or deletes a
  committed record. The same two scripts serve every repository that files
  failures, through `--root` and the working directory.
- A record carries no status. Whether a failure became a check is recorded
  only as a `reviewed` event (`became=check=<path>`, `policy=`, `env=` or
  `open`) in the hub log `docs/failures/collected.jsonl`, which holds such
  events for 10 of the 221 records: nine name a check path (three of them a
  test file, six a script such as `scripts/check_leak_wiring.py` or
  `harness/hooks/git_gate.py`) and one is `open`. No event or record states
  that the check was run against the failure and stopped it. Guards in
  `tests/test_failure_guards.py` cite the failure ids they close only in
  comments. No hook, guard or test prints `protected <id>` when it stops a
  failure; `harness/hooks/git_gate.py` prints `blocked [<reason>]`.
  `scripts/try_failure.py` does not exist.
- A Claude Code hook such as `harness/hooks/git_gate.py` runs only when Claude
  Code passes it a tool call as JSON on stdin; it blocks by printing its
  reason to stderr and exiting 2. Running a command in a checkout does not
  fire it. pytest shows a passing test's printed output only when run with
  `-s`.
- Lane work reaches `main` through `harness/farm/integrate.py`, which merges
  with `git merge-tree --write-tree` and refuses a merge that conflicts.
  `.gitattributes` sets no merge driver, so two branches that each add a line
  at the end of the same file conflict.
- `skills/leak-check/scripts/collect.py collect` reads a repository's
  committed `docs/failures/*.md`, agent-harness included.
- Lane contracts refuse only `forbidden_paths` (`harness/farm/scope.py`), and
  the issued contracts do not forbid `docs/failures/`. Lane sessions are not
  told that they may file failures.
- Spec `docs/specs/failure-auto-resolve.md` (t-ah-20261029-161110) builds on
  the status defined here.

### Finished

The storage this section names is superseded by
`docs/specs/local-main-pr-only.md` item 2, which this Spec follows: every
failure record is one file, never rewritten, under `docs/failures/`. Where
this section says `docs/failures/failures.jsonl`, a failure's six original
fields are `records/<id>.json` and each change of its `status`, `check`,
`tried` and `prevented` is a new file under `status/` naming the failure
(its current status is the newest one, `recorded` when it has none); where
it says `relations.jsonl`, each link is a file under `links/`; where it says
`collected.jsonl`, each collection event is a file under `events/`. A
"line appended" or "set back" there is a new file. The tools recognise this
storage by its directories; the protection marker line is unchanged.

1. agent-harness's failure records are stored in one tracked file,
   `docs/failures/failures.jsonl`, one JSON object per line with unique ids,
   in the manner of `docs/TODO.jsonl`. Lines are not required to be in id
   order, since records appended in parallel on different branches meet in
   either order (item 8). No `docs/failures/f-*.md` remains in agent-harness.
   Create `docs/failures/failures.jsonl`.
2. Each record is one JSON object with the fields id, premise, source, broke,
   decision, provenance and status. The six existing fields keep their
   current meaning and validation rules, including the refusal of cause, fix,
   severity, owner and lesson. Every existing record is carried over with its
   id and the five other field values unchanged.
3. `status` is one of two values:
   - `recorded`: the failure is only recorded.
   - `enforced`: a mechanism keeps the same failure from happening again, and
     that one failure was actually caused again and stopped. The record then
     carries three more fields: `check`, a non-empty string naming the
     repository-relative path of the tracked file of that mechanism, which
     exists and contains the record's id; `tried`, written by a person or an
     agent; and `prevented`, written by `scripts/try_failure.py`.
     Neither `tried` nor `prevented` holds free text. A record that lacks
     `prevented` is `recorded`, however capable its check is.
   - A `recorded` record never carries `prevented`. It may carry `check` and
     `tried`, in the shapes below, while its trial has not been run or has
     not succeeded; its `check` file is then not required to exist.
   - The mechanism is one of two kinds, named by `tried.kind`. In both,
     `tried.command` is a JSON array of strings run as argv without a shell,
     so the marker can only come from running the `check` file:
     - `stop`: a hook or guard script that stops the failure as it is about
       to happen. `tried` holds exactly `kind`; `command`, which is `python3`
       then the `check` path, optionally followed by more arguments; `input`,
       a string given on stdin (empty when the mechanism reads none); and
       `commit`, the full git commit at which it is run with the mechanism in
       place. The arguments and `input` carry the failing operation as the
       mechanism receives it; for a Claude Code hook, `input` is the tool
       call JSON that Claude Code would pass it. A mechanism that cannot be
       given the failing operation this way, such as a guard that detects a
       repository state rather than an input (for example
       `scripts/check_leak_wiring.py`), is not tried as a `stop`; it becomes
       `enforced` only as a `fix` with a test.
     - `fix`: the construction is changed so the failure cannot happen, and a
       test confirms it. `check` names that test file. `tried` holds exactly
       `kind`; `command`, which is exactly `python3 -m pytest -q -s` then one
       argument `<check>::<test name>` naming a single test, so each trial
       runs one test and a passing test's output is shown; the whole `check`
       file without `::<test name>`, or more than one test, is refused.
       The test name may pass through a class (`<check>::<Class>::<test>`)
       or carry a parametrize id (`<check>::<test>[<id>]`), but the argument
       must make pytest collect exactly one test item: in the clean checkout
       of `tried.commit`, `python3 -m pytest --collect-only -q` with that
       argument must collect one item and no more, and a name that collects
       several, such as a parametrized test without its id, or none, is
       refused before any trial run;
       `commit`, the full commit after the fix; and `before`, the full commit
       before the fix, at which the failure reproduces, an ancestor of
       `commit` other than it. No separate reproduction command is written;
       the same test shows red before the fix and green after it.
     A failure handled only by a policy line (`policy=<unit>`) or an
     environment setting (`env=<unit>`) cannot be proven by a machine and
     stays `recorded`.
   - The marker line is exactly
     `protected <id>: read docs/failures/failures.jsonl id <id> for the reason`,
     with the record's id in both places, as a whole line of the run's
     combined stdout and stderr; no other wording counts and a line that
     only contains it does not count. The mechanism itself outputs it on a
     line of its own, at the point where it has confirmed that the failure
     was stopped: the hook or guard script for `stop`, the test for `fix`.
     `scripts/try_failure.py` never outputs it itself.
   - `scripts/try_failure.py <id>` runs `tried.command`, with `tried.input` on
     stdin for a `stop`, in a clean checkout of `tried.commit`, not in the current working
     tree. For a `stop` mechanism it writes `prevented` only when the output
     holds the marker line; the exit code does not decide it. For a `fix`
     mechanism it also runs `tried.command` in a clean checkout of
     `tried.before` into which only the `check` test file from `tried.commit`
     is brought, and writes `prevented` only when that run exits non-zero
     without the marker line (a failure while importing a part that does not
     exist before the fix counts as reproducing) and the run at
     `tried.commit` exits 0 with the marker line.
     `prevented` holds exactly `exit_code`, an integer, and `output`, a
     string, of the run at `tried.commit`, and for a `fix` mechanism also
     `before`, an object holding exactly `exit_code` and `output` of the run
     at `tried.before`. The script then sets `status` to `enforced`; when the
     conditions are not met it writes nothing and exits non-zero.
   - `scripts/check_failure_records.py` refuses an `enforced` record whose
     `tried` or `prevented` does not have these shapes, whose `check` file
     does not contain the id, whose `prevented.output` lacks the marker line,
     or, for a `fix`, whose `tried.command` does not collect exactly one
     test item at `tried.commit`, whose `prevented.exit_code` is not 0, whose
     `prevented.before.exit_code` is 0, whose `prevented.before.output` holds
     the marker line, or whose `tried.before` is not an ancestor of
     `tried.commit` other than it.
   - A person or an agent cannot set `prevented` by writing it: when a
     staged change adds or changes a record's `prevented`, the staged-change
     guard of `scripts/check_failure_records.py` runs that record's trial
     again as `scripts/try_failure.py` does, writing nothing, and refuses the
     change unless the trial meets the conditions above and each run's exit
     code and marker-line presence equal those in `prevented`. A hand-written
     `prevented` therefore lands only when the trial it claims actually
     succeeds. The owner accepts the cost of these re-runs and of item 5's
     (2026-11-03); a `fix` re-run runs its one collected test item. Create
     `scripts/try_failure.py`.
4. Every carried-over record is `recorded`, since no existing record or
   `reviewed` event carries a trial and its result. This includes the nine
   records whose `reviewed` event names a check; trying those checks is left
   to later work such as `docs/specs/failure-auto-resolve.md`. A carried-over
   record becomes `enforced` only through item 3.
5. A record can return from `enforced` to `recorded`. Each run of
   `scripts/check_failure_records.py` also runs every `enforced` record's
   `tried.command` in the current working tree, with `tried.input` on stdin
   for a `stop`.
   When the file the record's `check` names no longer exists or no longer
   contains the record's id, or that run no longer outputs the marker line
   (for a `fix`, or no longer exits 0), the mechanism counts as gone even if
   its file remains: the script reports that record by id with that file and
   a warning that the failure may reproduce and must be checked again, and
   keeps failing until the record's `status` is `recorded` and its
   `prevented` is removed. Any person or agent makes that change; removing
   `prevented` and setting `status` to `recorded` is never refused, and
   `check` and `tried` may stay for a later trial. Removing a test or script
   is not itself refused.
6. In agent-harness, `scripts/new_decision.py failure` appends a new record
   with status `recorded` as one line to `docs/failures/failures.jsonl`,
   keeping the clock-allocated id, the cross-worktree id claim and the
   captured `observed=`, `git=` and `run=` provenance. A defective body still
   costs no id and writes nothing. In one worktree, `scripts/new_decision.py`
   and `scripts/try_failure.py` write the file while holding one exclusive
   lock in the repository's git common directory, and `scripts/try_failure.py`
   replaces the file whole by writing a new file and renaming it, so a filing
   during a trial, or two filings at once, never overwrites or drops another
   record. In a repository without `docs/failures/failures.jsonl` it writes
   the markdown file as now.
7. `scripts/check_failure_records.py` validates `docs/failures/failures.jsonl`:
   one JSON object per line, the fields above, unique ids, the status values
   and items 3 and 5. Its staged-change guard keeps the file append-only
   except for a record's `status`, `check`, `tried` and `prevented`, within
   the writers item 3 sets: a staged change that removes a committed record
   or changes its id, premise, source, broke, decision or provenance is
   refused. For a repository with no `failures.jsonl`, `--root` keeps
   validating the markdown form as now.
8. A lane session may file a failure from its worktree with
   `scripts/new_decision.py failure`; the record is appended there and reaches
   `main` with the lane's work. `.gitattributes` gives
   `docs/failures/failures.jsonl` the `union` merge driver, so branches that
   each appended records merge without a conflict, both through `git merge`
   and through the `git merge-tree` of `harness/farm/integrate.py`, and the
   merged file holds every record of both sides. Records appended by two
   lanes and by `main` in parallel all reach `main` with distinct ids and
   none is lost. When both sides changed the same record, the merged file
   holds two lines with that id and `scripts/check_failure_records.py`
   refuses it until one line per id remains.
   `harness/global/reference/governance-failures.md` states that lane sessions
   file failures as main sessions do.
9. `skills/leak-check/scripts/collect.py collect` reads agent-harness's
   committed records from `docs/failures/failures.jsonl`, does not collect
   again a record already collected from its markdown file only because its
   storage changed, and keeps reading `docs/failures/*.md` in other
   repositories.
10. `harness/global/reference/governance-failures.md` and the governance table
    in `harness/global/CLAUDE.md` describe agent-harness's single file and the
    two status values, the two mechanism kinds, the fixed `protected <id>`
    marker line and that the mechanism itself outputs it,
    the `tried` and `prevented` an `enforced` record needs, that
    `scripts/try_failure.py` writes `prevented` and a hand-written one is
    refused unless its trial succeeds, and how a record returns to
    `recorded`.
11. Create `tests/test_failures_json.py`. It covers items 3 to 9 in temporary
    repositories, including at least: a `stop` trial whose hook outputs the
    marker line from `input` on stdin becomes `enforced`; a `tried.command`
    that does not start with `python3` and the `check` path (or the fixed
    pytest prefix for a `fix`), such as one that only prints the marker, is
    refused; a `fix` `tried.command` naming the whole `check` file without
    `::<test name>` is refused; a `fix` `tried.command` naming a
    parametrized test that collects two items is refused, while one naming a
    single test inside a class, or one parametrize id, is accepted; a marker inside a longer line does not count; a `fix` test red
    at `tried.before` and green with the marker at `tried.commit` becomes
    `enforced`, and one green at `tried.before`, or with `tried.before` not
    an ancestor of `tried.commit`, does not; a record with `check` and
    `tried` but no `prevented` is valid as `recorded`; a hand-written
    `prevented` whose trial fails is refused by the staged-change guard; an
    `enforced` record whose stopping logic is removed while its file keeps
    the id fails until it is set back to `recorded`; two branches that each
    append a record merge through `git merge-tree` with both records kept; a
    filing made while `scripts/try_failure.py` writes keeps both changes; and
    `collect.py collect` does not collect again a record already collected
    from markdown.
12. `python3 scripts/check.py` and `python3 scripts/todo_v3.py validate` pass
    after the change.

## Non-goals

- Failure records of repositories other than agent-harness are not migrated
  (owner, 2026-10-29: 「まずはagentharnessのみ」).
- No carried-over record is tried in this work (owner, 2026-11-03: 「試すのは後の作業(failure-auto-resolve など)に任せる」).
- No check of test strength in general, such as mutation testing (owner,
  2026-11-03: 「mutation テストのような、テスト全般の強さの確認は要らない」).
  A test or hook that outputs the marker without confirming anything, or a
  test that is red before the fix only because it imports a part the fix
  adds, still passes its trial; nothing here judges what the mechanism
  checks beyond that one trial (owner, 2026-11-03: 「その失敗を実際にもう一度起こして止まったという 1 件ごとの証明で足りる」, 「直す前に無い部品を読み込んで落ちる場合も再現とみなしてよい」).
- Existing hooks, guards and tests are not changed to output `protected <id>`
  in this work, since no record is tried in it.

## Owned paths

- `.agent-harness.json`
- `.gitattributes`
- `.gitignore`
- `AGENTS.md`
- `README.md`
- `WINDOWS.md`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-015947.md`
- `docs/failures/f-ah-20261005-111717.md`
- `docs/failures/f-ah-20261005-112323.md`
- `docs/failures/f-ah-20261005-120320.md`
- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/farm/close_lane.py`
- `harness/farm/collision_check.py`
- `harness/farm/controller.py`
- `harness/farm/fixgate.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/scope.py`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/faults.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/git_gate.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/render_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks-global/pre-push`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/pre-push`
- `scripts/governance_docs.py`
- `scripts/investigate.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/render_harness.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `scripts/try_failure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/SKILL.md`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_failures_json.py`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`

Derived by `scripts/todo_v3.py admit`.

## Acceptance

`python3 -c "import json,re,subprocess,sys,tempfile,pathlib; [subprocess.run(c,check=True) for c in (['python3','-m','pytest','-q','tests/test_failures_json.py'],['python3','scripts/todo_v3.py','validate'])]; sys.path.insert(0,'scripts'); import check_failure_records as f; g=lambda *a: subprocess.run(['git',*a],capture_output=True,text=True,check=True).stdout; B='574023176fc70f07a62f6b77aa27068439d834d7'; t=pathlib.Path(tempfile.mkdtemp()); ps=[p for p in g('ls-tree','--name-only',B,'docs/failures/').split() if re.fullmatch(r'docs/failures/f-ah-[0-9-]+\.md',p)]; [(t/pathlib.Path(p).name).write_text(g('show',B+':'+p)) for p in ps]; o={q.stem:f.parse_record(q)[0].fields for q in t.iterdir()}; r=[json.loads(l) for l in open('docs/failures/failures.jsonl')]; m={x['id']:x for x in r}; M='protected %s: read docs/failures/failures.jsonl id %s for the reason'; assert len(o)==221 and len(m)==len(r) and all(i in m and all(m[i][k]==v[k] for k in f.FIELDS) and m[i]['status']=='recorded' and 'prevented' not in m[i] for i,v in o.items()); assert all(x['status'] in ('recorded','enforced') and (x['status']=='recorded')==('prevented' not in x) and (x['status']=='recorded' or (x['tried']['kind'] in ('stop','fix') and M%(x['id'],x['id']) in x['prevented']['output'].splitlines() and x['id'] in open(x['check']).read() and (x['tried']['kind']=='stop' or (len(x['tried']['command'])==6 and x['tried']['command'][:5]==['python3','-m','pytest','-q','-s'] and x['tried']['command'][5].startswith(x['check']+'::'))))) for x in r); assert g('ls-files','docs/failures/failures.jsonl').strip()=='docs/failures/failures.jsonl' and not g('ls-files','docs/failures/f-*.md'); d=open('harness/global/reference/governance-failures.md').read(); assert all(s in d for s in ('docs/failures/failures.jsonl','scripts/try_failure.py',M%('<id>','<id>'))) and 'failures.jsonl' in open('harness/global/CLAUDE.md').read()"`

## Execution notes

- Migrated all 227 markdown records present at the lane base without changing any original field. They and the attempt observations remain `recorded`; no historical mechanism was tried.
- Added structured stop/fix trials, historical proof replay, current protection checks and demotion, shared writer locking (fcntl, or msvcrt on native Windows), trials run through the current interpreter in place of the stored `python3` and atomic replacement, union merging, and collection identity preservation with legacy markdown fallback.
- Added 63 collected temporary-repository test cases with per-guard RED/GREEN evidence. Private snapshot clone creation disables installed hooks, including during policy validation.
- Refreshed the stale installed global hook copy with `scripts/global_hooks.py install`, retaining its previous bytes in attempt scratch. Existing fixtures assume system temporary directories outside both Git and the real home; the full validation run uses a dedicated `/tmp` tree recorded in `report.md.scratch` under the brief's exception. Logs and the hook backup stay in attempt scratch. The lane's implemented hooks validate its migration at commit time.
- Validation: `python3 scripts/todo_v3.py acceptance --row t-ah-20261103-223933` passed with the recorded system temporary directory. This includes the complete repository route, 63 failure JSON cases, TODO validation and the 221-record historical comparison; all 302 current records are unique and `recorded`, including the two that main filed as markdown before the lane rejoined it at `3df87843f`, the twelve before it rejoined at `7c14bcee9` and the 24 before it rejoined at `735b36b0c`, carried over with their six fields unchanged; main filed none before the lane rejoined it at `81dd81fd1`, 24 before it rejoined at `bc53f36ba` and eight before it rejoined at `71361410c`, also carried over unchanged. The 302 records are the 297 markdown records on main at `71361410c` (227 at the lane base, then 2, 12, 24, 0, 24 and 8) and five observations the lane filed.

Reconciliation ef7a631152db63b5f718d8f6f5098e4f82e8330a t-ah-20261103-223933 DONE: Landed PR #19 for 223933-1 at c56a54e32d3690859728064953de9beb3e054e78

