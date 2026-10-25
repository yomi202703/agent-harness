---
name: herdr-ops
description: Delegate work to herdr CLI agents with report-based completion and isolated writer worktrees; use inside `HERDR_ENV=1`.
hooks:
  PreToolUse:
    - matcher: "Agent|Task|Workflow"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_delegation.py"
    - matcher: "Bash"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_herdr_commands.py"
---

# herdr-ops

The owner talks to you; workers you start on herdr do the work. You discuss, brief, review and report — no file reads, retries or test output in this context. Scripts pin herdr 0.9.0 / protocol 22 and refuse other versions.

## Held by code

- `spawn.py --env KEY=VALUE` is repeatable, confirms exports before agent start, refuses credential and `HERDR_*` keys, and records keys only in the ledger, trace and stdout.

- Session hooks: `deny_delegation.py` refuses `Agent`, `Task` and `Workflow`. `deny_herdr_commands.py` refuses server-wide calls, splits, workspace creation/closure, machine dispatch and any herdr group or leaf without arguments. Its header lists the denied calls; `--help` passes. Use `pending.py` to list your workers.
- Scripts print one JSON line, capped at 1024 bytes (overflow at `detail_path`); validated `review_summary.py` envelopes retain all findings within 4096 bytes. An error carries `code`, `message` and `next`: do what `next` says.
- `HERDR_ENV=1` is required; `pin_check.py` refuses versions off the pin. `cleanup.py` closes only its ledger's tabs. Scratch goes by script, records stay (`scratch.py`): a run spawned into a farm lane is cleaned when `close_lane.py` closes the lane, which a landing by `integrate.sh` does itself; any other run a week after its cleanup, by the sweep `cleanup.py` runs. `deliver.py` and `wait_report.py` stop on `blocked`; `wait_any.py` batches it. Completion is the report file (tmp-then-rename) alone, never `--wait`, `agent wait` or `agent read`.

## Yours

- `needs_decision` is your turn within the authority tiers of the global layer: answer it yourself and report; `blocked` returns input or permission approval to you, which you resolve externally and never by approving a permission prompt automatically; the owner decides Spec changes, undelegated acts and landing. Repeated left_behind findings and exhausted rows are the session's to handle. Never answer with `send-keys`.
- Merging is the owner's act. Report branch, worktree, verdict, checks, diffstat and findings; worktrees survive tab cleanup.
- A worker's shell is outside the hook; the brief `deliver.py` composes carries the same list to it.

## Recipe

```bash
S=~/.claude/skills/herdr-ops/scripts
python3 "$S/round.py" --lane "$LANE" --worktree "$WORKTREE" --branch "$BRANCH" \
  --base "$BASE_COMMIT" --unit "$UNIT" --row "$ROW" --round-dir "$RUN"
```

One invocation runs one round; writer kind defaults to codex
(`--writer-kind claude` reverses the pair). Loop round 1 spawns a writer, closes
its pane, then a fixing reviewer; every later round spawns only the fixing
reviewer, as a writer in the lane worktree, handed the previous round's open
items. Use the same round directory for revision rounds;
a caller that moves rounds across directories passes `--round-offset` (rounds
already spent) so the loop round stays counted.
The row must be open in the worktree's `docs/TODO.jsonl`; both briefs name that
queue and its decision-unit directory. There is no caller-written task file.
`deliver.py --resolve-key` accepts only a verbatim quotation from the worker's
TODO row or its named decision unit (located by ledger `cwd` and `task_id`).
If those records do not answer the question, ask the owner and pass their exact
words with `--owner-answer`; the durable answer marks them as the owner's.
Before any keyed answer is sent, `deliver.py --resolve-key` durably saves its
question revision, monotonic per-question sequence, stable answer id and exact
text in `answer-<id>.json`. The highest sequence is the latest accepted answer;
repeating its text reuses its id, even when revisions share a timestamp.
That record answers the question even if no send or receipt ever happens.
If recording fails, nothing is sent. Every send and replay carries the same id
and text and tells the worker to acknowledge an applied id without applying it
twice. Receipts are evidence only; their failure never reopens a question.
Recorded answers reach the next generated brief. `--answer-id <id>` replays an
existing record. Recovery reads the worker's final report and status file first.
A finished worker advances without any pane send, even if its pane is gone.
Only an unfinished living worker receives a replay of the latest answers; a
gone worker with no report is, outside a recorded outage or sleep, `died`
before the counted retry and `exhausted` when that retry is spent; a replacement receives the records
in its brief.
Recovery follows the persisted `stop_state` in the round record.
`needs_decision` returns exit 12 and accepts `--resume` after the recorded
question revision has a durable answer. A herdr `blocked` worker also returns
exit 12, with stop state `blocked`; resolve its input or approval externally,
then `--resume` rechecks it without sending permission approval or spending a
retry. Resume uses completion evidence first, then replays only if work is
unfinished.
Worker observations share one normalizer and one recovery policy: a vanished
ledger-bound worker is never a terminal bad target, including during brief
delivery to a replacement. The round record saves the normalized `failure_event`
with its stop state; the policy uses the persisted retry count.
Recoverable delivery failures outside a recorded outage or sleep use that shared
policy: `died` if the retry is unspent, `exhausted` if spent, both exit 2. Only `died` permits the one counted
`--retry` on the same record and round number. A controller lost without an
outcome follows that retry path too. Retry preserves commits and completed
writer work, and closes every tab in the round's ledger before a replacement
spawn. Failures overlapping recorded network outages or sleep return exit 2 with
`infrastructure_hold`; after recovery `--retry` rechecks the existing report and
worker without spending the normal retry. A live attempt is preserved. Temporal
overlap does not establish a cause. Writer/reviewer deadlines exclude the union of those recorded intervals; local
command and herdr call timeouts keep their limits.
`exhausted` (the retry is spent) and `terminal` (a named cause an answer
or retry cannot fix) return exit 2 and accept neither recovery flag; the session
handles exhausted rows. `--timeout-ms` defaults to 3600000 per writer/reviewer;
timeout recovery does not allocate a new round.
Exit 0 means done, 10 changes-needed, 11 blocking (failing acceptance
included), 12 needs_decision or blocked, 14 left_behind for the session, 2 an error/refusal. Follow `detail_path` for the complete record when stdout overflows.
For bare workers, parallel assignments or recovery outside a completed round,
use spawn/deliver/wait/cleanup directly; read `reference/ops/multiwait.md` for
batches, re-arm, ack and keyed answers. `wait_report.py` is diagnostic only.

