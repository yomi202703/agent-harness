# inv-timeout

## Aim

Starting an investigation does not fail because the Supervisor was busy with
work of its own for a few seconds, and a start that fails anyway does not leave
its name taken. Today the start of strip-comments-ivy in ~/Projects/ivy
(2026-12-13T18:21:31Z) ended with `spawn.py exited 2: {'code':
'supervisor_unanswered', 'message': 'the Supervisor did not answer the request
for what the providers offer: timed out'}`, no agent started, and the owner had
to start the same work again as strip-ivy.

Row: t-ah-2f736ce9f24bfa226643ec0028d3cd56.

## Repository

~/harness/agent-harness

## Scope

The owner's words (verbatim):

- 2026-12-14, on recording the failure: 「deをideaにして」.
- 2026-12-14, asked whether to restart the Supervisor now and run
  `supervisor.py forget` for the 22 vanished repositories (test-leftover
  Scope 5, not yet run): 「実行する」 (done; P6).
- 2026-12-14, after hearing that all 22 came in through the engine's own
  enrollment from where sessions run: 「てかrepo管理もするか？supervisorが」;
  then, offered that the Supervisor watch only the repositories
  `_dev/farm/repositories` lists, the engine's enrollment be removed, a
  listed repository that is gone be reported as a fault without a
  subprocess, and the manual `forget` command no longer be needed:
  「一覧だけにする」.
