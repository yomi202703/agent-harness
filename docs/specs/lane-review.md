# Lane review: the main session looks at a lane's history every five rounds

## Scope

Row `t-ah-20261110-133308`. The owner's words, verbatim.

2026-11-10, the idea:

> mainによる定期的なセッション介入とかもやりたいんだよね。mainじゃなくてもいいかもしれないが,laneが無限loopしている可能性って十分にあると思うんだよね.それを定期的(5周ごととか？)に介入し、これ何度もみてるね！とか指摘する必要があると思っているんだよね.これはcontroller側の修正なのかな. エスカレーションでも悪くはないんだけど、厳密にそれを決めることってできない気がするから.　あと、今回のinvestigateの修正によってだいぶmainが暇になったと思うし

2026-11-10, answers in this investigation:

> とりあえずmainでいいと思うんだよね. 2確定でいいや。あとoptionは現時点ではつける必要ない. 3確かに,どこで入れるか？は争点なんだよな. 今ってwriter→reviewr→bare opus→...なんだっけ?であるなら,それ以降のセッション全てにこのroleが指摘した事項全てを注入する方が良い気がするんだよね。これって別に誰か特定のやつに決める必要ないと感じるし、今後も出てくる指摘だろうから. 介入の仕方だが、特にloopが生じていないか,を見るべきだと思う.同じ論点が繰り返されていないか、繰り返している場合は何を選ぶのが正解か、そもそもこの論点(実装自体）必要なのか？,もし決められない場合は人間エスカレーションも考慮する、という感じだ. 4続ける.そしてmainでの意思決定が確定次第、報告する感じだな.もし人間エスカレーションと決定した場合はそこで中断していいだろう.5別にしていい.

2026-11-10, further answers:

> mainの会話で. でもそうか。mainが回答した時にどこか記録されるべき場所が必要だね.
> 1周はbareのfixまで回るのを,１周かな. 2それはsupervisorの役目だから違うしmainも止まっている.

> exhaustedはsupervisorの役目なので今回のlaneで考える必要はないですね.

A repeated infrastructure stop (`outside_incomplete`, `acceptance_timeout`, a
usage limit) is not this review's concern: it is the supervisor's
(「2それはsupervisorの役目だから違うしmainも止まっている」). The same holds for
an exhausted lane: the main session does not review it before resuming it
(「exhaustedはsupervisorの役目なので今回のlaneで考える必要はないですね.」).

Pass scheduling by the supervisor (row `t-ah-20261110-130236`) and removing
time limits other than the supervisor's (row `t-ah-20261110-120843`) stay in
their own rows (「5別にしていい」).

### Facts this Spec relies on

- `harness/farm/controller.py` `drive_loop` runs the next round on exit 10 and
  11 without stopping and keeps no count of rounds. Since
  d-ah-20261109-190138, `skills/herdr-ops/scripts/round.py` no longer exits 14
  and takes no `--approach-brief`; a left_behind item is an ordinary open item
  handed to the next round. Nothing in either file stops a lane whose open
  items keep coming back.
- A round is: loop round 1 spawns a writer; every round spawns a fixing
  reviewer as a writer in the lane worktree; then the read-only outside check
  (`skills/herdr-ops/scripts/outside_check.py`: bare Opus in odd loop rounds,
  a shell-less Codex in even ones), repeated by the other family when it has
  no findings; then the row's acceptance (`round.py` docstring).
- `round.py` `task_text` builds the fixing reviewer's brief from the row's
  assignment, the rejoin task, unclosed findings, handed items and recorded
  answers. Its comment: "Durable answers are the only caller-authored addition
  to an assignment." No path exists for another reader's text to reach a
  round's workers.
- `round.py` marks a repeat only by `prior` (same path and line) and a
  reviewer's `same_theme_as`, counted in `repeats`.
- `controller.py` `escalate` appends one ESCALATION item to main's
  `docs/human-input.jsonl`, addressed by `recipient` and `session`;
  `controller.py wait` delivers new items to the open main session.

### Loops seen in round records (`_dev/farm/rounds/`, 2026-11-10)

- **The same point in new words.** Lane 223933-1 (row
  `t-ah-20261103-223933`) ran about 40 loop rounds over twelve directories and
  reached exit 0 five times; at least eight landing preparations refused its
  PR body for the same owner quotation cut off at 「ただし「できる」」, each time
  in different words, and `repeats` is 0 in every record. Lane 202951-1 was
  refused at least four times for citing 「Acceptance」 as an owner reason. Lane
  190743-2 was given the same finding on `harness/farm/spec.py:71`
  (`approves()` accepting only LANDINGOK) at least four times.
- **The same stop again.** `outside_incomplete` stopped lanes 034625-2 and
  004446-1 twelve times each; `acceptance_timeout` stopped 163346-1 eight
  times and 004446-1 nine times; a Codex usage limit stopped 202951-1 six
  times. Each failed retry made the lane exhausted, and each resume started a
  new `L-cN` directory where the same stop recurred.
- **Sent back after exit 0.** A failed landing preparation (PR body check or
  combining with main) sends a done lane back to running; lane 223933-1's
  repeated point came by this route.

### Finished behaviour

1. **Trigger.** The controller counts a lane's cycles. One cycle is one round
   that ran through its outside check and handed the result on to be fixed
   (「1周はbareのfixまで回るのを,１周かな」): a round record with exit 10 or
   11. The count runs over every `round_dir` the lane has used, so a
   continuation in `L-cN` keeps counting. Every fifth cycle it asks the main
   session that admitted the lane's row (the row's `session`) for a lane
   review, through an ESCALATION item with `recipient: "session"`, naming the
   lane, the cycle number and every `round_dir` the lane has used. The cycle
   number is part of the item's condition, so each fifth cycle gets its own
   item even while an earlier review is still pending. Counting is the only rule; whether the lane is looping is left to the
   main session (「厳密にそれを決めることってできない気がする」). The period is fixed
   at five, with no option (「2確定でいいや。あとoptionは現時点ではつける必要ない」).
