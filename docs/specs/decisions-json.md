# Decision records are one JSON file each, looked up through one command that follows supersession

## Scope

### The owner's words (verbatim)

- 2026-11-05: 「decisions-json decision（docs/decisions/units と relations）を failures と同じく JSON にして、機械で検知・強制・制約をかけられる土台にしたい。目的は、置き換え済みの古い決定を参照してしまう失敗を防ぐこと。JSON 化だけでは防げないので、決定を引く入口のコマンドを 1 つにし、そこで置き換え済みなら後継をたどって最新を示す。実装は failures-json の lane が着地してから行い、その形（jsonl への追記、移行の手順）に揃える。」
- 2026-11-05, answering whether units and relations are one file or two,
  what the lookup command is called, whether only agent-harness is migrated,
  whether direct reading is stopped, what a partial supersession shows,
  whether this is the failures-json row's next step, and whether an
  unreachable decision fails: 「1 1本にまとめる。relation に「どう関連しているか」を書く欄を足す。肥大したときの git の衝突・差分の扱い（月ごとに分けるか）も決める。2 新しいスクリプトではなく new_decision.py に引くコマンドを足し、書く・引く・検査するを1本にする。3 はい。4 直接読むのは止めない。関連は複数あり得るので、引いたときは関連をすべて種類と説明つきで示す。5 一部だけの置き換えなら古い決定と後継を並べて示す。6 独立した行にして failures-json の後に置く。7 コマンドは失敗させ、check_decision_records.py でも拒否する。」
- 2026-11-05, answering whether the single file is kept unsplit, whether
  only new relations carry the description, whether a relation records a
  partial or whole supersession, and how markdown repositories are treated:
  「1 ok（1本、分けない）。2 ok。3 relation に置き換えが一部か全部かを記録する。全部なら最新だけを示し古い方は「置き換え済み」の一行にする。一部なら並べて示す。既存の supersedes は一部として扱う。4 round 1 の 3 の答えを変える。今後は全リポジトリに反映させる。global の md（harness/global から生成されるもの）も修正対象。」
  This replaces 「3 はい」 of the previous answer: every repository that
  keeps a ledger moves to the new form, not only agent-harness.
- 2026-11-05, answering who migrates the other repositories, whether
  writing to a repository not yet migrated is refused, whether a wholly
  superseded decision's other relations are still shown, and whether the
  shape check may fail an unmigrated repository: 「1 agent-harness の lane は migrate を作るところまで。各リポジトリの移行は、そのリポジトリで lane を開いて行う（open_lane.py --repo）。他のリポジトリで farm が回るかは t-ah-20261105-145656 で確かめる。2 OK。3 決定全体の「最新」はない。最新が意味を持つのは同じ問いの supersedes の鎖の先だけ。show は「この問いへの今の答え」を示し、古い決定の関係は省かずすべて種類と説明つきで示す。4 受け入れる。」
  This refines 「最新を示す」 of the first words: there is no latest
  decision overall, only the current answer at the end of one question's
  `supersedes` chain.
- 2026-11-05, answering whether this work also migrates agent-harness's own
  ledger and whether the current answers' own relations are shown:
  「1 この lane で agent-harness 自身の docs/decisions も migrate する（他のリポジトリは別の lane）。2 今の答え自身の関係も表示する。表示は「引いた決定」「置き換えられた決定」「今の答え」に分ける。」
  This narrows 「migrate を作るところまで」 of the previous answer: this
  work builds `migrate` and runs it on agent-harness; other repositories
  stay with their own lanes.
- 2026-11-05, answering what `# current answer` holds when the looked-up
  decision is itself the current answer, and whether the section headings
  are English: 「1 今の答えの欄には「引いた決定と同じ」と 1 行だけ書き、全文は繰り返さない。2 見出しは英語でよい。」
- 2026-11-05, answering whether that one line is the English
  `same as looked up: <id>` or the Japanese 「引いた決定と同じ」:
  「1 英語の same as looked up: <id> でよい。」
