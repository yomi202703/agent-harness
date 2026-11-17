# Controller script: rows run from the ready queue to the landing word

## Scope

Apply d-ah-20261019-003909 with d-ah-20261019-002527, d-ah-20261019-012614, d-ah-20261019-012754, d-ah-20261019-013423, d-ah-20261019-024323, d-ah-20261019-030409, d-ah-20261019-030823, d-ah-20261019-031434 and d-ah-20261019-031527. The owner said: 「今はあなたが回しているというこの状況を無くしたい」. Where `_dev/plan/controller-design.md` (2026-10-13) differs from these decisions, the decisions hold. Its K = 3 budget, resident controller, owner-chosen outcome and owner-bound second left_behind are superseded.

On 2026-10-19 the main session did every step by hand:

- wrote every contract and opened every lane;
- ran every `round.py` call and chose the next round from each exit code;
- ran each lane's acceptance receipt;
- relayed each landing request to the owner.

This Spec moves that work into a script. The main session and the owner remain only for the decisions and acts the script is forbidden to take.

### Facts this Spec relies on (main at 8bd8da04)

- **round.py basics.** `skills/herdr-ops/scripts/round.py` refuses to run without `HERDR_ENV=1`. It prints one JSON line capped at 1024 bytes and writes the full record to `<round-dir>/round-<N>.json`. It holds `<round-dir>/round.lock` while it runs; a second call on the same directory is refused with `round_busy`.
- **round.py exit codes.**
  - 0: done.
  - 10: open items. Exit 11 and the `blocking` verdict are removed (docs/specs/escalation.md item 4); a record stored with 11 counts as 10.
  - 12: needs_decision.
  - 14: left_behind.
  - 2: either a record with `stop_state` `died`, `infrastructure_hold` or `terminal` (or `exhausted` in a record stored before docs/specs/escalation.md), or a refusal that writes no record (`round_usage`, `round_busy`, `not_in_herdr`, `branch_mismatch`, `base_mismatch`, `round_row`, `round_incomplete`).
- **round.py recovery flags.**
  - There is no `--retry` (docs/specs/escalation.md item 5). After a `died`, `infrastructure_hold`, `exhausted` or `terminal` stop, a plain call runs `cleanup.py --discard-unfinished` on the stopped round and starts the next round in the same directory.
  - `--resume` is accepted only on `needs_decision`, after the answer is recorded with `deliver.py --resolve-key`. That flag accepts only a verbatim quotation from the row or its decision unit, or the owner's words with `--owner-answer`.
  - `--approach-brief` is accepted only after exit 14.
  - `--rejoin-main COMMIT` is accepted only after exit 0, without `--resume` or `--approach-brief`. It starts another fixing-reviewer round to merge that commit, resolve conflicts and pass the earlier overlapping rows' acceptance, followed by the usual review and outside check.
  - `--round-offset` must equal the offset the directory started with.
  - Exit 0 requires one commit with a complete check, no finding, passing acceptance and no open item, so a round that exits 0 leaves no open item.
- **Landing request.** On exit 0 for a Spec row, `round.py` appends a pending LANDING item with `recipient: "owner"` to main's `docs/human-input.jsonl`. The item's evidence holds the judged commit. `round.py` also sets the row `waiting_owner`. `_spec.landing_input` commits both files under `todo_v3.queue_lock`.
- **Landing.** `integrate.sh` refuses a landing in each of these cases:
  - no receipt at `<lane worktree>/_dev/farm/receipts/<lane>/spec-acceptance.json` made by `harness/verify/run.sh` at the lane head's tree;
  - no `--owner-input` naming an answered LANDING item for that row whose evidence holds the lane head;
  - an answer that is not an approval (`harness/farm/spec.py` `preflight`).

  It then builds the merge candidate, re-runs its own acceptance and that of overlapping rows landed after the lane's original `base_commit` (exit 5 on failure), and fast-forwards main. A conflict or failing earlier acceptance triggers a controller pass and sends the lane back to its worker. Next it reconciles with the caller's `--outcome`/`--note` and commits; `reconcile --outcome DONE` re-runs acceptance on main. Last, it calls `close_lane.py`. Exit 7 means landed but not reconciled, and a rerun with the same input completes it.
