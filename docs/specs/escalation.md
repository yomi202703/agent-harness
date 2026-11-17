# escalation: every lane stop and every third cycle goes to the main session, and findings carry no severity

## Scope

Row `t-ah-20261116-174745`.

### Facts this Spec relies on

- `harness/farm/controller.py` raises a lane review every fifth cycle
  (`REVIEW_PERIOD = 5`; a cycle is a round record with exit 10 or 11, counted
  over every `round_dir` the lane has used). The review is an ESCALATION item
  with evidence `kind: "lane-review"`; `drive_loop` raises it after the round
  and starts the next round without waiting (`docs/specs/lane-review.md`
  Finished 2). The lane stops only when the main session answers with
  `controller.py answer --id ID --owner-question W`, which appends a second
  ESCALATION (`kind: "lane-review-owner"`) that `owner_stop` finds before the
  next round.
- On 2026-11-15 lanes 023659-1 and 022025-1 raised their fifth- and
  tenth-cycle reviews from 03:52 JST; the main session answered at 12:44,
  while both lanes went on repeating one point to rounds 13 and 17.
- In the 26 lanes of `_dev/farm/rounds/` with six or more cycles, read on
  2026-11-16, every lane came back to a point it had already raised; the
  first repeat came at cycle 2 in 8 lanes, 3 in 6, 4 in 7, 5 in 3, 7 in 1 and
  9 in 1. In 9 of the 26 the repeating point was marked `[minor]`.
- `drive_loop` re-runs a stopped round by itself: `--retry` at once for a
  round stopped `died` with no retry spent, `--retry` after
  `INFRASTRUCTURE_PAUSE_S` (60 s) for `infrastructure_hold`, `continue_lane`
  for `exhausted` in a lane not yet continued, and `--retry` for a round
  record without an outcome. In `_dev/farm/rounds/` (read 2026-11-16), 134
  rounds spent their counted retry: 41 went on and 93 ended `exhausted`.
  `died` covers unlike stops: a worker past its deadline (in rounds before
  d-ah-20261110-120551), a pane gone, a PR body refused at landing
  preparation (`landing_input`, 32 of the 93), an outside check or
  acceptance that did not finish, a worker's own `blocked:` status line (a
  herdr `blocked` agent stops `blocked` instead, exit 12).
- Time limits left in a round: acceptance 10 minutes (`round.py`
  `ACCEPTANCE_TIMEOUT_MS`, inside it `todo_v3.py` `ACCEPTANCE_TIMEOUT_S`
  600 s, which also stopped a landing preparation with exit 124,
  f-ah-20261107-203132) and the outside check 30 minutes (`round.py`
  `OUTSIDE_TIMEOUT_MS`, `outside_check.py` `DEFAULT_TIMEOUT_MS`). In the
  round records the outside limit ended a check twice: a ChatGPT check on
  2026-10-20 and a bare Opus check on 2026-11-10 at 00:24 JST, whose window
  began while the Mac slept until 23:56.
- `round.py` `task_text` puts into a worker's brief only the round
  directory's recorded `needs_decision` answers and the lane review's
  judgments. An answer to any other escalation reaches no worker: lane
  202643-1's continued round 202643-1-c2 ran without the main session's
  answer a1d2e8c78ae10f9886c7 in its task.txt and stopped `exhausted` again
  on the same landing check (f-ah-20261115-010205).
- A worker has had no report deadline since d-ah-20261110-120551; its
  retrigger is "A lane waits on a live worker that never reports and nothing
  notices it." In lane 183545-1 round 4 the reviewer printed "API Error: Your
  computer went to sleep mid-response." and went idle; `wait_any.py`
  recorded only `stalled_suspect` and the round waited about 17 hours
  (f-ah-20261115-002006). `scan` ends a settled worker as `died` only when
  the last `API_ERROR_LINES` (15) screen lines match `^\W*API Error:`.
