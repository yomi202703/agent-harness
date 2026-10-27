## Scope

On 2026-10-20 the owner pasted a draft spec, "Spec v3 Draft: Infrastructure Failure Awareness", and said: 「B. 分けてOK」, choosing three rows by its phases, each verified by a one-off check through a named entry point instead of kept tests. This is Phase 3. It starts after Phase 1 (row t-ah-20261019-223110) and Phase 2 (row t-ah-20261020-034625) have landed; all three own `harness/infrastructure/monitor.py`, so they never run at once.

Finished behaviour, using herdr's existing session restore (`herdr --resume`) after a reboot:

1. `python3 harness/infrastructure/monitor.py status --state-dir DIR` also prints `reboots`: the reboot events recorded in `DIR/history.jsonl`, oldest first, each with its `at` time and the old and new boot identifiers.
2. `skills/herdr-ops/scripts/round.py` finds rounds left unfinished by a reboot, using the monitor's reboot record.
3. A worker PID or launch command recorded before the reboot is never taken as valid after it, including in the report checks of `skills/herdr-ops/scripts/_reports.py`.
4. When a herdr-restored agent session can be matched to its round by a trustworthy session identifier, the round's records are made consistent with it. When it cannot, the worker is never bound to the wrong round; the round is reported as needing recovery.
5. A reboot alone never spends the round's normal retry.
6. Interrupted tool calls and agent work are never resent automatically.

Do not add kept tests.

## Owned paths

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
- `docs/specs/chatgpt-app-request-volume.md`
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
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/publish_report.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/wait_any.py`
- `skills/herdr-ops/scripts/wait_report.py`

## Acceptance

`python3 -c 'import sys,json,tempfile,subprocess as s;d=tempfile.mkdtemp();M=[sys.executable,"harness/infrastructure/monitor.py"];o=lambda now,b:s.run(M+["once","--state-dir",d,"--now",now,"--probe","ok","--continuous","10","--awake","10","--boot-id",b],check=True,capture_output=True);o("2026-01-01T14:00:00Z","b1");o("2026-01-01T14:10:00Z","b2");r=json.loads(s.run(M+["status","--state-dir",d,"--now","2026-01-01T14:10:05Z"],check=True,capture_output=True,text=True).stdout)["reboots"];assert len(r)==1 and "b1" in json.dumps(r) and "b2" in json.dumps(r),r;sys.exit(s.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider","skills/herdr-ops/scripts/tests"]).returncode)'`

## Execution notes

Owned paths re-derived on readmission: Name every file the work touches in Scope, so ownership is derived instead of hand-written.

Implemented in `harness/infrastructure/monitor.py`, `harness/farm/controller.py`,
`skills/herdr-ops/scripts/_reports.py`, `skills/herdr-ops/scripts/round.py`,
`skills/herdr-ops/scripts/spawn.py`, `skills/herdr-ops/scripts/wait_any.py`,
`skills/herdr-ops/scripts/deliver.py`, and `skills/herdr-ops/scripts/cleanup.py`.
This file, `docs/specs/infra-failure-phase3.md`, records execution only.

Status exposes chronological reboot records. Workers record their boot and a
verified herdr session id (or the existing bootstrap-bound Codex thread).
Recovery invalidates old process evidence and updates ledger/round bindings only
for a unique restored session. Missing or ambiguous identities, unfinished idle
sessions, and interrupted tool stages remain `infrastructure_hold` with
`reboot_recovery`; the controller parks them for a recovery acknowledgement.
Rechecking spends no normal retry and resends neither interrupted work nor old
answers. Newly recorded answers retain their normal delivery path. Durable final
report seals survive boot changes; unsealed reports require current identity.
A round the controller had already stopped as `died` or `infrastructure_hold`
before the reboot keeps that stop: once old process evidence is invalidated, a
stage naming no worker returns to its own normal retry instead of holding.
A `died` stop whose worker has no unique restored session likewise returns to
its own retry, which replaces that worker without observing or closing its
pre-reboot pane and, since the shutdown may have killed it, without spending
the normal retry.
That replacement takes a new dispatch name: the pre-reboot dispatch keeps its own.
A restored worker that later exits is replaced by its retry: cleanup closes its
tab on the pane's own idle shell, and a present agent binds only by session.
Delivery to a restored worker sends a prompt only while its pane still holds the
restored session; another agent there is refused as `reboot_recovery`.

Acceptance: 44 existing guards passed; after rejoining main 819f2498, 69 pass, and still 69 after rejoining db21135f and fc7e1a23. Disposable checks cover stale PID/launch
rejection, unique and ambiguous session restoration, retry preservation through
the round driver, interrupted tool holds, report finality, answer replay, and
controller recovery handoff. No kept tests were added. The controller's landing
continuation is main's: it continues only when sent back with `--rejoin-main`.
No live machine reboot was performed.

Reconciliation 1a6de45150883f179d8428a95432416238cef84a t-ah-20261020-034711 DONE: Landed 034711-2 at e8e737d5129391fabd36045817a77ec3c81e39bc

## Source text

# Rounds survive a Mac reboot (Phase 3)

## Scope

On 2026-10-20 the owner pasted a draft spec, "Spec v3 Draft: Infrastructure Failure Awareness", and said: 「B. 分けてOK」, choosing three rows by its phases, each verified by a one-off check through a named entry point instead of kept tests. This is Phase 3. It starts after Phase 1 (row t-ah-20261019-223110) and Phase 2 (row t-ah-20261020-034625) have landed; all three own `harness/infrastructure/monitor.py`, so they never run at once.

Finished behaviour, using herdr's existing session restore (`herdr --resume`) after a reboot:

1. `python3 harness/infrastructure/monitor.py status --state-dir DIR` also prints `reboots`: the reboot events recorded in `DIR/history.jsonl`, oldest first, each with its `at` time and the old and new boot identifiers.
2. `skills/herdr-ops/scripts/round.py` finds rounds left unfinished by a reboot, using the monitor's reboot record.
3. A worker PID or launch command recorded before the reboot is never taken as valid after it.
4. When a herdr-restored agent session can be matched to its round by a trustworthy session identifier, the round's records are made consistent with it. When it cannot, the worker is never bound to the wrong round; the round is reported as needing recovery.
5. A reboot alone never spends the round's normal retry.
6. Interrupted tool calls and agent work are never resent automatically.

Do not add kept tests.

## Owned paths

- `harness/infrastructure/monitor.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/_reports.py`

## Acceptance

## Non-goals

The draft's non-goals: no `caffeinate`, no progress watchdog, no transcript watching, no CPU or memory checks, no agent hooks, no cause inference, no event delivery, no external database, no automatic re-instruction, no timeout unification.

## Execution notes

## Source text

「B. 分けてOK」