- **Ready rows.** `todo_v3.py ready` lists open rows with done dependencies and no active lane, sorted by (p, id). Owned-path overlap permits concurrent work: `open_lane.py` prints warnings, while dirty owned main files, unreadable contracts and an incomplete `--independent-of` list still halt.
- **Placeholder.** A row without an acceptance command has the Acceptance `python3 scripts/todo_v3.py acceptance-missing --row <id>`.
- **Notices.** Claude Code re-invokes a session when a background task it started exits. Nothing else delivers a message to the main session unasked. Row t-ah-20261019-020725 (`harness/hooks/human_input_stale.py`) plans a hook that shows pending `docs/human-input.jsonl` items when the session next receives a prompt.

### Finished behaviour

1. **Entry points.** Create `harness/farm/controller.py` with five commands:
   - `run`
   - `drive L`
   - `plan`
   - `answer --id ID --text W`
   - `wait`

   Paths are resolved from the main worktree (`git rev-parse --git-common-dir`, then its parent). Controller files live in `_dev/farm/controller/`, which is untracked. Logs go to `_dev/farm/controller/log/<command>-<UTC timestamp>-<pid>.log`.

2. **One `run` at a time, no lost call.** `run` works in this order:
   1. It atomically writes a uniquely named JSON request under
      `<git-common-dir>/farm-controller.requests/`, recording the caller's
      `CLAUDE_CODE_SESSION_ID` and `HERDR_ENV` (including absent values).
   2. It tries a non-blocking flock on `<git-common-dir>/farm-controller.lock`. If the lock is held, it exits 0.
   3. The holder repeats these steps:
      1. Read the queued requests, removing each just before its pass.
      2. Run one pass (item 3) per request under that request's session and
         herdr environment. Detached children inherit that context. Restore
         the holder's environment after each pass, including a failed pass.
      3. Release the lock.
      4. If requests remain, try the lock again and continue on success. Otherwise exit.

   A caller publishes its request before it tries the lock, and the holder
   checks for requests after releasing the lock. A call that finds the lock
   held is served by the holder or a later holder with its original session.
   A failed pass does not discard other callers' requests.

3. **Pass.** Each pass does two things:
   1. **Lanes.** For every controller file `_dev/farm/controller/L.json` whose state is not `closed`, it starts `drive L` detached unless that lane's driver lock is held (item 4). A lane listed in the registry as closed sets its file to `closed`.
      Every idle lane in state `landing` is first checked with `integrate.sh --check-only`. Exit 5 withdraws its pending LANDING item and sets `state: "running"` with saved flags `--rejoin-main <current main commit>`, then starts its driver. Other check results leave that landing state unchanged.
   2. **New rows.** It applies the start check (item 8) to the first row of `todo_v3.py ready` whose `session` matches the caller's `CLAUDE_CODE_SESSION_ID`, or which has no `session`. A row that passes is started, and then `ready` is queried again before the next row. A row that fails is escalated and the next row is taken. A saved `starting` row assigned to another session is also left alone. `admit --hold` records an admission hold, so `ready` excludes the row until `python3 scripts/todo_v3.py release --row ROW` clears it through the scripted queue writer.

   Starting row R as lane L happens in this order:
   1. Write `L.json` with `state: "starting"` and `row`.
   2. Write `contracts/L.toml` from `todo_v3.py contract --row R --lane L` and commit it by path, unless that file is already committed with the same text.
   3. Run `open_lane.py L --worktree ~/harness/lane-L --contract contracts/L.toml --repo <main> --independent-of <every open lane>`. Skip this step if the registry already holds an open L.
   4. Set `state: "running"`, with `base` (the registry `base_commit`), `round_dir` (`<main>/_dev/farm/rounds/L`) and `offset: 0`.
   5. Start `drive L` detached.

   A pass that finds `state: "starting"` resumes at the first unfinished step. L is the row id's suffix plus `-1`, or the next free number. If `open_lane.py` refuses, the start is escalated to the session and the file is set to `closed`.

   No concurrency cap or Owned-path exclusivity is applied. Rows whose Owned paths overlap an open lane may start on the same pass.

