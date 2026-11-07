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

| Caller choice | Selection |
| --- | --- |
| When to use | Visible, resumable delegation for repository inspection, implementation, retries and tests; keep task judgment and reporting in the session. Choose a reader or a writer and independent workers or an orchestra according to scope and the extra pane and report hop. |
| Worker family | Claude is the default; its model is optional and effort is refused. Codex uses codex-ops' model and effort pin and updates before starting. Other kinds take explicit argv after `--`. |
| Owner authority | Reserve Spec changes, undelegated acts, landing on main and irreversible acts for the owner. Resolve input and approval externally; handle worker questions, exhausted rows and repeated findings within session authority. |

<!-- skillctl commands:start -->

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/spawn.py" --help`

```text
usage: spawn.py [-h] [--env KEY=VALUE] [--kind KIND] [--model MODEL]
                [--effort EFFORT] --name NAME [--task-id TASK_ID]
                [--attempt-number ATTEMPT_NUMBER] --created-file CREATED_FILE
                [--cwd CWD] [--write] [--worktree WORKTREE]
                [--workspace WORKSPACE] [--label LABEL] [--report REPORT]
                [--timeout-ms TIMEOUT_MS] [--start-now]

Create a new tab and start one agent in it; record both in the run ledger.

Always `tab create --no-focus`, never a split of an existing pane: a split
shares a tab with its parent and `tab close` would take the parent down. The
tab id is written to the ledger before `agent start` runs, so a start that
times out still leaves a tab cleanup.py can close.

A run spawned into a farm lane (`--worktree`, or a `--cwd` inside one)
records the lane on its entry, and scratch.py removes its scratch when the
lane closes.

`--write` makes the worker a writer: it runs in a worktree of its own
(`_worktree.py`), passed in with `--worktree` (a farm lane, which this script
never cuts), or cut here from HEAD on a `deleg/*` branch only in a repository
without contracts/lanes.jsonl; in a farm repository `--write` without
`--worktree` fails with farm_lane_required. The worktree
outlives the tab; cleanup.py never removes it, worktrees.py does. Without
`--write` the worker is a reader in `--cwd`, and the tree's status is recorded
so cleanup.py can tell whether it wrote.

A kind whose CLI takes a first prompt on its command line (claude, codex) is
not started here: the entry is left `spawn_state: deferred` with its argv, and
the first deliver.py launches it with one line naming the brief file as the
last argument, so no prompt is typed into the agent (see `_start.py`).
`--start-now` keeps the immediate start for those kinds.

`--report` overrides a fresh per-attempt report path allocated beside the ledger.
Report/status channels cannot overlap another live entry or an existing report.
The client, server and socket pin is checked before any tab or writer worktree.
Claude accepts --model and refuses --effort; Codex uses codex-ops' model and
effort pin and updates before starting. Other kinds take explicit argv after --.
For separate sign-ins pass --env KEY=VALUE (for example CLAUDE_CONFIG_DIR);
credentials and HERDR_* keys are refused. Sign in before dispatch.

options:
  -h, --help            show this help message and exit
  --env KEY=VALUE       repeatable; confirm exports before start, refuse
                        credential/HERDR_* keys, record keys only
  --kind KIND
  --model MODEL
  --effort EFFORT
  --name NAME
  --task-id TASK_ID     unit/task identity, defaults to worker name
  --attempt-number ATTEMPT_NUMBER
  --created-file CREATED_FILE
  --cwd CWD
  --write
  --worktree WORKTREE
  --workspace WORKSPACE
  --label LABEL
  --report REPORT
  --timeout-ms TIMEOUT_MS
  --start-now           start the agent here even for a kind whose first
                        prompt goes on its command line
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/deliver.py" --help`

```text
usage: deliver.py [-h] --target TARGET (--text TEXT | --text-file TEXT_FILE |
                  --task-file TASK_FILE | --answer-id ANSWER_ID)
                  [--report REPORT] [--created-file CREATED_FILE]
                  [--attempt-id ATTEMPT_ID] [--resolve-key RESOLVE_KEY]
                  [--owner-answer] [--writer | --reviewer]
                  [--prior-report PATH] [--prior-findings PRIOR_FINDINGS]
                  [--fixing] [--base BASE] [--quotation-base QUOTATION_BASE]
                  [--branch BRANCH] [--timeout-ms TIMEOUT_MS]
                  [--prompt-timeout-ms PROMPT_TIMEOUT_MS]

Submit a prompt and confirm delivery, including fresh report/status evidence.

--task-file composes the worker protocol, publication command and role brief.
--writer requires an isolated assigned worktree; --reviewer adds the report
format, with --fixing for a reviewer that fixes and commits within scope.
For a Spec row the supplied Spec is the implementation instruction; legacy
row/unit instructions remain supported. For parallel assignments use wait_any.py --help for batches, re-arm and acknowledgement.

--resolve-key records the question revision, per-question sequence, stable
answer id and exact text before sending. Recording failure sends nothing;
repeating accepted text reuses its id. --answer-id replays that record without
changing it. Receipts are evidence, not authority to reopen an answer. Recorded
answers reach replacement briefs. Quotation validation uses tracked files at
the attempt's pinned base; --owner-answer attributes the owner's exact words.
The caller decides authority, never by approving permission with key presses.
Codex delivery uses its thread; other agents receive agent prompt, never
send-keys. Recovery reads sealed reports before replaying unfinished work.

options:
  -h, --help            show this help message and exit
  --target TARGET
  --text TEXT
  --text-file TEXT_FILE
  --task-file TASK_FILE
  --answer-id ANSWER_ID
                        replay an existing durable answer without changing its
                        text
  --report REPORT
  --created-file CREATED_FILE
  --attempt-id ATTEMPT_ID
  --resolve-key RESOLVE_KEY
  --owner-answer        with --resolve-key: send the owner's exact words,
                        marked as the owner's
  --writer
  --reviewer
  --prior-report PATH   earlier attempt report to read in the writer brief
                        (repeatable)
  --prior-findings PRIOR_FINDINGS
  --fixing              with --reviewer: the reviewer is a writer that fixes
                        what it finds (round.py)
  --base BASE
  --quotation-base QUOTATION_BASE
                        pin this attempt's quotation sources to the lane base
                        commit
  --branch BRANCH
  --timeout-ms TIMEOUT_MS
                        bound on `agent wait --until working` after each
                        prompt
  --prompt-timeout-ms PROMPT_TIMEOUT_MS
                        bound on the `agent prompt` call that carries the
                        brief (default 30000)
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/wait_any.py" --help`

```text
usage: wait_any.py [-h] --created-file CREATED_FILE [--timeout-ms TIMEOUT_MS]
                   [--poll-ms POLL_MS] [--grace-ms GRACE_MS]
                   [--after-seq AFTER_SEQ] [--ack-through ACK_THROUGH]
                   [--close-key CLOSE_KEY] [--question-event QUESTION_EVENT]

Wait on every run worker, persist a full batch, then replay until
acknowledged. --after-seq excludes currently handled events from this
presentation only. Fresh/recovery calls omit it. --ack-through records post-
handling consumption.

options:
  -h, --help            show this help message and exit
  --created-file CREATED_FILE
  --timeout-ms TIMEOUT_MS
  --poll-ms POLL_MS
  --grace-ms GRACE_MS
  --after-seq AFTER_SEQ
  --ack-through ACK_THROUGH
  --close-key CLOSE_KEY
  --question-event QUESTION_EVENT
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/wait_report.py" --help`

```text
usage: wait_report.py [-h] --target TARGET --report REPORT
                      [--created-file CREATED_FILE] [--timeout-ms TIMEOUT_MS]
                      [--hold-ms HOLD_MS] [--poll-ms POLL_MS]
                      [--status-from STATUS_FROM]

Wait for a ledger-bound, atomically published and finalized report (G7).

options:
  -h, --help            show this help message and exit
  --target TARGET
  --report REPORT
  --created-file CREATED_FILE
                        ledger binding the report to its worker
  --timeout-ms TIMEOUT_MS
  --hold-ms HOLD_MS
  --poll-ms POLL_MS
  --status-from STATUS_FROM
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/cleanup.py" --help`

```text
usage: cleanup.py [-h] --created-file CREATED_FILE [--dry-run]
                  [--attempt-id ATTEMPT_ID] [--discard-unfinished]

Close the tabs this run created, and nothing else.

options:
  -h, --help            show this help message and exit
  --created-file CREATED_FILE
  --dry-run
  --attempt-id ATTEMPT_ID
                        close only this attempt's tab; the ledger stays open
  --discard-unfinished  also close live workers with no published report,
                        after saving their screens
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/pending.py" --help`

```text
usage: pending.py [-h] [--root ROOT] [--created-file CREATED_FILE]

Recover active attempts, questions, unacked events and waiter ownership from
disk. No git subprocesses; tab_alive remains unknown. The herdr calls are one
`agent get` on a pre-G7 worker whose published report is not yet sealed, and,
when that worker was launched by deliver.py and herdr shows it gone, one `pane
process-info` to see that its launch no longer holds the pane, so a worker
that has gone since counts as finished (G7); it writes no seal or run file,
which stays a waiter's to write. Saved writer identity is copied from the
ledger. Cleaned runs stay visible while durable work is open.

options:
  -h, --help            show this help message and exit
  --root ROOT
  --created-file CREATED_FILE
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/round.py" --help` — Resume a stopped round only

```text
usage: round.py [-h] --lane LANE --worktree WORKTREE --branch BRANCH
                --base BASE --row ROW --round-dir ROUND_DIR [--unit UNIT]
                [--writer-kind {codex,claude}] [--resume | --retry |
                --approach-brief FILE | --rejoin-main COMMIT]
                [--round-offset ROUND_OFFSET] [--timeout-ms TIMEOUT_MS]
                [--acceptance-timeout-ms ACCEPTANCE_TIMEOUT_MS]
                [--outside-timeout-ms OUTSIDE_TIMEOUT_MS]

Run one round of the writer-once, fixing-reviewer loop on an existing lane.

The loop round is --round-offset plus the directory's round number. Loop round 1
spawns a writer on the row; every round then spawns a fixing reviewer as a
writer in the lane worktree, only after the previous pane is closed, handed
the previous round's open items. No round after the first spawns a writer.
The read-only outside check (outside_check.py: bare Opus in odd loop rounds,
a shell-less Codex in even ones) then judges the reviewer's last commit; a check
with no findings is repeated there by the other family. The row's
acceptance runs on that same commit. A round's open items are the outside
findings, each failing acceptance test with its output, and every finding the
reviewer reported unfixed; they go to the next round's reviewer. Done (exit 0)
only when, on one commit with a clean worktree, both families' outside checks
completed with no findings, acceptance passed and no item is open. An outside check
that did not complete or cannot be read stops the round with stop_state died,
or infrastructure_hold when it overlaps a recorded outage or sleep, and spends
no round: --retry resumes at the outside check on the same record.

After exit 0, --rejoin-main COMMIT starts another fixing-reviewer round in
the same directory. Its generated task asks the reviewer to merge that main
commit, resolve conflicts and pass earlier overlapping rows' acceptance.
The rejoin requirement persists through later rounds until the commit is an
ancestor of the judged head; its acceptance entries join the usual checks.

Required: --lane --worktree --branch --base --row --round-dir.
V3 dispatch uses the Spec brief and acceptance adapter, validates the bound
lane, and queues a LANDING request on main after a clean completed review.
--unit and the row admission gate apply only to legacy/v2 rows.
--writer-kind defaults to codex; the reviewer is always the other family.
Round numbers are allocated under a lock from contiguous round-<N>.json records.
The open row in the worktree's docs/TODO.jsonl supplies both workers' assignment.
Spec rows name the Spec as the sole implementation instruction. Legacy/v2
briefs name the queue and units. Both include unclosed earlier findings and
recorded needs_decision answers. A legacy row carrying `quote` puts its file and
text in both briefs, with the reviewer's duty to raise every change whose
basis is not in it and every citation too vague to decide that. Caller-written task files are not accepted.
Findings retain review_summary's text in `finding`; `prior` lists R:I references
(1-based indices) at the exact same path and line. Reviewers append the optional
`same_theme_as: R:I <label>` suffix; the validator admits only earlier ids and
the labels left_behind, introduced and moved. `repeats` counts marked findings.
A failing acceptance test that was handed to this round is labelled
left_behind by the script. Ids are <loop round>:<index> over the open items.
An item is followed to its root through left_behind and moved marks. Each left_behind on a root goes to the orchestrator (exit 14): the next round
is refused until the session passes --approach-brief FILE, a JSON array of
handed item ids and verbatim quotations from any file tracked at the lane's base,
or the owner's own words as {item_id, owner_words} (owner, 2026-10-29). Repeated left_behind on the same root uses
the same session approach-brief requirement. The owner decides Spec changes, undelegated
acts and landing. An introduced or moved repeat is an ordinary open item.

Exit codes: 0 done; 10 open items; 11 open items with a blocking one;
12 needs_decision or blocked; 14 left_behind for the orchestrator; 2 died,
infrastructure_hold, exhausted or terminal, with code/message/next. Persisted
stop_state controls recovery: only an answered needs_decision or an externally
resolved blocked worker resumes; only died and infrastructure_hold retry, and an
infrastructure_hold retry spends no counted retry.
Output is one JSON envelope capped at 1024 bytes, overflow at detail_path.
Records are published atomically at allocation and every stage, including errors.
Questions preserve tabs for the caller; only recorded answers are replayed.
Use --resume after the caller records the question's answer with
--resolve-key. Use --retry once for a died round, keeping its number and commits, and for an
infrastructure_hold round without spending that retry; a failed retry is
exhausted and the session handles it; neither --resume nor --retry is allowed in that directory. Use --resume for a blocked worker once its
input or approval was given outside this script. Terminal refusals permit
neither recovery flag; after resolving the cause, a plain call closes the stopped
round's tabs and starts the next round in the same directory. Each worker has a 60-minute deadline.
Completed reviews clean up only that round's ledger tabs, never the worktree.
Nothing lands a branch.

For recovery, inspect pending.py --help before choosing --resume or --retry.

options:
  -h, --help            show this help message and exit
  --lane LANE
  --worktree WORKTREE
  --branch BRANCH
  --base BASE
  --row ROW
  --round-dir ROUND_DIR
  --unit UNIT           legacy/v2 decision unit; unused for Spec rows
  --writer-kind {codex,claude}
  --resume              resume needs_decision after its keyed answer was
                        recorded, or blocked after its input or approval was
                        given
  --retry               retry a died round once, or an infrastructure_hold
                        round without spending that retry, preserving its
                        number and commits
  --approach-brief FILE
                        JSON array of {item_id, quote: {file, text}} or
                        {item_id, owner_words} after a left_behind (exit 14)
  --rejoin-main COMMIT  after exit 0, merge main and fix conflicts or earlier-
                        row acceptance in the next round
  --round-offset ROUND_OFFSET
                        loop rounds before this directory's first; 0 by
                        default
  --timeout-ms TIMEOUT_MS
                        deadline per writer/reviewer (default 3600000)
  --acceptance-timeout-ms ACCEPTANCE_TIMEOUT_MS
                        deadline for the row's acceptance (default 600000)
  --outside-timeout-ms OUTSIDE_TIMEOUT_MS
                        deadline for the outside check (default 1800000)
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/worktrees.py" --help`

```text
usage: worktrees.py [-h] {list,close} ...

List and close the worktrees writing workers ran in.

positional arguments:
  {list,close}

options:
  -h, --help    show this help message and exit
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/worktrees.py" list --help`

```text
usage: worktrees.py list [-h] [--repo REPO] [--into INTO]

options:
  -h, --help   show this help message and exit
  --repo REPO
  --into INTO
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/worktrees.py" close --help`

```text
usage: worktrees.py close [-h] [--repo REPO] [--into INTO] --branch BRANCH
                          [--discard]

options:
  -h, --help       show this help message and exit
  --repo REPO
  --into INTO
  --branch BRANCH
  --discard
```

### `python3 "$HOME/.claude/skills/herdr-ops/scripts/smoke_live.py" --help`

```text
usage: smoke_live.py [-h] --out OUT [--runs RUNS] [--kind KIND]
                     [--model MODEL] [--effort EFFORT] [--write |
                     --trust-setup] [--repo REPO]

Live smoke: spawn, deliver, wait for the report, clean up, n times, on the
real herdr.

options:
  -h, --help       show this help message and exit
  --out OUT
  --runs RUNS
  --kind KIND
  --model MODEL
  --effort EFFORT
  --write
  --trust-setup
  --repo REPO
```

<!-- skillctl commands:end -->