- Recorded in `docs/specs/local-main-pr-only.md` (round 3, committed
  2026-11-10), on the records every writer appended to or rewrote:
  「3. 根本の直し方をする。衝突は、1つのファイルに全員が追記し、既存の行を書き換えていることから起きている。human-input、TODO の行の状態、lane の開閉などの記録は、1件1ファイルで足すだけにして、書き換えない。…決定記録の units/ と同じ形にする。…」
- 2026-11-10, idea row `t-ah-20261110-162923`: 「decisions-jsonはideaに戻しておいて.」
- 2026-11-12, idea row `t-ah-20261112-202643`: 「戻しましょう」
- 2026-11-13, on starting this investigation: 「どちらもやりましょう」
- 2026-11-13, answering whether decision records become one JSON file per
  record, one `decisions.jsonl`, or stay markdown; whether the reason the
  row went back to idea on 2026-11-10 bears on this work; and whether the
  other repositories are migrated by this work: 「1A 2関係ない 3b」
  「1A」 replaces 「1本にまとめる」 and 「1本、分けない」 of 2026-11-05:
  units and relations keep one file per record, in the form failure records
  took (`docs/failures/records/<id>.json`). 「3b」 replaces 「各リポジトリの移行は、そのリポジトリで lane を開いて行う」
  and 「他のリポジトリは別の lane」 of 2026-11-05: this work migrates every
  repository that keeps a ledger.
- 2026-11-13, answering whether each other repository's migration reaches
  its main through a pull request the owner merges or through a commit on
  its main, and whether the five repositories this Spec then named are all of
  them: 「1a 2OK」
- 2026-11-13, answering whether each other repository's own tools that read
  or guard its `.md` decision records are changed in its migration pull
  request, and whether agent-harness's live files that cite a unit by its
  `.md` path cite the `.json` path while records are left as they are:
  「1a 2 a」
- 2026-11-13, answering how the time between running `migrate` and the
  owner's merge is covered — agent-harness's pull request first, then, once
  the owner has merged it, the main session running `migrate` again on
  agent-harness's main for the `.md` records that reached main meanwhile and
  only then on the five other repositories, or the new check reading `.md`
  records until the last repository moves: 「a」
  This orders 「1a」 of the same day: the other repositories' pull requests
  are opened only after agent-harness's has been merged.
- 2026-11-14, on ivy, dotfiles and xlsx-jsf, which land locally, where
  xlsx-jsf's ledger is not yet on GitHub and dotfiles' is not committed:
  「この2つって必要なさそうなんだけどな...」; then, answering whether
  dotfiles and xlsx-jsf are left out of the migration, so that
  `new_decision.py unit` and `relation` refuse to write there until a later
  `migrate`, and whether ivy's migration is a branch the owner merges
  locally: 「a」
  This narrows 「3b」 and 「2OK」 of 2026-11-13 and 「今後は全リポジトリに反映させる」
  of 2026-11-05: the migration covers agent-harness, MSprimary, TDF and ivy,
  which the next answer divides between this row and a later one.
  It replaces 「1a」 of 2026-11-13 for ivy: no GitHub pull request.
- 2026-11-14, answering whether the main session keeps running `migrate` on
  agent-harness's main, after each merge of a pull request of a lane that
  was open at this work's merge, until all such lanes have landed; and
  whether the steps after the owner's merge are a separate row whose
  completion is that no `.md` record remains in agent-harness, MSprimary,
  TDF and ivy: 「1a 2a」
  So this row ends with agent-harness's tools and its own lane's migration;
  the steps on main and in the other repositories after the owner's merge
  are another row's (Non-goals). The next answer keeps with this row what a
  lane open at the merge does in its own tree when it rejoins main (item 3).
- 2026-11-14, answering whether a branch lane that rejoins main after this
  work's merge runs `migrate` in its own tree, with its admission's `.md`
  unit counted unchanged when the `.json` of the same id replaces it, as for
  this work's own lane; and whether `show` in a root not yet migrated ends
  with the `migrate` message as `unit` and `relation` do: 「1a 2a」
- 2026-11-14, answering what `todo_v3.py admit` does with its adoption unit
  in a ledger not yet migrated: 「まだ移行していないリポジトリのことは考えない」;
  then, answering whether that also takes back the refusal of `unit`,
  `relation` and `show` there: 「考えない」
  This replaces 「2 OK」 of 2026-11-05 and 「2a」 of 2026-11-14 on that
  refusal: nothing is decided for a ledger not yet migrated.
