# Main agents work each record-only failure through to a resolution

## Scope

### The owner's words (verbatim)

- 2026-10-29: 「並行して考えたいことがある。failureについてだ。これを自動的に改善する仕組みを導入したい。現時点では、ただ記録するだけとなっている。で私が明示的に連絡しないとmainはそれを見ようとしない。ということで、failureにstatusを設けるのが良いと持っている。つまりただの記録であるのか、それともスクリプトで強制され２度と起こらないものなのかを確認する設計かだ。後者については問題ない。前者だが,それをrepoのmainのagentに自動的に存在していると送られ、再現するかの確認→原因分析→テストケース作成→テスト実行（失敗）→修正→テスト実行（成功）という一連のe2eを自動的に行うように設計してほしい。それが成功したら記録を自動的に、解決したとして残されるようにしたい。扱うのはmainにいるagentのみでlaneにはその通知はされないようにする。」
- 2026-10-29: 「失敗の記録に原因や直し方を書くことは禁じられています→もちろん書かない。これは書くのではなく、mainがやるべきworkflowだ。」
- 2026-10-29: 「なるほど.加えて再現しないのは何か条件があるということか、それがわからない場合はそのfailureは閉じない方が良いだろうね。でそれについては人間側にエスカレーションされる方が理想だろう。もしくは別の、たとえばネット環境を確認したり別のmetadataと紐づけるみたいなのも考えられるがそこまでいくと冗長だ。」
- 2026-10-29: 「まるにはtodoに残しておいて」
- 2026-11-09: 「失敗の記録はfailures.jsonlに移ったので、それに合わせて調べ直す。保留は外してよい。」
- 2026-11-09, answering which records are handled, who handles them, what
  counts as resolved, how many run at once and which repositories: 「1 全部対象。ただし先に過去の失敗と同じものかをチェックする段階を通す。2 mainではなくworkerの方が良い。controllerが失敗ごとにworkerを立てる。他の作業中のlaneには通知しない。ただ、一度過去の失敗と同じものが再現しているのかをチェックする段階が必要。1failureごとにみてると同じ失敗なのに複数の解決方法で動こうとするのは問題なので。3 両方数える。どちらもtry_failure.pyで前は起きて後は防げたことを確かめる。4 同じものをまとめた後、同時に2件まで。5 まずagent-harnessだけ。」
  This replaces the 2026-10-29 「扱うのはmainにいるagentのみ」: the work is
  done by workers the controller starts, not by main agents.
- 2026-11-09, answering how a stop is shown to have happened before, whether a
  worker is a lane, what makes records the same failure, what happens when an
  enforced failure reproduces, and what starts the work: 「1 ガードを入れる前のcommitでも試す。2 普通のlaneと同じ。TODO行、worktree、round.pyの審査、mergeは私が決める。3 collect.pyの前提の形で候補を作り、最後はworkerが決める。まとめた結果は、decisionのrelationsと同じように、failure同士のつながりの記録として残す。4 そのまとまりに入れて直し直す。statusはrecordedに戻す。私には報告だけ。5 controllerが動くたび。同時に2件まで。」
- 2026-11-09, answering what the earlier stop trial runs, where the links
  live and what they mean, what the owner decides for a worker, and whether
  one trial covers a group: 「1 前のhooks設定のまま失敗した操作をやり直す。2 docs/failures/に新しいファイル。意味はまず「同じ失敗」だけ。3 私が決めるのはPRのmergeだけ。他のlaneと同じくPRで出す。4 まとまりで1つの確かめと試しで足りる。」
  This makes the earlier 「TODO行、worktree、round.pyの審査、mergeは私が決める」
  narrower: of these, only the PR merge waits for the owner.
- 2026-11-09, answering the name of the link file and whether a replay
  blocked by an unrelated hook counts: 「1 relations.jsonlでよい。2 他のhookがすべて通したときだけ数える。」

### Now

- agent-harness's failure records are one tracked file,
  `docs/failures/failures.jsonl`, one JSON object per line (Spec
  `docs/specs/failures-json.md`). It holds 318 records; every record read
  carries status `recorded`. `scripts/new_decision.py failure` appends a
  `recorded` record; the six original fields are immutable and only
  `status`, `check`, `tried` and `prevented` may change
  (`scripts/check_failure_records.py`).
