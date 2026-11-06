# A Spec's Acceptance checks only this work, in the lane, within the limit

## Scope

### The owner's words (verbatim)

- Round 1: 「Acceptance の決まり自体を改善したい。現在は終了できないであろうacceptanceを調査役が作成してしまう傾向が非常に強いため保留が多すぎる。原因調査とかこにどのような保留があったのかの特定、原因の抽象化、分析,改善案の立案までやってほしい」
- Round 2: 「例として、check_test_evidence.py は登録された 224 件のテストを毎回全部走らせ、600 秒の上限を超えていた。テストを走らせるのは agent ではなく裏で動く機械的な supervisor の役目だと考えているので、その前提で acceptance に何を書くべきかも考えてほしい。」
- Round 3, answers to the investigators' questions:
  1. 「既存テストを全部走らせることは、lane の Acceptance にも supervisor にも毎回はさせない。lane ごとには、その lane が変えたファイルを使うテストだけを supervisor が裏で走らせ、Landing の提案はその結果が出てからにする。全件は Landing 後に main で裏で定期的に回すだけにし、誰も待たない。そこで壊れているのが見つかったら failure と TODO にする。」
  2. 「前者にする。check_test_evidence.py はオプションなしでは EVIDENCE の形式確認だけにし、テストの実行はオプションを付けたときだけにする。実行するときは「この差分に関係するテストだけ」も指定できるようにする。」
  3. 「Acceptance のためのテストファイルは作ってよい。ただし lane の中だけに置いて捨てるのではなく、普通の残すテストとして EVIDENCE 行を付ける。後から同じ確認をもう一度できなくなるからだ。「Do not add kept tests」という書き方はやめる。」
  4. 「lane で通せるオフラインの部分だけを Acceptance にして採用し、実測・実機・私の選択が要る部分は別の行に分けて hold にする。」
  5. 「既存の行の Acceptance も書き直す。ただしこの Spec には入れず、決まりが入った後に行ごとに行う。止まっている理由がこれだけの hand-steps を最初にする。」
  6. 「テストの数が多すぎ、1 件ごとも重い(本物の clone や hook 付きの commit をするので 1 件 10〜15 秒)ように見える。EVIDENCE を元にテストケースを管理する仕組み(各テストが何を守っているか、同じものを守るテストや無くなった仕組みを守るテストを外す、変えたファイルからどのテストを走らせるかを決める、重いテストを軽い書き方に直す)も必要になると考えている。これをこの Spec の範囲に入れるべきか、別の Spec に分けるべきかを、1 の絞り込みとの関係も含めて調べて示してほしい。」
- Round 4, answers to the investigators' questions:
  1. 「当面は controller の Landing 準備で走らせ、supervisor ができたらそちらに移す。ただし MacBook が重くなって別の作業に支障が出ないよう、テストを走らせるのは同時に 1 つだけにして他の lane は順番待ちにし、低い優先度で走らせる。」
  2. 「launchd などの OS の仕組みには頼らない。将来ほかの環境にも展開したいので、Mac に依存させたくない。全件実行は時間で回すのではなく、controller が Landing を終えたときに裏で 1 回起動する。main が変わるのは Landing のときだけだからだ。supervisor ができたらそちらに移す。将来 GitHub などに push するようになったら、CI で回す形も考える。」
  3. 「これは main の話で lane は関係ない。見つかった failure 記録と hold の TODO 行は、main_suite.py 自身が controller の ESCALATION と同じように main に commit してよい。commit は agent ではなく harness がする方針だからだ。」
  4. 「一段だけでよい。さらに辿ると共通の部品を変えたときにほぼ全件が走って絞る意味がなくなる。一段で漏れたものは Landing 後の全件実行で拾う。」
- Round 5, answers to the investigators' questions:
  1. 「lane のテストが全件実行の後ろで待つのはそれでよい。ただし全件実行の途中で次の Landing が来たら、走っている分は最後まで走らせ、その間に来た Landing はまとめて、終わった後に最新の main で 1 回だけ走らせ直す。途中で止めてやり直すと、Landing が続いたときに全件が一度も終わらないからだ。」
  2. 「同じテストの失敗について hold 行が開いている間は、新しい failure 記録も行も作らない。別のテストが新しく壊れたときは作る。全件実行で見つかった failure への対応は、main セッションではなく、調べる権限を持つ別の agent に任せたい。main の負担が減り、効率もよいからだ。ただしその対応役を作るのはこの Spec ではなく別の Spec にし、この Spec は hold 行を作るところまでにする。」
  3. 「Landing した main の commit から一時的な worktree を作り、その中で走らせる。main の作業ツリーには他のセッションや私の commit されていない変更が混ざっていて、Landing した commit そのものを確かめられないからだ。」
- Round 6, answers to the investigators' questions:
  1. 「全件実行の上限は全体で 30 分ほどに延ばし、加えてテスト 1 件ごとに 2 分ほどの上限を付ける。全件実行は誰も待たないので 600 秒にこだわる必要はない。終わらないテストが鍵を持ち続ける心配は、1 件ごとの上限で止めて失敗として記録すれば防げる。根本の対策は、テストを外す条件を足すことだ。2026-10-16 の Evidence-Driven Review の決まりで、残すテストは私が認めた保証か実際に見つかったバグに結びつくものだけにしたが、入れる条件しかなく外す条件がないため、約 20 件から 225 件に増えた。守っているコードが無くなったテスト、同じものを守るテスト、長く落ちていない finding のテストのまとめ方などは、テスト管理の別の Spec で扱う。」
  2. 「failure は私が確認するものではない。main_suite.py が自動で作る行に私の言葉を渡したり、私が採用したという決定記録を書いたりしてはいけない。作ったのは main_suite.py だと分かる形で、私の採用を名乗らない記録にする。そのために admit --hold とは別の入口が要るなら、それも Spec に書いてほしい。」
  3. 「ほかに、Acceptance の決め方として次も検討してほしい。調査役が Acceptance のコマンドを先に書く代わりに、Acceptance を「その lane が作ったテストが通る」という決まった形にし、完了の条件を「そのテストが通り、かつレビューの指摘が 2 回続けて 0 件」にする。調査役は Spec に何を確かめたいかを書くだけにする。これをこの Spec に入れるべきか、入れるならどう書くかを示してほしい。」
