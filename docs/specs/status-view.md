# A read-only status view that shows main the whole state in one run

## Scope

### The owner's words (verbatim)

- 2026-11-07: 「status-view main が全体の状況を 1 回で見られる、読むだけのコマンドを作る。見るのは main だけで、私は見ない。1
  区分は 4 つ。私待ち（main に入れる確認、私宛ての質問、答えていない調査の質問、/adopt 待ち）、main 待ち（main
  宛ての質問。古くなったものは印を付ける）、動いているもの（lane ごとの行・round・最後に動いた時刻、実行中の調査、main の
  worker、他の session の worker は名前と状態だけ）、止まっているもの（使い切り・blocked と、その時間に monitor
  が記録したスリープや回線断）。2 lane が進んだ・閉じた・行が done になった後の main
  宛ての質問は自動で閉じる。私宛てのものは閉じずに印だけ付ける。3 agent-supervisor2 の audit とは別に作り、Supervisor
  ができたらその状態も読む。」
- 2026-11-07: 「status-view 1 古い質問は自動で閉じない。止める側のバグの印なので残す。status_view
  は読むだけのままにし、表示するときに「古い」の印と理由（lane が進んだ・閉じた・作り直した・行が
  done）を付け、理由ごとの件数も出す。2 古いかどうかは状態で決め、時間では決めない。全部の質問に待った時間を出す。3 自分の
  session の分だけ詳しく出す。他の session は質問の件数と worker の名前・状態だけ。4 最後に動いた時刻は最新の round
  の記録を使う。」
- 2026-11-07: 「status-view 1 round を使い切って -cN に移った lane も「作り直した」に数える。2
  記録を書く側が、作った時刻を各記録に入れるようにする。3 他の session についても、理由ごとの「古い」の件数を出す。」
- 2026-11-07: 「status-view 1 今ある記録に時刻は後から入れない。表示ではコミットの時刻を使う。2
  LANDING、IRREVERSIBLE、RECURRENCE の記録にも created_at を入れてよいように、todo-v3 の 7.3 も変える。」

The second words replace the first on closing: no question is closed by this
work. The third words replace the second on other sessions: they also get
stale counts per reason.

### Now

- No single command shows the whole state. The pieces are read separately:
  `scripts/todo_v3.py` keeps rows in `docs/TODO.jsonl` and requests in
  `docs/human-input.jsonl`; `harness/farm/controller.py` keeps one state file
  per lane under `_dev/farm/controller/` (`starting`, `running`, `waiting`,
  `landing`, `closed`) with the lane's `row`, `round_dir` and, while waiting,
  the `input` it waits on and its `resume_kind`; round records are
  `round-N.json` in the lane's `round_dir`; `scripts/investigate.py` keeps
  each investigation's `_dev/explore/NAME/status.json` (`state` `running`,
  `completed`, `failed` or `dry-run`, `round`, `owner_questions`);
  `harness/infrastructure/monitor.py` records `sleep`, `network` and `reboot`
  events in its `history.jsonl`.
- A request in `docs/human-input.jsonl` has a `type` and a `recipient`.
  `register_input` writes LANDING, IRREVERSIBLE and RECURRENCE with
  `recipient` `owner`. `controller.py escalate` writes ESCALATION with
  `recipient` `session` by default; a worker question becomes `owner` unless
  its key starts with `outside-owned`. An ESCALATION copies `session` from
  its row when the row has one.
- `todo_v3.py stale_inputs` marks a pending owner request stale when all its
  rows are done or dropped or it overlaps another pending request of the same
  type; it skips ESCALATION. `harness/hooks/human_input_stale.py` prints new
  and stale requests on SessionStart and UserPromptSubmit, only on `main`.
- Only LANDING is withdrawn by a script (`withdraw_input`, and
  `close_landing_inputs` after a landing). Any other type is closed only by
  `resolve_input` with the owner's answer, and `withdraw_input` refuses it, so
  a main-addressed ESCALATION whose lane went on or closed stays pending
  until main answers it by hand.