- The main session cc39361b raised no turn between 03:22 JST on 2026-11-15
  and the owner's prompt at 12:43, although lane reviews for it were
  recorded at 03:52 and 03:57; both reached it through the UserPromptSubmit
  backup path. The Supervisor's registry holds that session with `agent:
  null` and `cannot_wake: "no wake route for this runtime or target"`:
  `wake_kind` returns the waiter route for a Claude Code session only when
  `session.get('agent')`, the herdr agent's name, is set
  (`harness/supervisor/supervisor.py` `wake_kind`).
- A finding carries a severity chosen by the agent that writes it: the fixing
  reviewer's report lines `- [blocking|minor] path:line sentence` and its
  verdict `ok`, `changes-needed` or `blocking`
  (`harness/workers/scripts/_common.py`, parsed by
  `harness/workers/scripts/review_summary.py`), and the outside check's
  `severity` field (`harness/workers/scripts/outside_check.py`). `round.py`
  uses it three ways: a round is done (exit 0) while every open item is a
  `[minor]` reviewer or outside finding (`minor`, `record["done"]`); an
  outside check with only `[minor]` findings is repeated by the other family
  (`outside_check`); and a round with a `[blocking]` item exits 11 instead of
  10 (`round_verdict`, `EXITS`).

### Finished behaviour

1. **Every third cycle.** The controller raises a lane review on every third
   cycle of a lane: cycle 3, 6, 9, and so on, counted as today over every
   `round_dir` the lane has used. The period is fixed at three, with no
   option (owner, 2026-11-16: 「とりあえず3週にしましょう」).
2. **The lane stops on its review.** A lane review is an ESCALATION like any
   other the controller raises. When `drive_loop` raises it, the lane's state
   becomes `waiting` on that item and no further round starts. When the main
   session answers it with `controller.py answer --id ID --text W`, the lane
   resumes with its next round, and W is kept in the lane's per-lane record
   and reaches every later worker of the lane as it does today
   (`docs/specs/lane-review.md` Finished 4). The decision text of the review
   item says that the lane is stopped until the item is answered.
3. **No owner question command.** The main session that wants the owner's
   view asks the owner itself before it answers the review, and answers with
   `--text` (d-ah-20261115-025440: every item is the main session's).
   This narrows that unit, whose choice keeps `answer --owner-question W` to
   hold a lane while the main session asks: under item 2 the review itself
   holds the lane (owner, 2026-11-16: 「waitingというか、escalationではないのかい？」).
   `controller.py answer --owner-question`, the `lane-review-owner` item kind
   (`REVIEW_OWNER`), `owner_stop`, the `owner_questions` list of the per-lane
   record, the `REVIEW_OWNER` resume branch of `drive_loop` and the
   `--owner-question` part of `answer_hint` are removed.
4. **Findings carry no severity.** A finding is one line
   `finding: path:line sentence` (`finding: sha:1 sentence` on a commit
   message), from the fixing reviewer and the outside check alike; neither
   is asked for, nor gives, a severity. The label `finding:` only marks the
   line's kind, as `verdict:`, `checks:` and `closed:` do (owner,
   2026-11-17: 「OK」). The reviewer's verdict is `ok` or `changes-needed`.
   In the reviewer's report (`review_summary.py`), a finding is a line that
   begins `finding: `, where today a line that begins `- [blocking] ` or
   `- [minor] ` is; one without `path:line` is located at `report:1` as
   today, and every other line, a note or a fixed list among them, is
   counted in `ignored` as today. `outside_check.py` records each finding of
   a family in the same form. `round.py` reads a finding that an earlier
   round stored with its tag (`- [blocking] path:line sentence`,
   `- [minor] path:line sentence`) as the same finding in the new form, so
   a lane open when this work lands keeps its stored findings (`located`,
   `prior_findings`).
   The outside check's answer schema has no `severity`, and neither has the
   finding schema of `skills/barecheck/scripts/bare.py`, which serves the
   Opus outside check and the owner's `/barecheck` alike (owner,
   2026-11-16: 「消す」). In `round.py`:
   - a round is done (exit 0) only when no item is open, with the other
     conditions of `record["done"]` unchanged; `minor` is removed (owner,
     2026-11-16: 「minorとblockingはagentの主観に依存してしまう」,
     「区別を無くしたい」);
   - an outside check with no findings is repeated on the same commit by the
     other family, in place of one with only `[minor]` findings;
   - exit 11 and the round verdict `blocking` are removed; a round with open
     items exits 10, and the controller treats exit 10 as it treats 10 and
     11 today.
5. **Every stop goes to the main session.** The controller starts nothing
   again on its own after a round stops (owner, 2026-11-16: 「本来,自動retryって必要ないものなはずなんですよね。全部ツール側のバグによるものな気がするし、何ならmainに届くものをみてみたい気持ちもある.なのでaにしたい.」).
   Where `drive_loop` today re-runs by itself, it instead sets the lane
   `waiting` on an ESCALATION raised through `waiting`, whose decision text
   names the round, its stage, its stop state and its error code and
   message, or, for a record without an outcome, that the round has none:
   - a round stopped `died` with no retry spent, which today it runs again
     at once with `--retry`;
   - a round stopped `infrastructure_hold`, which today it runs again with
     `--retry` after `INFRASTRUCTURE_PAUSE_S`; that constant is removed;
   - a round stopped `exhausted` in a lane not yet continued, which today it
     continues at once into a new `L-cN` directory (`continue_lane`);
   - a round record without an outcome, left by a lost driver, which today it
     runs again with `--retry`.

   When the main session answers such an item with `controller.py answer`,
   the lane resumes by a prompt, not by a recovery flag: whatever the stop's
   kind, the controller starts the next round in the same round directory,
   as it does today for an answered `terminal` stop, and the workers of that
   round are told in their brief why the lane stopped and what the main
   session answered (item 6) (owner, 2026-11-17: 「retry引数よりも,
   プロンプトの方が良いんじゃないんですか？変にコードだけで縛るよりも汎用的で良いと感じた。止まった原因とかも一緒に説明したらagentが納得して再開するだろうし.」;
   the same directory, 「a」). Because the lane stays in its directory, the
   findings not yet closed and the open items of earlier rounds reach the
   next round's brief through the directory's history as they do today. In
   `round.py`:
   - a plain call whose last round stopped (`died`, `infrastructure_hold`,
     or `exhausted` in a record stored before this work) is accepted as it
     is today after `terminal`: it closes the stopped round's tabs with
     `cleanup.py --discard-unfinished`, keeping their screens, and
     allocates the next round. A last round without an outcome is first
     recorded `died` (`controller_died`), as today. A last round stopped
     `needs_decision` or `blocked` still refuses a plain call
     (`round_incomplete`), except one that crossed a reboot: `drive` stops
     an unfinished last round that crossed a recorded reboot, a
     `needs_decision` one included, as `infrastructure_hold` with code
     `reboot_recovery` before it checks the call, as today, so the
     controller's plain call after the main session's answer is accepted;
   - a stopped round anywhere in the history no longer refuses the
     directory (`round_incomplete` for an unfinished earlier round applies
     only to rounds without a stop state), and `handed_items` skips any
     stopped round without items of its own, as it skips a `terminal` one
     today;
   - the round after a stopped round whose writer had not published its
     report has the writer again (`WRITER_ROLES`), and the history check
     that ties `WRITER_ROLES` to loop round 1 accepts such a round. This
     narrows d-ah-20261013-124703 (a writer works loop round 1 only) by
     the owner's 「a」 of 2026-11-17, which chose it.

   A reboot is resumed the same way, never in place (owner, 2026-11-17:
   「b.」). A round stopped `infrastructure_hold` with code `reboot_recovery`,
   and an answered worker question (exit 12) whose asking worker predates a
   reboot, go on with the next round in the same directory once the main
   session answers, and that round's workers are told in their brief that the
   round crossed a reboot, at which stage, and what the main session
   answered; the restored worker's conversation is not carried over. Removed:
   the controller's `reboot` resume kind, its `held_answer` and the
   `--retry` it runs for a question asked before a reboot
   (`asked_before_reboot` now only chooses this route over `deliver.py`);
   and `round.py`'s in-place recovery: `recover_reboot`, `release_resting`
   and the `pending`, `resting`,
   `unspent_retry` and `no_replay_answer_ids` keys of a record's
   `reboot_recovery`. Kept as today: `round.py` stops a round that crossed a
   reboot as `infrastructure_hold` with code `reboot_recovery`
   (`reboot_events` and the `stop` in `drive`); `reboot_hold`, whose callers
   are all removed, goes too. Kept as well: `wait_any.py`, `cleanup.py`,
   `spawn.py` and `deliver.py` do not observe, close, spawn on or deliver to
   a pane recorded before a reboot (`predates_reboot`), so the cleanup
   before the next round leaves such tabs open. In `_dev/farm/rounds/`, read on
   2026-11-17, no round record holds the code `reboot_recovery`.

   `round.py` has no retry (owner, 2026-11-17: 「削除する.」). A stopped
   round stays stopped, and a lane goes on only with its next round.
   Removed: the `--retry` option, `prepare_retry`, the counted retry
   (`retry_count` and the `retries` list of a new record, and the
   `round_retry_exhausted` refusal), the `exhausted` stop state that
   `harness/workers/scripts/_worker_failure.py` `policy` and `persist_stop`
   give a second failure, `round.py`'s turning of a retried `died` round into
   `exhausted`, and `--retry` in `round.py`'s usage text and in the
   `--rejoin-main` refusal. A worker gone or a transient failure stops a
   round `died`. A round record stored before this work with `retry_count`
   or stop state `exhausted` is read as today, and its answered escalation
   resumes like any other under this item. In the controller, the
   `exhausted` resume kind, the `continued` test of `drive_loop` and
   `continue_lane` are removed: no new `L-cN` directory is made. A lane
   whose state already names an `L-cN` directory goes on in it, and cycles
   are still counted over every `round_dir` the lane has used (item 1). `--resume` for an answered `needs_decision` or a `blocked`
   worker is unchanged. `scripts/status_view.py` lists under Stopped each
   lane waiting on an ESCALATION of this item, where today it lists lanes
   and rounds stopped as `exhausted`.
   A failed landing preparation after a round that exited 0 (resume kind
   `landing`) resumes the same way: once the main session answers, the
   controller starts the next round in the same directory, whose workers
   are told the failure and the answer (item 6), where today it prepares the
   landing again on the same head with no worker.
   A driver that finds a round outcome `round.py` persisted after the
   driver was lost reads it as today (`recovered`); that is no re-run.
   A lane that could not be opened is held the same way. When `starting`
   closes a lane and escalates `open_lane.py refused the start`
   (`open-refused`) or a start refusal (`start-refused`), the ready-row loop
   of `pass_once` starts no lane for that row, and `plan` lists none for it,
   while that ESCALATION is pending; once the main session
   answers it, the pass that `controller.py answer` starts opens the row
   again (owner, 2026-11-16: 「OK」): a row from the ready-row loop as a
   ready row, and a row opened from an investigation's worktree (the
   `adopted` path of `pass_once`, whose lane state records `tree`) from that
   worktree, which the item's evidence records and the pass hands to
   `pass_once` as its `adopted` request. Today a ready row is opened again
   by the next pass at once while its item stays pending
   (f-ah-20261114-012229), and an adopted row is opened again by nothing
   until the main session starts a pass with its `adopted` request by hand
   (f-ah-20261114-001843).
6. **An answer reaches the round that resumes.** When the main session
   answers an ESCALATION of a lane with `controller.py answer --id ID --text
   W`, W is added to the brief of the workers of the first round the lane
   starts after that answer; `round.py` `task_text` adds it beside the recorded answers, and
   the round record keeps it. A later round does not get it. For a stop of
   item 5 the brief also holds the item's account of the stop: the stopped
   round, its stage, its stop state, its error code and message and, for a
   worker ended under item 7, the saved screen's path. The stopped worker is
   gone by then (closed, dead or ended without its report), so the answer
   goes to the round's new worker (owner, 2026-11-16: 「a」). Three kinds keep their own route: an answer to a
   worker's own question (exit 12, `needs_decision`) is delivered to the
   asking worker by `deliver.py` as today; the answer to a `blocked`
   worker's item acknowledges input or approval the main session gave the
   live worker itself, and `--resume` rechecks that worker without sending
   it anything, as today; and a lane review's answer reaches every later
   worker through the per-lane record (item 2).
7. **A worker whose turn ended without its report has stopped.** In
   `harness/workers/scripts/wait_any.py` `scan`, a worker whose herdr status
   has been `idle` or `done` for the grace period (`DEFAULT_GRACE_MS`, 10 s)
   with no published report ends as `died`,
   whatever the cause, and its pane's last screen is saved under the round's
   `screens/` directory as `scan` saves it today. Where today it records
   `stalled_suspect` and the round goes on waiting, the round now stops, and
   the controller escalates it under item 5 with the saved screen's path in
   the item's evidence and decision text; the main session reads the cause
   there. No text on the screen is matched: the `API_ERROR` pattern,
   `API_ERROR_LINES` and the `api_error` branch of `scan` are removed (owner,
   2026-11-16: 「そもそもapierrorであるかどうか、という判定方法自体筋がわるい。」).
   A `launched` worker keeps today's `stalled_suspect` event.
   This narrows d-ah-20261110-120551, whose choice ends a worker as `died`
   only when its pane or process is gone and leaves a live worker that is
   stuck to the supervisor: its retrigger, "A lane waits on a live worker
   that never reports and nothing notices it", was seen in lane 183545-1
   (f-ah-20261115-002006), and a live worker whose turn has ended without
   its report is now ended by `scan` (owner, 2026-11-16: 「OK」). A worker
   that is `working` still has no deadline.

   A worker does not end its turn to wait (owner, 2026-11-17: 「そもそもそんなことさせない、も候補に入れられるけどね」,
   「回さないようにするでいいと思うが」). Today a Claude Code worker can
   leave a command running in the background and end its turn, and herdr
   then shows it `done` while it waits: in `_dev/farm/rounds/` (read
   2026-11-17), 196 of the 230 worker attempts that `scan` marked
   `stalled_suspect` from `idle` or `done` later published their report,
   and the jobs the workers named in `paused:` lines were test runs,
   acceptance and `scripts/check.py`. So `harness/workers/scripts/flags.py`
   `claude_args` starts every Claude Code worker with:
   - `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`, which removes
     `run_in_background` and stops Claude Code moving a timed-out command or
     a subagent to the background (Claude Code environment variables
     reference);
   - `BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS` at 86400000
     (24 hours), so that a foreground command such as the common check is
     not cut off; Claude Code has no setting without a limit, and the owner
     needs none (「時間制限って必要なの？」);
   - the `Monitor`, `Agent` and `Workflow` tools denied: a lane has no use
     for Monitor, which still runs in the background, and no worker starts a
     subagent, which a workflow also starts and runs in the background
     (owner, 2026-11-17: 「laneのやつが使いたくなることはなさそうだ」,
     「subagetを使わせないでOK」).
   The brief's rule "Before ending a turn with a job still running, append
   `paused: <job> until <condition>`" (`harness/workers/scripts/_common.py`)
   is removed, and with it the `paused` status kind: the `paused` flag of
   `wait_any.py`, the `paused` field of `harness/workers/scripts/pending.py`
   and the `paused` worker state of `scripts/status_view.py`. A Codex worker
   is started as today.
8. **An escalation wakes the main session.** `harness/supervisor/supervisor.py`
   `wake_kind` gives the `asyncRewake` waiter route to every Claude Code
   session the owner operates in herdr that is not a herdr-ops worker,
   whether or not herdr's agent list gives its pane an agent name; a session
   in a herdr pane counts as in herdr. A new ESCALATION addressed to such a
   session therefore reaches it as input through its waiter, like a
   subagent's reply, without the owner typing first. The route table of
   `docs/specs/agent-supervisor2.md` item 8 is unchanged.

   A merged lane reaches the main session the same way (owner, 2026-11-17:
   「mainに知らせるべきだ」, 「b」). When `harness/farm/integrate.py`
   `follow_remote`, which every controller pass runs first (`follow_main`),
   fast-forwards local main over a lane's close record (`closed_by`), it
   writes, before it removes that lane and its row's material, a `LANDED`
   item to `docs/human-input/` for that lane, addressed to
   the row's origin session as an ESCALATION is, whose decision text names
   the lane, the row and the merge. The Supervisor delivers `LANDED` as it
   delivers `LANDING` and `ESCALATION`, and the main session resolves it
   with `controller.py answer --id ID --text W` (`answer_item` accepts it);
   the answer resumes no lane and opens no row, and the pass that
   `answer` starts, as it does after every answer (`detach`), runs as any
   pass does. The pass that brings in the merge is any pass
   that runs today: nothing is added that starts a pass on a merge (see
   Follow-ups).
9. **Acceptance has no time limit.** The acceptance stage runs the tree's
   common check until it ends (owner, 2026-11-16: 「checkpyがクソだから、落ちたやつだ。多分今後はもう落ちないと思う.　廃止していいだろう」).
   Removed: `round.py`'s `ACCEPTANCE_TIMEOUT_MS`, its
   `--acceptance-timeout-ms` option and `ARG_DEFAULTS` entry, and the
   `acceptance_timeout` refusal; and `scripts/todo_v3.py`'s
   `ACCEPTANCE_TIMEOUT_S` with the exit 124 "acceptance exceeded" result of
   `run_acceptance`, which `round.py`'s acceptance and the landing
   preparation both run.
10. **The outside check has no time limit.** Each family's call runs until
    it ends (owner, 2026-11-16: 「３０分は廃止」); a call that exits without an
    answer stops the round as today and is escalated under item 5. Removed:
    `round.py`'s `OUTSIDE_TIMEOUT_MS`, its `--outside-timeout-ms` option and
    `ARG_DEFAULTS` entry; `harness/workers/scripts/outside_check.py`'s
    `DEFAULT_TIMEOUT_MS`, its `--timeout-ms` option, the deadline that the
    turns of one outside conversation share (each part of a split material
    has its own conversation) and the "gave no final answer within"
    refusal.
    `outside_check.py` passes `None` as the timeout to
    `skills/barecheck/scripts/bare.py` `check` and `timeout=None` to the
    Codex client's `run_exec` (`skills/codex-ops/scripts/client.py`, whose
    default is `TIMEOUT`, 1800 s), and each runs its call without a limit;
    the codex-ops default is unchanged for its other callers.
11. **Text that describes the old behaviour.** The comments and docstrings of
   `harness/farm/controller.py`, `harness/workers/scripts/round.py`,
   `harness/workers/scripts/outside_check.py`,
   `harness/workers/scripts/review_summary.py`,
   `harness/workers/scripts/_common.py`, `harness/workers/scripts/wait_any.py`,
   `harness/workers/scripts/_worker_failure.py`, `scripts/status_view.py`,
   `scripts/todo_v3.py` and `skills/barecheck/scripts/bare.py` that describe the five-cycle period,
   the lane going on during a review, `--owner-question`, a finding's
   severity, the acceptance or outside check time limit, the controller re-running a
   stopped round on its own, a retry or `exhausted`, or a reboot recovered in place are
   rewritten to the behaviour above. These `.md` files describe the old
   behaviour and are rewritten in the same work:
   - `harness/config/infrastructure-monitor.md` (「the farm controller runs
     that retry itself once the outage closes」);
   - `docs/specs/lane-review.md` (the Scope paragraph on an exhausted lane
     resumed without the main session's review, Finished 1 period, 2, the
     owner question of 5);
   - `docs/specs/infra-failure-phase2.md` items 2 and 3 (a held failure that
     spends no normal retry);
   - `docs/specs/discard-words.md` item 9 (`--owner-question` stays);
   - `docs/specs/supervisor-owns.md` (the lane review as an open item that
     does not hold the lane);
   - `docs/specs/check-skill.md` item 7 and `docs/specs/check-skill2.md`
     item 6 (the repeat of a check without a blocking finding);
   - `docs/specs/check-skill2.md` items 2, 3 and 4 (the outside check's
     30-minute `--timeout-ms` for each `bare.py` call, a finding's severity
     of blocking or minor, and the lane line `- [severity] path:line
     sentence`; the investigation's `CLAUDE_TIMEOUT` is unchanged), and its
     Non-goals, where the Codex conversation keeps its present answer form:
     that form loses `severity` under item 4;
   - `docs/specs/controller.md` (exit 11 in the exit list, and in item 4 the
     routes of 10 and 11, of `died` to `--retry` once and of a first
     `exhausted` to `L-c1` without the main session);
   - `docs/specs/main-sync.md` Non-goals (the 60-second
     `INFRASTRUCTURE_PAUSE_S` pause as a rule in use);
   - `docs/specs/infra-failure-phase3.md` items 4 and 5 (a restored session
     rebound to its round, and a reboot sparing the round's retry);
   - `docs/specs/deliver-pane.md` item 2 (rebinding "as `round.py`
     `recover_reboot` rebinds a restored session"; the rebinding of
     `investigate.py` itself is unchanged), and the same reference in the
     docstring in `scripts/investigate.py`;
   - in `harness/config/infrastructure-monitor.md`, also the reboot
     paragraph (the lane parked for an acknowledgement, after `herdr
     --resume`, and then `--retry`) and the `infrastructure_hold` retry
     that spends no normal retry;
   - `docs/specs/controller.md` also: the `--retry` recovery flag, item 4's
     "on `--retry` or `--resume`, the same round" and its routes of
     `exhausted`;
   - `docs/specs/controller-resume-exhausted.md` and
     `docs/specs/controller-exhausted-tabs.md` (an answered `exhausted`
     round continued into a new round directory, and its tabs closed by
     `continue_lane`, which is removed);
   - `docs/specs/status-view.md` item 2's Stopped list (lanes and rounds
     stopped as `exhausted`);
   - `docs/specs/skill-to-harness.md` (the `paused:` line among a status
     file's lines);
   - `docs/specs/work-placement.md` (the `<lane>-cN` directories made "when a
     round is exhausted", which no lane makes any more).
12. **Removed test.** `harness/workers/scripts/tests/test_guards.py::test_only_minor_reviewer_and_outside_findings_let_a_round_be_done`
   is removed with `minor`; its line leaves
   `harness/workers/scripts/tests/EVIDENCE.jsonl` and the removal is recorded
   in `tests/DELETED.jsonl`.

## Non-goals

- Deciding whether a lane loops: the controller only counts cycles; the main
  session judges.
- Rewriting finding text already stored in round records of earlier rounds.
- A lane in which no worker runs after the main session's answer: what
  happens then is not decided here, and its cause is analysed when it is
  seen (owner, 2026-11-17: 「動かなかった場合については今回考えない」).
- Notifying the owner outside the main session's conversation: no outgoing
  webhook, push notification or chat message is sent (owner, 2026-11-16:
  「c」).

## Follow-ups

- Whether a Codex worker that `codex queue` has just given an answer, and that starts its turn up to 12 s later (`docs/specs/agent-supervisor2.md`), needs a longer grace than item 7's 10 s before it is ended as `died` (owner, 2026-11-17: 「codex workerについては今考えない。今後考える」).
- A GitHub webhook that tells this machine when the owner merges a lane's PR, so that a controller pass runs then and item 8's `LANDED` item reaches the main session right after the merge; it needs a relay to the Mac and its own safeguards (owner, 2026-11-17: 「webhook必要でしたわ」, 「b」).

## Execution notes

- Lane 174745-1, round 1 (commit 72082b7f4). Choices the Spec left open:
  - Item 6: an answer is kept in the per-lane record under `answers` (beside
    `judgments`, read through `--judgments`); `round.py` `task_text` gives it
    to the first round that starts after it and marks the item in that
    record's `escalation_answers`, which keeps the item, its account and the
    answer, so a later round skips it. An answer to a
    worker's question that predates a reboot goes the same way, with the
    reboot named in its account.
  - Item 5: the driver keeps `advance` in the lane state for an answered
    stop, so the next call is a plain one. A `died`, `infrastructure_hold`
    or `exhausted` record is kept as recorded; only an unfinished,
    `needs_decision` or `blocked` last round is re-stopped for a reboot.
    Open- and start-refused items carry evidence kind `lane-start`; the
    controller skips their rows while they are pending.
  - Item 7: `--settings` carries the three variables as `env`, and the
    denied tools are one word, `--disallowedTools=Monitor,Agent,Workflow`,
    since the spaced form takes the later prompt word too. The investigation
    agent, also started through `spawn.py`, gets the same arguments.
  - Item 8: the merge a `LANDED` item names is the first first-parent commit
    of the fast-forward that added the lane's close record; its id hashes
    `["LANDED", lane, merge]`, so a pass that sees the same merge again
    writes nothing.
- Checks: `python3 scripts/check.py` passed 28/28;
  `pytest harness/workers/scripts/tests` 20 passed; `pytest tests` 151
  passed, 1 skipped. Disposable checks covered the `finding:` parser and the
  old tags, the outside answer without severity, `claude_args`, `wake_kind`
  and `write_landed` on a scratch merge.