## Readers and writers

`round.py` spawns a writer with `--write` on the supplied lane in loop round 1
only, closes that pane, then spawns the fixing reviewer of the opposite family
with `--write` there; it fixes, commits and reports only what it left unfixed.
After it, `review_summary.py` validates the report, `outside_check.py` runs the
read-only outside check on the reviewer's last commit (bare Opus on odd loop
rounds, ChatGPT on even; ChatGPT gets row, authority, referenced documents
and diff with context; bare Opus gets row, authority, changed names and a
short diff, and reads the judged commit's tree itself with Read and Glob,
plus web search and arXiv, no GitHub), then
the row's acceptance runs in the worktree. Both outside check families verify
the Spec and find bugs: Spec to code (required behaviour is present), code to
Spec (added behaviour follows the Spec or an existing contract), and code to
existing behaviour (working paths remain working). Each finding cites the Spec
and the code. Internal code is not rejected merely because the Spec does not
name it. The fixing reviewer searches changed sites and the paths they reach
thoroughly, fixes within scope, and looks elsewhere only by choice. ChatGPT's
shared client carries the whole prompt by file; the preflight measures its returned argv and inherited
environment, so oversized material can pass while OS transport limits still
fail closed. An incomplete or unreadable check
stops the round as `died`, or as `infrastructure_hold` when it overlaps a recorded
outage or sleep and is not a settled answer. `--retry` reruns the check once,
spending the one retry only after `died`.
Outside answers include `need`, an array of exact repository-relative file
paths. Nonempty requests keep findings provisional; the orchestrator sends the
full requested text at the judged commit in the same conversation (ChatGPT
reply, Opus resume with the same read-only limits); a path that is not tracked
text there is answered as unavailable. A request for a path that conversation
already received stops the check; a path another conversation received is
served again, and an over-budget request splits unless every path in it was
already sent or answered in the conversations it continues and every tracked one
among them was already served again by a split, which stops the check. As each part on main, every conversation has the
whole `--timeout-ms`, spent across its turns. The 100,000-byte
conversation budget counts UTF-8 prompts and responses; a first message packs to
half of it; larger initial or requested material goes into separate
conversations with shared context and whole files, never truncated. Indivisible
sections may exceed the packing target. Every part must complete with no
further requests; a conversation that split is recorded complete only for its
split, since its own last answer still asked for material. `rally.json` links every turn's material, answer, requests and
conversation id under the round's outside-check directory.
The fixing reviewer verifies handed items on the current branch and distinguishes
two kinds. A spec mismatch cites a Spec or existing contract passage (a decision
unit, SKILL.md or reference file) that the code disagrees with: take it as correct
and fix it without a test; never close it as wrong. A bug claims a failure (a
crash, wrong result, or lost or corrupted state): write a test reproducing the
claimed failure and run it to decide, rather than reasoning. If it fails, fix
the bug and rerun until it passes; if it passes, close the handed item as wrong.
There is no exception for bugs hard to test. Apply the same method to the
reviewer's own search: fix a suspected bug only after its reproducing test
fails; neither fix nor report one whose test passes.