- Round 7, answers to the investigators' questions (items 3 and 4 of round 6 are held):
  1. 「その案のとおりこの Spec に入れる。lane が新しく作ったテストだけでなく、書き換えたテストも「その lane が作ったテスト」に含める。」
  2. 「round.py がいま求めている、同じ commit で両方のモデル系統の外部チェックが 0 件、という意味でよい。review round を 2 回必須にはしない。」
  3. 「round 4 の答えを変える。全件実行は Landing の直後に走らせるのではなく、私がマシンを使っていない間にまとめて走らせる。Landing の直後に走ると重くて作業の邪魔だからだ。私がいないことは推測せず、私が明示的に出す「離席中」の印で判断する。Claude Code は作業中に自分で caffeinate を起動しているので、caffeinate が動いているかどうかは印にならない。Landing では全件実行が必要だという要求だけを残し、離席中の印があるときに、たまった要求に対して最新の main で 1 回だけ走らせる。印を出し入れする仕組みそのものはこの Spec では作らず、別の Spec にする。この Spec では、全件実行が何を見て印の有無を判断するかと、印が出たときに誰が全件実行を起動するかを決めてほしい。controller は操作をきっかけにしか起動しないので、何も操作しない間に起動されない点も踏まえること。途中で印が消えたとき、つまり私が戻ってきたときの扱い(最後まで走らせるか、テストとテストの間で止めて次に印が出たときに続きから再開するか)も、案として示してほしい。」
- Round 8, answers to the investigators' questions:
  1. 「A にする。私が戻ってきて離席中の印を消しても、走っている全件実行は最後まで走らせる。」
  2. 「印はマシン全体で 1 つでよい。印が表すのは私がこのマシンから離れていることで、全件実行の重さもマシン全体にかかるからだ。」
  3. 「意図して Spec のテストを全部外したときは、その Spec の --spec は通す。テストを外したせいで、後から同じファイルを変える別の行の Landing が止まってはいけない。」
  4. 「スリープ中は止まり、起きたら続きから走る形でよい。スリープを止めること自体は away-mode の Spec で扱う。」
- Round 9, answers to the investigators' questions:
  1. 「過去の EVIDENCE に載っていたことだけでは「意図して外した」とみなさない。それだと lane が誤って別の Spec のテストを消しても黙って通ってしまう。テストを外したことを明示的に記録し、その記録がある Spec の --spec を通す。記録の形と書き方はテスト管理の Spec で決め、この Spec には「外した記録がある Spec は通す」ことだけを書く。」
  2. 「check.py を全部走らせるのでも、テスト以外だけにするのでもなく、重複しているテストだけを除く。EVIDENCE に登録されたテストは先に走らせているので、check.py の側ではそれを飛ばし、登録されていないテストと、テスト以外の検査はそのまま走らせる。登録されていないテストが今どれだけあり、どれくらい時間がかかるかも数えて示してほしい。」
  3. 「Landing 前に lane の関連テストを走らせるときにも、1 件 2 分の上限を付ける。テストを走らせるのはマシン全体で同時に 1 つだけなので、終わらないテストが 1 件あると、他の lane も全件実行も待たされ続けるからだ。」
- Round 10: 「関連テストが限度（全体 600 秒、1 本 120 秒）に収まらないときは、そのテストを限度に収まるように書き換えてよい。限度そのものは変えない。」
- Round 11:
  1. 「前回の「限度そのものは変えない」は取り消す。関連テストの全体の限度を 600 秒から 1200 秒にする。1 本 120 秒の限度は残す。限度に収まらないテストを書き換えることは求めない。どうせ消すテストなので、手間をかけない。」
  2. 「lane 自身の Acceptance にも、1 本 120 秒の限度をかける。」
  3. 「3 と 4 は今はやらない。」 (the investigators' round 10 questions 3 and 4: recording each `scripts/check.py` command's run time in `main_suite.py`, and moving chatgpt-app into guard execution)