4. **Driver.** `drive L` takes a non-blocking flock on `_dev/farm/controller/L.lock`; if the lock is held, it exits. While holding it, the driver runs `round.py` for L in a loop. It reads each outcome from both the process exit status and `round-<N>.json`, where N is the round it expected:
   - on a normal round, the record's `round` + 1;
   - on `--resume`, the same round.

   A record whose `round` or `exit_code` does not match is treated as missing. The outcomes route as follows:
   - **10:** next round in the same directory; every third cycle the lane stops on its lane review instead (docs/specs/escalation.md items 1 and 2).
   - **2 with a record (`died`, `infrastructure_hold`, `terminal`), or a record without an outcome:** escalate to the session, naming the round, its stage, its stop state and error code and message (or that the round has no outcome), set `state: "waiting"`, and stop. The controller never re-runs a stopped round on its own (docs/specs/escalation.md item 5).
   - **A refusal with no record:** escalate to the session with the refusal JSON from stdout as evidence, and stop the driver. Its answer starts the lane's next round in the same directory, as a recorded stop's does (item 10).
   - **`round_busy`:** another driver or an orphan `round.py` holds the round. The driver exits without escalating.
   - **12:** escalate the question (item 6), set `state: "waiting"` with the item id, and stop.
   - **14:** escalate to the session with `left_behind_items`, set `state: "waiting"`, and stop.
   - **0:** take the landing steps below, then stop.

   **Landing steps on exit 0:**
   1. In the lane worktree, run `harness/verify/run.sh --out _dev/farm/receipts/L/spec-acceptance.json -- python3 scripts/todo_v3.py acceptance --row R`.
   2. Run `integrate.sh L --repo <main> --check-only`. It trial-merges current main, then runs earlier overlapping rows' acceptance in a temporary candidate checkout. Those rows landed after L's original registry `base_commit` on main's first-parent history and changed a file the candidate changes against main. Exit 0 and exit 3 both pass; exit 5 means a conflict or failing earlier acceptance; checkout integrity failures exit 1.
   3. If both pass, set `state: "landing"` and `head` to the judged commit. The owner's landing word is next.
   4. If either fails, run `todo_v3.py withdraw-input --id <LANDING id> --reason <failure>`. That sets the item `withdrawn`, keeps the row bound to the open lane, and commits under the queue lock. When the receipt passed and check-only exited 5, set `state: "running"` with saved flags `--rejoin-main <current main commit>` and run the next round without an escalation. Its fixing reviewer merges main in the same lane, resolves conflicts and makes the named earlier entries pass within the row's requirements. No work is discarded or rebased. The usual review, outside check, acceptance and landing preparation run again. Every send-back counts as another round under the existing budget and continuation route. Any other preparation failure escalates to the session as before.

   Every driver ends by calling `controller.py run`, so rows made ready meanwhile start without another trigger.

5. **Triggers.** These calls invoke `controller.py run` detached, with a new session, stdin closed and output to a log:
   - the end of a successful `integrate.sh` landing;
   - a landing refused for a conflict or failing earlier-row acceptance;
   - the end of `todo_v3.py admit`, unless `--hold` was supplied;
   - the end of `todo_v3.py release --row ROW`;
   - the end of a `close_lane.py` close that is not `--abandon`;
   - the end of `controller.py answer`;
   - the end of every driver.

   The caller does not wait. A detached process inherits the caller's environment. When `HERDR_ENV=1` is missing, `run` writes one session escalation with recovery `run controller.py run from a herdr pane` and starts nothing.

   After the controller lands, the first run is by hand.