- Recorded in `docs/specs/local-main-pr-only.md` (round 21), on the
  switch-over of the shared record files: 「取り込んだ後に、移行をもう一度やって、その間に古いファイルへ書かれた分も記録ファイルにしたうえで、古いファイルを消す PR を別に出す。」

### Now

- Each decision unit is its own markdown file `docs/decisions/units/{id}.md`
  and each relation its own file `docs/decisions/relations/{id}.md`
  (`docs/decisions/README.md`): 1059 unit records and 339 relation records,
  besides `docs/decisions/relations/README.md`, which every reader skips
  (`SKIP_NAMES`).
- `scripts/new_decision.py` takes one argument, the kind to write: `unit`,
  `relation` or `failure`. It creates one file per record with `O_EXCL`,
  after claiming the id in the git common directory, and serves other
  repositories too: it walks up to `docs/decisions`, `report/decisions` or
  `decisions` and reads the namespace prefix off the existing ids.
- `scripts/check_decision_records.py` validates the markdown field lists
  (unit fields `UNIT_FIELDS`, with `confirmation` binding from 2026-07-31
  through `VERSIONED_UNIT_FIELDS`; relation fields id, subject, type, object,
  provenance; type one of `supersedes`, `constrained-by`, `enabled-by`),
  refuses a relation whose subject or object names no existing unit, and
  refuses a staged change that modifies or deletes an existing record.
  Nothing checks for a cycle of `supersedes` relations. It runs in
  `scripts/check.py`.
- A relation records no text saying how its two units relate, and no field
  says whether a `supersedes` relation replaces all or part of its object;
  per `scripts/check_superseded_citations.py`, some relations supersede only
  one rejected alternative of their object.
- No command looks a decision up. A reader opens the unit file, which reads
  exactly as it did when it was in force; only a `supersedes` relation file
  says it was replaced. For example `d-ah-20261018-010002` is the object of
  the `supersedes` relation `r-ah-20261105-124110` whose subject is
  `d-ah-20261105-124109`.
- `scripts/check_superseded_citations.py` reads every `supersedes` relation
  under `docs/decisions/relations/` and fails when a live tracked file cites
  a superseded unit without naming a successor.
- Failure records did not end in `docs/failures/failures.jsonl`.
  `docs/specs/failures-json.md` (row `t-ah-20261103-223933`, done) defers its
  storage to `docs/specs/local-main-pr-only.md` item 2: every record is one
  JSON file, never rewritten, in a directory of its own, "in the form of
  `docs/decisions/units/`". A failure is `docs/failures/records/<id>.json`
  (379 files) holding its six original fields, written by
  `scripts/new_decision.py failure`. `docs/specs/failure-merge.md` removed
  failure status and collection: the files under `docs/failures/status/` and
  `docs/failures/events/` stay, but no tool writes or reads them
  (`scripts/records.py`, `scripts/check_failure_records.py`). Row states
  (`docs/rows/`), human-input and lane records are one JSON file each,
  written through `scripts/records.py`. `docs/failures/failures.jsonl` and
  `docs/TODO.jsonl` remain as the old shared files of the switch-over; the
  `merge=union` line in `.gitattributes` names only
  `docs/failures/failures.jsonl`.
- `scripts/check_decision_records.py` `parse_record` reads a markdown record
  into a map from field name to one string; nested bullets are folded into
  the value with their markers stripped. The rule that binds units dated
  from 2026-10-02 (`VERSIONED_REJECTED_SHAPE`), one rejected option per
  nested bullet or `UNKNOWN`, reads the raw field line, since the folded
  value no longer shows the shape.
- Some rules judge only new records: the cited-place refusal
  (`docs/specs/work-placement.md` item 1) judges the record files whose names
  are absent from main's tree (`new_record_files`), and the numeric-claim
  gate judges the unit files staged as added, copied, modified or renamed
  (`_staged_unit_names`). Units already on main cite such places, for example
  `d-ah-20260730-018` names `~/.local/bin/tabby-claude-hook`.
