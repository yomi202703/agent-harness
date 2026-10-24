## Scope

On 2026-10-20 the owner pasted a draft spec, "Spec v3 Draft: Infrastructure Failure Awareness", and said: 「B. 分けてOK」, choosing three rows by its phases, each verified by a one-off check through a named entry point instead of kept tests. This is Phase 2. It starts after Phase 1 (row t-ah-20261019-223110, `docs/specs/agent-sleep-network.md`) has landed `harness/infrastructure/monitor.py`; both rows own that file, so they never run at once.

On 2026-10-24 the owner removed the ChatGPT part from this row. The owner said 「Chatgptの話しているのよくないかもしれないね.」; asked 「「よくない」とおっしゃったのは、どちらの意味でしょうか。
1. この lane から ChatGPT の部分を外したい（仕様を変えることになります）。
2. 外部チェック役が ChatGPT の部分を指摘しすぎるのが気になる。
3. それ以外。」, the owner answered 「1」. This Spec no longer requires anything of a ChatGPT outside check: neither its deadline nor its failure detail.

Later on 2026-10-24 the session asked:
「1. client.py 以外で lane がすでに直した ChatGPT の部分（外部チェックの仕組み・点検の進め方・説明文の中のもの）は、どうしますか。A. main の元の形に戻す。B. 残す（点検役から「仕様にない動き」と指摘される可能性があります）。」
「2. 仕様の変え方はどちらにしますか。A. 動いている lane はそのままにして、仕様の「触ってよいファイルの範囲」を私が手で狭める（68から62。増えるものはありません。本来この範囲は登録の手続きで決めるものですが、lane が動いている間はその手続きが使えません）。B. lane をいったん閉じて、仕様を登録し直し、新しい lane で始め直す。」
「3. 司令塔を止めるのは、あなたの役目です。今すぐ止めますか。それとも、lane が自然に止まって待ちの状態になるまで待ちますか。」
The owner answered 「1A, 2A, 3止める」. 1A: the ChatGPT parts the lane already changed go back to main's original form. 2A: lane 034625-2 stays open, and Owned paths are narrowed by hand from 68 to 62, adding none. 3 is the owner's own act on the controller and asks nothing of this Spec.

Finished behaviour:

1. `python3 harness/infrastructure/monitor.py excluded --state-dir DIR --since ISO8601 --until ISO8601 --kind work|local` prints one JSON object with `excluded_seconds`: for `work`, the length of the union of the network outages and sleep intervals recorded in `DIR/history.jsonl` that fall inside the window, never counting an overlap twice; for `local`, 0. Example: work starts 14:00, network goes OFFLINE 14:20, sleep 14:30-14:40, network ONLINE 14:50: `excluded_seconds` is 1800.
2. Deadlines:
   - The Claude/Codex writer and reviewer deadline in `skills/herdr-ops/scripts/round.py` (`--timeout-ms`, default 60 minutes) is extended by the `work` exclusion.
   - Local command timeouts and local herdr call timeouts keep their behaviour and are not extended by network outages.
   - An internal timeout does not spend the round's normal retry when it happened inside a recorded outage or sleep.
3. Failure handling:
   - A failure during a recorded outage or sleep is held, not confirmed as the agent's own failure, and does not spend the normal retry.
   - After recovery, the existing worker and report state is checked again: a sealed report goes on to normal completion; a still-running agent is not started twice.
   - Overlap in time with an outage alone never confirms a cause. Without a recorded outage or sleep, the existing failure policy is unchanged.
4. Worker states, in `skills/herdr-ops/scripts/_worker_failure.py` and `skills/herdr-ops/scripts/wait_any.py` (which must not mistake a sleep for a dead worker): herdr `blocked` with no report is not treated as a dead worker (`WORKER_GONE`), does not spend the retry, and is returned to the caller as needing input or approval. Permission approval is never automated. Report seals, `needs-decision`, and `working`/`idle`/`done` keep their behaviour.
5. ChatGPT parts the lane changed before this revision are at main's version (answer 1A): the ChatGPT parts of the outside-check mechanism (the herdr-ops outside check script), the ChatGPT parts of the inspection procedure in `skills/herdr-ops/scripts/round.py`, such as its ChatGPT resume, and the ChatGPT sentences in the explanatory text (the herdr-ops skill document and the infrastructure monitor's configuration note). The ChatGPT client script, which this Spec no longer owns, is at main's version too. Execution notes name these files. Answer 1A covers only ChatGPT parts.