6. **Landing and reconciliation.** The owner lands with `integrate.sh L --owner-approved --owner-input ID`. For a v3 row, `integrate.py` defaults `--outcome DONE` and `--note "Landed L at <head>"` when they are absent. The existing landing then:
   - re-runs acceptance on the merge candidate and fast-forwards;
   - reconciles DONE, which re-runs acceptance on main, and commits;
   - closes the lane;
   - calls the controller.

   Reconciliation stays inside `integrate.sh`, which already completes an interrupted reconciliation on rerun (exit 7). A conflict or failing earlier-row acceptance leaves main unchanged and triggers a pass that sends the lane back from `landing` to `running`, withdrawing its pending LANDING item. Other refusals leave it in `landing`.

   DONE records that the merge candidate and main passed the row's Acceptance. It does not prove every line of Finished behaviour.

7. **Escalations.** Each escalation is one item appended to main's `docs/human-input.jsonl` under `todo_v3.queue_lock` and committed by path in the same lock. Its fields are:
   - `type: "ESCALATION"`;
   - `recipient`: `"session"`: every new item is the main session's, which decides itself whether to ask the owner (an item recorded before docs/specs/discard-words.md keeps the recipient it was written with);
   - `session`: the row's admitting `CLAUDE_CODE_SESSION_ID`, when the row carries it;
   - `status: "pending"`;
   - `rows` and `lane`, either of which may be empty for an environment failure;
   - `decision`: the exact question or the stop reason;
   - `evidence`: the exit code, `stop_state`, the record path when a record exists, or the refusal JSON. For a start-check stop it holds the Spec path, the missing path or placeholder, and the Acceptance text.

   The item's id is a hash of the rows, the lane, the condition (question key and text, missing path, or refusal code) and the Spec blob. The same unresolved condition is never appended twice; a changed condition gets a new item. `todo_v3.py inputs` lists ESCALATION items whatever their recipient.

   Notice: `controller.py wait` records the ids of the pending ESCALATION and LANDING items in main's `docs/human-input.jsonl` whose `session` matches the caller's `CLAUDE_CODE_SESSION_ID`, or which carry none, then checks the file every 30 seconds. When a matching pending item appears whose id was not recorded, it prints those items as JSONL and exits 0. The main session keeps one `controller.py wait` running as a background task and starts it again after each exit, so a new item reaches it without a prompt. This works only while the session is open. Otherwise t-ah-20261019-020725's hook shows pending items at the next prompt.

8. **Start check** (d-ah-20261019-030823). A row is escalated to the session instead of started in either case:
   - Its Acceptance equals the placeholder.
   - Its Acceptance names a repository-relative path that does not exist at HEAD and that the Scope does not mention. A path here is a whitespace- or quote-delimited token that contains `/` or ends in a file extension, has no shell metacharacter, and does not start with `/`, `~`, `$` or `-`.

   The escalation names the token and the Acceptance text. Paths built by a variable or created by an earlier command in the Acceptance are not detected; they surface as a failing first round.

9. **Exit-12 routing.** Every question, whatever its `[key=…]`, goes to the main session, which decides itself whether to ask the owner (docs/specs/discard-words.md item 9).