- No request records when it was made. An ESCALATION holds `id`, `type`,
  `recipient`, `status`, `rows`, `lane`, `decision`, `evidence` and
  `session`; `controller.py escalate` derives its `id` from its row, lane,
  condition and Spec blob, reuses a pending item with that `id`, and commits
  each new one to `docs/human-input.jsonl` as "Record controller escalation
  ID". `register_input` derives the `id` of a LANDING, IRREVERSIBLE or
  RECURRENCE request from a hash of all its other fields, and registering the
  same pending request again is a retry that returns it. The only time a
  request holds is the `closed_at` that `withdraw_input` and
  `close_landing_inputs` write. `docs/specs/todo-v3.md` 7.3 lists what each
  owner request contains (its rows, the decision, the controller's
  recommendation and its evidence). A round record has no "last changed"
  field; `round.py` rewrites `round-N.json` atomically at every stage, and
  itself falls back to that file's modification time
  (`skills/herdr-ops/scripts/round.py`).
- Lane names are the row id's last part and a number (`lane_name`); a row
  started again gets the next number, with its own controller state file. A
  lane that used up its rounds goes on in a new `round_dir` named
  `LANE-cN` (`continue_lane`), keeping the same lane name and controller
  state file and dropping the state's `input`; an ESCALATION written from a
  round record names that record's path in `evidence.record`.
  `session_matches` treats a record or row with
  no `session` as every session's, and one with a `session` as that
  session's only, compared with `CLAUDE_CODE_SESSION_ID`.
- `harness/supervisor/supervisor.py` does not exist yet;
  `docs/specs/agent-supervisor2.md` item 13 defines its own `audit` command.

### Finished

1. **One read-only command.** Create `scripts/status_view.py`. Run as
   `python3 scripts/status_view.py` from the agent-harness checkout, it
   prints the whole state once and exits. It is for the main session; the
   owner does not read it (owner: 「見るのは main だけで、私は見ない。」). It
   writes no file, takes no lock that holds up a writer, commits nothing,
   starts no lane, worker or session and sends nothing to any session (owner:
   「読むだけのコマンド」). A file that is missing or cannot be read is shown
   as unreadable with its path, and the rest is still shown. `--json` prints
   the same content as one JSON object.
2. **Four sections, in this order** (owner: 「区分は 4 つ。」):
   - **Waiting for the owner (私待ち):**
     - pending LANDING requests (「main に入れる確認」);
     - pending requests with `recipient` `owner`, ESCALATION included
       (「私宛ての質問」), which only an item recorded before
       `docs/specs/discard-words.md` holds: every new item has `recipient`
       `session` and is shown under main;
     - investigations whose latest round is `completed` with
       `owner_questions` above 0 and no later round started
       (「答えていない調査の質問」);
     - investigations whose latest round is `completed` and whose
       `docs/specs/NAME.md` no row in `docs/TODO.jsonl` holds (「/adopt 待ち」).
   - **Waiting for main (main 待ち):** pending ESCALATION requests with
     `recipient` `session` (「main 宛ての質問」), each with its row and lane.
   - **Moving (動いているもの):**
     - each lane whose controller state is `starting`, `running` or
       `landing`, with its row, its latest round number and the time it
       last moved (「lane ごとの行・round・最後に動いた時刻」). That time
       is the modification time of the latest `round-N.json` in the lane's
       current `round_dir` (owner: 「最後に動いた時刻は最新の round
       の記録を使う。」); a lane with no round record yet shows none;
     - each investigation whose `status.json` is `running`;
     - main's herdr-ops workers; workers started by another session show
       only their name and state (「他の session の worker は名前と状態だけ」).
   - **Stopped (止まっているもの):** lanes waiting on the escalation of a
     stopped round (`died`, `infrastructure_hold`, `terminal`, a round
     without an outcome, a landing failure; docs/specs/escalation.md item 5)
     and rows or lanes that are `blocked`, each with when it stopped, and the `sleep` and `network` intervals `monitor.py` recorded
     in that time (「その時間に monitor が記録したスリープや回線断」), read
     from the monitor's history without probing.