Do not add kept tests.

## Owned paths

- `docs/failures/f-ah-20261005-153841.md`
- `docs/failures/f-ah-20261005-153842.md`
- `docs/failures/f-ah-20261006-212551.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/controller.py`
- `harness/infrastructure/monitor.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/orchestra.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-kinds.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s;d=tempfile.mkdtemp();M=[sys.executable,"harness/infrastructure/monitor.py"];T=lambda h,m,x=0:"2026-01-01T%02d:%02d:%02dZ"%(h,m,x);o=lambda now,pr,c,a:s.run(M+["once","--state-dir",d,"--now",now,"--probe",pr,"--continuous",str(c),"--awake",str(a),"--boot-id","b1"],check=True,capture_output=True);x=lambda k:json.loads(s.run(M+["excluded","--state-dir",d,"--since",T(14,0),"--until",T(15,0),"--kind",k],check=True,capture_output=True,text=True).stdout)["excluded_seconds"];o(T(14,0),"ok",0,0);o(T(14,20),"fail",1200,1200);o(T(14,20,10),"fail",1210,1210);o(T(14,20,20),"fail",1220,1220);o(T(14,30),"fail",1800,1800);o(T(14,40),"fail",2400,1800);o(T(14,50),"ok",3000,2400);assert x("work")==1800,x("work");assert x("local")==0;sys.exit(s.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider","skills/herdr-ops/scripts/tests"]).returncode)'`

## Execution notes

Owned paths re-derived on readmission: Name every file the work touches in Scope, so ownership is derived instead of hand-written.

Implemented in lane `034625-2`:

- `harness/infrastructure/monitor.py` now exposes clipped union exclusions and a shared read-only API. A confirmed outage resumes at a failed wake probe while sleep stays a separate interval. `AGENT_HARNESS_INFRA_STATE_DIR` isolates the shared store for checks.
- `skills/herdr-ops/scripts/_worker_failure.py`, `wait_any.py`, and `round.py` persist infrastructure holds separately from agent failures, preserve the normal retry on recovery, recheck existing reports and agents, and extend writer/reviewer work deadlines. Blocked workers return for external input or approval with no counted retry.
- `skills/herdr-ops/scripts/outside_check.py` marks a settled answer (`answered`) so `round.py` never holds it as an infrastructure failure; its ChatGPT parts, `skills/chatgpt-app/scripts/client.py`, the ChatGPT resume in `round.py` and the ChatGPT sentences in `skills/herdr-ops/SKILL.md` and `harness/config/infrastructure-monitor.md` are at main's version (Scope 5, commit cb183d4b). The outside check's lost-controller resume and its widened refusal record in `round.py` are at main's version too, so every check runs in a fresh directory.
- `harness/farm/controller.py` routes blocked and held recovery without delivering approval text. `harness/config/infrastructure-monitor.md` and `skills/herdr-ops/SKILL.md` document these entry points and states.
- The named Acceptance passed (1,800 work seconds, zero local seconds, all 31 existing herdr guards). Disposable checks covered interval clipping and overlap, held sleep failures, live/report recovery, retry preservation, deadline extension, and controller routing; the ChatGPT checks were dropped with Scope 5. No kept tests were added.

Revised on 2026-10-24 after the owner's 「1」 quoted in Scope: the ChatGPT outside-check deadline (former Scope 2, second half) and ChatGPT failure detail (former Scope 5) are removed. Acceptance had no ChatGPT part and is unchanged. Scope 5 was added later the same day from the owner's 「1A」 quoted in Scope.

Owned paths narrowed by hand on the same revision, as the owner chose with 2A quoted in Scope: an earlier path is kept only when `python3 scripts/todo_v3.py owned --spec docs/specs/infra-failure-phase2.md` still derives it from the revised Scope, and no path is added while lane 034625-2 is open (section 5.4 of `docs/specs/todo-v3.md`). Dropped: `docs/specs/chatgpt-app-after-redesign.md`, `docs/specs/herdr-ops-review-roles.md`, `docs/specs/outside-check-material-size.md`, `docs/specs/outside-check-split-material.md`, `docs/specs/outside-check-split-threshold.md`, `skills/chatgpt-app/scripts/client.py`.