- `enforced` needs a tracked `check` file containing the id, a structured
  `tried` of kind `stop` (a hook or guard given the failing operation) or
  `fix` (a construction change confirmed by one test), and a `prevented`
  written only by `scripts/try_failure.py <id>`. For `fix` it runs the test
  in a clean checkout of `tried.before` (must fail without the marker) and of
  `tried.commit` (must pass with the marker). For `stop` it runs only at
  `tried.commit` and requires the marker line
  `protected <id>: read docs/failures/failures.jsonl id <id> for the reason`.
  A `stop` `tried` holds exactly `kind`, `command` (starting with `python3`
  and the check file), `input` and `commit`, with no earlier commit. One trial
  proves one id: the check must contain that id and the output must carry
  that id's marker.
- Claude Code hooks are declared in `harness/config/hooks.toml`, each with
  its script, events and tool matcher.
- `scripts/check_failure_records.py` refuses any field outside the six
  original ones and `status`, `check`, `tried`, `prevented`. In
  `docs/failures/` it reads only `failures.jsonl`, `collected.jsonl` and
  markdown records; another file there is not checked. When an
  `enforced` record's mechanism no longer confirms protection, validation
  stays red until the record is set back to `recorded` and `prevented` is
  removed; `check` and `tried` may stay.
- Nothing starts work on a `recorded` record. Review and collection start only
  on the owner's word (`harness/global/reference/governance-failures.md`).
  That document says `skills/leak-check/scripts/collect.py digest` groups
  records by premise shape; the code lists pending records by repository,
  each with its `premise` and `broke`, and lists `open` shapes by id. Of the
  hub log's `reviewed` events, nine name a check path; none of those records
  was tried.
- Decision relations are separate append-only records under
  `docs/decisions/relations/`, one edge per file (`subject`, `type`,
  `object`, `provenance`), written by `scripts/new_decision.py relation` and
  never nested inside the record they link
  (`harness/global/reference/governance-decisions.md`). Failure records have
  no such link record.
- `harness/farm/controller.py` starts lanes only for ready TODO rows, with no
  concurrency cap, and drives each through `round.py`. A ready lane is pushed
  and opened as a pull request; the owner's answered `LANDING` item in
  `docs/human-input.jsonl` and `harness/farm/integrate.sh` then merge it
  (`docs/specs/inv-pr-landing6.md`). Escalations go to
  `docs/human-input.jsonl`.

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

1. Every `recorded` record in agent-harness's `docs/failures/failures.jsonl`
   is a target, the existing ones included. Other repositories are not
   handled.
2. Before any fix is attempted, a grouping stage checks each target against
   past failures, so one failure is never worked on with several fixes at
   once. Candidate groups are formed from the records' premise shape, the
   premise as `skills/leak-check/scripts/collect.py` presents it; the worker
   makes the final decision on which records are the same failure.
3. The grouping result is kept as link records between failures in a new
   file: `docs/failures/relations.jsonl` will be created. It is separate from
   the failure records and append-only like decision relations: one link per
   line, naming two failure ids. A link has one meaning, "same failure as";
   no other relation type is accepted. `scripts/check_failure_records.py`
   refuses a link naming an id absent from `docs/failures/failures.jsonl`,
   any other link type, and a staged change that rewrites or removes an
   existing link. The six original fields of a failure record are not changed
   and no new field is added to it.
4. When a record is the same failure as an `enforced` one and that failure is
   reproducing, the record joins that group, the `enforced` record is set back
   to `recorded` with `prevented` removed, and the group is fixed again. The
   owner is told of this; it is not escalated to the owner as a question.
5. On every run, `harness/farm/controller.py` starts one worker per group,
   with at most two groups being worked on at the same time. Lanes already at
   work are not told. The main session does not do this work.
6. A worker is an ordinary lane: it has its own TODO row, worktree and
   `round.py` review, and goes out as a pull request like any other lane. Its
   row is admitted, its worktree opened and its rounds run without waiting for
   the owner. The owner decides only the merge of its pull request, through
   the existing `LANDING` answer and `harness/farm/integrate.sh`.
7. A worker runs, in order: check that the failure reproduces, analyse the
   cause, write the check, see it fail, fix, see it pass.
8. A group is resolved when `scripts/try_failure.py` has confirmed once for
   the group, with one check and one trial, that the failure happened before
   and was prevented after. Every record of the group then becomes
   `enforced`, and `scripts/check_failure_records.py` accepts that one trial
   for every record linked to it as the same failure. Both kinds, `stop` and
   `fix`, count.
   For `stop`, `scripts/try_failure.py` also replays the failing operation, the
   same `input`, at a commit before the mechanism was added, through the hooks
   that commit's `harness/config/hooks.toml` declares for that operation's
   event and tool. The failure counts as having happened before only when
   every one of those hooks lets the operation through and none outputs the
   marker, as it already requires a red `tried.before` for `fix`. If any of
   them stops the operation, for whatever reason, the trial is refused and
   nothing is recorded. `scripts/check_failure_records.py` accepts and checks that earlier
   commit and its result in a `stop` record. The cause and the fix are not
   written into the failure record.
