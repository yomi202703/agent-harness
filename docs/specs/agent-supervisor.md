# A resident Supervisor that watches agents and delivers each notice to its origin session

## Scope

### The owner's words (verbatim)

- 2026-10-28: 「私は個人的に,良いと思っているのは何かその返事を待つための共通基盤を作ることだと思っています。今はおそらく作る必要がある時にあなたが使い捨てで作っているという感じですよね？そうではなく、常時立ち上げられているdeamonのような共通基盤があり、そこに起動したagent、起動元、id、状態みたいなのが管理されており,起動した際はそのidの状態さえ変化すれば良いみたいな感じにすることができるのではないだろうかと考えている.これだと他sessionに届く可能性も低いし、agent側の労力も減らすことができる。加えてstatusも現状のファイルを書き込む、をtriggerにすればそこをスクリプトがみてstatus変更をすることで回避できる。」
- 2026-10-28: 「そもそもwaiter自体をずっと立てておいて、+sessionを立ち上げたagentを検知してこいつに送るべきだ、と理解させる方がbetterな気がする。waiter側から能動的に報告してくれる方が理にかなっているように見えるけど。」「ネット切れなども把握できるのであれば再開した時点でsessionに自動的に連絡することだってできる」
- 2026-10-28: 「ちなみにね。この思想はchatgptappにも使えると思っているんだよね。過去何度も起こっている読み込みできない問題やリクエスト数型はこれで解決できそうだ。todoにやると残しておいてほしい。」
- 2026-10-29: 「1やりましょう」

The draft this Spec is converted from was written by ChatGPT in conversation 6ae22790-9d4c-83ee-95ef-d410818b2eca at the owner's request (「OK.specを考えてください」).

### Now

- `harness/farm/controller.py` appends ESCALATION and LANDING records to `docs/human-input.jsonl`. Each record carries the `session` that started the lane. The controller deliberately has no resident loop. `controller.py wait` waits for the caller's session's records, but only when a session remembers to start it.
- `harness/hooks/human_input_stale.py` runs on SessionStart and UserPromptSubmit. It names each new pending record once per checkout, not per session. Sessions outside the repository fall back to its queue. So the first session that receives an owner message consumes the notice, whichever session it belongs to (docs/failures: queue notifications consumed by another session; lane 172119-2 sat unnoticed for about 3 h 40 min).
- Sessions write throwaway `until ...; do sleep 60; done` background loops by hand.
- `harness/config/infrastructure-monitor.plist` already installs one launchd agent for `harness/infrastructure/monitor.py`.
- `skills/chatgpt-app` sends one invocation at a time from the calling session. A read can end in a failure (for example exit 11 "CDP socket closed") while the conversation holds a complete reply, and request counts are not tracked across sessions.

### Finished

1. **One Supervisor.** A deterministic program, not an AI agent, runs as one launchd user agent per Mac: started at login and restarted after a crash. It never answers a question, reviews, approves, merges or lands. The lane controller keeps its role.
2. **Registry.** A SQLite database in the user's state directory records:
   - sessions: provider (Claude Code or Codex) plus session id, repository, state (active, inactive, unknown), last seen;
   - agents and lanes: agent id, lane, origin session, repository, process identity (pid and start time), status and report paths, last heartbeat, last progress;
   - notices: queue id qualified by repository, recipient, origin session, delivery attempts, last attempt, acknowledgement, resolution.
   A session is identified by provider and session id, never by pid or working directory. An agent's origin session is fixed when it is registered.
3. **Registration without memory.** A SessionStart hook registers the session. The controller registers each agent before starting it; if registration fails, the agent does not start and the controller reports the failure.
4. **State from files.** A change to a registered status or report file, or to the queue, makes the Supervisor reread its content and update state. It does not infer state from modification times. A file it cannot parse keeps the last good state and is recorded as a monitoring fault. At start, on wake from sleep and at a fixed interval it reconciles every registered file, so a change written while it was down is still found. A change seen twice has one effect.
5. **Origin-only delivery.** A notice with `recipient=session` goes only to its origin session. No other session receives or consumes it, whether or not that session is active or in the same repository. With no living origin, the notice stays undelivered. `human_input_stale.py` stops sharing "already shown" ids per checkout and shows a session only its own notices; it remains a recovery path.
6. **Delivery is not resolution.** The registry separates detected, attempted, acknowledged and resolved. Resolution comes only from the queue record being answered. A notice is never marked answered because it was delivered.
7. **Stall detection.** With configurable defaults:
   - a new notice is attempted within 60 s;
   - a session notice unacknowledged for 5 min is reported to the owner;
   - a session notice unresolved for 15 min is reported;
   - a running lane with no progress for 15 min is recorded as a suspected stall;
   - a vanished agent process and an unreadable status file are recorded.
   Waiting for the owner is not a fault. Nothing is killed on a suspected stall. Repeated reports of one fault are rate-limited, but the fault stays visible.
8. **Recovery.** After a Supervisor restart, wake or network return it rereads the registry, queue and status files and retries undelivered notices. It never starts a new AI session and never picks another session for an orphaned notice.
9. **Audit command.** One command shows whether the Supervisor runs, registered sessions and agents, each lane's state, pending notices with their delivery results, last progress, suspected stalls and recent restarts. When the Supervisor is down, the command says so.
10. **Phase 2: waking an idle session.** For Claude Code, a FileChanged hook on the session's notice file with an `asyncRewake` command exiting 2 is enabled only after a test on this machine shows an idle session waking on an outside write, also after a directory change and with several sessions open. Codex is enabled only after a tested interface exists. An untested route stays off, and its notices remain undelivered and reported.
11. **chatgpt-app.** The same registry records each chatgpt-app invocation: origin session, conversation, state and request count. A failed read whose conversation holds a complete reply is reconciled from the conversation instead of being reported as lost. Request counts are visible in the audit command.
12. **Safety.** Local only: no network listener, IPC limited to the user. No record content is run as a shell command.

Phase 1 is items 1–9 and 12. Phase 2 is item 10. Item 11 follows Phase 1.

Files to create: `harness/supervisor/supervisor.py`, `harness/config/agent-supervisor.plist`, `tests/test_supervisor.py`.

## Owned paths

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
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261028-025721.md`
- `docs/failures/f-ah-20261028-031940.md`
- `docs/failures/f-ah-20261028-194516.md`
- `docs/failures/f-ah-20261028-205112.md`
- `docs/failures/f-ah-20261028-205649.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261029-014104.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/config/infrastructure-monitor.plist`
- `harness/farm/controller.py`
- `harness/hooks/human_input_stale.py`
- `harness/infrastructure/monitor.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_failure_guards.py`

## Acceptance

python3 -m pytest -q tests/test_supervisor.py

## Non-goals

- Restarting a lost agent automatically.
- Watching while the Mac sleeps or no user is logged in.
- Changing review, landing or owner approval.
