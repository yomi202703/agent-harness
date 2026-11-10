# local-main-pr-only: local main takes no direct commit; everything reaches main through a GitHub PR, one per lane, and local main only fast-forwards to GitHub's main

## Scope

### The owner's words (verbatim, round 1)

「local-main-pr-only ローカルの main には直接 commit できないようにする。main に入るものは全部 GitHub の PR を通し、ローカルの main は GitHub の main に早送りで付いていくだけにする。PR は 1 lane につき 1 本で、その lane の変更、行の状態、lane の開閉や controller の記録まで全部その 1 本に入れる。PR は出した時点で衝突なくそのまま merge できる状態にする。lane に属さない記録(admit、escalation と回答、失敗記録、決定記録、セッションの小さな修正)をどこに置くかも決めてほしい。消した LANDINGOK を引用している cross-platform-mac-linux の Spec も合わせて直す。」

「まずはどこに依存関係があるかを把握し、修正が必要な対象を洗い出してほしい」

### The owner's words (verbatim, round 2)

「1. controller が出す escalation は、docs/human-input.jsonl に1行足すだけにして commit しない。私への報告は今と同じく herdr の中継で届く。私の回答も同じファイルに書き、commit しない。lane の PR にも記録用の PR にも入れない。」

「2. lane が ready になっても、round.py は LANDING を human-input.jsonl に書かない。lane の PR を GitHub に出す(更新する)ことが着地の報告になる。私が GitHub で merge したら着地で、そのあと integrate.sh がローカル main を早送りし、行を閉じ、lane を閉じる。」

「3. lane に属さない記録(admit、失敗記録、決定記録、investigation の snapshot、セッションの小さな修正)は、セッションが自分の branch に commit しておき、余裕のあるときにまとめて1本の PR で出す。1記録につき1本にはしない。escalation と回答は 1 と同じで commit しない。admit した行が、その PR を私が merge してから始まるのはそれでいい。」

「4. commit-auto(ターンの終わりに main へ自動で commit する仕組み)は捨てる。代わりは 3 のまとめ PR。」

「5. 記録をリポジトリの外に移す計画は残す。それまでは、lane の記録(行の状態、lane の開閉、contract)をその lane の PR に入れる。」

「6. 3 OS の検査は GitHub Actions が PR ごとに走らせる。farm は着地の判定をせず、3 OS の結果を待たずに PR を出す。LANDINGOK はなくして PR に一本化し、全部緑かを見て私が merge する。」

「7. はい。修理の PR もほかと同じで、私が GitHub で merge したことが LANDINGOK の代わりになる。round 13 の条件はそれで満たす。」

Item 7's 「はい」 answers whether round 13's 「修理の着地にも LANDINGOK は要る」 in
`docs/specs/cross-platform-mac-linux.md` is met by the owner's merge of the
repair PR on GitHub.

### The owner's words (verbatim, round 3)

「1. 記録 PR を merge したあとは、controller が pass のたびに GitHub の main を見て、進んでいればローカル main を早送りする。」

「2. 修理が止まったときの失敗記録は、controller が記録として1件1ファイルで書き、セッションの記録 PR で main に入れる。二度書かない確認は、そのファイルが作業ツリーにあるかで見る。置き換えた行の drop は、置き換える側の行の lane の PR に入れる。」

「3. 根本の直し方をする。衝突は、1つのファイルに全員が追記し、既存の行を書き換えていることから起きている。human-input、TODO の行の状態、lane の開閉などの記録は、1件1ファイルで足すだけにして、書き換えない。escalation への回答も、escalation を書き換えずに別のファイルとして足し、answered かどうかは回答ファイルの有無で決める。決定記録の units/ と同じ形にする。こうして記録は全部 commit し、履歴を追えるようにする。round 2 で答えた 1 の「commit しない」と 3 の「escalation と回答は commit しない」は、これで置き換える。escalation と回答は、lane のものはその lane の PR に、lane に属さないものは記録 PR に入れる。」

「4. 捨てた lane の閉じた記録は、セッションの記録 PR に入れる。」

「5. その読み方で合っている。integrate.sh は worktree と branch を消すだけで、何も commit しない。」

「6. 3 の形にして、lane の PR 同士が記録で衝突しないようにする。」

Round 3 item 3 replaces round 2 item 1 and the sentence 「escalation と回答は
1 と同じで commit しない」 of round 2 item 3; the Spec follows round 3 where
they differ. Round 3 item 5 confirms that `integrate.sh` fast-forwards local
main to the merged PR, which carries the closed row and lane, and then only
removes the worktree and branch.

### The owner's words (verbatim, round 4)

「移行しましょう」

This answers whether the existing lines of `docs/TODO.jsonl`,
`docs/human-input.jsonl` and `contracts/lanes.jsonl` stay frozen as starting
records, or are first turned into one file per record so that readers only
ever read the new files: they are migrated.

### The owner's words (verbatim, round 5)

「同じPRでいい」

This answered whether the migration of `docs/TODO.jsonl`,
`docs/TODO.done.jsonl`, `docs/human-input.jsonl` and `contracts/lanes.jsonl`
into one file per record should be its own row and PR that lands first.
That is part of the switch-over, which this Spec does not describe
(round 23).

### The owner's words (verbatim, round 7)

「1. merge は Create a merge commit だけにする。Spec にそう書く。」

「2. この lane の切り替えは1回だけの特別な作業として扱う。PR を出す前に、たまった記録を記録 PR で先に入れる。PR を出してから merge するまでは admit も lane の起動も記録の commit もしない。merge の直前に、その時点の記録からもう一度移行して PR を更新する。」

Item 1 answers which GitHub merge method the owner uses for lane PRs and
records PRs. Item 2 is about the switch-over, which this Spec does not
describe (round 23).

### The owner's words (verbatim, round 8)

「1. それはこの lane が気にすることではない。PR を出すのは走っている lane がないときにする、という段取りの話なので、Spec には書かない。」

「2. 1 のとおり PR を出すときには lane がないので、merge 直前の再移行はやめる。PR を出すときに1回だけ移行する。」

Both items are about the switch-over, which this Spec does not describe
(round 23).

### The owner's words (verbatim, round 10)

「failures も同じく1件1ファイルにする」

