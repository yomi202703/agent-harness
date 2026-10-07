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

An owner answer reopens a waiting row and preserves their exact words in
`reason`. For a round's `needs_decision`, first supply the existing round's
ledger, worker target and question key so `deliver.py` can record the answer:

```sh
python3 skills/grill-run/scripts/run.py UNIT --repo LANE \
  --answer ROW 'Exact owner words' --answer-ledger LEDGER \
  --answer-target TARGET --resolve-key KEY
```

Delivery confirmation is secondary to a durable matching answer record. The
same round resumes; a needs-decision stop and resume consume no round. Other
owner waits need only `--answer ROW WORDS`. A returning defect is an owner stop
at its first occurrence, including during a final sweep. Status changes, added
rows and dependencies are applied with the queue scripts and committed by path.
Controller queue commits refresh unfinished rounds' queue snapshots on every
write path, including an owner answer after exhausted retries. A worker/reviewer
queue edit (including an edit followed by a restoration in a later commit)
refuses the round and stops as `BLOCKED`, preserving the evidence.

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
- The round adapter publishes each writer/reviewer deadline to the outer
  watchdog, giving each role its full sixty minutes. Administrative work before
  or between roles has the same bounded allowance. A timeout closes only that
  round's ledger-bound workers. `process_scope.py` tracks adapter child groups,
  including sandbox replay sessions, and closes them on completion or watchdog
  termination. Acceptance has a single outer watchdog; its adapter does not
  race a second deadline. Local queue and integration scripts use a bounded
  control call, independent of shortened agent deadlines used in tests.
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