10. **Answers and resume.** `controller.py answer --id ID --text W` records W on an ESCALATION item with `resolve-input` semantics, then calls `run`. W is the main session's text, whether or not it asked the owner first, and is held to no quotation. It refuses LANDING items and refuses an item assigned to another session before writing an answer or changing queue or lane state. Items without `session` remain answerable by any caller. On the next pass, the lane's driver resumes:
    - **Exit 12:** W is delivered as written with `deliver.py --resolve-key <question_key>`. Then the round runs with `--resume`. The controller never edits a contract, so an answer does not widen the lane. A file outside Owned paths that a worker then edits is refused by `integrate.sh`'s path gate.
    - **Exit 14:** W must name an approach-brief file, and the next round runs with `--approach-brief W`.
    - **Recorded stop (`died`, `infrastructure_hold`, `terminal`, `exhausted`) or a round without an outcome:** the next round runs in the same round directory with no recovery flag, and its workers' brief carries the stop and W (docs/specs/escalation.md items 5 and 6). `round.py` first closes the stopped round's tabs, keeping their screens. A refusal before that next round is recorded, such as a failed tab cleanup, resumes the same way on its answer. A landing failure resumes with the next round too.
    - **Refused open or refused start:** the row is not started or planned while the item is pending; the answer's pass opens it again (an adopted row from the tree its evidence names).
    - **Any other refusal with no record:** the answer starts the lane's next round in the same round directory, as for a recorded stop (docs/specs/escalation.md item 5).
    - **Start-check stop or environment stop:** nothing resumes. The session fixes the Spec or the lane, and the next trigger picks the row up.

11. **Plan.** `controller.py plan` takes no lock, writes nothing, and prints one JSON object with these keys:
    - `start`: the ready rows belonging to the caller (or without `session`) that the start check passes, in ready order, each `{"row", "lane"}`. Lane names are distinct, match `[a-z0-9]+([-.][a-z0-9]+)*`, and name no existing registry lane.
    - `escalate`: each ready row it stops, `{"row", "reason", "detail"}`, where reason is `acceptance-missing` or `missing-path`.
    - `lanes`: each controller file's lane and state.
    - `unmanaged`: open registry lanes without a controller file.

### Depends on

- t-ah-20261019-020725 (human-input-stale): the hook that shows escalations.

### Non-goals

- No landing without the owner's word.
- No change to `round.py` exit codes or `--approach-brief`; the added `--rejoin-main` flag carries only a generated merge task.
- No resident watcher.
- No path added to an open lane.
- No concurrency cap.
- No permanent tests.

### Settled with the owner

- No follow-up row after a landing: under today's `round.py` a landing request exists only after exit 0, which has no open item, so d-ah-20261019-031527's follow-up never fires (owner word 「remove it」).
- Exit-12 questions other than `outside-owned` keys went to the owner (owner word 「私が質問を受け入れる」); docs/specs/discard-words.md item 9 replaces this, and every question now goes to the main session (item 9 above).
- New escalations and landing requests reach the open session through a background `controller.py wait` (owner word 「OKm」).
- No special handling for abandoned lanes: the owner does not abandon lanes. An interruption comes from a lost network or sleep, which a round reports as `died` and the driver escalates to the main session (docs/specs/escalation.md item 5; owner word 「私がlaneを止めることは絶対にないと思っていい」).
- No end-to-end acceptance fixture: the controller goes into use at once, and the main session starts it on real rows (owner word 「別にいらなくね？だってすぐ実践導入するもの。それを君が使って起動すればいい。」).

## Owned paths

- `.gitignore`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage4-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-120320.md`
- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261009-161132.md`
- `docs/human-input.jsonl`
- `docs/specs/controller.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/farm/attest.py`
- `harness/farm/close_lane.py`
- `harness/farm/collision_check.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/receipts.py`
- `harness/farm/registry.py`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/faults.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/hooks/exec_guard.py`
- `harness/hooks/human_input_stale.py`
- `harness/verify/run.sh`
- `scripts/check_repo_shape.py`
- `scripts/check_todo.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/SKILL.md`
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
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_farm_close_lane.py`
- `tests/test_harness_guards.py`

## Acceptance

