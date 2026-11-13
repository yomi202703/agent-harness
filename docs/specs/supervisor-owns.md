# supervisor-owns: the Supervisor owns timed work and lane watching

## Scope

### The owner's words (verbatim)

The idea row is `t-ah-20261111-162254`, merged from five rows.

- 2026-11-08: 「自動削除はsupervisorが走らせます」

  This answered who runs the test auto-deletion, `scripts/prune_tests.py
  prune` (d-ah-20261108-062051, unknown-then). The owner's 2026-11-11 「A」
  below takes it out of this Spec.

- 2026-11-10: 「時間系は、supervisor以外廃止したい.」

  This was said after the per-worker 60-minute deadline of a lane round was
  removed (d-ah-20261110-120551).

- 2026-11-10: 「これもcontrollerよりもsupervisorが管理した方が良いのかもねぇ....」

  「これ」 is what starts a controller pass. A merge on GitHub starts none, so a
  merged lane stays waiting for integration until some other event starts one.

- 2026-11-10: 「閉じちゃうのは問題だね.supervisorで管理できるようにするべきかもね。後別セッションから見るとエスカレーション対応できないみたいだ。それも問題だと思う.そこらへんの自由度を許容させたい.todoに書いておいて」

  「閉じちゃう」 is closing an owner session: its herdr workspace closed with
  it, and lane 004446-1 stopped on a cleanup that could not find its tab
  (f-ah-20261110-203039). An escalation can be answered only from the session
  it belongs to; `harness/farm/controller.py answer` refuses it from another.

- 2026-11-10: 「本来、investigateとか関係なく,agent自体を監視できる方が理想なんだろうね.」

- 2026-11-11: 「はい.」

  This accepts the recommendations of a ChatGPT consultation the owner
  asked for: scheduled jobs and long waits move into the Supervisor while
  command time limits and short in-process waits stay (long waits taken
  back below); the Supervisor
  starts every controller pass, including on a merge, in a process of no
  owner session (taken back below); and any owner session may answer any
  escalation.

- 2026-11-11: 「結局テストの自動削除って必要なの？　そもそも作られること自体が間違い、みたいな感じじゃなくて？」 and then 「A」

  「A」 chooses to take the test auto-deletion out of this Spec. Whether it
  stays at all, and which tests are kept, is left to the separate
  investigation test-refactor, which looks at where tests come from.

- 2026-11-11: 「止まっていると人間が認識でないもの、報告するべきものはないな。だって基本私はmainにいるもの.てことは報告の必要ない。」

- 2026-11-11: 「いやごめんみるべきかも。 lane単位でみて、そしてその状態がescalationなら何もしない。 それ以外ならmainに報告する、って感じか.どの状態かはよくわかっていないが何かのタイミングでescalationになっていたら」

  These two answer whether the Supervisor should report an agent it judges
  stopped. The owner works in the main session, and a wait recorded as an
  escalation already reaches it, so a single agent is not reported. A lane
  is watched as a whole: a stopped lane with an escalation open gets
  nothing more, and any other stopped lane is reported to the main session.
  Earlier in the same conversation the owner accepted (「1A」) that a
  running process counts as moving even if it may be hung, and chose
  (「A」) that the report goes to the session that admitted the lane's row,
  where its escalations already go.

- 2026-11-11: 「あー。これ、本来lane閉じた時に消されるものが残っている、という状態を想定していて古いよね？このpy自体必要なさそうだ」 and then 「あー.どうせ俺が消したくなったら消すやつだわ。」

  These answer what becomes of the daily `_dev/explore/` sweep,
  `scripts/explore_sweep.py`. What it moves is the working directories of
  herdr-ops runs and investigations, not lane leftovers, and the owner
  deletes them when the owner wants. So the sweep is removed, not moved
  into the Supervisor.

- 2026-11-11: 「起動のちょうどのタイミングで止まった時が困る、って感じか？いやでも起動はコマンドだから止まってても動くはず。だよね。 てことはsupervisorは起動をする必要がないのでは」

  This takes back the Supervisor starting controller passes. `detach`
  already starts a pass detached from the caller's session
  (`start_new_session`), so closing a session does not stop it; what
  stopped lane 004446-1 was its tabs' workspace closing with the session.

- 2026-11-11: 「私はまともなのでmergeは動いている時しかしない、を前提にしましょう」

  This answers what starts the pass that cleans up after a merge on
  GitHub. The owner merges only while something is running, so a following
  pass comes from that, and nothing watches GitHub for merges.

- 2026-11-11: 「１Aだな。加えてだが,そもそも止まっている具体的な理由、ってそもそも特定するべきだ思う？」 and then 「Bで良さそうだ。とりあえず」

  「１A」 keeps the Supervisor running `monitor.py` every 60 seconds in place
  of launchd. 「B」 chooses that the stopped-lane notice names the lane and
  nothing else: no reason and no pointers to records.

- 2026-11-11: 「roundの設計自体も変えるべきだな。このsessionでは対応しない。 mainにround設計の再構築をすると報告しておいて. 2元のセッションは閉じない。」

  The first part leaves a lane round's wait for its workers out of this
  Spec; the round's design is to be rebuilt apart from it, and the main
  session was told so. 「2」 answers where the stopped-lane notice goes when
  the lane's origin session has closed: that does not happen, since the
  origin session is not closed, so item 4 sends it to the origin session
  only.