- 2026-12-14, on what leaves with a repository removed from that list (its
  queue and fault, its farm steps and requests, their `step-N` files, the
  farm part's watch of it): 「全部外す」.
- 2026-12-14, on the process-table read before every request: skip it for
  requests that do not use it, and keep the queue read on the loop:
  「使わない問い合わせで省く」.
- 2026-12-14, on the start side, after hearing that the longest answer
  after the forget was 0.99 s at load average 48: keep both checks and only
  lengthen the wait for `model_lists`: 「待ちを長くするだけ」; and its length,
  offered 20 s (as `page_url`), 10 s or 30 s: 「20秒」.
- 2026-12-14, after the trial (P10) showed that the list alone also drops
  the Supervisor's own checkout, which its config names: keep the queues the
  config names (by default its own checkout) beside the list: 「常に監視する」.
- 2026-12-14, on the two tests of `tests/test_forget_repository.py`, which
  fail because the `forget` command and the ops `forget_repository` and
  `watch` are removed (P10), offered to rewrite them as tests of removal
  from the list or to delete them: 「削除する」.
- 2026-12-14, on a start that fails before a result while another
  investigation linked to it during the start
  (`tests/test_link_while_starting.py`, P10): remove it as any other such
  failure and drop every link that names it, telling the linking
  investigation nothing: 「消してリンクも外す」.
- 2026-12-14, on the findings of the bare check (`[review]`, 7 findings, all
  confirmed against the code): on a `backup` request from a repository not
  listed (sent by `harness/hooks/human_input_stale.py` at each owner input):
  not read, not enrolled, answered with nothing to hand: 「登録せず、渡すもの無しと答える」;
  on the parent's `split NEW` allowance that `spin-off` uses before
  `launch()`: given back when NAME is freed: 「許可も戻す」; on `rpc()`'s
  timeout, which bounds each socket operation and not the whole wait: make
  20 s the bound of the whole `model_lists` wait: 「合計20秒の上限にする」; on
  step 2366 and request 1203 of test-leftover Scope 5, still in the live
  registry: remove them now with `supervisor.py forget`: 「今 forget で消す」
  (done; P12).
- 2026-12-14, on a start that fails before an agent exists: remove what it
  made so that NAME is free, keeping the record of a failure after the tab
  exists: 「消して名前を空ける」.

Now:

- `harness/supervisor/supervisor.py` `rpc()` gives a caller 4 s (`timeout=4`)
  for each of connect, send and each read of the answer line
  (`settimeout` bounds each blocking operation, not their sum). `harness/workers/scripts/providers.py`
  `supervisor_lists()` asks `{"op": "model_lists"}` through it once, with no
  second try, and turns `OSError`/`ValueError` into `ChoiceRefused(...,
  "supervisor_unanswered")`.
- An investigation's start asks that twice within about two seconds:
  `scripts/investigate.py` `starting_checks()` calls
  `providers.start_choice(model, effort, ROOT)` for `start` and
  `providers.inherited_choice(held, parent, providers.supervisor_lists())`
  for `spin-off`, each of which asks `model_lists` through
  `supervisor_lists()` and checks with `check_offered()`, then `launch()` writes
  the investigation's directory and `status.json` and runs
  `harness/workers/scripts/spawn.py`, which calls `providers.require_offered`
  again for the same role and choice. In strip-comments-ivy the first was
  answered and the second timed out: its `herdr/trace.jsonl` holds
  `pin_check` at 18:21:33 and `emit_error` `supervisor_unanswered` at 18:21:37,
  4.1 s after spawn began.
- The Supervisor answers a request only when its single asyncio loop is free.
  The main pass runs `read_files()` synchronously on that loop.
  `read_files(interval=True)`, every `reconcile_seconds` (about 30 s), calls
  `read_queue()` for every repository whose `queue` fault is active, and each
  such call starts with `queue_read_lock()`, which runs `git rev-parse
  --absolute-git-dir` as a blocking subprocess before it finds the repository
  gone.
- A request other than `agent_*` and `page_*`, `model_lists` included, is
  answered only after `connection()` awaits `hold_table()`, which reads the
  whole process table (`ps` and `precise_start` for each process) in a
  thread, although `handle()` for `model_lists` only returns the lists it
  holds. That read does not hold the loop, but it delays that reply.
- The Supervisor's `queues` are filled by two routes. The farm part
  (`harness/supervisor/farm.py` `read_repositories()` → `serve_repository()`)
  enrolls each repository listed in `_dev/farm/repositories` of the harness
  checkout, which `scripts/setup_repo.py` appends to and which the Supervisor
  watches. The engine also enrolls, through `enroll()` → `queue_home()`, the
  repository of any registered session (`register_session`), hosted agent
  (`register_hosted`), lane work (`register_work`) and any cwd a herdr read
  reports for a session, whenever that directory's git common dir has
  `docs/rows`. A request with op `watch` adds a repository to `queues`
  directly. A request with op `backup`, which
  `harness/hooks/human_input_stale.py` sends at each owner input with the
  repository the session runs in, reaches `backup_for()` → `read_queue()`,
  which adds that repository to `queues` too. All 22 vanished repositories
  came in by the engine's routes.
- The farm part's `serve_repository()` makes `_dev/farm/records/docs/rows`
  under each listed repository with `mkdir(parents=True)`, so a listed
  repository whose directory is gone is made again at the Supervisor's start
  and at each read of the list, and is then read with its subprocess.
- A queue is never removed by the Supervisor itself. `supervisor.py forget`
  (op `forget_repository`), landed with test-leftover (9d858eb16, 2026-12-13
  22:10 JST), removes a named repository that is no longer on disk; Scope 5 of
  docs/specs/test-leftover.md says it is run on the live Supervisor, on the
  owner's word, for the 22 vanished repositories once that lane has landed.
  Its row t-ah-3b330be1088725b03d85d7beedcf28d4 is done, the command has not
  been run, and no row holds that step. The running Supervisor (pid 46022)
  started 2026-12-13 17:42:30 JST, before that landing, so it does not have
  the op.
- A failed start keeps its name: `launch()` makes `_dev/explore/NAME/` and
  `status.json` before spawn.py runs and, on failure, records `"state":
  "failed"` there; `new_name()` refuses any NAME whose directory exists
  ("investigation NAME already exists"); `investigate.py resume` passes it
  over ("its start failed"). The failed record also keeps `"agent_state":
  "discussing"`. docs/specs/spec-link.md describes a spin-off whose start fails
  after its directory is made as standing "as an investigation whose `start`
  failed does today". The idea row is not held: strip-ivy started on the same
  row t-ah-b209612132eb3d95d88e46039ebd5660.
- `spin_off()` uses the parent's `split NEW` allowance
  (`investigation_tools.take`, written to the parent's `status.json`) before
  `launch()` runs, so after a failed spawn the same `spin-off` is refused at
  `investigation_tools.gate` with 'its allowance is used up'.

Change:

1. The Supervisor's repositories are the ones `_dev/farm/repositories` of
   the harness checkout lists, plus the queues its config names (by default
   its own checkout, as today), and no others. The Supervisor's `queues` is
   those as last read: a repository added to the list is enrolled; one
   removed from it leaves `queues` with its `queue` fault, its farm steps and
   requests leave the registry with their `step-N` files in the state
   directory, and the farm part stops watching it, as `forget_repository`
   does today. The engine no longer enrolls a repository from a session's, hosted agent's or lane
   work's directory, nor from a cwd a herdr read reports, and the request
   op `watch`, which adds a repository to `queues` directly and which no
   script or harness module outside the tests sends, is removed. A `backup`
   request for a repository that is not among them neither reads nor
   enrolls it, so it hands nothing of that repository; what it hands the
   calling session from the repositories among them is handled as today. A listed repository whose directory is not on disk
   is not read and runs no subprocess, and the farm part makes no directory
   under it; it holds an active `queue` fault saying it is not on disk, and
   it is read again once its directory is there. `supervisor.py forget`
   and the op `forget_repository` are removed (supersedes part of
   test-leftover Scope 5). Its two tests
   `test_the_engine_removes_the_queue_fault_steps_requests_and_files_of_a_vanished_repository_alone`
   and `test_the_running_supervisor_forgets_a_vanished_repository_and_refuses_one_on_disk`
   are deleted with their lines in `tests/EVIDENCE.jsonl`; what leaves with
   a repository is tested by the property test of Change 1.
   `test_what_is_held_of_a_repository_is_its_own_and_no_other`, of
   `holdings_of()`, which the removal still uses, stays.
2. A request whose handling does not use the process table is answered
   without the process-table read: `model_lists`, `audit`, `drop_work`,
   `background` and `backup_unavailable`, whose handling reaches no
   `table()` call. A request whose handling identifies its caller or matches
   processes (`identity`, `whoami`, `show`, `inv_tool`, `register`, `work`
   through `attach_workers()`, `launch`, `launch_target`, `backup`,
   `printed`) reads it as today. The queue read stays on the loop.
3. `providers.supervisor_lists()` waits up to 20 s in all, from the start
   of the connect to the end of the answer line, for the Supervisor's answer
   to `model_lists`, in place of `rpc()`'s default 4 s for each operation,
   with no second try. Both checks stay where they are: `investigate.py`
   `starting_checks()` and `spawn.py`'s check, which is also the check of
   every other agent spawn.py starts. Other requests keep their waits.
4. A `start` or `spin-off` of `scripts/investigate.py` whose `spawn.py` run
   fails with no result (no `attempt_id`) and leaves no entry in NAME's
   `herdr/ledger.json` leaves NAME free: `launch()` removes
   `_dev/explore/NAME/` it made and every link in `_dev/explore/links.json`
   that names NAME (the one `investigation_links.add()` made for a spin-off,
   and any link another investigation made while NAME was starting), without
   a message to the investigation on the other end; for a spin-off it also
   gives back the parent's `split NEW` allowance that `spin_off()` took; and
   the command fails with the reason as today, so the same command can be
   given again. A start that fails
   after `spawn.py` returned a result keeps its record with `"state":
   "failed"` as today. (Supersedes, for the case of a failed spawn, the
   sentence of docs/specs/spec-link.md that a spin-off whose directory was
   made stands as an investigation whose start failed.)

## Verification

- Test: Change 1, as a property: over reproducibly generated histories of
  `_dev/farm/repositories` contents (repositories added, removed, listed
  while not on disk, put back on disk) interleaved with registrations of
  sessions, hosted agents and lane work whose directories lie in listed and
  in unlisted repositories, herdr reads reporting such cwds and `backup`
  requests for listed and unlisted repositories, a
  Supervisor on a state directory of its own ends each step with `queues`
  equal to the listed set as last read; a removed repository leaves no
  queue, `queue` fault, step, request or `step-N` file; a listed repository
  not on disk holds an active `queue` fault, its interval pass starts no
  subprocess, seen through a stand-in for the subprocess runner, and its
  directory is not made again.
- Test: Change 2: a Supervisor whose process-table reader is a stand-in
  that counts its calls answers each request of the list in Change 2 that
  does not use the table with no call, and each that identifies its caller
  with the table read as today.
- Test: Change 3: `providers.supervisor_lists()` against a stand-in
  Supervisor socket that answers `model_lists` after more than 4 s and less
  than 20 s returns the lists; against one that does not answer, and
  against one that sends the answer line in pieces with pauses each under
  20 s that add up to more, it raises `supervisor_unanswered` once 20 s have
  passed from the connect.
- Test: Change 4, end to end: `scripts/investigate.py start` run as `/main
  inv` runs it, with `spawn.py` failing before a result, leaves no
  `_dev/explore/NAME/` and the same command then starts NAME; the same for
  `spin-off`, which also leaves no link of NAME in `_dev/explore/links.json`;
  for `spin-off`, the same command given again passes
  `investigation_tools.gate`;
  the same for a start to which another investigation links while it starts,
  after which no link names NAME (the failing case of
  `tests/test_link_while_starting.py` is rewritten to this);
  a start whose `spawn.py` returned a result and whose next step fails keeps
  `status.json` with `"state": "failed"`.
- Owner: after landing, on the owner's `/main restart`, the probe of P4 is run again
  for the same 240 requests, and `stalls.jsonl` is read for holds of the loop
  in `read_files` and for replies to `model_lists`.

## Preconditions

Measured 2026-12-14 on this machine:

- P1: `~/.local/state/agent-harness/supervisor/stalls.jsonl` keeps the newest
  500 records (`STALL_RECORDS`); on 15:30 JST it spanned 12:57 to 15:30 JST,
  so the records of 2026-12-14 03:21 JST are gone. In those 2.54 h it holds
  303 holds of the loop over 1 s, 298 of them in the part `read_files`, about
  every 30.5 s, median by hour 1.9 to 2.4 s, the longest 6.78 s, 14 of them
  4 s or longer. It holds 197 replies over 1 s; 18 of all records name a
  caller that had left before the answer (`backup` 9, `background` 3,
  `backup_unavailable` 1, and 5 whose line was never read). `model_lists`
  replies took up to 2.88 s, 2.65 s of it before the line was read.
- P2: The live registry's `queues` holds 32 repositories; 22 have an active
  `queue` fault and none of the 22 is on disk (faults since 2026-11-20 to
  2026-12-11: 12 pytest repositories under `test_new_sets_up_the_path_give0`,
  two `/private/tmp` or scratchpad repositories, two farm round scratch
  repositories, two spec-link trial repositories, one TDF explore clone, and
  claude-account-router, fainas and aircombat-ai-2026 under ~/Projects).
- P3: On a copy of the live registry (taken through SQLite's backup API into
  this session's scratchpad), with the process table held as the live pass
  holds it and the real `queue_read_lock`, `read_files(interval=True)` took
  1.27, 1.16 and 1.24 s at load average 12 to 15, of which `read_queue` for
  the 22 faulted repositories was 1.23 s (22 `git rev-parse` subprocesses,
  about 55 ms each). With `queue_read_lock` replaced by one that runs no
  subprocess it took 5 ms.
- P4: 240 `model_lists` requests through `rpc()`, one a second from 15:35:20
  to 15:39:29 JST at load average 11.5 to 15, all answered: median 0.24 s,
  95th percentile 0.96 s, longest 3.70 s, 3 of them 2 s or longer, none 4 s
  or longer. `stalls.jsonl` records 10 of them over 1 s: in 6 most of the
  time was `handled` (from before `hold_table()` to the reply: 0.94 to
  3.68 s, the 3.70 s one included), in 4 it was before the line was read
  (1.28 to 1.75 s, the loop held by `read_files`).
- P6: On the owner's word (2026-12-14, Q0 「実行する」), the main word
  `restart` stopped Supervisor pid 46022 and started pid 73474 at
  9488130d4, and `supervisor.py forget` removed all 22 vanished
  repositories (queue and `queue` fault each; no step or request). The
  registry's `queues` then held 10 repositories, the same 10 that
  `_dev/farm/repositories` lists.
- P7: After the forget of P6, the same probe as P4, 15:46:09 to 15:50:09
  JST with load average rising to 48.6: all 240 answered, median 0.30 s,
  95th percentile 0.64 s, longest 0.99 s. `stalls.jsonl` holds no hold of
  the loop over 1 s from the forget to 15:50 JST, against one about every
  30 s before it (P1).
- P8: On the owner's word (2026-12-14, 「コピーして消す」), the failed record
  `~/Projects/ivy/_dev/explore/strip-comments-ivy/` (status.json, the Spec
  template, an empty `herdr/ledger.lock`, `herdr/trace.jsonl`; ignored by
  ivy's `.gitignore`, named by no other record there, no branch or worktree)
  was copied to `_dev/explore/inv-timeout/strip-comments-ivy-failed/` and
  removed from ivy.
- P9: Lane aa6f3ae2-1 (inv-model) landed as 836e9534d after P10 and P11 ran:
  it changed `scripts/investigate.py` `starting_checks()` and
  `harness/workers/scripts/providers.py` (`start_choice`,
  `inherited_choice`, `investigate_start_choice`), so the trials of P10 and
  P11, based at 9488130d4, predate it.
- P5: The Supervisor answered `supervisor.py whoami` normally on 2026-12-14
  afternoon.
- P10: Trial on a worktree at 9488130d4 with Changes 1 to 4
  (`trial-check-0001.log`, 2026-12-14): 12 failed, 1390 passed, 3 skipped.
  Nine of them failed because the trial's first cut made `queues` the farm list
  alone and so also removed the queues a Supervisor's config names (by
  default its own checkout): `test_supervisor_integration.py` (4),
  `test_kept_wait_restart.py` (4) and `test_chat_page.py::test_a_session_started_from_the_page_is_registered_and_given_what_its_notice_route_missed`.
  With those queues kept beside the list, all nine pass (rerun of those
  files, the same interpreter as `scripts/check.py`). Three kept tests fail
  by the Change itself:
  `test_forget_repository.py::test_the_engine_removes_the_queue_fault_steps_requests_and_files_of_a_vanished_repository_alone`
  and `::test_the_running_supervisor_forgets_a_vanished_repository_and_refuses_one_on_disk`
  (the op `forget_repository`, the `forget` command and the op `watch` are
  gone), and `test_link_while_starting.py::test_a_link_made_while_the_agent_starts_keeps_its_message[True]`
  (a start whose spawn fails before a result while another investigation
  links to it no longer keeps `status.json` with the link message).

- P11: Trial rerun on the same worktree with the queues the config names
  kept beside the list, the two tests of Change 1 deleted and the failing
  case of `test_link_while_starting.py` rewritten as Change 4 says
  (`trial-check-0002.log`, 2026-12-14): the whole check passed, 1400 passed,
  3 skipped. The trial did not show: that the farm part's watch of a
  repository's files stops when the list drops it (the trial leaves that
  watch in place), that the farm part serves again a listed repository
  whose directory comes back, and how the live Supervisor's holds and
  replies change (measured after landing, per Verification).

- P13: Trial on a new worktree at a38a3e442 (after inv-model's landing),
  ended and made again on the owner's word (2026-12-14, 「今の main で作り直す」),
  with the trial of P11 carried over and the findings of the bare check
  added (a `backup` reads only a repository in `queues`; `rpc(...,
  total=True)` for `model_lists`; the `split NEW` allowance given back)
  (`trial-check-0003.log`): the whole check passed, 1409 passed, 3 skipped.
  It did not show what P11 names as not shown, nor the 20 s bound against a
  slow answer, which the Verification's Change 3 test covers.
- P12: On the owner's word (2026-12-14, 「今 forget で消す」), `supervisor.py
  forget` on the live Supervisor (pid 97050, main's code) for the repository
  of step 2366 and request 1203 (a pytest-4090 directory, not on disk):
  'removed queue no, queue fault no, steps [2366], requests [1203]', exit 0;
  `step-2366` and `step-2366.err` are gone from the state directory. This
  completes test-leftover Scope 5.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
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

## Non-goals

- Moving the queue read or any other part of the main pass off the event
  loop (owner, 2026-12-14: 「使わない問い合わせで省く」).
- A command that removes a repository from `_dev/farm/repositories`; it is
  edited as today.
- The waits of requests other than `model_lists`.
- Asking the Supervisor once per start instead of twice (owner, 2026-12-14:
  「待ちを長くするだけ」).

## Execution notes

Lane 2f736ce9-1, worker attempt 007d2d9f115b45dea027bc7f34b86a49, based at 769e76f1f.

What was done, by Change:

1. `harness/supervisor/farm.py`: `read_repositories()` serves each listed repository and, for each served or
   absent one the list no longer holds (the farm's own checkout always stays), `unserve_repository()` closes its
   `drops` watch and calls the new `unenroll` callback; the engine's `unenroll()` (`supervisor.py`, in place of
   `forget_repository`) removes the queue, the `queue` fault, the steps and requests (found by `holdings_of()`)
   and the `step-N` files. A listed repository not on disk is held in `Farm.absent`, enrolled (the engine holds
   its `queue` fault, set in `enroll()` and in `read_queue()`) and not made; `serve_absent()` runs in `schedule()`
   and serves it again when its directory is there, and the farm wakes every 30 s (`ABSENT_SECONDS`) to look. A
   served repository whose directory later goes is moved to `absent` the same way. `enroll()` takes the listed
   path as listed (no `queue_home()` mapping to a main checkout, no `docs/rows` test). The engine no longer
   enrolls from `register`, `register_hosted`, `register_work` or a herdr cwd; the op `watch`, the op
   `forget_repository` and `supervisor.py forget` are removed. `backup_for()` returns `{}` for a repository not in
   `queues`, before it reads or reserves anything.
2. `NO_TABLE_OPS` in `supervisor.py`: `connection()` skips `hold_table()` for those five ops.
3. `rpc(..., total=True)` bounds the whole wait (connect to the end of the answer line) by `timeout`;
   `providers.supervisor_lists()` passes `MODEL_LISTS_SECONDS = 20` with it. Both checks and the other requests'
   waits are unchanged.
4. `scripts/investigate.py` `launch()`: a failure with no `attempt_id` and no `created` entry in the ledger calls
   `withdraw_start()` (removes `_dev/explore/NAME/`, then `investigation_links.drop_name()`, which also drops the
   mirrored entry in another repository's record); `spin_off()` gives the `split NEW` allowance back
   (`give_back_split()`) when `launch()` fails and NAME's directory is not there. A ledger that cannot be read is
   taken to hold an entry, so the record is kept.

Tests: `tests/test_repository_list.py` (Change 1, seeded histories on an in-process engine and farm part, with the
`todo_v3.git` runner counted), `tests/test_table_free_requests.py` (2), `tests/test_model_lists_wait.py` (3, real
time: about 27 s), `tests/test_start_failure.py` and the rewritten failing case of
`tests/test_link_while_starting.py` (4). The two tests of `test_forget_repository.py` and their lines of
`tests/EVIDENCE.jsonl` are deleted; `test_what_is_held_of_a_repository_is_its_own_and_no_other` stays. Round 3
dropped all of these (see below); the lane tests in `_dev/explore/inv-timeout/lane-tests/` check the Verification's
`Test:` items.

Where the work meets a premise or leaves a choice of its own:

- The Spec says a `backup` for an unlisted repository "hands nothing of that repository" while what it hands from
  the listed ones "is handled as today"; the owner's words on the finding are 「登録せず、渡すもの無しと答える」.
  `backup_for()` neither reads nor enrolls such a repository and hands none of its notices, and reserves for the
  session as today, so a delivery owed from a listed repository is still handed (review, 03b84c402).
- A running step process of a removed repository is not stopped: its step row is deleted, so its exit status is
  written to no row (`store.update` finds none) and `process_ended` finds none.
- A queue the config names stays when the list drops it, but its steps and requests still leave (the Spec does not
  say). `read_files()` also reads, with no subprocess, a queue that is not on disk and holds no fault, so the
  fault does not wait for the 30 s interval or for a file notification.
- `read_repositories()` removes nothing when the list file itself is missing, and a removal waits
  `LIST_SETTLE_SECONDS` (0.5 s, in the farm's own thread) and reads the list again before it is applied:
  `setup_repo.py` rewrites the list in place (truncate, then write), so a read can meet it empty, and a removal
  deletes steps and requests.
- The seeded histories run with `file_notifications` off and the farm part driven by calls, not by its kqueue, so
  the watch of the `drops` directory is checked by its bookkeeping (`watches`, `descriptors`, `drop_fds`), not by
  an event.
- Review (03b84c402): the farm part's start also removes, as for a repository dropped from the list, each queue
  the registry held from before the start for a repository the list does not hold (`Farm.held_queues()`), since
  its served and absent sets start empty and would never name such a queue.
- Not done, since it needs the owner's `/main restart`: the probe of P4 for the same 240 requests and the read
  of `stalls.jsonl` (Verification, Owner).
- Round 2 merged main 07adcee08 (ece767176), which brought `scripts/comment_gate.py` into the acceptance command;
  the acceptance at 2a340b35b had failed only because the lane's tree lacked that file. The comments and
  docstrings the lane had added were then removed with `scripts/remove_comments.py` (814a97a61), after which the
  gate exits 0. The conflicts took main's side of the docstrings and the lane's removal of `forget`.
- Round 3 merged main cac9e6fc8 (3f376eff8). Main's test-prune (a705e4768) had deleted
  `tests/test_forget_repository.py` and `tests/test_link_while_starting.py` whole, its checker refuses a `contract`
  line a lane adds, and its Scope has a lane landing after it drop its own Spec-grounded tests. The conflicts took
  main's deletion and main's `tests/EVIDENCE.jsonl`, so `test_what_is_held_of_a_repository_is_its_own_and_no_other`
  (which Change 1 says stays) and the rewritten case of `test_link_while_starting.py` (which the Verification names)
  are gone; the lane's four test files, all `contract`, were then dropped (1f148d14f). They never reached main, so
  `tests/DELETED.jsonl` holds no line for them, as for the lanes that landed after test-prune.
- Round 3 fixed the failure of the lane test listed-repositories-property (c9fe12359): lane work registered in a
  listed repository not on disk made each pass run `git rev-parse` in it through `read_work()` →
  `lane_closed_on_main()` → `records.main_checkout()`; `lane_closed_on_main()` now returns False for a repository
  not on disk without running git, the answer git gave there. All ten lane tests pass, and so do
  `.agent-harness-check` (38 passed) and the comment gate.