- `docs/decisions/relations/README.md` states the relation form as one file
  per edge, `{id}.md`, and names the first edge `r-ah-20260726-001.md` and
  the first unit `../units/d-ah-20260726-001.md`;
  `docs/decisions/README.md` names `docs/decisions/units/d-ah-20260726-001.md`
  as the first unit. `scripts/check_decision_records.py` names
  `docs/decisions/relations/README.md` among the contract sources in force.
- Besides `scripts/new_decision.py`, these tools write or read a unit or
  relation as `{id}.md`: `scripts/todo_v3.py` `admit` writes the adoption
  unit through `new_decision.allocate`; `scripts/check_todo.py`,
  `harness/workers/scripts/round.py` and
  `harness/workers/scripts/outside_check.py` look a unit up as
  `docs/decisions/units/{id}.md`; `scripts/check_superseded_citations.py`
  reads the relations and the units' pinned Spec digests.
- `scripts/new_decision.py unit`, `relation` and `failure` read the record's
  body on stdin as a markdown field list without the title line and the
  `id` field. `unit` and `relation` write it as a markdown file; `failure`
  writes the same kind of body as the JSON file `records/<id>.json`.
- This work's row is adopted onto a branch lane (`docs/specs/branch-lanes.md`):
  `scripts/todo_v3.py admit` commits the row's state record, the adoption
  decision unit (today a `.md` file) and the Spec on the branch, and
  `harness/farm/integrate.py` `admission_file_issues` refuses the lane when a
  file that admission commit added differs at the lane's head, a removed
  file included.
- Records are checked where they are written, not on every commit
  (d-ah-20261109-141610): `scripts/new_decision.py` validates a record
  before it writes it, and `scripts/check.py` runs
  `scripts/check_decision_records.py` on agent-harness. The machine-wide
  pre-commit hook (`scripts/repo_policy.py`) runs no decision-record check
  in any repository; `scripts/governance_gate.py --root` runs the check on
  another repository when called.
- Besides agent-harness, five repositories on this machine keep a ledger
  under `docs/decisions/`, each in markdown, counted on their checked-out
  branch: `~/Projects/MSprimary` (359 units, 230 relations),
  `~/Projects/TDF` (323 units, 74 relations), `~/Projects/ivy`
  (92 units, 35 relations), `~/dotfiles` (5 units, 2 relations) and
  `~/harness/xlsx-jsf` (5 units, no relation, branch `master`).
  MSprimary and TDF land through Bitbucket pull requests: each
  `.agent-harness.json` names `"service": "bitbucket"`, the remote
  `bitbucket` and `"landing_mode": "pr"`, as agent-harness's names GitHub,
  `origin` and `pr`. ivy, dotfiles and xlsx-jsf have a GitHub remote
  `origin` and no `.agent-harness.json`, so they land locally
  (`docs/specs/bitbucket-landing.md` item 9): their main moves by local
  commits, and nothing makes it follow `origin`. ivy's main equals
  `origin/main`. xlsx-jsf's `master` is 7 commits ahead of `origin/master`,
  among them `ee0284c`, which adopted its ledger. dotfiles' `units/` and
  `relations/` are untracked. The other ledgers found under the home directory are
  worktrees of these repositories or of agent-harness, a clone of
  MSprimary under `~/.cache/msp-ci-docker`, and a worktree whose repository
  record is gone (`~/v104work/wt-a19pass`).
- Those repositories' own tools read or guard their `.md` records:
  in TDF, the Claude Code hook `scripts/decisions_gate.py` refuses a write
  to an existing `docs/decisions/units/*.md` or `relations/*.md`, and
  `pipeline/scripts/completion_gate.py` looks for a sign-off in the units;
  in ivy, `scripts/todo_to_json.py` and `templates/workbench.html` open
  `docs/decisions/units/{id}.md`; xlsx-jsf's `AGENTS.md` describes the unit
  form under `docs/decisions/units/`.
- In agent-harness, the tracked files outside `docs/decisions/` and `_dev/`
  that cite a unit by its `docs/decisions/units/{id}.md` path are records
  that are never rewritten (failure records, row state records,
  `docs/TODO.done.jsonl`, `docs/archive/`, `tests/EVIDENCE.jsonl`,
  `tests/DELETED.jsonl`, lane contracts under `contracts/`, and one Spec),
  except three live files: `harness/config/hooks.toml`,
  `harness/leak-check/leak_scan.py` (both in a comment) and
  `harness/global/reference/absorbed-agency-agents.md`.