This answers whether this lane also turns `docs/failures/` into one file per
record, with each status change as a new record and links and collection
events as files of their own, or leaves `docs/failures/failures.jsonl` as it
is: failure records take the same one-file-per-record form as the other
records (round 3 item 3).

### The owner's words (verbatim, round 12)

「1. ローカル main が PR を通さずに動く必要はない。reference-transaction を戻し、ローカル main の更新は GitHub の main への早送りだけを通して、ほかは全部断る。main を守るための pre-commit と pre-merge-commit の処理は、これに置き換えて消す。」

「2. 最後に書いたものが勝つ、でよい。開いている lane の行にセッションが書くことはまずないので、断る仕組みは足さない。」

Item 1 answers whether refusing a commit and a merge commit while HEAD is
main is enough, given that `git cherry-pick`, `git revert`, `git am`,
`git rebase`, `git update-ref` and `--no-verify` pass those hooks: a
reference-transaction hook comes back and is the only guard of local main.
Item 2 answers whether a session's tools should refuse a state record for a
row whose lane is open: they do not, and the state record written last by
the clock wins.

### The owner's words (verbatim, round 16)

「1. controller が失敗記録から行を作る仕組みは止めて消す方向なので、この Spec では扱わない。2. この lane を取り込むときは、先に移行を済ませてから取り込み前の確認と取り込み後の後始末をする。3. cross-platform の Spec は LANDINGOK のところだけ合わせる。テストケースや Acceptance には触らない。」

Item 1 answers where the controller's own failure-group admissions
(`harness/farm/controller.py` `failure_workers`, which writes a generated
Spec in the main checkout and admits and releases its row) are committed:
this Spec does not cover them. Item 2 is about the switch-over, which this
Spec does not describe (round 23). Item 3 limits the
correction of `docs/specs/cross-platform-mac-linux.md` to its LANDINGOK
passages and leaves its test cases and Acceptance section as they are.

### The owner's words (verbatim, round 20)

「1. この lane だけの特別な取り込み手順はやめる。記録の移行はこの lane のブランチの中で commit し、取り込みは今ある普通の手順で行う。2. cross-platform の Spec の「farm が実行結果を判定する」ところも、私が結果を見て merge する形に合わせる。テストケースや Acceptance には触らない。3. new_decision.py は commit しないので、commit はセッションが自分でする、と書く。4. open_lane.py は今のコードの通りブランチから開いている lane を数える。そこは変えない。5. pending の例外は入れない。ローカル main は GitHub の main への早送りだけで、ほかは全部断る。」

Item 1 is about the switch-over, which this Spec does not describe
(round 23). Item 2 widens round 16 item 3: the cross-platform Spec's passage
in which the farm judges the three-OS run is also corrected. Item 3 answers
that `scripts/new_decision.py` only writes the record file and the session
commits it. Item 4 answers that `open_lane.py`'s collision gate keeps
counting open lanes from `refs/heads/lane/`. Item 5 answers that the hook of
item 1 has no `pending` exception.

### The owner's words (verbatim, round 21)

「1と2. この lane では古いファイル（lanes.jsonl や human-input.jsonl などの JSONL）は消さずに残し、新しいコードは読まない。取り込みは今ある普通の手順でそのまま行う。取り込んだ後に、移行をもう一度やって、その間に古いファイルへ書かれた分も記録ファイルにしたうえで、古いファイルを消す PR を別に出す。」

Its words 「新しいコードは読まない」 hold in the finished behaviour: no reader
or writer uses the old JSONL files (item 2). The rest is about the
switch-over, which this Spec does not describe (round 23).

### The owner's words (verbatim, round 22)

「この lane では、取り込みの処理（merge 後の後始末）と reference-transaction フックは変えない。どちらも、古いファイルを消す後の PR で切り替える。この lane は最初から最後まで今の仕組みで取り込む。」

This is about the switch-over, which this Spec does not describe
(round 23). The finished behaviour includes the hook (item 1) and the
post-merge steps of items 4 and 6.

### The owner's words (verbatim, round 23)

「切り替えの途中の段取り（この lane をどう取り込むか、古いファイルをいつ消すか、後の PR、もう一度の移行など）は Spec に書かない。Spec には出来上がりの姿だけを書く。切り替えはそのときにセッションがやる。これまでのラウンドで足した段取りの記述も消す。」

So the Finished behaviour below states only the finished form. How this
lane is landed, when the old files are removed, any later PR and any
further migration run are left to the session at the time of the
switch-over.

### Now

In a repository configured by `.agent-harness.json` (agent-harness names
`yomi202703/agent-harness`, remote `origin`, main branch `main`):

- **Landing is the owner's merge of the lane's PR on GitHub**
  (d-ah-20261109-140655). `harness/farm/integrate.py` `_publish_ready` pushes
  `lane/<lane>` and opens or updates the PR after `--check-only` has
  trial-merged the lane head with GitHub's main, fetched for that judgement
  (`docs/specs/main-sync.md`). A conflict exits 5 and the controller sends
  the lane back with `--rejoin-main`; no PR is opened.
- **After the merge, local main is not only fast-forwarded.** `finish_merged`
  in `harness/farm/integrate.py`, which the controller runs for each landing
  lane, fast-forwards local main to GitHub's main when it can, and otherwise
  runs `git merge --no-edit` of GitHub's main into local main, because local
  main holds records GitHub's main lacks. It then reconciles the row and
  closes the lane, both as new commits on local main.