Lane 034625-2 after this revision: the ChatGPT client script is no longer owned, so the lane returns it to main's version; `validate --lane` and landing refuse a lane change to a path outside Owned paths. The lane's other ChatGPT edits stay inside Owned paths: the ChatGPT request records, resume, deadline extension and failure detail in `skills/herdr-ops/scripts/outside_check.py`, the ChatGPT resume, the ChatGPT-only hold handling and the docstring sentence on the ChatGPT first send in `skills/herdr-ops/scripts/round.py`, and the ChatGPT sentences in `skills/herdr-ops/SKILL.md` and `harness/config/infrastructure-monitor.md`. Scope 5 names them by role, not by path, so that ownership derivation stays as above. Asked 「1. client.py 以外で lane がすでに直した ChatGPT の部分（外部チェックの仕組み・点検の進め方・説明文の中のもの）は、どうしますか。A. main の元の形に戻す。B. 残す（点検役から「仕様にない動き」と指摘される可能性があります）。」, the owner answered 「1A」 (within 「1A, 2A, 3止める」): the lane returns them to main's version, as Scope 5 states.

Reconciliation 7a2a6f86484e629aec6fe54453218a64257dde77 t-ah-20261020-034625 DONE: Owner said merge; c7 round 4 ok at 0b259dba, acceptance 31 passed

## Source text

# Infrastructure failures do not spend retries (Phase 2)

## Scope

On 2026-10-20 the owner pasted a draft spec, "Spec v3 Draft: Infrastructure Failure Awareness", and said: 「B. 分けてOK」, choosing three rows by its phases, each verified by a one-off check through a named entry point instead of kept tests. This is Phase 2. It starts after Phase 1 (row t-ah-20261019-223110, `docs/specs/agent-sleep-network.md`) has landed `harness/infrastructure/monitor.py`; both rows own that file, so they never run at once.

Finished behaviour:

1. `python3 harness/infrastructure/monitor.py excluded --state-dir DIR --since ISO8601 --until ISO8601 --kind work|local` prints one JSON object with `excluded_seconds`: for `work`, the length of the union of the network outages and sleep intervals recorded in `DIR/history.jsonl` that fall inside the window, never counting an overlap twice; for `local`, 0. Example: work starts 14:00, network goes OFFLINE 14:20, sleep 14:30-14:40, network ONLINE 14:50: `excluded_seconds` is 1800.
2. Deadlines:
   - The Claude/Codex writer and reviewer deadline in `skills/herdr-ops/scripts/round.py` (`--timeout-ms`, default 60 minutes) and the outer deadline of a ChatGPT outside check in `skills/herdr-ops/scripts/outside_check.py` are extended by the `work` exclusion.
   - Local command timeouts and local herdr call timeouts keep their behaviour and are not extended by network outages.
   - An internal timeout does not spend the round's normal retry when it happened inside a recorded outage or sleep.
3. Failure handling:
   - A failure during a recorded outage or sleep is held, not confirmed as the agent's own failure, and does not spend the normal retry.
   - After recovery, the existing worker and report state is checked again: a sealed report goes on to normal completion; a still-running agent is not started twice.
   - Overlap in time with an outage alone never confirms a cause. Without a recorded outage or sleep, the existing failure policy is unchanged.
4. Worker states: herdr `blocked` with no report is not treated as a dead worker (`WORKER_GONE`), does not spend the retry, and is returned to the caller as needing input or approval. Permission approval is never automated. Report seals, `needs-decision`, and `working`/`idle`/`done` keep their behaviour.
5. ChatGPT failure detail from `outside_check.py` to its caller distinguishes: failure before send, sent but reply not settled, HTTP 429, CDP connection error, and timeout, and keeps the conversation id when one exists. The detail is not lost by stderr truncation. HTTP 429 is never treated as a network outage. A request with an issued conversation id is never resent unconditionally.

Do not add kept tests.

## Owned paths

- `harness/infrastructure/monitor.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/chatgpt-app/scripts/client.py`

## Acceptance

## Non-goals

The draft's non-goals: no `caffeinate`, no progress watchdog, no transcript watching, no CPU or memory checks, no agent hooks, no cause inference, no event delivery, no external database, no automatic re-instruction, no timeout unification. Reboot recovery is Phase 3.

## Execution notes

## Source text

「B. 分けてOK」