- Round 12:
  1. 「B にする。止まったテストや回ってこなかったテストは失敗の記録と保留の行に残し、走ったテストが全部通っていれば取り込みは進める。同じテストは 1 件にまとめ、lane のたびに記録や行を増やさない。」 (option B of the investigators' round 11 question 1)
  2. 「lane 自身の Acceptance の全体の限度も 1200 秒にする。」

Where a later answer differs from an earlier one, the later one holds:
round 12 item 1 replaces, for a related guard stopped at 120 seconds or not
reached within 1200 seconds, item 4's handling of that guard as a failing
Acceptance: it is recorded and held, and the landing goes ahead;
round 12 item 2 replaces the 600-second total of the lane's own Acceptance;
round 11 item 1 replaces round 10 as a whole: the related run's total limit
is 1200 seconds, not 600, and no rewrite of a guard that does not fit is
asked for;
round 7 item 3 replaces round 4 item 2's 「controller が Landing を終えたときに裏で 1 回起動する」;
the rest of round 4 item 2 (no launchd or other OS job, later moved to a
supervisor or CI) still holds. Round 9 item 1 makes only an explicit removal
record, and not an earlier EVIDENCE line, count as removing a Spec's guards
on purpose (round 8 item 3).

### Now: the rule an investigator follows

- `docs/specs/spec-writing.md` says only "Acceptance supplies one executable
  command that checks the outcome." It says nothing about how long the
  command may run, where it runs, what it may depend on, or which existing
  checks it should not repeat. The investigator writes the Spec by that file
  (`skills/investigate/SKILL.md` step 3: the same role "investigates, edits
  `docs/specs/NAME.md`").
- `docs/specs/todo-v3.md` section 2.4 says Acceptance is one command, should
  check what the change touches, must not grow a large test base, and that an
  Acceptance over the 10-minute limit is not fixed as a condition; the
  Controller may replace it with a smaller one. Section 14.2 says running the
  whole suite mechanically so that work stops is to be avoided. These are not
  repeated in `spec-writing.md`, so a Spec is written without them and the
  replacement happens only after the lane has stalled.
- `scripts/todo_v3.py validate`/`admit` refuse an Acceptance that chains,
  pipes, redirects or backgrounds commands
  (`docs/failures/f-ah-20261103-222539.md`).
- `harness/farm/controller.py` `start_check` splits the Acceptance into
  pieces and escalates `missing-path` for a piece that looks like a file name
  and does not exist, and `acceptance-missing` for the placeholder
  `todo_v3.py acceptance-missing --row ...`. Since row t-ah-20261025-154856
  (`docs/specs/start-check-program-body.md`, done) it no longer looks up the
  program after `-c` of `python`, `bash`, `sh` or `zsh` as paths. That row's
  own Acceptance is itself one long `python3 -c` program, and its Spec says
  "Do not add kept tests".
- `scripts/check.py` runs the whole route: every validator, `unittest
  discover -s tests` and one pytest process per `skills/*/scripts/tests`.
  It stops at the first command that fails and runs from the checkout that
  holds the script. It has no option to leave out tests, and it does not run
  `skills/leak-check/tests`, which is not under `skills/*/scripts/tests`.
- Tests `scripts/check.py` runs that the guard execution of
  `check_test_evidence.py` does not run: the suite
  `skills/chatgpt-app/scripts/tests`, whose 48 EVIDENCE lines are
  registered but skipped by guard execution (`SEPARATE_ACCEPTANCE`), and
  the 7 tests of `skills/leak-check/scripts/tests/test_collect.py`, which
  has no EVIDENCE file and is skipped as deferred (`DEFERRED`). Every other
  directory guard execution covers has Git's empty tree as its base, so each
  of its tests has an EVIDENCE line and is a registered guard that
  `scripts/check.py` runs a second time. Three chatgpt-app tests are opt-in
  real-app sends, skipped unless `CHATGPT_APP_E2E=1` (for example
  `test_e2e_reply.py` lines 28-30); recorded runs of the rest were "102
  passed, 3 opt-in real-app tests skipped". No run time of these tests is
  recorded at this snapshot.
- `scripts/check_test_evidence.py` validates every `EVIDENCE.jsonl` and then,
  because `_dev/plan/evidence-driven-review-spec.md` exists, runs every
  registered guard in one pytest child, all within 600 seconds; a timeout is a
  failure. It has no option to run fewer guards. The registered guards are
  the lines after the header of `tests/EVIDENCE.jsonl` (145),
  `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl` (71),
  `skills/codex-ops/scripts/tests/EVIDENCE.jsonl` (10) and
  `skills/leak-check/tests/EVIDENCE.jsonl` (3), 229 at this snapshot;
  `skills/chatgpt-app/scripts/tests` (49) is skipped as having its own
  acceptance. Running every guard already passed 600 seconds once: the run
  stopped at about 41% (`docs/failures/f-ah-20261104-003132.md`).
  `run_guards` refuses an empty guard list. Its deadline and `main`'s
  600 seconds are measured with `time.time()`, the wall clock, which keeps
  advancing while the machine sleeps, so a run interrupted by sleep is
  killed as timed out when the machine wakes.
- Removing a test requires removing its EVIDENCE line in the same change:
  a line naming a test that does not exist is refused ("names a test that
  does not exist"). So every guard removed from main leaves, in main's
  history, a commit whose EVIDENCE file still had that line.
- `tests/test_evidence_guards.py` calls `run_guards` and `check_root`
  directly, not `main`, so a change to what `main` runs by default does not
  change what those guards exercise.
- An EVIDENCE line must carry a guard node id, its ground, `red` (rev and
  assertion), `green` (rev) and status; `green.source_blobs`, which names the
  source files a guard was verified against, is optional and absent from
  some lines (for example `tests/EVIDENCE.jsonl` line 145).
- `harness/farm/controller.py` `landing` runs the lane's Acceptance in the
  lane worktree and then `integrate.sh --check-only` before it marks the
  lane `landing`; `harness/farm/integrate.py` runs that Acceptance again on
  the merge candidate together with the Acceptance of earlier rows that
  changed the same files. A heavy Acceptance is therefore paid at least twice
  per landing. Nothing runs the related existing tests of a lane's change,
  and nothing runs the whole suite on main after a landing. A landing
  preparation that fails other than by `--check-only` exit 5 withdraws the
  LANDING item and escalates to the session with no resume kind, so the
  lane stays parked until the session fixes the Spec or the lane
  (`docs/specs/controller.md` items 4 and 10); only exit 5 sends the lane
  back to a fixing round with `--rejoin-main`.
- Each lane is driven by its own detached `controller.py drive` process
  holding only that lane's lock, so the landing preparation of several lanes
  can run tests at the same time at normal priority. Only the landing itself
  is serialised, by `farm-integrate.lock` in the git common directory.
- `harness/farm/integrate.py` `main`, when a landing returns 0, already
  starts a detached controller run (`_trigger_controller`). The controller
  commits its escalations to main itself under `todo_v3.py`'s queue lock
  (`Controller.escalate`, `V.commit_paths`). `controller.py` `detach` starts
  nothing outside the farm's own checkout unless `FARM_CONTROLLER_ANY_CHECKOUT=1`
  is set, so the temporary repositories of tests do not start real runs
  (`may_start`).
- Landing already checks a commit in a temporary worktree and not in the
  main checkout: `integrate.py` `run_acceptance` adds it with
  `--no-checkout`, writes the files from the object database, creates the
  ignored entries `scripts/check_repo_shape.py` requires
  (`ignored_shape_entries`; without them that check failed on every
  candidate, `docs/failures/f-ah-20261020-145435.md`) and removes the
  worktree afterwards.
- `scripts/todo_v3.py admit --hold` admits a new row without a completed
  investigation, but still needs a Spec file directly under `docs/specs/`
  and non-empty `--owner-words`. It writes a decision unit answering "Which
  implementation specification did the owner adopt?" with `actor=owner` and
  those words as its basis, and commits the queue, the Spec and the unit with
  `commit_paths`, which commits only those paths. It also records the
  caller's `CLAUDE_CODE_SESSION_ID` as the row's `session`. In
  `scripts/todo_v3.py` only `admit`, `migrate` and `reconcile` add rows.
- `docs/specs/todo-v3.md` section 3.9 lets only the Controller add a row
  without owner adoption, and only a Spec derived from an existing Spec;
  section 4.5 says a derived Spec names its parent and takes the parent's
  authority with no new decision unit, and section 4.4 lists derived work
  among the things that get no unit.
- A failure record's provenance needs `date=`, `actor=`, `model=`,
  `observed=` and `git=`; `actor` is free text and `decision` may be
  `UNKNOWN` (`scripts/check_failure_records.py`).
- `scripts/check.py` runs `unittest discover -s tests` and the pytest of
  every `skills/*/scripts/tests`, which run the registered guards again, with
  no time limit on any command.
- A lane's Acceptance runs at least four times: in each review round
  (`skills/herdr-ops/scripts/round.py`, 10-minute limit), in `controller.py`
  `landing`, on the merge candidate in `integrate.py`, and on main in
  `todo_v3.py reconcile --outcome DONE`; `integrate.py` also runs it again
  for later rows that change the same files.
- `round.py` exits 0 (done, which makes the landing request) only when, on
  one commit with a clean worktree, the outside checks of both model
  families completed with no findings, the Acceptance passed and no item is
  open: a check with no findings is repeated on the same commit by the other
  family. Any finding goes to the next round's fixing reviewer.
- An EVIDENCE line's `contract` is free text quoting the owner or naming a
  Spec in prose (for example `tests/EVIDENCE.jsonl` lines 138-145); no field
  names the Spec whose lane made the guard.
- `docs/specs/agent-supervisor2.md` (held) builds a Supervisor that delivers
  notices to sessions; it does not run tests.
- The guard child of `check_test_evidence.py` hands pytest whole test files
  (`pytest_worker`: the files of the expected guards), and its witness fails
  any collected test that is not in the expected list ("executed without an
  evidence record"). So a run limited to some guards of a file that also
  holds other registered guards fails today; a limited run has to pass node
  ids, not files.
- `line_problem` does not refuse fields beyond the required ones, so an
  added EVIDENCE field passes validation. A guard may be named on only one
  line ("is already named on line"), so a guard rewritten by a later lane
  keeps one line.
- The controller has no resident loop and starts only from these calls:
  the end of a landing, a landing refused for a conflict, `admit` without
  `--hold`, `release`, a `close_lane.py` close, `controller.py answer` and
  the end of every driver (`docs/specs/controller.md` item 5; its Non-goals:
  "No resident watcher"). While nobody operates, nothing in the repository
  starts. Claude Code's own `caffeinate` (owner, round 7) is not a sign of
  absence. The one shared state directory outside a checkout today is
  `~/.local/state/agent-harness/` (`docs/specs/agent-sleep-network.md`
  Execution notes: the infrastructure monitor's state).

### Now: what was held, and why (from `docs/TODO.jsonl`,
`docs/human-input.jsonl` lines 1-191 and `docs/failures/`)

1. **Acceptance runs more than this work.** `docs/specs/hand-steps.md`'s
   Acceptance is `python3 scripts/check_test_evidence.py && ...`; the run
   stopped at about 41% of the guards with "verification incomplete"
   (`docs/failures/f-ah-20261104-003132.md`). `docs/specs/failures-json.md`
   runs `scripts/check.py` (the whole route) before its own checks. Escalation
   767ebb5aa9e1b4581c92: an Acceptance that ran a whole skill suite was cut at
   270 s by an unchanged looping test the work did not touch.
2. **Acceptance needs what a lane does not have.** Row t-ah-20261014-163314
   was dropped because "Its Acceptance needs main published"; escalation
   4e9a2c8764cbe3027e8e: live measurements impossible while the owner's off
   file exists; `docs/specs/agent-supervisor2.md` needs
   `RUN_SUPERVISOR_LAUNCHD_TEST=1` (launchd) and three test files that do not
   exist; `docs/specs/chatgpt-issue-wait.md` requires real ChatGPT sends while
   its Acceptance runs only the existing suite.
3. **Acceptance cannot pass until the owner decides.** Escalation
   3d4bbaf60c42bd221552 (t-ah-20261020-022512): the Spec defers the work to an
   owner choice and "Exact Acceptance currently exits 1 as expected".
4. **No Acceptance at all.** Five `acceptance-missing` escalations (rows
   t-ah-20261014-133428, t-ah-20261020-022512, t-ah-20261019-224528,
   t-ah-20261021-142655, t-ah-20261021-154515); two are still pending.
5. **Acceptance names a test file that was never made.** `missing-path` for
   `tests/test_new_todo.py` (twice) and
   `skills/herdr-ops/scripts/tests/test_scratch.py` (still pending, row
   t-ah-20261015-182507 open).
6. **Acceptance is a whole program inlined in `python3 -c`.** Eleven
   `missing-path` escalations named no real file but a piece of the inlined
   program: `c.stdout+c.stderr`, `docs/specs/x.md`, `docs/specs/zz-probe.md`,
   `rounds/x`, `MacOS/ChatGPT`, `t/`, `docs/specs/zz.md`, `rd/round-2.json`,
   `controller.py`, `d/`, `r/`. All were closed by hand
   (「片付け」, 「用が済んだものは閉じてOK」). The misreading was fixed by
   row t-ah-20261025-154856, but an inlined program can still not be read
   or run again as a test.
7. **Acceptance in a form admission refuses.** `failures-json.md` and
   `hand-steps.md` joined commands with `&&`.
8. **Acceptance that does not check the Scope.** Escalation
   eef10125ad976d0036f4: "the supplied acceptance does not detect these
   bare-name references"; `chatgpt-issue-wait.md` Finished items 1-6 are
   measurements in Execution notes no command checks.

Held rows today: four rows with `hold: true` (t-ah-20261029-145740,
-152847, -161110, t-ah-20261031-041828), and open rows t-ah-20261015-182507,
t-ah-20261020-022512 and t-ah-20261021-142655 with pending escalations.

### Abstracted causes

- A. The writing rule names no limits, so an investigator writes "every check
  that proves it" into one command: the whole route, every guard, the real
  service, the published remote.
- B. Running existing tests is put on the Acceptance, that is on the agent's
  lane, although the owner treats it as the mechanical supervisor's job.
- C. Kept tests are discouraged (many Specs say "Do not add kept tests"), so
  the test is inlined as a `python3 -c` program, which `start_check` misread
  until row t-ah-20261025-154856 and which nobody can read or run again
  later.
- D. Work whose result is a measurement, a live behaviour or an owner choice
  is given a command anyway, which either cannot pass in a lane or does not
  check the Scope.

### Finished

1. `docs/specs/spec-writing.md` replaces "Acceptance supplies one
   executable command that checks the outcome" with the fixed Acceptance
   (owner, rounds 6 and 7: 「その案のとおりこの Spec に入れる。」):
   - The investigator writes in Scope what is to be checked: the conditions
     and results the lane's tests must show. The investigator writes no
     Acceptance command.
   - The Acceptance of every Spec is the one command
     `python3 scripts/check_test_evidence.py --spec docs/specs/NAME.md`,
     which `scripts/todo_v3.py admit` writes, as it writes Owned paths.
   - The lane adds or rewrites kept tests for what Scope asks. They stay in
     the repository as ordinary tests, each with its EVIDENCE line naming
     the Spec (item 3), so the same check can be run again later (owner,
     round 3). A test the lane rewrote counts as one the lane made (owner,
     round 7: 「書き換えたテストも「その lane が作ったテスト」に含める。」).
     A Spec does not say "Do not add kept tests", and a test is not inlined
     in `python3 -c`.
   - The work is done as `round.py` already decides: on one commit, the
     outside checks of both model families find nothing and that command
     passes. A second clean review round is not required (owner, round 7).
   - Existing tests are not the lane's: they are run by the mechanical
     process of items 4 and 5 (owner, rounds 2 and 3).
   - The lane's tests run offline in the lane's worktree, with no owner
     action, no live external service or app, no published remote, no
     launchd job and no environment switch. When part of a work's result is
     a measurement, a live run or an owner choice, the Spec covers only the
     part a lane can pass offline and the rest is written as a separate row
     admitted with `--hold` (owner, round 3).
2. `docs/specs/todo-v3.md` section 2.4 says the same and points to
   `spec-writing.md`. `scripts/todo_v3.py admit` writes the fixed command
   into a Spec's `## Acceptance`, replacing what is there. Specs admitted
   before keep theirs until they are rewritten row by row (Non-goals).
3. `scripts/check_test_evidence.py` run without options validates every
   `EVIDENCE.jsonl` as now and does not execute the registered guards.
   An option executes them, with the existing witness and 600-second budget.
   A second option, given a base revision, limits execution to the
   registered guards of the test files related to the change from that base:
   test files the change adds or modifies, and test files that name a
   changed file by path, filename or Python import, by the same one-step
   reference rule `scripts/todo_v3.py owned` uses. It does not follow
   references further: what one step misses is caught by item 5 (owner,
   round 4). A change with no related registered guard executes none and
   passes. A third option, given guard node ids, limits execution to those
   registered guards; an id no EVIDENCE line registers is refused.
   A fourth option, `--spec docs/specs/NAME.md`, limits execution to the
   registered guards whose EVIDENCE line lists that Spec in a new optional
   field `specs`, a list of Spec paths. A lane that creates a guard writes
   its line with its own Spec; a lane that rewrites a guard adds its Spec to
   that line's list and keeps the earlier ones, so an earlier Spec's
   Acceptance, run again by `integrate.py` for later rows that change the
   same files, still finds its guards. A Spec that no line lists is
   refused, as `run_guards` refuses an empty list, so a lane that made no
   test does not pass, and neither does a later row whose lane deleted that
   Spec's guards by mistake. An earlier commit's EVIDENCE line listing the
   Spec does not change this (owner, round 9: 「過去の EVIDENCE に載っていたことだけでは「意図して外した」とみなさない。」).
   The one exception is a Spec with an explicit record that its guards were
   removed: `--spec` then executes nothing, prints that the Spec's guards
   were removed, and exits 0, so a later row that changes the same files is
   not stopped at landing by `integrate.py` (owner, rounds 8 and 9:
   「その記録がある Spec の --spec を通す。」). The form of that record and how
   it is written belong to the test-management Spec (Non-goals), which adds
   reading it to `--spec`; until then no Spec has such a record.
   The `specs` field also covers
   guards under `skills/chatgpt-app/scripts/tests`, which full execution
   skips. Every limited run (change, node ids, Spec) passes node ids, not
   whole files, to pytest, so the other guards of the same file are neither
   run nor reported as "executed without an evidence record".
   The total budget stays 600 seconds unless the caller gives another one
   (item 4 gives 1200, item 5 gives 1800). A per-guard limit may be given
   (items 4 and 5 give 120 seconds). `--spec` always applies a total of
   1200 seconds and 120 seconds per guard by itself, so the fixed command of
   item 1 needs no further option (owner, round 11: 「lane 自身の Acceptance にも、1 本 120 秒の限度をかける。」;
   round 12: 「lane 自身の Acceptance の全体の限度も 1200 秒にする。」).
   A guard still running at the per-guard limit is stopped, the run fails,
   and the guards after it still run within the total budget. A guard
   running when the total budget runs out is stopped too. Stopping does not
   depend on a pytest plugin, which `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` keeps
   out. The output names, by node id and in three separate lists, every
   guard that ran and failed, every guard that was stopped, and every guard
   not reached when the total budget ran out, so items 4 and 5 can tell
   them apart and record each of them. A `--spec` run fails on a stopped or
   unreached guard as on a failing one; only item 4 treats them otherwise.
   The total budget and the per-guard limit are measured with a clock that
   does not advance while the machine sleeps (Python's `time.monotonic()`
   is one on macOS and Linux), not with `time.time()`. A run the machine's
   sleep pauses continues when it wakes, with only its awake time counted
   (owner, round 8: 「スリープ中は止まり、起きたら続きから走る形でよい。」).
   Whenever guards are executed, `check_test_evidence.py` first takes one
   exclusive test lock in the git common directory, waiting while another
   run holds it, so only one test run happens on the machine at a time and
   the others wait in turn; a lane's run waits behind a running full run of
   item 5 (owner, round 5: 「lane のテストが全件実行の後ろで待つのはそれでよい。」).
   When it is started by the `main_suite.py` run that already holds the
   lock, it does not wait on that hold. The total budget starts once
   the lock is held. The pytest child runs at lowered scheduling priority, set with
   Python's own means and not an OS service (owner, round 4).
4. `harness/farm/controller.py` `landing`, after the lane's Acceptance
   passes and before it marks the lane `landing`, runs
   `scripts/check_test_evidence.py` in the lane worktree with execution
   limited to the change from the lane's base commit, a total budget of 1200
   seconds (owner, round 11: 「関連テストの全体の限度を 600 秒から 1200 秒にする。」)
   and a per-guard limit of 120 seconds (owner, round 9: 「Landing 前に
   lane の関連テストを走らせるときにも、1 件 2 分の上限を付ける。」), so one
   guard that never ends is stopped, reported and releases the test lock
   instead of keeping other lanes and the full run waiting. No agent runs
   these tests (owner, rounds 3 and 4: 「当面は controller の Landing 準備で走らせ」).
   `landing` reads item 3's three lists:
   - A related guard that ran and failed is handled as a failing Acceptance
     is today: the lane is not marked `landing` and the failure is escalated
     naming those guards. So Landing is proposed only after every related
     guard that ran has passed.
   - A related guard stopped at 120 seconds, or not reached within the 1200
     seconds, does not stop the landing (owner, round 12: 「止まったテストや回ってこなかったテストは失敗の記録と保留の行に残し、走ったテストが全部通っていれば取り込みは進める。」).
     For those not already covered (item 5's rule), `landing` writes one
     failure record with `actor=controller.py` and `decision: UNKNOWN`,
     naming the lane's checked commit, the row and those guards as stopped
     or not reached, and a derived Spec as item 5 does, adds it as a held row
     through item 6 and commits both to main under the queue lock, as it
     commits an escalation. It then marks the lane `landing` when no related
     guard failed. A guard that is covered gets no new record or row, so a
     guard stopped in one lane after another adds nothing (owner, round 12:
     「同じテストは 1 件にまとめ、lane のたびに記録や行を増やさない。」).
     When writing or committing the record or row fails, the lane is not
     marked `landing` and that failure is escalated.
   Neither limit is raised for any lane: `landing` passes the 1200 and 120
   seconds itself and takes no other value from the Spec, the row or the
   lane. Nothing in this Spec asks the lane, the session or another row to
   rewrite such a guard so that it fits (owner, round 11: 「限度に収まらないテストを書き換えることは求めない。どうせ消すテストなので、手間をかけない。」).
5. Create `scripts/main_suite.py`, the full run on main.
   - Requests. A landing does not run it. Where `harness/farm/integrate.py`
     `main` triggers the controller after a landing that returns 0, it
     leaves one request for a full run in the git common directory (owner,
     round 7: 「Landing では全件実行が必要だという要求だけを残し」). Any number
     of requests cause one run, on the main commit current when that run
     starts (owner, rounds 5 and 7: 「たまった要求に対して最新の main で 1 回だけ走らせる。」).
   - The away mark. `main_suite.py` runs only while the owner's away mark is
     present, and it never guesses absence from idle time, a screen state or
     a running `caffeinate` (owner, round 7). The mark is a file named
     `away` in `~/.local/state/agent-harness/`, the harness's shared state
     directory outside every checkout; an environment variable can point to
     another directory, so tests use a temporary one. Its presence alone is
     the mark; its content is not read. There is one mark for the whole
     machine, shared by every checkout (owner, round 8: 「印はマシン全体で 1 つでよい。」).
     Making and removing the file belongs to another Spec (Non-goals).
   - Who starts it. `main_suite.py start` is the one entry; it returns at
     once and starts the run detached, under the same farm-checkout
     condition as `controller.py` `detach`. The run begins only when a
     request and the mark are both present; otherwise it exits. It is
     called from two places, because nothing starts while nobody operates
     (`docs/specs/controller.md` item 5; owner, round 7: 「controller は操作をきっかけにしか起動しないので」):
     the end of a landing that left a request, which covers a landing
     while the owner is already away; and the command of the other Spec
     that sets the mark, which covers requests left while the owner was
     present. That Spec states that its set command calls
     `main_suite.py start`. No timer, launchd or other OS job starts it,
     and nothing waits for it (owner, round 4).
   - Landings during a run. A run is never stopped by a landing. A request
     left while a run is in progress is kept; when the run ends, it checks
     for requests and the mark again, and if both are present it clears
     the requests and runs once more on the main commit current at that
     moment (owner, round 5).
   - The owner returning during a run (the mark removed). The mark is
     checked only before a run begins. A run in progress goes to its end
     even when the mark is removed meanwhile; it keeps no saved progress
     and its results always cover one whole commit (owner, round 8:
     「私が戻ってきて離席中の印を消しても、走っている全件実行は最後まで走らせる。」).
     After it ends, a request left meanwhile starts another run only if the
     mark is present again.
   - Sleep. While the machine sleeps the run is paused with it and continues
     on waking; the sleep time does not count against the 1800 or 120
     seconds (item 3; owner, round 8). Keeping the machine awake belongs to
     the away-mode Spec (Non-goals).
   - Where it runs. It checks the main commit it runs for in a temporary
     worktree made from that commit, as `integrate.py` makes the landing
     candidate's (no checkout hook, files written from the object
     database, the ignored entries `check_repo_shape.py` requires), never
     in the main checkout, and removes that worktree afterwards (owner,
     round 5: 「main の作業ツリーには他のセッションや私の commit されていない変更が混ざっていて」).
   - What it runs. In that worktree, under one hold of the test lock and
     the lowered priority of item 3, it executes every registered guard with
     that worktree's `scripts/check_test_evidence.py` execution option and
     then that worktree's `scripts/check.py` with the option of item 7, so
     the registered guards just executed are not run a second time while
     unregistered tests and every check that is not a test still run
     (owner, round 9: 「重複しているテストだけを除く。」). `scripts/check.py`
     runs with `CHATGPT_APP_E2E` removed from its environment, so the
     opt-in real-app tests stay skipped and no real ChatGPT send happens.
     The whole run, both together,
     has 1800 seconds; each guard has 120 seconds (owner, round 6:
     「全件実行の上限は全体で 30 分ほどに延ばし、加えてテスト 1 件ごとに 2 分ほどの上限を付ける。」).
     `scripts/check.py` gets what remains of the 1800 seconds and is stopped
     when that runs out. A stopped guard or command releases the test lock
     like any other end of the run.
   - What it records. A failing item is a guard node id that failed or
     reached its 120 seconds, a guard not reached when the 1800 seconds ran
     out, the guard execution ending with no receipt, or the
     `scripts/check.py` command that failed or was stopped. For failing items
     not already covered, it writes one failure record under `docs/failures/`
     that `scripts/check_failure_records.py` accepts, with
     `actor=main_suite.py` and `decision: UNKNOWN`, naming the checked commit
     and those items; writes a Spec under `docs/specs/` that names the record,
     the items and the checked commit and says it is derived from
     `docs/specs/acceptance-rules.md`; and adds it as a held row through item
     6. Its Acceptance runs the failing guards by node id with item 3's third
     option, or the failing `scripts/check.py` command itself; these rows
     do not go through `admit`, and their guards do not list the new Spec,
     so the fixed command of item 1 does not fit them. It commits
     them to main in the main checkout under the queue lock, as
     `controller.py` commits an escalation (owner, rounds 3 and 4:
     「main_suite.py 自身が controller の ESCALATION と同じように main に commit してよい。」).
     An item is covered while an earlier row added through item 6 for the
     same guard node id or `scripts/check.py` command, by `main_suite.py` or
     by item 4, is neither done nor dropped; when every failing item is covered it writes
     and commits nothing (owner, round 5: 「同じテストの失敗について
     hold 行が開いている間は、新しい failure 記録も行も作らない。別のテストが新しく壊れたときは作る。」).
   - It stops at the held row; nothing in this Spec handles the failure
     further.
6. Add `scripts/todo_v3.py hold-failure --by MAKER --spec SPEC --record RECORD`,
   the entry through which `main_suite.py` (item 5) and `controller.py`
   `landing` (item 4) add their rows; `admit --hold` stays as it is. `MAKER`
   is `main_suite.py` or `controller.py`; any other value is refused, and
   so is a record whose `actor=` is not `MAKER`. It refuses a Spec that is
   already registered, a record that does not exist under `docs/failures/`
   or that `check_failure_records.py` refuses, and a Spec that does not
   name the record. It takes no owner words and writes no decision unit,
   because the owner neither adopts nor reviews these rows (owner, round 6:
   「main_suite.py が自動で作る行に私の言葉を渡したり、私が採用したという決定記録を書いたりしてはいけない。」);
   the row takes its authority from `docs/specs/acceptance-rules.md`, as a
   derived Spec does (`docs/specs/todo-v3.md` section 4.5). The row has
   `hold: true`, no `session`, and the reason `MAKER: RECORD found failing
   at COMMIT`, so it shows which program made it. It writes
   Owned paths as `admit` does, uses the same validated, receipted queue
   writer, commits only the queue, the Spec and the record with
   `commit_paths` in a message naming `MAKER` and the record, and
   does not trigger the controller.
   `docs/specs/todo-v3.md` sections 3.6 and 3.9 say this command exists and
   is the only way a row is added without owner adoption outside
   reconciliation.
7. `scripts/check.py` gets an option that leaves out the registered guards
   that `check_test_evidence.py`'s full guard execution runs: the tests of
   every directory that execution covers, read from the EVIDENCE files as
   that execution reads them. With it, `scripts/check.py` runs no command
   whose every test is such a guard (today `unittest discover -s tests`
   and the pytest of `skills/herdr-ops/scripts/tests` and
   `skills/codex-ops/scripts/tests`), leaves such guards out of a command
   that also holds other tests, and runs every other command as now: the
   validators that are not tests, the suite `skills/chatgpt-app/scripts/tests`,
   which full execution skips, and `skills/leak-check/scripts/tests`,
   which has no EVIDENCE file (owner, round 9: 「登録されていないテストと、テスト以外の検査はそのまま走らせる。」).
   A test added under a covered directory with no EVIDENCE line is refused
   by `check_test_evidence.py` validation before this matters. Without the
   option `scripts/check.py` runs everything as now.
8. Create `tests/test_acceptance_rules.py`, with one line per test in
   `tests/EVIDENCE.jsonl` whose `specs` lists `docs/specs/acceptance-rules.md`.
   It checks, in temporary repositories, that `--spec` runs only the guards
   whose line lists that Spec, including one listed with a second Spec after
   a rewrite, does not run or report another guard of the same file,
   refuses a Spec no line lists, and still refuses one whose every line an
   earlier commit had and a later commit removed together with its tests;
   that `--spec` with no other option stops a listed guard that sleeps past
   120 seconds, reports it by its node id as stopped and fails, and has a
   total of 1200 seconds (the clock is replaced in the test);
   that `controller.py` `landing` runs the limited execution with a
   per-guard limit and passes 1200 and 120 seconds whatever the Spec or the
   lane holds; that when a related guard sleeps past that limit and every
   related guard that ran passed, the test lock is free afterwards, one
   failure record with `actor=controller.py` and one held row through
   `hold-failure --by controller.py` are committed to main, and the lane is
   marked `landing`; that a second lane with the same stopped guard, while
   that row is open, commits no new record or row and is marked `landing`;
   that a related guard not reached within the total budget is recorded the
   same way; and that a related guard that ran and failed leaves the lane
   not marked `landing`, whatever else was stopped; that
   `scripts/check.py` with the option of item 7, in a temporary repository,
   does not run a registered guard of a covered directory and still runs an
   unregistered test of a directory with no EVIDENCE file and a check that
   is not a test, and without it runs both; that `main_suite.py` runs
   `scripts/check.py` with that option and without `CHATGPT_APP_E2E`;
   that the budgets do not count time the
   wall clock advances while the run's own clock does not (the clock is
   replaced in the test); that a run whose away mark is removed while it
   runs still runs every guard and records its result; that `admit` writes the fixed command as a
   Spec's Acceptance; that a landing returning 0 leaves a request and, with
   no away mark, starts no run; that `main_suite.py start` with a request
   and the mark runs once on the latest main commit for several requests,
   and with only one of them runs nothing; that
   `check_test_evidence.py` without options exits 0 on valid evidence
   without starting pytest and still refuses malformed evidence; that with
   the execution option it runs the guards; that with the change option it
   runs only the guards of a changed test file and of a test file importing
   a changed file, and not of a file reaching it only through a second
   import; that the node-id option runs only the named guards and refuses an
   unregistered one; that with a per-guard limit a guard that sleeps past it
   is stopped and reported by its node id while a later guard still runs and
   passes; that a second execution waits while the test lock is held; that
   `hold-failure` adds a held row with no `session` and a reason naming
   `main_suite.py`, writes no file under `docs/decisions/`, commits only the
   queue, the Spec and the record, leaves `todo_v3.py validate` passing, and
   refuses a missing record, a `--by` other than `main_suite.py` or
   `controller.py`, and a record whose `actor=` differs from `--by`; that
   a failing guard `main_suite.py` finds while a row `controller.py` added
   for the same guard is open gets no new record or row; that `main_suite.py` checks the given commit in
   a temporary worktree that is gone afterwards and leaves an uncommitted
   change in the main checkout untouched and uncommitted; that, given a
   failing guard, it commits an accepted failure record with
   `actor=main_suite.py` and a held row to main through `hold-failure`; that a second run with the same failing guard while that row is
   open commits nothing, and one with another failing guard commits a new
   record and row; that two requests left during a run cause exactly one
   more run, on the latest main commit, after the first ends while the mark
   is present; and that
   `spec-writing.md` and `todo-v3.md` section 2.4 carry the rules of items
   1 and 2.

### Relation to managing tests from EVIDENCE (owner, round 3 item 6)

- The narrowing of item 3 does not need the test management the owner
  describes: it picks tests from what their files reference, which the
  repository already derives for Owned paths, and not from what an EVIDENCE
  line says a test protects. `green.source_blobs` cannot be used for this
  today because it is optional and missing from some lines.
- The rest of that management (what each test protects, removing tests
  that protect the same thing or a mechanism that no longer exists, and
  rewriting heavy tests) is a judgement made for each of about 229
  registered guards, not a rule change. One such rewrite is already recorded:
  `tests/test_investigate_rounds.py::test_adopt_takes_the_owners_command_spec_and_title`
  went from 6.5 minutes to under 20 seconds by no longer cloning the
  repository (`tests/EVIDENCE.jsonl` line 144). It belongs in its own Spec,
  written after this one lands, together with conditions for removing a
  guard: its code is gone, another guard protects the same thing, or it
  guards a finding that has not failed for a long time (owner, round 6:
  「入れる条件しかなく外す条件がないため、約 20 件から 225 件に増えた。」).
  If that Spec later makes an EVIDENCE line name the files a test depends
  on, item 3's selection can use it instead.
- Until then the full run of item 5 is expected to fit 1800 seconds: the
  one recorded run reached about 41% of the guards in 600 seconds
  (`docs/failures/f-ah-20261104-003132.md`), about 1460 seconds for all of
  them if the rest is no slower. With item 7, `scripts/check.py` no longer
  runs those guards again; it runs its validators, the chatgpt-app suite
  (48 registered lines, about 100 tests with parameters, 3 real-app tests
  skipped) and the 7 leak-check collect tests, each of which makes two
  real Git repositories. Their run time is not recorded; the first full
  run shows whether what remains of the 1800 seconds is enough.
- When that Spec removes a guard, it removes the guard's line and so its
  `specs` entry. A Spec whose guards are all removed keeps an Acceptance
  that passes only if that Spec also writes the explicit removal record
  (item 3; owner, round 9); without it the later rows `integrate.py`
  checks against that Spec are stopped at landing.

### What the fixed Acceptance changes and leaves (items 1 to 3)

- No investigator writes a command, so held kinds 4 to 7 above (no
  Acceptance, a test file never made, an inlined program, a refused form)
  cannot come from the Acceptance line. Kind 2 is still handled by item 1's
  split into held rows. `--spec docs/specs/NAME.md` names the Spec itself,
  which exists at HEAD, so `start_check` passes it.
- Whether the lane's tests check what Scope asks is left to review: a weak
  test passes the fixed command. The outside check's spec-to-code direction
  is the judge, as it already is for an investigator's command written
  before the code (held kind 8).

### When the owner returns during a full run

Settled by the owner in round 8 as option A of round 7: the run goes to its
end (item 5). The owner may feel up to 1800 seconds of awake load after
coming back. No progress is saved between away periods.

## Non-goals

- Rewriting the Acceptance of already admitted Specs. It is done row by
  row after this Spec lands, `docs/specs/hand-steps.md` first (owner,
  round 3).
- Managing tests from EVIDENCE: what each guard protects, conditions for
  removing duplicate, obsolete or long-quiet guards, rewriting heavy guards,
  including a related guard that does not fit item 4's limits (see above;
  owner, rounds 6 and 11), and the form and writing of the explicit
  record that a Spec's guards were removed, with reading it in `--spec`
  (owner, round 9).
- Recording how long each `scripts/check.py` command takes in
  `main_suite.py`'s output, and moving `skills/chatgpt-app/scripts/tests`
  into guard execution and out of `scripts/check.py` (owner, round 11:
  「3 と 4 は今はやらない。」).
- Moving the runs of items 4 and 5 to a supervisor, which does not exist
  yet, and running item 5 in CI after the repository is pushed (owner,
  round 4).
- Handling a failure the full run finds. The owner wants a separate agent
  with the rights to investigate it, made by another Spec; this Spec ends at
  the held row (owner, round 5).
- A new admission gate that judges an Acceptance's meaning
  (`docs/specs/todo-v3.md` sections 9.3 and 14.5).
- Making and removing the away mark, and anything that sets it for the
  owner. Another Spec makes that command; it calls `main_suite.py start`
  when it sets the mark (owner, round 7). Keeping the machine from sleeping
  while the owner is away also belongs to that away-mode Spec (owner,
  round 8).

## Owned paths

- `.agent-harness.json`
- `.gitignore`
- `README.md`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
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
- `docs/failures/f-ah-20261020-153702.md`
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-150809.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-012150.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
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
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261024-150249.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193839.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174022.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-185440.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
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
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261028-194516.md`
- `docs/failures/f-ah-20261028-205112.md`
- `docs/failures/f-ah-20261028-205649.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261031-021032.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261103-225058.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-003132.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/failures/f-ah-20261104-203317.md`
- `docs/failures/f-ah-20261104-204419.md`
- `docs/failures/f-ah-20261105-124447.md`
- `docs/failures/f-ah-20261105-125945.md`
- `docs/failures/f-ah-20261105-135020.md`
- `docs/failures/f-ah-20261105-135632.md`
- `docs/failures/f-ah-20261105-142423.md`
- `docs/failures/f-ah-20261105-150445.md`
- `docs/failures/f-ah-20261105-190804.md`
- `docs/failures/f-ah-20261105-201323.md`
- `docs/failures/f-ah-20261106-011112.md`
- `docs/failures/f-ah-20261106-011152.md`
- `docs/failures/f-ah-20261106-142749.md`
- `docs/failures/f-ah-20261106-182753.md`
- `docs/failures/f-ah-20261107-023547.md`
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
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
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
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/faults.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/exec_guard.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_failure_records.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_test_evidence.py`
- `scripts/check_todo.py`
- `scripts/git-hooks/pre-commit`
- `scripts/investigate.py`
- `scripts/main_suite.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/setup_repo.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/chatgpt-app/reference/ui-contract.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`
- `skills/chatgpt-app/scripts/tests/test_e2e_reply.py`
- `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `skills/leak-check/tests/EVIDENCE.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_acceptance_rules.py`
- `tests/test_evidence_guards.py`
- `tests/test_failure_guards.py`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_todo_idea.py`

Written by `scripts/todo_v3.py admit`.

## Acceptance

`python3 scripts/check_test_evidence.py --spec docs/specs/acceptance-rules.md`

## Execution notes

Owned paths re-derived on readmission: A Spec's Acceptance checks only this work, in the lane, within the limit