- Row `t-ah-20261105-145656` (`docs/specs/farm-other-repo.md`), which was to
  show that the farm runs a lane in another repository, was dropped on
  2026-11-12.
- `scripts/setup_repo.py` creates, and `scripts/check_repo_shape.py`
  requires, every entry of the shape tree in `harness/global/CLAUDE.md`,
  including `docs/decisions/units/` and `docs/decisions/relations/`.
  `scripts/check_doc_roles.py` requires the governance table's decision row
  to name `docs/decisions/units`.
- The governance table of `harness/global/CLAUDE.md` gives the decision row
  the read column "before changing a settled rule, default or path", naming
  `docs/decisions/units/`, and the failure row reads "through `todo_v3.py
  failures` before a merge, ...". Its pointer to
  `governance-decisions.md` says to read it "before writing a decision unit
  or relation record, and when a field cannot be filled honestly".
- `harness/global/reference/governance-decisions.md` describes one markdown
  file per decision, named `{id}.md`, and `docs/decisions/README.md` names
  `docs/decisions/units/{id}.md` and `docs/decisions/relations/{id}.md` as
  where new records go.

### Finished

1. Every decision unit is one JSON file `units/{id}.json` and every relation
   one JSON file `relations/{id}.json` under the decisions root (for
   agent-harness `docs/decisions/units/` and `docs/decisions/relations/`),
   in the form failure records take (`docs/failures/records/{id}.json`): one
   JSON object per file, created once and never rewritten, moved or deleted
   (owner, 2026-11-13: 「1A」). The object's keys are the record's field
   names, each value a string, except `rejected` when its options are
   separate: a JSON array of strings, one per option, where the markdown form
   puts one option per nested bullet. In a ledger that holds `.json`
   records, no agent-harness tool writes a unit or relation as `{id}.md`, and none reads one except to migrate it (item 2), to refuse
   it (item 4), or to match a migrated `.json` to the `.md` of the same id
   in a commit reachable from `HEAD` or in an admission commit (items 2
   and 3); the agent-harness tools named in Now
   write and read the `.json` file, with the same results as now.
2. `scripts/new_decision.py migrate` turns every markdown record under a
   decisions root's `units/` and `relations/` into its `.json` file, with its
   id and every field value as `scripts/check_decision_records.py` parses it
   today, gaining no field, and removes the `.md` file; a `rejected` field
   written as nested bullets becomes the array of item 1, one element per
   bullet. It writes nothing
   when the result would fail `check` (item 9). A root with no markdown
   record is left unchanged. The removal of a `.md` record by `migrate` is not
   a deletion the staged-change guard refuses. A `.json` record is a
   migrated record when the `.md` of the same id is in a commit reachable
   from the tree's `HEAD`. A migrated record is judged as a record
   already on main: the cited-place refusal does not judge it, the
   numeric-claim gate does not judge it even when it is staged as added or
   renamed, and items 5 and 6 do not require `description` or `extent` of
   it.
3. This work runs `migrate` on agent-harness inside its own lane, so its
   pull request carries the migrated ledger; it is opened before any other
   repository's migration (owner, 2026-11-13: 「a」). The lane's own
   adoption unit, which its admission commit added as `.md`, is migrated
   with the rest. For every branch lane, `admission_file_issues` counts a
   `.md` unit its admission commit added as unchanged when the lane's head
   holds, in its place, the `.json` file of the same id that `migrate` makes
   of it. A branch lane open at this work's merge that later merges main
   runs `migrate` in its own tree, which item 4's message names, and lands
   with the result (owner, 2026-11-14: 「1a」). No commit is made on main.
4. In a ledger that holds `.json` records, a markdown record under `units/`
   or `relations/`, such as one a lane or a records pull request brought in
   after `migrate` ran, is refused by `scripts/check_decision_records.py`
   with a message naming `new_decision.py migrate`.
5. A relation gains the field `description`, a non-empty string saying how
   its subject relates to its object. Like the cited-place refusal, it binds
   only relations not yet on main and not migrated (item 2); relations
   already on main or migrated do not gain it (owner, 2026-11-05: 「2 ok」).
6. A `supersedes` relation gains the field `extent`, `whole` when the
   subject replaces all of the object and `partial` when it replaces only
   part of it, such as one rejected alternative. It is required on a
   `supersedes` relation not yet on main and not migrated. A `supersedes`
   relation without `extent`, which is one that existed before this change,
   is read as `partial` (owner, 2026-11-05: 「既存の supersedes は一部として扱う」);
   one that carries `extent` is read by its value, on main or not.
7. `scripts/new_decision.py` is the one command that writes, reads and checks
   decisions (owner, 2026-11-05: 「書く・引く・検査するを1本にする」). It
   finds the decisions root as now (`--root`, else the first of
   `docs/decisions`, `report/decisions`, `decisions` walking up), so every
   subcommand serves any repository. `unit` and `relation` keep their
   clock-allocated ids, namespace prefix, cross-worktree id claim and
   validation before any id is taken. They read the same markdown field list
   on stdin as now, as `failure` does, and write the `.json` file that
   `migrate` would make of it (item 2): nested `rejected` bullets become the
   array, and `description` and `extent` are given as the field lines
   `- description: ...` and `- extent: whole` or `partial`.
   `scripts/todo_v3.py` `admit` keeps writing its adoption unit's body this
   way.
8. `scripts/new_decision.py show <id>` prints the current answer to the
   looked-up decision's question. There is no latest decision overall; a
   current answer is a unit at the end of the looked-up unit's `supersedes`
   chain, one that no relation supersedes (owner, 2026-11-05:
   「最新が意味を持つのは同じ問いの supersedes の鎖の先だけ」). Starting from
   the looked-up unit, it follows `supersedes` relations from object to
   subject until such units; a unit with several successors is followed
   along each.
   - The output is split into three sections, in this order, each opened by
     its own heading line: `# looked up` holding the looked-up unit,
     `# superseded` holding every other unit on the walk that some relation
     supersedes, and `# current answer` holding every current answer other
     than the looked-up unit (owner, 2026-11-05: 「表示は「引いた決定」「置き換えられた決定」「今の答え」に分ける」;
     「見出しは英語でよい」). When the looked-up unit is itself a current
     answer, `# current answer` holds, after its heading, the one line
     `same as looked up: <id>` and does not print the unit or its relations
     again (owner, 2026-11-05: 「今の答えの欄には「引いた決定と同じ」と 1 行だけ書き、全文は繰り返さない」;
     「英語の same as looked up: <id> でよい」). Otherwise a section with no
     unit holds only its heading line.
   - In the first two sections a unit is printed in full, as one JSON line,
     when every `supersedes` relation naming it as object is `partial`, so a
     partly replaced decision is shown next to its successors; it is printed
     only as the one line `superseded: <old> by <new>` when some relation
     supersedes it `whole`, one such line for each `whole` relation naming it
     as object (owner, 2026-11-05: 「全部なら最新だけを示し古い方は「置き換え済み」の一行にする。一部なら並べて示す」).
     A partly replaced unit prints no such line; its relation lines below
     show its successors. A current answer is always
     printed in full as one JSON line, once: under `# current answer`, or
     under `# looked up` when it is the looked-up unit.
   - Under every unit printed in any section, in full or not, every relation
     whose subject or object is that unit is printed as one JSON line holding
     its id, subject, type, object, its `description` and its `extent` where
     present, none left out (owner, 2026-11-05: 「古い決定の関係は省かずすべて種類と説明つきで示す」;
     「今の答え自身の関係も表示する」). A relation joining two printed units
     is printed under each.
   - `show` exits non-zero, printing which id it could not reach, for an
     unknown id, a successor id with no record, or a cycle of `supersedes`
     relations (owner, 2026-11-05: 「7 コマンドは失敗させ」).