2. **The lane goes on.** The lane is not paused for the review (「4続ける」);
   the review item does not set the lane `waiting`.
3. **What the main session looks at.** It reads the lane's round records and
   looks for a loop: whether the same point is being raised again; if so,
   which choice is right; whether the point, or the implementation itself, is
   needed at all; and, when it cannot decide, whether to escalate to the
   owner.
4. **The judgment reaches every later session.** The main session records its
   judgment by answering the review item with `controller.py answer --id ID
   --text W`, W being its own judgment. The controller keeps every judgment for the lane in one per-lane
   record under `_dev/farm/controller/`, outside any round directory, so a
   continuation into a new `L-cN` directory keeps them. Every judgment in that
   record is added to the brief of every worker session the lane starts after
   it is recorded (「それ以降のセッション全てにこのroleが指摘した事項全てを注入する」):
   - the fixing reviewer, through `round.py` `task_text`, beside the recorded
     answers;
   - the outside checks, Opus and Codex alike, through the material
     `skills/herdr-ops/scripts/outside_check.py` builds.

   Judgments accumulate; a later one does not replace an earlier one.
   Each answer is recorded in two places: on the review item in main's
   `docs/human-input.jsonl`, as every answer is, and in the lane's per-lane
   record with the item id and the cycle it reviewed
   (「mainが回答した時にどこか記録されるべき場所が必要だね」). Once its judgment
   is settled, the main session reports it to the owner in its own
   conversation (「mainの会話で」).
5. **Owner escalation stops the lane.** When the main session decides to
   escalate to the owner (「もし人間エスカレーションと決定した場合はそこで中断していいだろう」),
   it answers the review item with `controller.py answer --id ID --owner-question W`,
   W being the question for the owner. The controller records that answer and
   appends an ESCALATION item carrying W, with recipient `session` like every
   new item. Before it starts each round, the lane's driver looks for a
   pending ESCALATION made this way for the lane; finding one, it sets the
   lane `waiting` on that item and starts no further round. The main session
   asks the owner and, once it has the owner's answer, answers the item with
   `controller.py answer --id ID --text W`; the item is then no longer
   pending, so the driver does not stop on it again.
   A round already in flight finishes first; no worker is killed. On that
   answer the lane resumes like any other answered escalation, and the answer
   joins the lane's judgments under item 4, which record no owner/session
   distinction.

## Owned paths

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
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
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
- `docs/specs/herdr-agent-identity.md`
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
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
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
- `docs/specs/tool-simplify.md`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/controller.py`
- `harness/farm/spec.py`
- `harness/global/reference/governance-failures.md`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_pr_landing.py`
- `tests/test_status_view.py`

## Execution notes

Reconciliation a648da46c94c91ddacc9fbbe54d7e20762b8c881 t-ah-20261110-150140 DONE: Landed PR #77 for 150140-1 at 84789c5c892b463c893d4fbeff0157c96976466d