3. **Stale marks, never closing.** No request is closed, withdrawn or
   rewritten by this work, whoever it is addressed to (owner:
   「古い質問は自動で閉じない。止める側のバグの印なので残す。」,
   「私宛てのものは閉じずに印だけ付ける。」). When shown, a pending
   ESCALATION, to the owner or to main, gets a stale mark with each reason
   that holds (「「古い」の印と理由…を付け」):
   - `lane-advanced`: its lane has a round record later than the one it was
     asked from, or the lane's state no longer names it as its `input`
     (「lane が進んだ」);
   - `lane-closed`: its lane's controller state is `closed` or its registry
     entry has `closed_at` (「閉じた」);
   - `lane-recreated` (「作り直した」): another controller state file names
     the same row under a later lane number, or the lane went on in a
     `LANE-cN` round directory after using up its rounds, so its state's
     current `round_dir` is not the directory of the round record in the
     request's `evidence.record` (owner: 「round を使い切って -cN に移った
     lane も「作り直した」に数える。」);
   - `row-done`: every row it names is `done` in `docs/TODO.jsonl`
     (「行が done」).
   Other request types keep the reasons `stale_inputs` gives. Staleness is
   decided only from these states, never from how long a request has waited
   (「古いかどうかは状態で決め、時間では決めない。」). Each section that
   holds requests also prints the number of stale requests per reason
   (「理由ごとの件数も出す」).
4. **Created time and time waited.** The writers record when each request
   is made (owner: 「記録を書く側が、作った時刻を各記録に入れるようにする。」):
   `register_input` in `scripts/todo_v3.py` and `Controller.escalate` in
   `harness/farm/controller.py` add `created_at`, the local time with its
   offset in ISO 8601 as `closed_at` is written, to each new record. It is
   added after `register_input` computes the `id`, so the same request still
   gets the same `id` and a retry still returns it; a record that already
   exists, reused or returned, keeps the `created_at` it has and gets none
   added. No existing record is rewritten to add one (owner:
   「今ある記録に時刻は後から入れない。」). Every pending request
   shown has the time it has waited up to the run
   (「全部の質問に待った時間を出す。」), counted from its `created_at`; a
   record without one is counted from the committer time of the first commit
   that added its `id` to `docs/human-input.jsonl`, read from git without
   writing (owner: 「表示ではコミットの時刻を使う。」), and with neither its
   time waited is shown as unknown.
4b. **todo-v3 7.3 allows `created_at`.** In `docs/specs/todo-v3.md` 7.3
   (Batch), the list of what each item contains gains one entry: the time the
   request was made (`created_at`), which a LANDING, IRREVERSIBLE or
   RECURRENCE record may hold (owner: 「LANDING、IRREVERSIBLE、RECURRENCE
   の記録にも created_at を入れてよいように、todo-v3 の 7.3 も変える。」).
   The rest of 7.3 is unchanged.
4a. **This session in full, others in short** (owner:
   「自分の session の分だけ詳しく出す。他の session は質問の件数と worker
   の名前・状態だけ。」). The running session is
   `CLAUDE_CODE_SESSION_ID`. Requests, lanes and investigations whose record
   or row has no `session` or this session are shown in full as in 2 to 4.
   For each other session the view shows only its number of pending
   requests, its number of stale requests per reason of 3 (owner:
   「他の session についても、理由ごとの「古い」の件数を出す。」) and its
   workers' names and states.
5. **Separate from the Supervisor.** This command is not
   `harness/supervisor/supervisor.py audit` and does not depend on it (owner:
   「agent-supervisor2 の audit とは別に作り」). When
   `harness/supervisor/supervisor.py` exists, the view also shows the
   Supervisor's state through a read-only call to it, and says when that
   state is the last stored one or cannot be read; when it does not exist,
   the view says so and shows the rest (owner:
   「Supervisor ができたらその状態も読む。」).