9. `scripts/new_decision.py check` runs the same validation as
   `scripts/check_decision_records.py` on the root and exits as it does.
10. `scripts/check_decision_records.py` validates the `.json` records: each
    file holds one JSON object whose `id` is its file name without `.json`,
    the fields of items 5 and 6, and no cycle of `supersedes` relations
    (owner, 2026-11-05: 「check_decision_records.py でも拒否する」). Its
    other rules keep their meaning, including the dated requirements, the
    rejected-shape rule from 2026-10-02 read on the `.json` form (a unit
    dated from then holds `rejected` as an array, or as one string whose
    start is `UNKNOWN` in any letter case, as the rule accepts on the field
    line today), the
    closed relation types, the endpoint resolution and the staged-change
    guard against rewriting or deleting a committed record.
11. The documents state the new form (owner, 2026-11-05:
    「global の md（harness/global から生成されるもの）も修正対象」):
    `harness/global/reference/governance-decisions.md` describes one JSON
    file per record, the `description` and `extent` fields and `migrate`,
    and states that a decision is read through `new_decision.py show <id>`;
    it no longer describes one markdown file per record. In agent-harness,
    `docs/decisions/README.md` and `docs/decisions/relations/README.md`
    name `{id}.json` where they
    name `{id}.md` as the record form, and a path they cite to a record
    (such as the first unit and the first edge) names its `.json` file. In
    agent-harness the three live files named in Now cite the `.json` path;
    records that cite a `.md` path are left as they are (owner, 2026-11-13:
    「2 a」).
    The decision row of the governance table in `harness/global/CLAUDE.md`
    says, in its read column, that a decision is read through
    `new_decision.py show <id>` before changing a settled rule, default or
    path, in the way the failure row names `todo_v3.py failures`; it keeps
    naming `docs/decisions/units/`, as `scripts/check_doc_roles.py` requires
    (owner, 2026-11-05: 「決定を引く入口のコマンドを 1 つにし」;
    「global の md（harness/global から生成されるもの）も修正対象」).
    `harness/generated/AGENTS.md` is regenerated with
    `python3 scripts/render_harness.py`.

