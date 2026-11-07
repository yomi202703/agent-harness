# Run the same tests on macOS, Linux and Windows in GitHub Actions

## Scope

The owner said, in round 2 of the investigation, replacing the earlier "macOS and Linux only, not Windows":

> 他の OS で使ったときに壊れないかの検証を最低保証としてやりたい。対象は macOS・Linux・Windows。1 GitHub Actions で 3 つの OS に同じテストを流す。2 マシンは GitHub が用意する標準のものでよい。3 lane では workflow とそれを確かめる手元のテストまで。push 後の初回結果は私が見る。Windows などで落ちたテストは一覧にして、直すのは別の行にする。4 t-ah-20261020-022512 を置き換える。

In round 3 the owner answered: 「d-ah-20261027-191220 と d-ah-20261027-194106 を見て。非公開リポジトリだが push する前提にする。」, 「流すのはテスト群だけで、scripts/check.py の流れは入れない。実物のアプリや herdr がないと動かないテストは洗い出して、外す理由を書いて。」 and added: 「やりたいのは agent-harness に CI を足すことではなく、ワークフローとしての一貫性。agent-harness から対象のリポジトリを指定して開発し、いつものように lane を切って push まで行い、PR で GitHub Actions が自動で macOS・Linux・Windows のテストを走らせて、その結果を farm が判定するところまでを 1 本の流れにしたい。inv-pr-landing6 の PR の流れとのつながりも見て。agent-harness 自身はその最初の対象。」