Write these tests under `_dev/explore/` in the lane worktree, which git ignores.
Do not keep a test whose run showed the finding wrong. A test that failed before
the fix caught a real defect: keep it under `_dev/explore/kept-tests/` as a
`test_*.py` file until the lane closes. Do not delete or weaken a kept test.
Along with the task's checks and the reproducing tests, every fixing reviewer
runs every kept test before its verdict, when that directory holds a test:
`python3 -m pytest -q -p no:cacheprovider _dev/explore/kept-tests`.
A failing kept test is a finding to fix: fix it and rerun until every kept test
passes, or report it as a finding when its fix is outside the row's requirements.
At lane close, a kept test reaches main only as a regression guard that caught
a real defect, with valid RED before the fix and GREEN after, its line in
the skill's `EVIDENCE.jsonl`, and only within the Spec's Owned paths; commit
that tracked guard on the lane branch. Any other kept test goes with the worktree
when the lane closes and the worktree is removed.

Close fixed, already resolved or out of scope items with
`closed: R:I <disposition>: <one-line reason>`. Close a wrong bug finding with
`closed: R:I wrong: test <path> passed: <one-line reason>`, where `<path>` starts
with `_dev/explore/`. `review_summary.py` checks that shape only, returns the
admitted item in `closed_items` with its path in `test`, and lists inadmissible
closure line numbers in `rejected_closures`, leaving those items open.
`round.py` saves the closures and excludes closed defects from later briefs
and finding registries, keeping history on disk. A fresh confirmation that
the defect remains overrides a closure.
Open items are reviewer findings, outside findings, failing acceptance tests
with their output and a dirty worktree; done (exit 0) needs one commit with a
complete check, no finding, passing acceptance and no open item. It closes
only that round's tabs. The worktree survives. Read its validated result, never
run `git diff` on a writer branch or read raw test output. Choose another round
for `changes-needed` or `blocking`. The reviewer marks follow-ons of earlier
findings with `same_theme_as: R:I <label>`, the label left_behind (the earlier
defect is still there), introduced (a new defect the fix created) or moved (the
earlier defect at another site); an unlabelled mark is refused. The record keeps
id and label beside exact path/line `prior` links and counts marked findings in
`repeats`. Use left_behind only after confirming the defect is still there.
Every left_behind on an item exits 14, including a second or later occurrence:
the next round is refused until the orchestrator passes a
new reviewer brief as `--approach-brief FILE`: a non-empty JSON array of
`{"item_id":"R:I","quote":{"file":"docs/decisions/units/UNIT.md","text":"verbatim passage"}}`.
Each id must be handed to this reviewer, and each quotation must occur in the
named file, either `docs/TODO.jsonl` (that row only) or its decision unit.
Free text and additional fields are refused by `round.py`.
Changes to the session's approach happen outside
`round.py`; Spec changes need the owner. Repeated left_behind on the same item
requires another session approach brief. An introduced or moved repeat is the caller's next round.
After exit 0, `--rejoin-main COMMIT` starts the next fixing-reviewer round to
merge that main commit, resolve conflicts and pass earlier overlapping rows'
acceptance before another landing request. It cannot be combined with
`--resume`, `--retry` or `--approach-brief`. The task comes from git and the
landed contracts; it uses the usual review and outside check, and no new writer.
Questions return to the caller without an answer or tab cleanup; inspect the
record and ledger before continuing. Landing on main is the owner's act.

## Read next

Read only the named section.

- Before a writer: `reference/ops/readers-writers.md`, then `reference/ops/recipe-writer.md`.
- Before `--kind codex` or `claude`, or a `--model`/`--effort` question: `reference/ops/recipe-kinds.md`.
- For a writer brief: `reference/recipes.md` (a1); add `deliver.py --writer`.
- For more on an error: `reference/ops/refusals.md`, then `reference/recipes.md` (b).
- On `needs_decision`/`worker_blocked`, or after a restart or compaction: `reference/ops/mid-task-restart.md`; run `pending.py` first.
- For other flags or hot-path reasons: `reference/ops/hot-path.md`.
- Before an orchestra: `reference/ops/orchestra.md`, `reference/recipes.md` (a2).
- After pin mismatch, upgrade or script change: `reference/recipes.md` (c); `reference/ops/read-next-full.md` for `smoke_live.py`.
- On a stuck pane: `reference/model.md` §5, then `reference/contract-0.9.0.md`.
- When unsure a call is yours: `reference/ops/judgment.md`.