- 2026-11-11: 「A」

  This takes the long waits out of this Spec. `wait_report.py`,
  `wait_any.py` and `controller.py wait` stay as they are:
  `controller.py wait` is itself the Supervisor's backup delivery route,
  waking a Claude session already relies on its waiter hook's own short
  loop, and a lane round's wait is left to the round's rebuild.

### Existing behaviour this changes

- `harness/supervisor/supervisor.py` is the resident Supervisor
  (`docs/specs/agent-supervisor2.md`), kept running by the launchd agent
  `harness/config/agent-supervisor.plist`. It runs no scheduled work.
- Every controller process, a `run` pass or a lane's `drive`, is started by
  `detach` in `harness/farm/controller.py`, which spawns it from the calling
  process and keeps the caller's environment. `detach` is called by
  `harness/farm/integrate.py`, `harness/farm/close_lane.py`,
  `scripts/todo_v3.py`, `scripts/investigate.py adopt` (`run
  --adopted-row`), `controller.py answer`, and by a pass and a `drive`
  themselves. Nothing starts a pass when a lane's PR is merged on GitHub.
- A lane's worker tabs are created by `skills/herdr-ops/scripts/spawn.py` in
  the workspace named by `--workspace` or the inherited
  `HERDR_WORKSPACE_ID`, that is, the calling owner session's workspace. herdr
  closes a workspace when its last tab closes.
- Timed work outside the Supervisor:
  - `harness/launchd/com.ivymee.explore-sweep.plist` runs
    `scripts/explore_sweep.py --apply` every 86400 seconds;
  - `harness/config/infrastructure-monitor.plist` runs
    `harness/infrastructure/monitor.py once` every 60 seconds;

### Finished

1. **Scheduled jobs run in the Supervisor, and the explore sweep is gone.**
   The Supervisor runs `harness/infrastructure/monitor.py once` every 60
   seconds. `harness/config/infrastructure-monitor.plist` is removed, with
   the install steps in `harness/config/infrastructure-monitor.md` that load
   it. `scripts/explore_sweep.py` and
   `harness/launchd/com.ivymee.explore-sweep.plist` are removed and nothing
   takes their place: `_dev/explore/` is emptied by the owner when the owner
   wants. The installed jobs go too: when the Supervisor starts, it boots out
   the launchd jobs `com.ivymee.explore-sweep` and
   `local.agent-harness.infrastructure-monitor` if they are loaded and
   removes their plist files from `~/Library/LaunchAgents`, so neither job
   runs from launchd any more. No launchd agent of this
   tree runs on a schedule; the only one left is
   `harness/config/agent-supervisor.plist`.

2. **Lane tabs live apart from owner sessions.** Controller processes are
   still started by `detach`, detached from the caller's session, as now.
   A lane's worker tabs live in one herdr workspace kept for lanes, not in
   any owner session's workspace. The controller keeps that workspace's
   herdr ID in a file under the repository's git common directory, beside
   `farm-controller.requests`, so the main checkout's `git status` does not
   show it. Each time the controller runs `round.py`, it checks with herdr
   that the recorded workspace exists; when it does not, because herdr
   closed it with its last tab or the herdr server changed, the controller
   creates a new workspace and records its ID. The check and the creation
   run under one lock file beside the ID file, so drivers that start
   together create one workspace. The first tab herdr makes with the
   workspace is left open, so the workspace does not close when the last
   lane tab closes. It runs `round.py` with
   `HERDR_WORKSPACE_ID` set to that ID, which `spawn.py` already uses when
   no `--workspace` is given, so `round.py` itself is not changed. Closing
   an owner session therefore closes no lane tab and stops no lane. Nothing watches GitHub for a merged PR:
   a merge is followed by the next pass that something else starts.

3. **Any owner session answers any escalation.** `controller.py answer`
   accepts an answer to an ESCALATION item from any session the owner works
   in, not only the session the item belongs to: any caller the Supervisor
   identifies as a session may answer, including an investigation's tab,
   which the Supervisor registers as a herdr-ops worker. A caller the
   Supervisor cannot identify is refused as now. Each item is
   answered once; a second answer to the same item is refused.

