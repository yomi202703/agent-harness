## Scope

The owner said: 「OK.todoにしておいて」, agreeing to bundle these defects found on 2026-10-20, the first day `harness/farm/controller.py` ran, into one row.

The item "Admit cannot write the placeholder with the right id" moved to row t-ah-20261021-154515 (`docs/specs/admit-placeholder-id.md`) on the owner's 「おすすめでOK,」 of 2026-10-23, adopting 「030831 からこの部分を外して、154515 に移す」.

1. **Start check misses a mistyped placeholder.**
   - Today `Controller.start_check` treats a row as unsettled only when its Acceptance equals `python3 scripts/todo_v3.py acceptance-missing --row <its own id>`.
   - Row t-ah-20261020-022512 was admitted with `--row PENDING`. `todo_v3.py admit` now commits and triggers `controller.py run` at once, so the controller opened lane 022512-1 and started a worker before the session corrected the id.
   - Finished: any Acceptance that runs `todo_v3.py acceptance-missing`, whatever its `--row` value, is escalated as `acceptance-missing` and never started.
2. **A session answer that is not a quotation fails late.**
   - `controller.py answer` records the answer and commits it. Only afterwards does `deliver.py --resolve-key` refuse it with `answer_not_quoted`, which raises a second escalation. This happened on lanes 132553-1 and 182517-1.
   - Finished: for an exit-12 item whose recipient is the session, `controller.py answer` checks the text with the same quotation rule against the lane's base commit before recording anything, and refuses with that rule's message.
3. **A recorded answer does not resume the round.**
   - On lane 132553-1, the escalation was recorded from round.py's `needs_decision` error envelope, and the lane state file kept `resume_kind: null`, so no pass resumed it.
   - A hand `round.py --resume` also stopped with `needs_decision`: the saved answer's `question_event` was `…:status:1:713` and the round's question `event_id` was `…:status:1:0`.
   - Finished: after `controller.py answer` records an answer for an exit-12 question, the next pass resumes that round and the worker receives the answer. This holds whether round.py reported the question as an exit-12 record or as a `needs_decision` error envelope.
   - Fix the matching in `skills/herdr-ops/scripts/round.py`, `skills/herdr-ops/scripts/deliver.py` or `harness/farm/controller.py`, wherever the cause is.

## Owned paths

- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261009-161132.md`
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
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261021-172152.md`
- `docs/failures/f-ah-20261021-194815.md`
- `docs/failures/f-ah-20261021-201356.md`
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
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/farm/controller.py`
- `harness/farm/sim/differential.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/receipt_run.py`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/contract-0.9.0.md`
- `skills/herdr-ops/reference/model.md`
- `skills/herdr-ops/reference/ops/mid-task-restart.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_delegation.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`

## Acceptance

`python3 -c 'import sys,tempfile,subprocess as s,pathlib as p;sys.path[:0]=["harness/farm","scripts"];import controller as c;q=chr(96);t=p.Path(tempfile.mkdtemp());n="docs/specs/x{}.md".format("");(t/"docs/specs").mkdir(parents=True);(t/n).write_text("# x\n\n## Scope\n\nx\n\n## Owned paths\n\n- "+q+"x"+q+"\n\n## Acceptance\n\n"+q+"python3 scripts/todo_v3.py acceptance-missing --row PENDING"+q+"\n\n## Execution notes\n");r=c.Controller(t).start_check({"id":"t-ah-20990101-000000","spec":n});assert r and r["reason"]=="acceptance-missing",r;sys.exit(s.run([sys.executable,"-m","pytest","-q","-p","no:cacheprovider","skills/herdr-ops/scripts/tests"]).returncode)'`

## Execution notes

Owned paths re-derived on readmission: the owner approved the Spec on 2026-10-23 (「3OK」)


Implemented in lane 030831-1: start-check detects the acceptance-missing subcommand independently of the row id; session exit-12 answers reuse delivery quotation validation at the registered lane base before writes; needs_decision error/detail envelopes and old null resume kinds recover the same round. Resume matches the latest answered revision of the same attempt/key and refuses newer unanswered or manually closed revisions.

Spec Acceptance passed (44 tests). The final guards against the unchanged base produced 11 expected failures and 2 passing controls; RED/GREEN logs are recorded in skills/herdr-ops/scripts/tests/EVIDENCE.jsonl. Pane boundaries were simulated; no live worker was started.

Reconciliation 9628e3dcd8ebb6f91b7e7efe837362760819bdb2 t-ah-20261020-030831 DONE: Owner said 取り込み; round 5 ok at a9fa0a24, acceptance 44 passed