`bash -c 'set -euo pipefail; b=$(git status --porcelain); p=$(python3 harness/farm/controller.py plan); test "$(git status --porcelain)" = "$b"; python3 -c "import json,re,subprocess,sys; sys.path.insert(0,\"scripts\"); import todo_v3 as V; from pathlib import Path; p=json.loads(sys.argv[1]); R=Path(\".\"); rows={r[\"id\"]:r for r in V.load(R)[0]}; ids=[json.loads(l)[\"id\"] for l in subprocess.check_output([\"python3\",\"scripts/todo_v3.py\",\"ready\"],text=True).splitlines() if l.strip()]; s=[x[\"row\"] for x in p[\"start\"]]; e={x[\"row\"]:x for x in p[\"escalate\"]}; reg={json.loads(l)[\"lane\"] for l in open(\"contracts/lanes.jsonl\") if l.strip()}; ln=[x[\"lane\"] for x in p[\"start\"]]; ph=lambda i: \"python3 scripts/todo_v3.py acceptance-missing --row \"+i; acc={i:V.acceptance_command(R,rows[i]).strip() for i in ids}; ok=len(s)+len(e)==len(ids) and set(s)|set(e)==set(ids) and s==[i for i in ids if i in s] and len(set(ln))==len(ln) and not set(ln)&reg and all(re.fullmatch(r\"[a-z0-9]+(?:[-.][a-z0-9]+)*\",l) for l in ln) and all(x[\"reason\"] in (\"acceptance-missing\",\"missing-path\") and x.get(\"detail\") and (x[\"reason\"]==\"acceptance-missing\")==(acc[i]==ph(i)) for i,x in e.items()) and all(acc[i]!=ph(i) for i in s) and isinstance(p[\"unmanaged\"],list) and isinstance(p[\"lanes\"],list); sys.exit(0 if ok else 1)" "$p"'`

This checks the plan only, including that each placeholder row is escalated and no placeholder row is started. The driver, routing, landing steps, escalations and answers are covered by the rounds' review and outside check, and by the first real rows the main session starts the controller on.

## Execution notes

- Implemented the five controller commands, detached triggers, queue-locked escalation and answer commits, round recovery and continuation, and landing preparation. V3 integration supplies DONE and the landing note when omitted; the owner input gate remains in place.
- Waiting lanes without a resumable answer and lanes awaiting landing are quiescent between triggers. A driver waits for an orphan round's lock before reading the round outcome, so it neither spins on round_busy nor stalls until an unrelated trigger. A repeated condition reuses only a pending escalation; a refused exit-12 answer becomes a new resumable escalation; the landing receipt directory is created before run.sh writes it. Interrupted invocations retain their expected round and prior record digest so a completed result can be recovered and an unchanged stale record cannot stand in for a new result.
- `plan` reads ready rows and their start checks from the invoking worktree (main for the session), so its Acceptance compares like with like in a lane; lane names avoid main's registry and controller files too. A dotted token is skipped as a module only when it resolves to a file at HEAD; a missing module is escalated. Landing withdrawal commits an uncommitted owner answer with the item instead of refusing, and a missing controller never changes a landing, close or admit exit.
- The specified Acceptance passed. Disposable checks exercised routing, recovery, locking, answers, notifications, and landing preparation; existing close-lane and harness guard suites passed. No permanent tests were added. Real dispatch and landing remain for the main session's first run after landing.

- Settled by the session on 2026-10-20 after outside checks in rounds 5, 6, 11 and 12 asked for opposite readings of item 8 and item 5:
  - Item 8: a file extension contains at least one letter, so version-like tokens such as `python3.11` or `0.5` are not paths. The start check also skips a dotted token that resolves to a Python module at HEAD, and the value side of a `key=value` token is judged as its own token. These exemptions are part of item 8; a reviewer does not report them as deviations.
  - Item 5: `todo_v3.py admit` commits the queue, the Spec and the decision unit before it triggers `run`, because the detached run reads committed files. If that commit fails, the admission is rolled back and admit fails.

Reconciliation c1ffe1b4722e4f483f1b38b07a70e4b9a546d8ec t-ah-20261019-200128 DONE: Landed controller-2: harness/farm/controller.py drives rows from start to landing request