4. **The Supervisor reports a lane that stopped without an escalation.**
   The Supervisor watches each open lane as a whole through its driver, the
   lane's `controller.py drive LANE` process: the driver runs the lane's
   rounds and waits for them, and each round runs and waits for the lane's
   workers. `detach` already registers each controller child with the
   Supervisor (`controller_child`); a `drive` child is registered with its
   lane's name too. A lane is moving while its registered driver process is
   running; a running driver counts as moving even if it may be hung. A
   lane is stopped when no driver of it is running, no pass (`controller.py
   run`, or `controller.py answer`, below) of its repository is running,
   and it is
   neither closed nor holding a PR that waits for the owner's merge. When a
   lane is stopped and its saved state is `waiting` on an open ESCALATION
   item (the item its state's `input` names), the Supervisor does nothing
   more. An open item that does not hold the lane, such as the lane review
   that lets the lane go on meanwhile, does not count. When a lane is stopped with no such item,
   the Supervisor sends one notice naming the lane to the session that
   admitted the lane's row, the lane's origin session, which is where its
   escalations go;
   the same stop is not reported again until the lane has moved. A lane
   between two steps of the normal path, opened but not yet given its
   driver, or answered but not yet driven again, is not stopped, because a
   pass or an answer of its repository is running throughout. Drivers of
   other lanes do not count: a pass only starts drivers and ends, while a
   driver runs for hours. Passes are
   registered as controller children (`controller_child`) as now.
   `controller.py answer` registers itself with the Supervisor as a
   controller process before it records the answer and ends only after its
   `detach` has registered the pass it starts, so the answer, the pass and
   the driver follow one another with no gap. The
   notice carries the lane's name only: the Supervisor does not find or
   state why the lane stopped. Today the Supervisor builds deliveries only
   from queue records of type LANDING, ESCALATION, IRREVERSIBLE and
   RECURRENCE; the stopped-lane notice is one more kind of notice the
   Supervisor makes itself and delivers to the origin session by the same
   route.

## Non-goals

- The test auto-deletion (`scripts/prune_tests.py`). This Spec neither
  schedules nor removes it; test-refactor decides it.
- Reporting single agents. Outside item 4, the Supervisor adds no notice
  that an agent has died, is waiting for input or has shown no progress.

## Owned paths

- `.gitignore`
- `README.md`
- `_dev/demo/stage5-violation.log`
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
- `docs/specs/branch-lanes.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/check-skill.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-no-main.md`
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
- `docs/specs/hand-steps.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/idea-merge.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/lane-review.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/ops-clients.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/review-recheck.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-herdr-ops.md`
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
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/team-repo.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `docs/specs/work-placement.md`
- `harness/config/agent-supervisor.plist`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/config/infrastructure-monitor.plist`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/row_material.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/hooks/supervisor_signal.py`
- `harness/hooks/supervisor_waiter.py`
- `harness/infrastructure/monitor.py`
- `harness/launchd/com.ivymee.explore-sweep.plist`
- `harness/supervisor/supervisor.py`
- `harness/supervisor/wake_herdr.py`
- `harness/verify/receipt_run.py`
- `scripts/check_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/land_records.py`
- `scripts/new_todo.py`
- `scripts/open_session.py`
- `scripts/prune_tests.py`
- `scripts/run_todo_done.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/conftest.py`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_scratch.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_pr_landing.py`
- `tests/test_status_view.py`
- `tests/test_supervisor.py`
- `tests/test_supervisor_integration.py`
- `tests/test_supervisor_launchd.py`
- `tests/test_supervisor_whoami.py`

## Execution notes

- Item 1: `Resident.schedule_monitor` starts `monitor.py once` as a child
  every `monitor_seconds` (60) without blocking the loop, with a 50-second
  limit; a failure is the fault `monitor/schedule`.
  `Resident.retire_launch_agents` runs `launchctl bootout gui/<uid>/<label>`
  for both retired labels and removes `~/Library/LaunchAgents/<label>.plist`
  once per start. Both apply by default only to `serve` without `--config`;
  a config names `monitor_argv` / `retired_launch_agents` to opt in.
  `scripts/explore_sweep.py` and both scheduled plists are removed;
  `harness/config/infrastructure-monitor.md` loses its install steps.
- Item 2: `controller.lane_workspace` keeps the ID in
  `<git common dir>/farm-lane-workspace` under
  `farm-lane-workspace.lock`, checks it with `herdr workspace get` (only
  `workspace_not_found` leads to a create; any other herdr failure raises and
  the driver parks the lane as `controller-driver`), and creates one with
  `herdr workspace create --cwd <main> --label "farm lanes" --no-focus`. It
  runs before each `round.py` call, which gets `HERDR_WORKSPACE_ID`.
- Item 3: `answer_item` refuses an item that is not pending; an ESCALATION
  with a session accepts any caller `op: identity` identifies; a LANDING
  keeps the origin-session check, which this Spec does not change.
- Item 4: `detach` sends `command` and, for `drive`, `lane` with
  `controller_child`; `answer` registers itself with the new
  `controller_self` op (only in the farm's home checkout, where its pass
  starts). `Supervisor.watch_lanes` runs after every file pass with a fresh
  process table; a stop is reported only when a second pass still sees it, a
  lane whose state file cannot be read or whose queue read failed is not
  judged, and a controller registered without `command` counts as a pass of
  its repository. The notice is `LANE_STOPPED`, recipient `session`, text
  `Lane <name> has stopped.`; it is resolved when the lane is no longer
  stopped.
- The Spec has no Acceptance section; the existing suites
  `tests/` and `skills/herdr-ops/scripts/tests` were run, with disposable
  checks of each item.
- While this was written, a run of the guard tests reached the live herdr
  through `lane_workspace` and created six `farm lanes` workspaces (w7–wC);
  their tabs were closed, which closed them. The guard fixture now stubs
  `lane_workspace`.