Create `tests/test_status_view.py`. With a temporary repository, queue,
controller state files, round records, investigation directories and a
monitor history, it checks each section and item of 2, each stale reason of 3
(`lane-recreated` both for a later lane number and for a `LANE-cN` round
directory) and the per-reason counts, that a request that has waited long while
its lane, lanes and rows are unchanged is not marked stale; that
`register_input` and `Controller.escalate` write `created_at` on a new record,
keep it on a retry or reused pending item, and give a retried
`register_input` the same `id`; the time waited of 4 from `created_at`, from
the commit and as unknown; the full and short views of 4a with two sessions,
the short one with its per-reason stale counts, the output with and without a
Supervisor, an unreadable file shown without hiding the rest, and that a run
of `scripts/status_view.py` changes no file.

## Owned paths

- `.agent-harness.json`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-135301.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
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
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-181815.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-021734.md`
- `docs/failures/f-ah-20261026-030330.md`
- `docs/failures/f-ah-20261026-030544.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-114541.md`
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
- `docs/failures/f-ah-20261027-180736.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-025721.md`
- `docs/failures/f-ah-20261028-030007.md`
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
- `docs/failures/f-ah-20261029-014104.md`
- `docs/failures/f-ah-20261029-150830.md`
- `docs/failures/f-ah-20261030-040950.md`
- `docs/failures/f-ah-20261031-021032.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261103-225058.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-154927.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/failures/f-ah-20261104-200327.md`
- `docs/failures/f-ah-20261104-203317.md`
- `docs/failures/f-ah-20261105-124447.md`
- `docs/failures/f-ah-20261105-125945.md`
- `docs/failures/f-ah-20261105-135020.md`
- `docs/failures/f-ah-20261105-135632.md`
- `docs/failures/f-ah-20261105-142423.md`
- `docs/failures/f-ah-20261106-011251.md`
- `docs/failures/f-ah-20261106-182753.md`
- `docs/failures/f-ah-20261107-023547.md`
- `docs/failures/f-ah-20261107-031411.md`
- `docs/failures/f-ah-20261107-033653.md`
- `docs/failures/f-ah-20261107-162041.md`
- `docs/failures/f-ah-20261107-162233.md`
- `docs/failures/f-ah-20261107-164040.md`
- `docs/failures/f-ah-20261107-164310.md`
- `docs/failures/f-ah-20261107-164407.md`
- `docs/failures/f-ah-20261107-170353.md`
- `docs/failures/f-ah-20261107-170449.md`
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
- `docs/specs/spec-bare-check.md`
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
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/infrastructure/monitor.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_status_view.py`
- `tests/test_todo_idea.py`

## Acceptance

`python3 -m pytest -q tests/test_status_view.py`


## Execution notes

Implemented `scripts/status_view.py` with text and JSON snapshots, the four
sections, state-based stale marks and counts, request wait times, session
summaries, saved worker observations, recorded infrastructure intervals, and
the optional read-only Supervisor audit. The view never closes requests.
New requests receive `created_at` after identity calculation; retries preserve
the stored record, and existing records receive no timestamp backfill.
Section 7.3 of todo-v3 now allows the optional creation time.

Acceptance: `python3 -m pytest -q tests/test_status_view.py` — 16 passed; the twelve contract-grounded guards were deleted under d-ah-20261108-054540.
Additional regression run with `tests/test_todo_idea.py` and
`tests/test_failure_guards.py`: 62 passed, one unrelated failure at
`tests/test_todo_idea.py:69`, which assumes the committed queue contains no
idea rows; the base already contains `t-ah-20261107-043749`. No queue or
request records were edited. Guard RED/GREEN evidence is in
`tests/EVIDENCE.jsonl`.

Reconciliation 92c27b0df9240da9f4529f95f830e0319dda8870 t-ah-20261107-170738 DONE: Landed PR #24 for 170738-1 at 0aa0f7410f96e55b5e704d9274d53d3f7d5ec8c5