## Non-goals

- The steps after the owner merges this work's pull request are a separate
  row's, with its own Spec, admitted after this row (owner, 2026-11-14:
  「2a」). That row is done when no `.md` record remains under `units/` or
  `relations/` in agent-harness, MSprimary, TDF and ivy. Its steps, in this
  order (owner, 2026-11-13: 「a」):
  1. The main session runs `migrate` on agent-harness's main again for the
     `.md` records that reached it after this work's run, such as the
     adoption units of lanes open at the merge, and opens that change as a
     pull request the owner merges. It does so again after each merge of a
     pull request of a lane open at this work's merge, until all such lanes
     have landed (owner, 2026-11-14: 「1a」). Until each such pull request is
     merged, `python3 scripts/check.py` on main fails on those records
     (item 4).
  2. Then it runs `migrate` on MSprimary, TDF and ivy, one commit on a branch
     cut from each repository's main branch. MSprimary's and TDF's branches
     are pushed to `bitbucket` and opened as Bitbucket pull requests (owner,
     2026-11-13: 「1a」); ivy's stays local (owner, 2026-11-14: 「a」). The
     owner merges each. Each commit also changes that repository's own tools
     named in Now to read and guard the `.json` records with the results
     they give the `.md` ones today (owner, 2026-11-13: 「1a」), and its
     `docs/decisions/README.md` and `docs/decisions/relations/README.md` as
     item 11 changes agent-harness's.
- Nothing is decided for a ledger not yet migrated, one holding only
  markdown records: what `scripts/check_decision_records.py`,
  `new_decision.py unit`, `relation` and `show`, and `scripts/todo_v3.py`
  `admit` do there (owner, 2026-11-14: 「まだ移行していないリポジトリのことは考えない」;
  「考えない」).
- `~/dotfiles` and `~/harness/xlsx-jsf` are not migrated (owner,
  2026-11-14: 「この2つって必要なさそうなんだけどな...」「a」).

- The frozen prose ADRs in `_dev/archive/decisions/` are not touched
  (`docs/decisions/README.md`).
- Failure records stay as they are; this work touches only decision units
  and relations.
- Nothing stops a reader from opening a decision record directly (owner,
  2026-11-05: 「直接読むのは止めない」).
