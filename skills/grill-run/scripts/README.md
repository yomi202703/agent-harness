# grill-run v2 controller (phase 3)

Run an already admitted unit on its existing farm lane:

```sh
python3 skills/grill-run/scripts/run.py d-ah-YYYYMMDD-NNNNNN --repo /path/to/lane
python3 skills/grill-run/scripts/inspect_unit.py d-ah-YYYYMMDD-NNNNNN --repo /path/to/lane
```

The default lane is `unit-<unit id>`, with branch `lane/unit-<unit id>`.
`--lane` selects an existing lane instead. The controller creates no worktree,
lands nothing, and requires a clean worktree at entry. Admission review and
lane provisioning remain the caller's prerequisites; this command refuses more
than one initial row (rows with `origin` are runtime additions).

The JSON result has one state and one exit code. Only `READY_TO_LAND` returns
0. Owner waits return 21, structural/gate errors 22, and an occupied unit lock
20. Read-only inspection returns 23 for `RUNNABLE` and 24 for `NEEDS_SEATS`.
Inspection can execute acceptance and the check-only integration gate, but
never dispatches workers/seats or writes the queue. Runtime checkpoints are
under the per-worktree git directory, `grill-run/<unit>/`, including row history,
seat start heads, links to unresolved findings, and retry state. Deadline values
are defined in `run.py:DEADLINES` and passed to the subprocess adapters.

An owner answer reopens a waiting row and appends the exact words to `reason`:

```sh
python3 skills/grill-run/scripts/run.py UNIT --repo LANE --answer ROW 'Exact owner words'
```

The next launch uses a new round directory whose prompt includes the answer and
all earlier findings. Stopped and exhausted records remain unchanged. Stopping,
answering, and allocating a new directory spend no round; a completed review
spends one. A worker failure retries one whole attempt in a fresh directory and
spends nothing. Every attempt includes output reading, parsing and validation;
malformed output consumes the retry like a crash.

`Runner.retry_step(policy, attempt)` takes only the durable retry policy key
and one whole-attempt callable. It calls the attempt at most twice and knows
nothing about subprocesses or result formats. The callable returns its accepted
final value; callers apply that value without further validation:

- Writer and reviewer share `work_row.round_attempt`, returning `RoundOutcome`
  after checking the reviewer findings, owner question, repeat metadata and
  writer prerequisite normalisation.
- `complete.completion_attempt` returns `Acceptance` after checking both the
  child's exit and the queue's resulting `done` status. A failed machine check
  is an accepted negative outcome, carried into the next round; malformed
  completion or a deadline consumes the retry instead.
- `readiness.final_acceptance_attempt` returns `Acceptance` only after checking
  that the command left the head and worktree unchanged.
- Each of the six seats, including every chatgpt-app call, uses
  `next_seat.seat_attempt` and `Runner.seat_attempt`. The returned findings have
  passed their final normalisation and theme-reference checks.
- `Runner.derive_attempt` returns `Derivation` with a complete row or link.
  It resolves theme references, returning defects and inherited scope inside
  the attempt, then checks the exact prospective row through `check_todo.py`
  using a disposable queue, copied policy and read-only decision link. This
  includes the writer's body, ownership, acceptance and waiting-reason rules.
  `add_row` only applies this prepared payload through the queue writer; no
  row is added and no id is allocated during validation.

Only controller queue commits move the persisted expected hash. Before each
queue write `Runner.check_queue_write` compares the working file with that hash.
Owner waits and answers never establish another baseline. Separately,
`Runner.round_touched_queue` reads every commit diff in a writer/reviewer
attempt's range; an edit followed by restoration also refuses the round.
A refused round stops as `BLOCKED`, preserving the evidence.

`round_adapter.py` executes the existing round CLI in a subprocess, extending
its generated task with all controller findings and the three invariant/fix
rules. It does not edit that tool. A worker can request a prerequisite by
appending `grill-prerequisite: ` and one JSON object to its report, with `claim`,
`evidence`, `affected_scope`, and `proposed_action`. An independent derivability
review must approve it before the controller adds a priority-1 row with the
origin row id and updates `depends_on`. An underived request waits for the owner.

`complete_adapter.py` uses the existing reviewer's queue completion gate and
receipts with a ten-minute acceptance evaluator that captures stdout/stderr.
A check failure after reviewer ok spends the round and carries its output into
the next task. A timeout retries once and consumes no round; a second waits.
Final acceptance failures create a new row because done rows are final.

The first four seats call the existing seats dispatch, one seat per run file,
using the `mutation-gap` mode at each locus and the installed manifest.
`seats_adapter.py` adds the admitted unit text and each row's acceptance to the
generated brief. All six seats receive the mechanically collected unit and row
checks, with the starting head recorded beside that context. The manifest
continues to qualify replay oracles; it is not substituted for the unit's
acceptance commands. Replayed ledger findings go to a separate codex derivability
call. Outside seats also receive a description generated from the branch diff.
The naked grok client gets an empty cwd, web search/fetch tools and denies
filesystem/terminal tools. ChatGPT uses the shared client in a fresh chat.
Their JSON findings must contain the same four normalisation fields. Client
pins/argv/response judgement stay in their existing clients. Skill registration
and dependency declarations belong to the explicitly separate adoption phase;
this phase loads the clients from the checkout without modifying the registry.

Narrow readings used where the design leaves a protocol unspecified:

- Later queue governance supersedes the design's file-order priority ties:
  ties use row id; inherited priority is computed without rewriting the row.
- A matching unfinished row, including an owner wait, is linked rather than
  duplicated. Unknown `same_theme_as` references are refused as holes.
- An added row interrupts a final sweep; after work it restarts at subject.
  First-pass progress is retained across added rows and owner answers.
- Unverified/malformed seat output is a hole, never evidence of an empty seat.
- `process_scope.invoke` is the only child-starting function. It creates a
  process group, waits with the step deadline, and kills and reaps that group
  in `finally`, on success and failure. For rounds it creates the owning herdr
  ledger before launching anything and cleans only that ledger in the same
  `finally`. Failed cleanup blocks the controller; it cannot enter an owner
  wait with an unclosed worker. `adapter_scope` redirects loaded tools'
  synchronous subprocess calls to this function and refuses direct Popen.
  The seats adapter bridges its blob stream and sandbox runner through invoke.
- The round adapter publishes separate writer and reviewer deadlines, starting
  before spawn/delivery, to the outer watchdog. Administrative work has a
  bounded allowance. Local queue and integration commands have a bounded
  control deadline independent of shortened agent deadlines in tests.
- Retry directories are fresh even after a transient worker failure because
  ownership cleanup retires their ledgers. An old checkpoint without an
  expected queue hash is refused; the controller cannot infer its baseline.
- An optional prerequisite line is a request, never authority to write a row;
  the independent reviewer and queue writer still decide admission and shape.

The ready gate reruns every acceptance on HEAD, executes
`integrate.sh --check-only`, and requires a clean
`git merge-tree --write-tree <current-main-object> <lane-branch>`. It checks that
main and HEAD have not moved during those checks. The Japanese ready message
includes added-row counts by origin in the JSON result.

`--commands FILE.json` replaces named subprocess commands with argv arrays for
controlled integration/testing. Production defaults call the installed tree's
tools. Tests use fake rounds, dispatch ledgers, outside agents, derivability
calls and integration gates, alongside real temporary git repos and real queue
writers. They never call herdr, codex, grok, claude, or ChatGPT.