- **Tools commit records directly on local main and do not push them:**
  - `scripts/todo_v3.py` `commit_paths` (used by `admit` and readmission,
    `release`, `after`, `drop`, `resolve-input`, `withdraw-input`);
  - `harness/farm/controller.py` `escalate` ("Record controller escalation
    ID", `docs/human-input.jsonl`, rolled back when the commit fails) and
    `starting` ("Add contract for lane LANE", `contracts/LANE.toml`);
  - `harness/farm/open_lane.py` (the lane's row in `contracts/lanes.jsonl`,
    "farm: open LANE", committed on the branch HEAD names after the lane
    branch is cut, so the lane branch does not hold it) and
    `harness/farm/close_lane.py` ("farm: close LANE", the row's `closed_at`
    and the contract, also for `--abandon`), through `commit_row`;
  - `skills/herdr-ops/scripts/_spec.py` `landing_input`, which `round.py`
    reaches for a done round: after `integrate.py` `publish_ready` opens or
    updates the PR, it registers a `LANDING` item and the row's
    `waiting_owner` state and commits `docs/TODO.jsonl` and
    `docs/human-input.jsonl` on main ("Request owner landing for ID at
    COMMIT");
  - `harness/farm/spec.py` `finish` ("Reconcile ID after landing: OUTCOME":
    `docs/TODO.jsonl`, the Spec's Execution notes, `docs/human-input.jsonl`),
    which records the PR's merge commit as the integration commit, and
    `preflight` refuses unless HEAD is main;
  - the investigation snapshot commit of `/investigate`, and the session's
    own commits of failure records written by `scripts/new_decision.py
    failure`, decision units and small fixes.
- **The records are shared files rewritten in place.** `docs/TODO.jsonl`
  holds one line per row, and a row's state change rewrites its line
  (`status`, `reason`, `depends_on`). `docs/human-input.jsonl` holds one line
  per item, and an answer or withdrawal rewrites the item's line (`status`
  `answered` or `withdrawn`, `answer`, `closed_at`). `contracts/lanes.jsonl`
  holds one line per lane, and closing it adds `closed_at` to that line.
  Every writer appends to or rewrites the same file, so two branches that
  each record something there conflict. Decision units are already one file
  per record, `docs/decisions/units/{id}.md`, with a clock id created with
  `O_EXCL`, the id first claimed in `<git common dir>/decision-ids`, which
  every worktree of the repository shares, because `O_EXCL` is only as
  wide as one directory (`scripts/new_decision.py`), and
  `scripts/check_decision_records.py` fails a change that rewrites or
  deletes an existing record (`docs/decisions/README.md`). Failure records
  are not one file each: they are lines of the shared
  `docs/failures/failures.jsonl`, to which `scripts/new_decision.py failure`
  appends under the failure lock, and whose `status` and protection
  metadata may change (`scripts/check_failure_records.py`):
  `scripts/try_failure.py` rewrites the file to set every record of a
  same-failure group `enforced` with `check`, `tried` and `prevented`, and a
  record whose check no longer confirms protection is demoted by setting
  `status` `recorded` and removing `prevented`. The six original fields of a
  committed line may not change. `docs/failures/relations.jsonl` (the
  same-failure links of `new_decision.py failure-link`, absent today) and
  `docs/failures/collected.jsonl` (the collection log of
  `skills/leak-check/scripts/collect.py` `collect`, `review` and `reject`)
  are appended too. The storage form is chosen by whether
  `failures.jsonl` exists; a repository without it keeps one markdown file
  per record, `f-*.md`, with no status. The protection marker an enforced
  record's proof and its check carry is the whole line `protected ID: read
  docs/failures/failures.jsonl id ID for the reason`, and `has_marker`
  matches that line exactly.
- **Readers of a lane's records take them from local main.**
  `scripts/todo_v3.py` `lane_records` reads `contracts/lanes.jsonl` from the
  committed main ref, and `ready_rows` and `active_contracts` depend on it
  (`docs/specs/main-sync.md` item 5). The controller's `registry` reads
  `contracts/lanes.jsonl` from the main checkout, and a lane whose row has
  `closed_at` is set closed. `integrate.py` `gather_issues` reads the
  lane's row and contract from the main checkout and hashes the contract
  against the anchored value (check (b)); check (c), through
  `harness/farm/scope.py` `check_scope`, refuses only a path of the lane
  diff that matches the contract's `forbidden_paths`, and Owned paths no
  longer limit a lane. A generated contract forbids `contracts/**` and
  `registry.toml`.
- **An idle landing lane is rechecked.** The controller's `recheck` runs
  `integrate.sh --check-only` on each lane in the landing state and sends it
  back with `--rejoin-main` when its head no longer combines with GitHub's
  main.
- The commit-auto row `t-ah-20261104-182433` (`docs/specs/commit-auto.md`)
  is already dropped (「1すてる.」); none of its end-of-turn commit exists.
- **Nothing refuses a direct commit on local main.** The pre-commit hook of
  both hook sets runs `scripts/repo_policy.py pre-commit`, which runs only
  the leak scan; `direct_commit_scope` and the `Owner-words:` rule are gone
  (d-ah-20261108-192252), and the reference-transaction and commit-msg hooks
  are deleted (d-ah-20261109-141610). The installed hooks are `pre-commit`
  and `pre-push` only (`scripts/repo_policy.py` `HOOKS`); git runs
  `pre-commit` only for `git commit`, and a merge commit made by `git merge`
  runs `pre-merge-commit` instead. `pre-push` still refuses a
  non-fast-forward update or deletion of GitHub's main and a new root. No
  hook constrains a caller who deliberately disables it
  (`scripts/repo_policy.py`).
- The repository has no GitHub Actions workflow (no `.github/` directory);
  `docs/specs/cross-platform-mac-linux.md`'s row creates the three-OS
  workflow and has not landed.
- **Readers of local main.** The controller reads the lane registry
  (`contracts/lanes.jsonl`), `docs/human-input.jsonl` and the ready rows from
  the main checkout (`docs/specs/main-sync.md` item 5). `close_lane.py`
  refuses to remove a worktree whose commits are not in its target branch.
- A repository with no `.agent-harness.json` lands locally through `land()`
  and keeps doing so (d-ah-20261109-140655).

### Finished behaviour

In a repository whose `.agent-harness.json` configures a GitHub main:

1. **Local main moves only by a fast-forward to GitHub's main** (round 12
   item 1). Both hook sets (`scripts/git-hooks` and
   `scripts/git-hooks-global`) install a `reference-transaction` hook again
   (create `scripts/git-hooks/reference-transaction` and
   `scripts/git-hooks-global/reference-transaction`), which runs `scripts/repo_policy.py reference-transaction`;
   `reference-transaction` is added to `HOOKS`, so `install` and `hooks`
   check its wiring in every worktree. Git aborts the transaction when the
   hook exits non-zero in the `preparing` or the `prepared` state and
   ignores its exit status in every other state (`githooks`); the hook
   judges in the `prepared` state, after the refs are locked, and exits
   zero in every other state. There it refuses every
   update of the configured main branch's ref, whether made through HEAD or
   not, unless the ref's current value is an ancestor of the new one and the new one
   is GitHub's main, as the remote-tracking ref of the configured remote and
   main branch holds it, or an ancestor of it; a deletion of local main is
   refused. The current value is read by the hook itself
   (`git rev-parse` of the ref), not taken from the old value git passes:
   git passes the all-zeroes old value when a ref is updated regardless of
   its current value, as `git update-ref` without an old value and
   `git branch -f` do, and when a ref is created (`githooks`). So a
   fast-forward of local main made that way is judged by the ref's real
   value, and local main created anew is judged as a creation, allowed only
   at GitHub's main or an ancestor of it. The refusal names the branch. So `git commit`, a merge commit,
   `git cherry-pick`, `git revert`, `git am`, `git rebase`, `git reset` and
   `git update-ref` cannot move local main off GitHub's main, and
   `--no-verify`, which skips `pre-commit` and `pre-merge-commit`, does not
   skip this hook. Updates of every other ref are not judged. The refusal
   has no exception for a checkout `scripts/repo_policy.py` counts as
   `pending` (round 20 item 5): in every configured repository local main
   moves only by a fast-forward to GitHub's main, and everything else is
   refused. An unconfigured repository is not judged. The guard of
   local main is this hook only: `pre-commit` keeps only its leak scan and
   gets no refusal for main, and no `pre-merge-commit` hook is added. No tool commits on local main: every commit a
   tool listed under "Now" makes on main today is either made on the branch
   of the PR that carries it (items 4 and 7) or not made at all (item 3).
2. **Every record is one new file, never rewritten** (round 3 items 3 and
   6). The human-input items, each row's admission and each later change of
   a row's state (release, `after`, drop, reconciliation),
   and each lane's open and close records are written in the form of
   `docs/decisions/units/`: one file per record in a directory of its own,
   named by an id taken from the clock, first claimed in the repository's
   common git directory as `scripts/new_decision.py` claims a unit's id, and
   then created with `O_EXCL`, stepping to the next free id when either the
   claim or the name is taken. Every writer takes its ids through that
   claim, whichever tree it writes in: the main checkout, a lane's worktree,
   the session's branch, and the farm's record commit of item 4, which
   claims each id before it puts the file into the commit's tree. So two
   records written in different trees never get the same name. The row,
   human-input item or lane a record belongs to is named by a field inside
   the file, never by its file name, so one row can have many state records
   and a human-input item keeps its existing 20-character id as a field
   that its answer or withdrawal names. No tool
   rewrites, moves or deletes a record file, and the repository's common
   check fails a change that rewrites or deletes one already on main, as
   `scripts/check_decision_records.py` does for decision units. Removing,
   before a fast-forward, an untracked copy in the main checkout whose
   content equals the committed file the fast-forward brings in (item 6) is
   not a deletion of a record: the record stays, committed, at the same
   path. A row's current state is its state record with the greatest id,
   that is, the one written last by the clock, whatever order the PRs that
   carry them merge in (round 12 item 2). So a release, `after` or drop a
   session writes for a row after its open lane's last push wins over the
   reconciliation that lane's PR carries, and no tool refuses a session's
   state record for a row whose lane is open. A lane is closed when its close record exists. The
   lane open and close records sit in their own directories under `docs/`,
   not under `contracts/**`.

   The existing records are migrated (round 4). Each line of
   `docs/TODO.jsonl` and `docs/TODO.done.jsonl` becomes one state record of
   that row holding the row as it stands; each line of
   `docs/human-input.jsonl` becomes the item's record holding every field
   except those its answer or withdrawal set, plus, when its `status` is
   `answered`, an answer record holding `answer` and, where the line has
   them, `closed_at` and any other field the answer set, or, when it is
   `withdrawn`, a withdrawal record holding `withdrawn`, `owner_words` and
   `closed_at` as far as the line has them; each line of
   `contracts/lanes.jsonl` becomes the lane's open record, plus a close
   record holding `closed_at` (and `abandoned`, where present) when the
   line has `closed_at`. The migrated files keep the order of the lines
   among themselves, never share a name with another record, and sort
   before every record written after the migration, so the rule that the
   record written last by the clock wins (round 12 item 2) holds across
   them; they cannot each take a clock second of their own, since there are
   well over a thousand and `scripts/new_decision.py` steps at most 120
   seconds (`MAX_STEPS`). The `status` `answered`,
   `withdrawn` or pending of a human-input line is not copied, because it
   follows from which records exist; a line with any other `status` keeps it
   in the item's record. No other field of a line is lost. Every reader
   and writer (`scripts/todo_v3.py`, `harness/farm/controller.py`,
   `open_lane.py`, `close_lane.py`, `integrate.py`, `spec.py`, `_spec.py`,
   `round.py` and any other tool that names them) uses only the record files
   and neither reads nor writes the four files (round 21), so no reader
   reads both forms, and the four files are not in the finished repository.
   The deletion check above applies to record files, not to the removal of
   these four files or of the failure files below. `scripts/check_repo_shape.py`
   accepts the new record directories under `docs/`. The new record
   directories are left out of Owned-path derivation, as
   `docs/decisions/**`, `contracts/**` and `docs/TODO.jsonl` are, and
   `docs/specs/spec-writing.md` names them in place of `docs/TODO.jsonl` and
   `docs/TODO.done.jsonl`.

   Failure records take the same form (round 10), each kind in a directory
   of its own under `docs/failures/`. A failure record is one file holding
   its six original fields, named by its failure id, which
   `scripts/new_decision.py failure` already takes from the clock after
   claiming it in the common git directory; it is never rewritten. Each
   change of a failure's status is a new status record naming the failure
   id: the enforcement `scripts/try_failure.py` records for every member of
   a same-failure group, holding `status` `enforced`, `check`, `tried` and
   `prevented`, and a demotion holding `status` `recorded`. A failure's
   current status is its latest status record, and `recorded` when it has
   none. Each same-failure link of `failure-link` and each collection event
   of `collect.py` `collect`, `review` and `reject` is one file of its own,
   named by the clock rule above. The migration turns each line
   of `docs/failures/failures.jsonl` into that failure's record file plus
   one status record holding its `status` and, where the line has them,
   `check`, `tried` and `prevented`; each line of
   `docs/failures/collected.jsonl`, and of `docs/failures/relations.jsonl`
   where it exists, into one event or link file, the status records, links
   and events named as the other migrated files above, in the order of the
   lines, so no field and no event is lost. Like the four files
   above, those files are read and written by no tool and are not in the
   finished repository.
   `scripts/new_decision.py` (`failure`, `failure-link`),
   `scripts/try_failure.py`, `scripts/check_failure_records.py`,
   `skills/leak-check/scripts/collect.py` (`collect`, `review`, `reject`,
   `digest`, `groups`) and any other tool that names those files read and
   write only the new files, and recognise this storage by its directories
   instead of `failures.jsonl`; a repository with neither keeps its markdown
   records, as now. `scripts/check_failure_records.py` keeps its checks of
   the fields, of a record's shape and of an enforced trial's history,
   applied to a failure's current status, and replays a proof when a status
   record adds it, as it does today for an added or changed `prevented`; its
   refusal of a rewrite or deletion covers every failure, status, link and
   event file, as the deletion check above. Its demotion advice names a new
   `recorded` status record in place of editing `status` and removing
   `prevented`. The protection marker line is not changed, though it names
   `docs/failures/failures.jsonl`, because the committed proofs of enforced
   records carry that exact line and are never rewritten;
   `harness/global/reference/governance-failures.md` says where the record
   now is.

   Since no two of these records share a file, two lane PRs, or a lane PR
   and a records PR, do not conflict over them.

   Escalations and answers are separate files, all committed (round 3
   item 3, replacing round 2 item 1). The controller's `escalate` writes
   its item as a new file in the main checkout's working tree; the
   rollback of `docs/human-input.jsonl` on a failed commit goes. The
   owner's answer, through `resolve-input` or the controller's `answer`,
   and a withdrawal through `withdraw-input`, are each a new file naming
   the item; the item's file is not changed. An item is answered when an
   answer file for it exists, and no longer pending when an answer or
   withdrawal file exists. An escalation or answer that belongs to a lane
   is committed in that lane's PR: the farm copies it from the main
   checkout's working tree into its record commit at the next push (item
   4). One that belongs to no lane, or to a lane closed without a merge, is
   committed in the session's records PR (item 7); the session does not
   carry the records of a lane that is still open. One of a lane whose PR
   merged without it, because it was written after the lane's last push,
   is still untracked in the main checkout after the fast-forward, and the
   session's records PR carries it too. The controller and
   `input_records` read these files from the main checkout's working tree,
   so an item and its answer are seen before the PR that carries them
   merges. The report to the owner still reaches the owner through herdr's
   relay, as now.
3. **A ready lane's PR is its landing report** (round 2 item 2). When a
   round is done, `round.py`, through `_spec.py` `landing_input`, opens or
   updates the lane's PR through `publish_ready`. It writes no `LANDING`
   item, no `waiting_owner` state record, and no commit on main; the only
   records the publish writes are those of the lane's record commit (item
   4), on the lane's PR. The controller then holds the
   lane in its landing state, as now.
4. **One PR per lane carries every record of that lane** (round 1; round 2
   item 5). These are committed on `lane/<lane>`, never on main:
   - the lane's change;
   - the lane's contract `contracts/LANE.toml` and its open record file
     (item 2): `open_lane.py` writes both in the main checkout's working
     tree, where they stay uncommitted, and commits the same files on the
     lane branch when the lane opens, so the lane's base on main is
     unchanged by the open;
   - the escalations the controller raises about the lane and their
     answers (item 2);
   - the row's state records after the lane (the reconciliation that
     `spec.py` `finish` writes today after the merge), including the drop of
     a row this row replaces (round 3 item 2) and the state records of the
     rows it relinks, and the lane's close record. These are only new record
     files (item 2), so two lane PRs do not conflict over them (round 3 item
     6): `finish` no longer writes a reconciliation note into the Execution
     notes of the lane's Spec, nor a note naming a next step's origin into
     another Spec's Execution notes. Those notes are fields of the state
     records it writes, and the reconciliation's retry check looks for its
     state record instead of the Execution-notes marker.
     `docs/specs/spec-writing.md` says that a relinked next step names its
     origin in its state record. `spec.py` `preflight` and `finish` run
     neither in the main checkout nor in the lane's worktree, but in a
     temporary detached checkout of the judged head that the farm creates
     for building the record commit and removes afterwards; `preflight`'s
     refusal unless HEAD is main is replaced by a refusal unless that
     checkout's HEAD is the judged head, and the edits `finish` makes there
     become the record commit's tree. The merge commit does not exist yet, so
     the reconciliation names the lane and the head of the lane's change in
     place of an integration commit. A derived REMAINDER or CONSOLIDATE Spec
     and the drop reason of a replaced row cite that head the same way, and
     the derived Spec is in the record commit too. The outcome and note come
     from where `finish_merged` takes them today, moved to the push: the
     controller's `--outcome` and `--note` when given, otherwise `DONE` and
     a note naming the lane and the judged head. `preflight`'s checks of
     that outcome (next steps, finished dependencies, the REMAINDER and
     CONSOLIDATE arguments) run against the fetched GitHub main before each
     push; when they refuse, nothing is pushed, as when `finish_merged`'s
     reconciliation is refused today. `recheck` adds no outcome check of its
     own: it stays the trial merge below.

   The last two kinds are put by the farm, at each push, into one record
   commit whose only parent is the judged head (the head the reviewer and
   acceptance judged). It is built without touching the main checkout or
   the lane's worktree, so the reconciliation and close record are not in
   the main checkout before the merge (item 5), and the local `lane/<lane>`
   stays at the judged head for the worker's next round. `_publish_ready`
   still requires `lane/<lane>` to equal the judged head; the PR head is the
   record commit, and `pr_identity`, the remote-branch recheck and the PR
   journal compare against that commit, while the PR journal and the
   `farm/acceptance` status, posted on the PR head, also name the judged
   head. When the lane changes again, the farm builds a new record commit on
   the new judged head, so no record of an earlier head is in the PR, and
   pushes it with `--force-with-lease` set to the PR head it last pushed, as
   the PR journal holds it; `pre-push` refuses a non-fast-forward update
   only of GitHub's main, not of a lane branch. Nothing already on GitHub's
   main is rewritten.

   The record commit, not the judged head, is the tree the owner merges, so
   before each push the farm also runs the repository's common check
   (`python3 scripts/check.py`) in the temporary checkout at the record
   commit. When it fails, nothing is pushed, no PR is opened or updated, and
   the farm reports the failing check; review and acceptance at the judged
   head are still required as now (`_publish_ready`).

   When the owner closes a lane's PR without merging it, nothing in that
   PR takes effect: `finish_merged` refuses as now ("PR is closed without
   merge") and the lane keeps its landing state until the session closes it
   with `close_lane.py --abandon` (item 7).

   Checks (c) and (f) judge the diff from the base to the judged head, and
   that diff holds the contract and open record file `open_lane.py`
   committed on the lane branch. Check (c) refuses every path of that diff
   matching the contract's `forbidden_paths` (`harness/farm/scope.py`
   `check_scope`), and the contract `contracts/LANE.toml` matches the
   generated `contracts/**`, so as it stands (c) would refuse every lane.
   `gather_issues` is therefore changed: before (c) and (f) judge the diff,
   it takes out of the changed paths, and out of the paths of each commit
   (f) judges, exactly the lane's own contract and its open record file,
   and reports a (c) issue instead when either differs at the judged head
   from what the open commit wrote. A worker's change to any other file under
   `contracts/**` is still refused by (c), and a rewrite or deletion of a
   record file already on main fails the common check (item 2). The farm's
   record commit sits above the judged head and is not in that diff.

   The PR head is the record commit, so the trial merge that decides
   whether the PR combines with GitHub's main (`--check-only`, at publish
   and at each `recheck`) is of the record commit, not only of the judged
   head: the record commit's only file that is not a record file is a
   derived REMAINDER or CONSOLIDATE Spec, which another change can still
   meet. When that trial merge conflicts, the lane is sent back
   with `--rejoin-main` as now, and its next push builds the record commit
   on the new judged head, which holds GitHub's main.
5. **An open lane is still seen while local main lacks its records.** Until
   the lane's PR merges, the controller's registry, `lane_records` with the
   `ready_rows` and `active_contracts` that depend on it, and `integrate.py`
   `gather_issues` with its anchor check (b) find the lane, its row and its
   contract as today: a running or landing lane keeps its row out of
   `ready_rows` and its contract still hashes to its anchor. They read the
   lane's open record and contract from the main checkout's working tree,
   where `open_lane.py` wrote them (item 4), committed or not;
   `lane_records` no longer reads them from the committed main ref.
   `open_lane.py`'s collision gate is not changed in what it counts (round
   20 item 4): it takes the set of open lanes from the ref store,
   `git for-each-ref refs/heads/lane/`, never from the registry, so a reset
   cannot hide an open lane from it; it still requires every open lane to be
   named in `--independent-of` and only warns on overlapping owned paths, so
   several lanes stay open at once; and it reads the registry only to
   refuse a corrupt one and as a hint for where a lane's contract lives, now
   from the open record files instead of `contracts/lanes.jsonl`.
   The rows `ready_rows` offers still come from local main (item 7), and a
   row's current state also counts the state records a release, `after` or
   drop wrote in the main checkout's working tree (item 6). A close record carried by an unmerged lane branch does not make the lane
   count as closed; the close record of a lane closed without a merge
   (item 7) does, from the main checkout's working tree, before the records
   PR that carries it merges.
6. **After the owner's merge, local main only fast-forwards** (round 2 item
   2). The owner's merge of the PR on GitHub is the landing. `integrate.sh`
   (`finish_merged`) then fast-forwards local main to the fetched GitHub
   main with `git merge --ff-only`, which brings in the closed row and the
   closed lane the PR carries, and removes the lane's worktree and local
   branch; it commits nothing (round 3 item 5). The lane then already reads
   as closed by its merged close record, so `close_lane.py`'s "already
   closed" refusal does not apply to this removal: the worktree, the branch
   and the lane's runs are removed the way the ordinary close removes them,
   with no close record written and nothing committed. Its `git merge --no-edit`
   of GitHub's main into local main is removed: when local main cannot
   fast-forward it stops and reports why, and changes nothing. Nothing
   pushes local main.

   On every pass the controller also fetches GitHub's main and, when it has
   advanced past local main, fast-forwards local main to it the same way
   (round 3 item 1), so a merged records PR reaches local main without a
   lane finishing. A record file the fast-forward brings in may already be
   in the main checkout's working tree, uncommitted, because it was written
   there (items 2 and 4). `git merge --ff-only` does not compare contents
   and stops when such an untracked file would be overwritten, so before
   each fast-forward, in `finish_merged` and in the pass alike, the
   controller compares every untracked file in the main checkout that the
   incoming commit adds with the file at that commit: one whose content is
   equal is removed from the working tree, and the fast-forward then puts
   the committed file in its place. If any differs, nothing is removed, the
   fast-forward is not run, and the controller reports the path. Only new,
   untracked files are written in the main checkout: the controller and the
   tools that run there (`escalate`, `answer`, `resolve-input`,
   `withdraw-input`, `open_lane.py`, the close of item 7, the repair-stop
   failure record, and `release`, `after` and `drop`, each of which only
   adds one state record of the row, item 2) only add record files and the
   lane's contract. So a release, `after` or drop takes effect for the
   controller at once, as it does today, and does not wait for the records
   PR that carries it: `ready_rows` takes the rows from local main and each
   row's current state from its state records on local main together with
   those in the main checkout's working tree (item 5). Anything
   that changes a tracked file, such as `admit` and readmission rewriting a
   Spec, and the session's small fixes, is done on the session's own branch
   (item 7), not in the main checkout. The one part of readmission that is not on the session's
   branch is the close of the readmitted Spec's open lane: `admit` runs
   `close_lane.py --readmit` against the main checkout, which removes the
   lane's worktree and writes only the new close record file there,
   uncommitted, so the controller sees the lane closed at once (item 5),
   and the session's records PR carries that close record with the rest of
   the lane's records (item 7). Local main still holds the row's old Spec
   until that records PR merges, so `ready_rows` withholds a row whose lane
   was closed by `--readmit` while that close record is in the main
   checkout's working tree and not yet on local main; once the fast-forward
   brings it in, with the rewritten Spec, the row is offered again and the
   controller opens a fresh lane from that Spec, as a row admitted through
   the records PR starts only after its merge (round 2 item 3). A modified tracked file in the main checkout that the
   fast-forward would overwrite stops it the same way: nothing is changed
   and the controller reports the path.

   A pass's fast-forward can bring in the close record of a lane whose PR
   the owner merged before `finish_merged` ran for it. After every
   fast-forward, in `finish_merged` and in the pass alike, each lane whose
   close record the fast-forward brought in and whose worktree or local
   branch is still there has them removed the same way as `finish_merged`
   removes them, committing nothing, so no lane is left with its worktree
   once it reads as closed.

   The owner merges every lane PR and every records PR on GitHub only with
   "Create a merge commit" (round 7 item 1), never by squash or rebase. So
   the lane's own commits, and the farm's record commit whose only parent
   is the judged head (item 4), are ancestors of GitHub's main after the
   merge, and `close_lane.py`'s check that the worktree's commits are in
   main and `git branch -d` both pass after the fast-forward.
7. **Records that belong to no lane are batched into one PR** (round 2
   item 3). `admit` and readmission (row record, Spec, decision unit),
   failure records, decision units, escalations and answers that belong to
   no lane or that a lane's merged PR did not carry (item 2), the records of a lane closed without a merge
   (`close_lane.py --abandon` or `--readmit`, or a repair lane whose PR the
   farm closes unmerged; round 3 item 4) — its close record and, since its
   branch never reaches main, its open record, contract, escalations and
   answers from the main checkout's working tree — the investigation snapshot and the session's
   small fixes are committed on the session's own branch, never on main.
   The main checkout stays on main for the fast-forwards of item 6, so the
   session's branch is checked out in a linked worktree of its own, cut
   from local main, and the tools that commit (`scripts/todo_v3.py`
   `admit` and readmission, and the session's own commits) are run with
   that worktree as their checkout (`--repo` or the working directory),
   where they commit on the branch HEAD names as they do today; run in the
   main checkout, their commit is refused by the hook of item 1.
   `scripts/new_decision.py` commits nothing: it only claims an id and
   creates the record file. So the session runs it in that worktree and
   commits the decision unit or failure record it wrote there itself
   (round 20 item 3). The records the controller and the tools
   write in the main checkout (item 6) are carried by the session onto its
   branch by copying each such untracked file, unchanged and at the same
   path, into that worktree and committing it there; the copy left in the
   main checkout is removed by the fast-forward of item 6 once the records
   PR merges, since its content equals the committed file.

   A repair lane whose PR the farm closes unmerged keeps its branch
   `lane/<lane>`, locally and on GitHub, for good
   (`docs/specs/cross-platform-mac-linux.md`), so it is not closed with
   `--abandon`, which force-deletes the branch, nor with `--readmit`, which
   discards its commits, and an ordinary close refuses it because its two
   failed attempts are commits not in main. The farm closes it with
   `close_lane.py` in a mode that keeps the branch: it keeps the ordinary
   close's refusal of uncommitted changes in the worktree, does not refuse
   commits that are not in main, since the kept branch holds them, removes
   the worktree and the lane's runs as the ordinary close does, leaves
   `lane/<lane>` and its commits as they are, and writes the close record.
   Its close record is written
   in the main checkout's working tree and committed nowhere there, like the
   other records of a lane closed without a merge, and the session's records
   PR carries it (round 3 item 4).

   When a cross-platform repair stops, the controller writes its failure
   record as one failure record file (item 2) in the main checkout's working
   tree, through `scripts/new_decision.py failure`, and commits nothing;
   the session's records PR takes it to main (round 3 item 2). A later pass
   does not file it again when a failure record file whose `run=`
   provenance names that `main` run, the way the pass finds the committed
   record today, is already in the main checkout's working tree, committed
   or not.
   When the session chooses, it pushes that branch and opens one PR into
   main for everything gathered on it (d-ah-20261107-221630), not one PR per
   record; the owner merges it on GitHub. Like a lane's PR, it combines with
   GitHub's main, fetched for that judgement, when it is opened: before each
   push the session merges the fetched GitHub main into its branch (a merge,
   so the push stays a fast-forward), and when that merge conflicts, the
   session resolves it on its branch before pushing; the records of item 2
   cannot be the cause, since no two of them share a file. The controller's
   `recheck` covers lane PRs only; when GitHub shows the records PR no
   longer mergeable, the session does the same again. Local main
   gets these records only by a fast-forward, so a row admitted this way is
   ready to the controller only after its PR is merged and local main has
   fast-forwarded to it.
8. **No end-of-turn commit** (round 2 item 4). Nothing commits on main at
   the end of a session's turn; the batched PR of item 7 is the route for
   what commit-auto would have committed.
9. **The farm does not judge the three-OS run** (round 2 item 6). GitHub
   Actions runs the three-OS check for each PR. The farm opens or updates a
   lane's PR without waiting for that run and reads no run result to decide
   a landing. The owner sees whether every job is green and merges. The
   workflow itself is created by `docs/specs/cross-platform-mac-linux.md`'s
   row, not by this work; until that row lands, a PR has no three-OS jobs,
   and this work adds none.
10. **The cross-platform Spec is corrected only where it relies on
    LANDINGOK or on the farm judging the run** (round 1; round 16 item 3;
    round 20 item 2). In `docs/specs/cross-platform-mac-linux.md`, the
    passage "The farm judges the run" (`harness/farm/integrate.py` requiring
    the cross-platform run's Linux, macOS and Windows jobs to succeed for the
    PR landing, refusing it otherwise and keeping the owner's `LANDING`
    answer) says instead that the farm reads no run result to decide a
    landing and opens or updates the PR without waiting for the run, and
    that the owner looks at the PR's Linux, macOS and Windows jobs and merges
    it on GitHub when all are green (round 2 item 6; item 9). The
    passage that says the repair lane's PR run "is judged at landing as
    above" says the same of the repair PR. The passage of "Starting a
    repair" that makes a repair lane's landing need the owner's `LANDING`
    answer `LANDINGOK` (d-ah-20261105-150038, whose approval word is
    removed) says instead that every landing there, a repair lane's
    included, is the owner's merge of its PR on GitHub
    (d-ah-20261109-140655), and that a repair green on all three OSes does
    not land without that merge. Round 13's 「修理の着地にも LANDINGOK は要る」
    stays quoted, with round 2 item 7's words beside it stating that the
    merge on GitHub meets it. Nothing else in that Spec is changed by this
    work: its other descriptions, its test cases and its Acceptance section
    stay as they are, even where the test cases or Acceptance describe the
    farm's judgement of the run (round 20 item 2), and including those that describe the repair-stop failure
    record committed straight to main and the rows judged by their status
    in `docs/TODO.jsonl` and `docs/TODO.done.jsonl`. Where those passages
    differ from this Spec, the behaviour is this Spec's: the repair-stop
    failure record is written as in item 7 (round 3 item 2), the hook of
    item 1 refuses a commit on local main, and a row's status is its
    current state record (item 2). The closing paragraph below does not
    reach that Spec.

Other existing Specs that describe a reconciliation or record commit made
on main after landing, such as `docs/specs/direct-fix.md`, follow item 4 and
item 6. Those that describe `docs/failures/failures.jsonl`,
`relations.jsonl` or `collected.jsonl` as the store, such as
`docs/specs/failures-json.md` and `docs/specs/failure-auto-resolve.md`,
follow item 2. `docs/specs/cross-platform-mac-linux.md` is changed only as
item 10 says.

A repository with no `.agent-harness.json` keeps its local landing and its
direct commits on main.

## Non-goals

- Moving the controller's records out of the repository. The owner keeps
  that plan (round 2 item 5; `docs/specs/main-sync.md`); until then the
  lane's records go into its PR as in item 4.
- GitHub branch protection or required checks.
- The controller's making of rows from failure records
  (`harness/farm/controller.py` `failure_workers`, which writes a
  failure-group Spec in the main checkout, admits it and releases it). The
  owner means to stop and remove it, and this Spec does not cover where its
  admissions are committed (round 16 item 1). Its admit commits on local
  main, so the hook of item 1 refuses it; as for any refused admit,
  `failure_workers` then removes the generated Spec and escalates once per
  group, and no failure-group row starts.
- Any change to `docs/specs/cross-platform-mac-linux.md` beyond item 10
  (round 16 item 3).
- The switch-over from the current form to the finished behaviour: how
  this lane is landed, when the old files are removed, any later PR and
  any further migration run. The session does it at the time (round 23).

## Owned paths

- `.agent-harness.json`
- `.gitattributes`
- `.gitignore`
- `README.md`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage4-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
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
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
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
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-skill.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failure-group-f-ah-20261005-012844.md`
- `docs/specs/failure-group-f-ah-20261005-013018.md`
- `docs/specs/failure-group-f-ah-20261005-013019.md`
- `docs/specs/failure-group-f-ah-20261005-013020.md`
- `docs/specs/failure-group-f-ah-20261005-015947.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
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
- `docs/specs/main-sync.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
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
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/close_lane.py`
- `harness/farm/collision_check.py`
- `harness/farm/controller.py`
- `harness/farm/fixgate.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/registry.py`
- `harness/farm/scope.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/absorbed-agency-agents.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `registry.toml`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks-global/pre-push`
- `scripts/git-hooks-global/reference-transaction`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/pre-push`
- `scripts/git-hooks/reference-transaction`
- `scripts/governance_docs.py`
- `scripts/governance_gate.py`
- `scripts/harnessctl.py`
- `scripts/investigate.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/prune_tests.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/seams.py`
- `scripts/setup_repo.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `scripts/try_failure.py`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/codex-ops/scripts/tests/test_error_message.py`
- `skills/codex-ops/scripts/tests/test_f_ah_20261005_013018.py`
- `skills/codex-ops/scripts/tests/test_resume_cwd.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_scratch.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `skills/leak-check/SKILL.md`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `skills/opencode-ops/scripts/script_ownership.json`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_harnessctl.py`
- `tests/test_pr_landing.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_status_view.py`

Generated by `scripts/todo_v3.py admit`.

## Execution notes

Lane 004446-1, round 1 (implementation of items 1-10 on `lane/004446-1`):

- Item 1: `scripts/repo_policy.py` installs a `reference-transaction` hook
  (`scripts/git-hooks/` and `scripts/git-hooks-global/`). In the `prepared`
  state it refuses every update of `refs/heads/<main>` unless the ref's
  current value is an ancestor of the new value and the new value is
  `refs/remotes/<remote>/<main>` or its ancestor; a no-op is allowed, and a
  deletion only as `git pack-refs` pruning (same value in packed-refs, no
  `packed-refs.lock`).
- Item 2: `scripts/records.py` holds every record directory, the clock-id
  writer (ids claimed under the common dir with O_EXCL) and the readers;
  `scripts/check_records.py` replaces `check_todo.py docs/TODO.jsonl` in
  `scripts/check.py` and judges immutability against the merge base of HEAD
  and main. The migration (`todo_v3.py migrate`) wrote the records of this
  tree; the old shared files stay in this lane, read by no code (round 21),
  and their removal and any re-migration are the switch-over (round 23).
- Items 3, 4: `_spec.landing_input` only calls `publish_ready`.
  `integrate.record_commit` builds the record commit in a temporary detached
  worktree of the judged head: GitHub main's records the head lacks are put
  there for `preflight` and left out of the commit; the lane's escalations
  and answers are copied from the main checkout; `spec.finish` and the close
  record are written there; only record directories and `docs/specs/` are
  staged; the commit is made with `commit-tree`; `scripts/check.py` runs at
  it. The trial merge (`build_candidate`) and the `--check-only` recheck use
  the record commit once the journal names it (`pr_head`, `judged`); the
  push uses `--force-with-lease` against the journal's `pr_head`.
  `gather_issues` removes the lane's contract and open record from (c)/(f)
  and reports a (c) issue when either differs at the judged head from the
  open commit (the commit that added the open record).
- Item 4 outcome: in a configured repository `integrate.sh LANE --outcome
  ... [--note --target --remainder-spec]` keeps the outcome in the PR journal
  and rebuilds and pushes the record commit with it; every later push reuses
  it. Without one the record commit reconciles DONE.
- Item 6: `integrate.fast_forward_remote` (removal of equal untracked added
  files, refusal naming each differing one, `merge --ff-only`),
  `closed_by` and `remove_closed` (`close_lane.py --after-merge`) are shared
  by `finish_merged` and the controller's `follow_main`, run at the start of
  every pass.
- Item 7: this tree has no cross-platform repair code yet, so the repair-stop
  failure record and the repair lane's `--keep-branch` close have no caller
  here; `close_lane.py --keep-branch` exists for them.
- A repository with no `.agent-harness.json` still lands locally:
  `landing_input` registers a LANDING item (now an uncommitted record file)
  and `spec.finish` commits the reconciliation records on main.