In round 4 the owner answered: 「失敗したら取り込まず、再度修正する。」, 「この lane でやる。」 (the farm's judgement of the result), 「workflow は GitHub のリポジトリ単位なので、開発リポジトリにも置く。本体は agent-harness に置き、開発リポジトリからはそれを呼ぶ形にしたい（非公開同士で呼べるか確かめて）。push は開発リポジトリの lane の branch へ行い、PR の結果で判定して、私の一言で main に取り込む。」 and 「agent-harness はすでに GitHub に push 済み（git ls-remote で main がある）。前提を確かめ直して。」

In round 5 the owner answered: 「一覧にある既知の失敗は、その行の番号を付けて対象から外す。それ以外の失敗があれば取り込まずに直す。外した失敗は、その行が直ったら外す一覧から消す。」, 「公開と confirm-publication は済んでいる（publicationBase が記録済み）。」, 「テストのコマンドは各リポジトリが .agent-harness.json に書く。この lane は agent-harness だけを対象にし、開発リポジトリの呼び出し側のファイルは使うときにそのリポジトリごとに足す。」 and 「Access 設定は私がオンにした。」

In round 6 the owner answered: 「.agent-harness.json にテストのコマンドと並べて置いてよい。」 (the known-failure list) and 「A。完了した行の項目が一覧に残っていたら、手元のテストを失敗にする。」 (a row's entries must be gone from the list once that row is done).

In round 7 the owner answered: 「取りやめになった行や、どこにも存在しない行の番号が付いた項目も拒否する。」

In round 8 the owner had an outside review of this Spec checked point by point: correct points are fixed, and nothing beyond the Spec is added (「Spec 以上の機能は足さない。」).

In round 9 the owner answered: 「Python は 3.14 にする（手元と同じ）。」, 「初回の失敗を直す行も普段どおり私が採用する。行はテスト 1 件ごと。」 and 「main との合流での実行はいらない。ただし main への直接 push は PR を通らないので、main への push でも同じ workflow を走らせ、落ちたら気づけるようにする（着地は止めない）。」

In round 10 the owner answered: 「私に知らせる必要はないが、エスカレーションの必要はある。main への push で落ちたら、farm がそれを読んでセッション宛ての ESCALATION を立てる。セッションが原因を調べて直す行の Spec を書き、採用は普段どおり私がする。着地は止めない。」

In round 11 the owner answered: 「この lane の着地後に終わった実行だけを見る。それより後のコミットで緑になった実行がある失敗は立てない。1 つの実行につき ESCALATION は 1 回だけ。」

In round 12 the owner changed how a red run on `main` is handled, replacing the two questions asked after round 11: 「落ちたら即エスカレーションはやめる。main の push で赤になったら、まず agent が直す。直す作業は私が一度だけ採用する常設の修理行で行い、lane と PR を通して 3 OS が緑になれば終わり（エスカレーションしない）。2 回試して緑にならなければ、agent の手に負えない範囲としてエスカレーションする。初回の失敗を 1 件ずつ私が採用するのは、着地直後の初回の実行だけに残す。」 Round 10's escalation to the session, and its session-written fixing row adopted by the owner, now applies only after two repair attempts have failed. Round 11's rules still apply: only runs completed after this lane's landing are judged, a failure already followed by a green run on a later commit is not acted on, and a run raises at most one `ESCALATION`.

In round 13 the owner answered: 「その読み方でよい。」 (the first run right after landing covers this lane's own PR runs and the first `push` run on `main` of this lane's landing commit), 「lane は同じでよい（修正自体がミスっている可能性があるので、同じ lane で直し直す）。push 2 回で緑にならなければエスカレーション。」, 「修理の着地にも LANDINGOK は要る。」 and 「失敗した修理 lane は捨てずに残し、セッションが書く修正行の材料にする。」

In round 14 the owner answered: 「待つ。エスカレーション中は新しい修理 lane を始めず、セッションの修正行が着地したあともまだ赤なら普段どおり修理する。」 and 「エスカレーションの時点で PR は閉じる、ブランチは残す」.

In round 15 the owner answered: 「そのつなぎ方でよい。加えて、main が緑になったら、または修正行が取りやめになったら、待つのをやめる。セッションが行を書かない場合は待ち続ける。」 (the fixing row's Spec names the `ESCALATION` item's id, and the wait ends when that row is finished) and 「ブランチはずっと残す。」

In round 16 the owner answered: 「1 つの ESCALATION に修正行は 1 本だけ。やり方を変えるときは同じ行の Spec を直し、別の行は作らない。取りやめたら待つのをやめる、はそのまま。」

In round 17 the owner answered: 「拒否の仕組みは足さない。1 本だけという決まりと、farm が最初の 1 本だけを見ることで足りる。」 Nothing refuses a second row naming an `ESCALATION` item that already has a fixing row; `scripts/todo_v3.py` is not changed by this work.

In round 18 the owner put into Scope the answer A they gave in lane `190743-1`: 「待ちのあとの修理 lane が 2 回とも失敗したら、その main の run の修理はそこでやめる。controller は、黙ってやめるのではなく、やめたことを記録に残す。修理 lane を 3 本目まで出すことは求めない。」

In round 19 the owner answered: 「修理をやめた記録は、失敗の記録（docs/failures）として残す。」, 「修理をやめたあとは、main が緑になるまで、新しい run が赤になっても修理は始めない。」 and 「修理をやめるときは、PR はマージせずに閉じ、ブランチは残す。」

This Spec replaces row `t-ah-20261020-022512` (`docs/specs/cross-platform-compat.md`). That row's open question, one Linux environment from any OS or the same code natively on each OS, is settled as the second: the same tests run natively on each OS. Its planned `docs/cross-platform.md` is not part of this work.

Where the workflow runs: decision `d-ah-20261027-191220` (superseding `d-ah-20261019-221320`) lets agent-harness be published to its GitHub remote, with publishing kept as the owner's act after a leak scan of everything the push would publish. Decision `d-ah-20261027-194106` keeps that repository private at first. The owner states that GitHub already holds agent-harness's `main` and that the Phase 0 publication and `scripts/repo_policy.py confirm-publication` are done, with `agent-harness.publicationBase` recorded; `docs/specs/inv-pr-landing6.md`'s execution notes also record that GitHub already held the original history. Failure record `docs/failures/f-ah-20261105-121852.md` still says agent-harness is not published, citing the superseded `d-ah-20261019-221320`. `.agent-harness.json` names the repository `yomi202703/agent-harness`, remote `origin` and main branch `main`. agent-harness is the first repository of the flow; the flow is meant to serve any repository the harness develops.

Calling one private repository's workflow from another: GitHub's documentation allows a workflow in a private repository to be called from another private repository only when the called repository's Actions setting permits it (Settings > Actions > General > Access, "Accessible from repositories owned by the user"). The owner states that this setting is now on for `yomi202703/agent-harness`; it is a GitHub setting, not a file in this tree. A call within one repository needs no setting. Workflow-level `env` of the caller is not passed to the called workflow.

How it joins the PR flow of `docs/specs/inv-pr-landing6.md` (row landed): a ready lane's branch `lane/<lane>` is pushed after the leak gate to the configured repository and a PR into the configured main is opened with the owner's `gh` login (`harness/farm/integrate.py`, `_publish_ready`). The farm posts the commit status `farm/acceptance` = success on the head SHA right after the push and before the PR is opened, so it carries the local review and acceptance only. At landing, the owner's second command (`integrate.sh` with `--owner-input`) reads the PR, requires `farm/acceptance` success at the approved head (`pr_status`, which reads that SHA's commit statuses and nothing else), rebuilds the candidate against remote main, and merges with `gh pr merge --merge --match-head-commit`. GitHub Actions jobs report as check runs, which `pr_status` does not read, so today a red Actions run would not stop a landing. The owner's approval is already bound to one head: `committed_landing` accepts the `LANDING` answer only when its evidence names the journal's head and its decision names the PR, `pr_identity` refuses a PR whose head differs from that head, and the merge request carries `--match-head-commit` with it; a lane that pushes again needs a new answer for its new head. That Spec introduced no CI-required checks or branch protection (GitHub's free plan refuses them for a private repository). PR readiness refuses to push any lane until the owner's Phase 0 publication is confirmed (`publication_ready`, which needs the local `agent-harness.publicationBase` that `scripts/repo_policy.py confirm-publication` records); the owner states that it is recorded, so lane PRs can now be pushed.

Current behaviour this work starts from:

- The repository has no CI configuration; there is no `.github/` directory.
- `scripts/check.py` is the validation route. Its tests are `python -m unittest discover -s tests` (10 test modules under `tests/`) and one `python -m pytest -q` per `skills/*/scripts/tests` directory, found by globbing rather than listed (4 now: chatgpt-app, codex-ops, herdr-ops, leak-check). The route stops at the first command that fails. Its other commands read this machine or the ledgers, for example `scripts/check_leak_wiring.py` reads the global `core.hooksPath` hook wiring and `scripts/repo_policy.py check` reads the installed hooks.
- The two chatgpt-app end-to-end tests (`test_e2e_two_cases.py`, `test_e2e_reply.py`) run only with `CHATGPT_APP_E2E=1`; they drive the real ChatGPT desktop app and send real conversations on the owner's account. Otherwise pytest skips them. `test_send_guards.py` in the same suite uses a stand-in app with no app, process or network.
- herdr-ops's live run against the real herdr is `skills/herdr-ops/scripts/smoke_live.py`, a script that refuses to run without `HERDR_OPS_LIVE=1` and `HERDR_ENV=1`; it is not a pytest test file. The herdr-ops suite's guards use constructed process responses, not a running herdr.
- `.gitattributes` keeps every text file LF on checkout, including on Windows.
- `WINDOWS.md` records that whether the harness runs on Windows is unverified (W1).

Finished behaviour:

- `.github/workflows/cross-platform.yml` will be created as the body: a reusable workflow (`on: workflow_call`) with one job per OS on GitHub's standard hosted runners `ubuntu-latest`, `macos-latest` and `windows-latest`. `macos-latest` is an arm64 (Apple silicon) machine, so macOS is tested on arm64 only; the owner accepted GitHub's standard machines. For a PR, each job checks out the PR's head commit (`github.event.pull_request.head.sha`), not the merge commit GitHub's `pull_request` checkout gives by default: the farm reads the result at that head SHA, and at landing it already rebuilds and tests the merge with current main itself (`pr_candidate`); there is no run against the merge with main. For a push to `main`, each job checks out the pushed commit (`github.sha`). The body does not check out agent-harness: the calling repository's token cannot read another private repository, so everything the body runs is written in the workflow file itself. It takes the test commands from the checked-out `.agent-harness.json`, so the body names no repository's tests.
- Every job uses Python 3.14, the version the owner runs locally (`harness/farm/integrate.py` already carries a 3.14-specific load rule), installed with `actions/setup-python`, and installs `pytest`; agent-harness declares no other package. Its steps run under that Python (`shell: python`), not bash or pwsh, so no step depends on the OS's shell. Each command is a list of arguments, run without a shell from the repository root; a first argument `python` means that installed Python (Windows has no `python3`, as `WINDOWS.md` records), and paths are repository-relative with `/`.
- Within a job every command runs even when an earlier one fails; the job records each command's exit code and, after the last command, fails if any was non-zero, so a failed command can never be reported as a successful job (`continue-on-error` is not used for this). A job whose `.agent-harness.json` gives no command fails. A failure on one OS does not cancel the other OSes' jobs, so one run shows every failing test on every OS.
- `.github/workflows/cross-platform-pr.yml` will be created as agent-harness's own caller. It runs when a PR into `main` is opened or its head is updated, so a lane PR opened by the PR flow gets the run without anyone starting it. It also runs on every push to `main`, because commits pushed straight to main, such as the paths `.agent-harness.json` lists under `direct_commit_scope`, pass through no PR; that run's result shows on the pushed commit in GitHub, the farm reads it only to start the standing repair row as below, and nothing reads it to stop a landing. It calls the body by its local path (`./.github/workflows/cross-platform.yml`), which GitHub takes from the same commit as the caller, so a PR that changes the body is tested with its change. A development repository gets its own caller, at the same path `.github/workflows/cross-platform-pr.yml`, with the same trigger and calling `yomi202703/agent-harness/.github/workflows/cross-platform.yml@main`, when that repository starts using the flow; no development repository's caller is added here.
- `.agent-harness.json` gains the repository's test commands. `scripts/repo_policy.py` reads that file and accepts keys it does not check, so the existing settings keep loading. agent-harness's commands are the test suites only: the `tests/` tests and one pytest run per `skills/*/scripts/tests` directory (one process per suite, as `scripts/check.py` runs them). The rest of the `scripts/check.py` route is not run.
- Tests that need the real ChatGPT app or a running herdr are not run, and the reason is written beside each exclusion: the two chatgpt-app end-to-end tests are left skipped by not setting `CHATGPT_APP_E2E`, because they send to the owner's account through the desktop app, which a runner does not have; `smoke_live.py` is not run, because it needs a live herdr and is not a test file. Any further test the lane finds that needs a real app or herdr is excluded only with its reason written the same way.
- Known failures: `.agent-harness.json` also holds, next to the test commands, the list of known failing tests, each with the OS it fails on, the test's full id as its runner reports it, and the id of the row that fixes it. A listed test is left out of the run on that OS only, matched by its exact id: no other test is left out with it. `python -m unittest discover` has no option to leave out one test and pytest's `--deselect` leaves out every test whose id begins with the given text, so neither is used as it is. A test that fails and is not listed fails the job. When a fixing row lands, its lane removes that row's entries from the list, so the test runs on that OS again. An entry is accepted only while its row is unfinished: a row in `docs/TODO.jsonl` whose status is `open`, `waiting_owner` or `blocked`, and whose id is not in `docs/TODO.done.jsonl`. The local test below refuses an entry whose row is `done`, is `dropped`, is in neither file, or is in `docs/TODO.done.jsonl` at all, also when the same id is in `docs/TODO.jsonl` too: that file holds only rows that left the queue finished (`scripts/check_todo.py`), so such an id is not an unfinished row. A row therefore cannot stay done or dropped while its test is still left out, and no test is left out under a row that does not exist.
- The farm judges the run. In `harness/farm/integrate.py`, when the configured main's `.agent-harness.json`, read from the remote main the landing fetches and not from the PR's head, holds test commands, the PR landing requires the cross-platform run in addition to `farm/acceptance`; a PR that removes or empties the commands is therefore still judged by the run. The run is identified by more than the SHA: the farm takes, among the GitHub Actions workflow runs for the approved head SHA with event `pull_request` and workflow file `.github/workflows/cross-platform-pr.yml`, the latest run and its latest attempt, and requires that run's Linux, macOS and Windows jobs each completed with conclusion success. A run of another workflow, a run with event `push` (the run on `main`, whether it passed or failed), an older run or attempt for the same SHA, or a run for another commit never counts. It reads the result at the approved head at each point where it now reads `farm/acceptance`. A failed, cancelled or missing job on any OS refuses the landing: the PR is not merged, the owner's `LANDING` answer is kept, and the report names each failing OS and job so the lane is fixed again. A run still in progress also refuses without merging and says it is unfinished. The merge itself stays the owner's two commands after the owner's word.
- A failed run on `main` is first repaired by an agent through one standing repair row, and escalated only when the repair fails twice. `docs/specs/cross-platform-main-repair.md` will be created as that row's Spec: fix whatever makes the failed `push` run on `main` that its lane is given go red, so that the three OS jobs succeed. The owner adopts it once, with the owner's own words, through the usual queue route (`scripts/todo_v3.py admit`, run by the controller after this lane lands, since a lane does not write `docs/TODO.jsonl`). After that, no repair needs a new adoption. The row is never set `done`. Each repair lane's landing leaves the row `open` for the next failure, and between repairs a controller pass does not start it. The controller finds the row by its Spec path, which only one row can name.
- Which runs are judged: the controller (`harness/farm/controller.py`) has no resident loop. In each controller pass that runs today (only under herdr), it uses the owner's `gh` login to read the GitHub Actions runs with event `push` on branch `main` of workflow file `.github/workflows/cross-platform-pr.yml`, in the repository `.agent-harness.json` names. GitHub starts a `push` run of a workflow only from a pushed commit that holds the workflow file. `.github/workflows/cross-platform-pr.yml` first reaches `main` with this lane's landing, so every such run belongs to the landing commit or a later one and completes after the landing. This lane's own `pull_request` runs are never judged here. The first `push` run, the one with the lowest run number, is the run of this lane's landing commit. It is the first run right after landing, and its failures are handled one test at a time by owner-adopted rows, as described under "What is shown where" below. It never starts the repair row and never raises an escalation. A later run counts as failed when its latest attempt has completed with any OS job not successful (failed, cancelled or missing). A failed run is not acted on when a later commit on `main` already has a successful run, meaning a `push` run of the same workflow on `main` with a higher run number, for a different commit, whose latest attempt completed with the Linux, macOS and Windows jobs each successful. A later run that is still in progress or failed does not hold the earlier failure back. A run still in progress is judged only once a later pass sees it completed. A successful run starts nothing. Failing to read the runs starts nothing, raises nothing and stops neither the pass nor any landing; a later pass reads them again.
- Starting a repair: when a pass finds a failed run that is acted on, the repair row has no open lane, no escalation is in effect and repair is not stopped (both below), the pass starts the repair row's lane. The lane's brief names the latest such failed run: its id and URL, the commit SHA, and each failing OS and job. While a repair lane is open, no second repair lane starts. A failure that arrives during the repair is taken up after that lane lands, if it is still not followed by a green run. The repair lane goes through the usual PR flow: its branch is pushed, the PR's `pull_request` run is judged at landing as above, and the landing needs the owner's `LANDING` answer `LANDINGOK` (decision `d-ah-20261105-150038`), as every landing does; a repair that is green on all three OSes does not land without it. When the repair lane's PR run at its head has all three OS jobs successful and the lane lands, the repair is finished and nothing is escalated. Before landing, the repair lane cannot give itself a green run by excluding the failing test: the local test refuses a known-failure entry that names the repair row, because that row is never finished and its entry would never be removed.
- Escalating after two attempts: an attempt is one pushed head of the repair lane's PR whose `pull_request` run of the caller completed with any OS job not successful. Both attempts are made in the same repair lane, because the first fix may itself be wrong: after the first failed attempt the same lane is fixed again, with that attempt's failing OS and jobs named to it, and its new head is pushed to the same PR as the second attempt. No second repair lane is opened for the same failure. When a repair lane has two such failed attempts, the pass records one `ESCALATION` in `docs/human-input.jsonl` through the controller's existing `escalate`, with recipient `session` and the repair row as its row, so it carries that row's `session`. Its evidence gives the failed `main` run's id, URL and commit SHA, and for each of the two attempts the head SHA, the run's id and URL, and each failing OS and job, and it names the repair lane and its branch `lane/<lane>`. The farm does not push that lane a third time for that failure. When it records the `ESCALATION`, the farm closes the repair lane's PR with the owner's `gh` login, without merging it and without deleting its branch; the repair lane then counts as no longer open. Its branch `lane/<lane>`, on GitHub and locally, and its two attempts are kept for good: neither the farm nor the session deletes that branch, also after the escalation ends or a later repair lands, so the session can read them, and the closed PR, as material for the fixing row it writes. The session that takes the item finds the cause and writes the Spec of a fixing row, naming the `ESCALATION` item's id in that Spec's Scope, and the owner adopts that row as usual (round 10). One `ESCALATION` has exactly one fixing row. When the session changes how to fix it, it corrects that same row's Spec and does not write another row naming the same item's id. The fixing row of an item is the earliest-admitted row in `docs/TODO.jsonl` whose Spec names that item's id; a later row naming the same id is not that item's fixing row, and its status changes nothing about the escalation. Such a later row is not refused: neither `scripts/todo_v3.py admit`, the farm nor the local test rejects it; the one-row rule is kept by the session and by the farm reading only the earliest row. The escalation is in effect from the time it is recorded until the first of these: the fixing row has status `done` in `docs/TODO.jsonl` (a v3 row stays in that file when it is done; `docs/TODO.done.jsonl` holds only swept v2 rows and v3 never appends to it, `scripts/check_todo.py`); the fixing row has status `dropped`, which ends the wait at once and does not move it to any other row; or `main` is green, meaning a `push` run of the caller on `main` with a higher run number than the escalated `main` run, for a different commit, whose latest attempt completed with the Linux, macOS and Windows jobs each successful. While no row names the item's id, and `main` is not green, the escalation stays in effect without limit. While it is in effect, no pass starts a repair lane, whatever `push` runs on `main` fail. Once it is no longer in effect, a pass judges the `push` runs on `main` as above: if a failed run is still acted on (not followed by a green run on a later commit), the pass starts a new repair lane as usual, with its own two attempts; if `main` is green, nothing starts. An attempt failure already named by an escalation, whether pending, answered or withdrawn, is not raised again, so a failed `main` run raises at most one `ESCALATION`, and answering the item does not bring it back. Stopping after the wait: when a repair lane started after an escalation's wait has ended also has two failed attempts for a failed `main` run that an `ESCALATION` already names, repair stops there. The pass raises no second `ESCALATION` for it, does not push that lane a third time, and starts no third repair lane for that run. It closes that lane's PR with the owner's `gh` login, without merging it and without deleting its branch, as at an escalation, so the lane counts as no longer open and its branch `lane/<lane>` is kept for good. The controller does not stop silently: the pass records the stop once as a failure record under `docs/failures/`, written with `scripts/new_decision.py failure` so that `scripts/check_failure_records.py` accepts it, and commits it straight to main as the controller's `escalate` commits `docs/human-input.jsonl` (`docs/failures/*.md` is in `.agent-harness.json`'s `direct_commit_scope`). Its `premise` is that the standing repair row makes the failed `push` run on `main` green within two attempts once the escalation's wait has ended; its `source` is `docs/specs/cross-platform-main-repair.md`; its `broke` names the `main` run's id, URL and commit SHA, the `ESCALATION` item's id, the repair lane and its branch `lane/<lane>`, and for each of the two attempts the head SHA, the run's id and URL and each failing OS and job; its `decision` is `UNKNOWN`; and its `run=` provenance names the `main` run's id, so the record of that run can be found again. The record holds no cause or fix, which the failure record refuses. The stop is in effect from that record until `main` is green, meaning a `push` run of the caller on `main` with a higher run number than the stopped `main` run, for a different commit, whose latest attempt completed with the Linux, macOS and Windows jobs each successful. While it is in effect, no pass starts a repair lane, whatever `push` runs on `main` fail, also for runs newer than the stopped one, and no pass files the stop again: a later pass finds the committed failure record naming that `main` run and treats repair as stopped. Once `main` is green, a later failed run is judged as above and starts a new repair lane, with its own two attempts and escalation. Nothing withdraws an item already raised. The repair row, its attempts and the escalation never block another landing: the PR landing does not read `push` runs. The farm does not notify the owner.
- `tests/test_cross_platform_workflow.py` will be created. Run locally, it fails unless: the caller runs on pull requests into `main` and on pushes to `main` and calls the body by its local path; the body names the three runners, checks out the PR head SHA for a PR and the pushed SHA for a push, sets up Python 3.14 on every OS, runs its steps under Python, runs every command from `.agent-harness.json` on each OS, fails the job when any command's exit code is non-zero or no command is given, does not cancel the other jobs on a failure, checks out no other repository, and does not set `CHATGPT_APP_E2E`; agent-harness's commands cover the `tests/` tests and every existing `skills/*/scripts/tests` directory, so a suite added later without a command fails this test; each exclusion gives a reason; and each known-failure entry names an OS among the three, a test id that names exactly one existing test, and the id of an unfinished row as above. The row rule is shown on ledgers the test writes itself, so it does not depend on what the real ledgers happen to hold: entries naming an `open`, a `waiting_owner` and a `blocked` row are accepted; entries naming a `done` row, a `dropped` row, a row only in `docs/TODO.done.jsonl`, an id in both files, an id in neither and the `open` row whose Spec is `docs/specs/cross-platform-main-repair.md` are each refused. The leaving-out rule is shown on test ids where one id begins with another: only the listed test is left out. With a fake `gh` on `PATH`, as `tests/test_pr_landing.py` does, it shows that the landing merges when the latest run of the caller workflow at the approved head has all three OS jobs successful, and refuses without a merge request when any OS fails, is cancelled, pending or missing, when only an older run or attempt succeeded, when only another workflow's jobs or another commit's run succeeded, when only a `push` event run of the caller succeeded, and when the PR's head removes the commands while main's file holds them. With the same fake `gh`, a controller pass on a temporary repository that holds an `open` row for `docs/specs/cross-platform-main-repair.md` starts that row's lane, and records no `ESCALATION`, for a completed failed `push` run of the caller on `main` that is not the first `push` run. Its brief names that run. The pass starts nothing for: a failed first `push` run, a successful run, a run in progress, a failed `pull_request` run, a failed run of another workflow, a failed run followed by a successful `push` run of the caller with a higher run number for a different commit, or a failing `gh`. It still starts the lane for a failed run when the only later runs are in progress, failed or for the same commit. It does not start a second repair lane while one is open. With two rows whose Specs name the same item's id, the earlier-admitted `open` and the later `done`, the escalation stays in effect; with the earlier `dropped` and the later `open`, it is no longer in effect. With the repair lane's PR showing one failed attempt it records nothing and gives the same lane its next round naming that attempt's failing OS and jobs, without opening a second lane. With two failed attempts it records exactly one session-addressed `ESCALATION` naming the repair row and the repair lane, closes that lane's PR without a merge request and without deleting the branch, does not push it again, and records no further one on a second pass or after that item is answered. While that item's escalation is in effect, a pass that sees a new failed `push` run on `main` starts no repair lane, also when no row names that item's id; after a row whose Spec names that item's id has status `done` in `docs/TODO.jsonl`, and likewise after such a row has status `dropped`, a pass starts a new repair lane for a failed run not followed by a green one, and starts nothing when the latest is green; after a successful `push` run of the caller on `main` with a higher run number for a different commit, the escalation is no longer in effect and a later failed run starts a new repair lane. When the repair lane started after the wait for that escalated `main` run also shows two failed attempts, the pass records no second `ESCALATION`, closes that lane's PR without a merge request and without deleting the branch, does not push it again, and commits exactly one failure record under `docs/failures/` that `scripts/check_failure_records.py` accepts and whose `broke` names that run, the item, the lane's branch and both attempts. On a second pass it starts no third repair lane for that run and files no further record; while no later green `push` run exists, a pass that sees a newer failed `push` run on `main` starts no repair lane; after a successful `push` run of the caller on `main` with a higher run number than the stopped run, for a different commit, a later failed run starts a new repair lane. The kept branch is not deleted in any of these cases. With a successful attempt it records nothing. A repair lane's landing leaves the row `open`. A PR landing whose approved head's `pull_request` run succeeded still merges while a `push` run on `main` has failed and while a repair lane is open. `tests/test_pr_landing.py` keeps passing.

What is shown where: Acceptance shows only the local behaviour above. That the workflow runs on GitHub's three machines, and what it reports there, is shown only by a real run after a push. The first such run happens on this lane's own PR, and the owner reads it. That landing is not yet judged by the farm, because the landing runs the farm code and `.agent-harness.json` of main, which do not hold this change until it lands; the owner's reading of that run is its judgement. From the next landing on, the farm judges every PR as above. For each test that fails in the first run, the lane reports the OS, the test id and the failure in its round; there is one fixing row per failing test, and the owner adopts each such row as for any other row, with the owner's own words, before it is admitted by the usual queue route (`scripts/todo_v3.py admit`, the controller's operation, since a lane does not write `docs/TODO.jsonl`); the lane then adds an entry naming that row and pushes again. Its PR lands only when every OS's job succeeds with those entries left out. The first `push` run on `main` happens when this lane lands. It is the first run right after landing, so a test that fails in it is reported the same way and gets its own owner-adopted fixing row. Only failed `push` runs after that one start the standing repair row, and that happens only once the owner has adopted the row.

## Non-goals

- Fixing tests that fail on Windows, macOS or Linux in the workflow's run. They are listed and fixed in separate rows.
- Adding a caller workflow or test commands to any development repository other than agent-harness.
- Reading the first run; the owner does that.
- Notifying the owner of a failed run on `main`. It is repaired through the standing repair row and escalated only to the session.
- Adopting the standing repair row; the owner does that once after this lane lands.
- GitHub branch protection or required checks; the judgement stays in the farm's landing.

## Replaces

`t-ah-20261020-022512`

4 t-ah-20261020-022512 を置き換える。

## Owned paths

- `.agent-harness.json`
- `.gitattributes`
- `.github/workflows/cross-platform-pr.yml`
- `.github/workflows/cross-platform.yml`
- `.gitignore`
- `README.md`
- `WINDOWS.md`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261006-131848.md`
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
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-150249.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193839.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-022907.md`
- `docs/failures/f-ah-20261026-033534.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-125736.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-200529.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-031836.md`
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
- `docs/failures/f-ah-20261030-020743.md`
- `docs/failures/f-ah-20261030-192720.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261103-225058.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/failures/f-ah-20261104-204419.md`
- `docs/failures/f-ah-20261105-121852.md`
- `docs/failures/f-ah-20261105-124447.md`
- `docs/failures/f-ah-20261105-125945.md`
- `docs/failures/f-ah-20261105-135020.md`
- `docs/failures/f-ah-20261105-135632.md`
- `docs/failures/f-ah-20261105-142423.md`
- `docs/failures/f-ah-20261105-150445.md`
- `docs/failures/f-ah-20261105-190804.md`
- `docs/failures/f-ah-20261105-201323.md`
- `docs/failures/f-ah-20261106-003713.md`
- `docs/failures/f-ah-20261106-004115.md`
- `docs/failures/f-ah-20261106-011112.md`
- `docs/failures/f-ah-20261106-011152.md`
- `docs/failures/f-ah-20261106-135256.md`
- `docs/failures/f-ah-20261107-023547.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-replace-held-draft.md`
- `docs/specs/chatgpt-app-reply-contradicted.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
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
- `docs/specs/cross-platform-main-repair.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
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
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/t-ah-20261017-032330.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/farm/attest.py`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/hookcheck.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/faults.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/global/reference/governance-todo.md`
- `harness/hooks/exec_guard.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks-global/commit-msg`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks-global/pre-push`
- `scripts/git-hooks-global/reference-transaction`
- `scripts/git-hooks/commit-msg`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/pre-push`
- `scripts/git-hooks/reference-transaction`
- `scripts/investigate.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/tests/EVIDENCE.jsonl`
- `skills/chatgpt-app/scripts/tests/test_e2e_reply.py`
- `skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py`
- `skills/chatgpt-app/scripts/tests/test_send_guards.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_cross_platform_workflow.py`
- `tests/test_failure_guards.py`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_todo_idea.py`

## Acceptance

`python3 -m pytest -q tests/test_cross_platform_workflow.py tests/test_pr_landing.py`

## Execution notes

Owned paths re-derived on readmission: Run the same tests on macOS, Linux and Windows in GitHub Actions