9. A failure that does not reproduce and whose condition is not known stays
   `recorded` and is escalated to the owner. Network checks and links to
   other metadata are not added.

## Owned paths

- `.agent-harness.json`
- `.gitattributes`
- `README.md`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/README.md`
- `_dev/measure/2026-08-12-seats-first-real-panel/briefs.json`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `_dev/skill-policy-handoff.md`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/failures/relations.jsonl`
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
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/failure-auto-resolve.md`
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
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/main-sync.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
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
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/config/settings.toml`
- `harness/farm/attest.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.sh`
- `harness/farm/sim/model.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/exec_guard.py`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_doc_pointers.py`
- `scripts/check_failure_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/git-hooks/pre-commit`
- `scripts/governance_docs.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/render_harness.py`
- `scripts/repo_policy.py`
- `scripts/todo_v3.py`
- `scripts/try_failure.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/script_ownership.json`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/leak-check/SKILL.md`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_harnessctl.py`
- `tests/test_pr_landing.py`

Derived by `scripts/todo_v3.py admit`.

## Execution notes

Owned paths re-derived on readmission: Main agents work each record-only failure through to a resolution


Implemented in lane 161110-1 (worker c29c5ac7):
- Links: `docs/failures/relations.jsonl` (`subject`, `type` = `same-failure`, `object`, `provenance`), written by `scripts/new_decision.py failure-link`; union merge in `.gitattributes`; staged guard compares committed lines as a multiset, so appends anywhere pass.
- Group proof: one trial's `check`/`tried`/`prevented` are copied to every member; the validator accepts a proof carrying any group member's marker and runs each distinct trial once.
- `stop` now requires `tried.before`; `prevented.before` lists each declared hook's `hook`, `exit_code`, `output`. "Lets through" follows Claude Code: not exit 2, no deny/block JSON answer, no marker. Hooks are chosen by `hook_event_name`/`tool_name` in `input` and run as `render_harness.render_hooks` renders that commit's hooks.toml (external scripts and arguments included); an `input` naming no event, or a commit whose hooks do not render, refuses the trial. Round 2: the staged `relations.jsonl` is judged against the staged records.
- Candidates: `collect.py groups` joins links and premise-shape overlap (word Jaccard >= 0.4, backticked spans as one placeholder); on the 325 current records this gives 314 groups, 9 with several records.
- Controller: `failure_workers()` runs in each pass before ready rows; it writes `docs/specs/failure-group-<id>.md`, admits it with `--hold` and releases it (the owner's adoption words quote this Spec's Finished 6). A group is skipped when a recorded member is named by a non-terminal worker Spec, or when every recorded member was named by a finished worker Spec none of whose records listed there as `recorded` became `enforced`. A finished worker that resolved part of its group judged the rest a different failure, so those records get a new worker (Spec `failure-group-<id>-<n>.md` when the name is taken); one that resolved nothing is not restarted.
- Round 3: the worker Spec lists each record's premise and source, so the files a source names, `harness/config/hooks.toml` and a new hook `harness/hooks/<id>.py` fall within the worker's Owned paths; a test file or runner named in a record is written `(a test)` there, since a Spec naming one is refused at admission.
- Round 4: the worker Spec says `relations.jsonl` will be created by the first link, so a worker owns it before any link exists; a refused group is escalated and the later groups still start; only the listing's own lines count as the ids a worker Spec names.
- Round 5: a worker Spec's ids are read only above its `## Execution notes`, so ids a worker names in its notes are not counted; a non-terminal worker row still held (its release failed after admission) is released on the next pass.
- Round 7: a finished worker counts as having resolved something when a record it listed as `recorded` is `enforced` now or was made `enforced` in a commit after its Spec was added, so a resolved group set back to `recorded` gets a new worker.
- Round 9: only `open` worker rows count toward the two at work; a worker waiting on its LANDING merge or blocked on an escalation keeps its records but not a slot. A `tried.before` hooks.toml is rendered by the current renderer; the reference says so.
- Round 14: a parked worker that pass_once sends back to work counts as at work in the same pass's failure_workers, so its free slot is not also given to a new group.
- Owner notice for a reopened `enforced` record (Finished 4) goes through the worker's report and Execution notes, which its PR carries; no new notice channel was added.

Reconciliation cbb2e1f600e7ae6ace1d16ffa24985763501ac1d t-ah-20261029-161110 DONE: Landed PR #27 for 161110-1 at eb8bc3592df5837fc49c9e965171b62b16ed7988

