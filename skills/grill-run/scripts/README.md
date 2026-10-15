# grill-run v2 controller (phase 3)

Run an already admitted unit on its existing farm lane:

```sh
python3 skills/grill-run/scripts/run.py d-ah-YYYYMMDD-NNNNNN --repo /path/to/lane
python3 skills/grill-run/scripts/inspect_unit.py d-ah-YYYYMMDD-NNNNNN --repo /path/to/lane
```

The default lane is `unit-<unit id>`, with branch `lane/unit-<unit id>`.
`--lane` selects an existing lane instead. The controller creates no worktree,
lands nothing, and requires a clean worktree at entry, except for the lane's
own receipt directory `_dev/farm/receipts/<lane>/`. Admission review and
lane provisioning remain the caller's prerequisites. Admission takes one or
more initial rows (rows without `origin`; rows with `origin` are runtime
additions), each after the first, by id, listing the one before it in
`depends_on` (`check_todo.admission_problem`); anything else is refused. A row
the controller adds inherits the `quote` of its origin row, or, for a seat,
of the unit's first quoting initial row, and is validated in a disposable
copy of the repository's shape so the quotation resolves as it would in the
queue.

Choose `--no-seats` at run start to skip all six seats, both the first pass and
every final sweep:

```sh
python3 skills/grill-run/scripts/run.py UNIT --repo /path/to/lane --no-seats
```

The checkpoint records `no_seats` for the unit's run. Omitting a mode flag on
resume or inspection inherits that choice. `--seats` explicitly selects the
default seated mode. An explicit choice that differs from the checkpoint is
refused as `BLOCKED` (exit 22), before any work or checkpoint change. Existing
checkpoints without the field retain seated behavior. On a new run, omission
also selects seats. Inspection accepts the same flags and, if it creates the
first checkpoint, fixes the mode there too.

In no-seats mode, inspection never reports `NEEDS_SEATS`; owner waits and
structural blocks retain their usual meaning. `READY_TO_LAND` requires every
row done, every acceptance passing and integration checks passing against
current main, without a seat sweep. Writer/reviewer rounds and their recovery
rules remain the same.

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
  is an accepted negative outcome, carried into the next round; an acceptance
  deadline or unevaluated check consumes the retry instead. Any other result,
  including exit 0 without `done`, is a completion machinery error (below) and
  is not retried.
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
`evidence`, `affected_scope`, and `proposed_action`. The adapter collects requests
from both the writer and fixing reviewer, including rounds with no writer. It
passes the review headers and findings separately to the bounded validator and
preserves the full worker report and requests in the round record. An independent derivability
review must approve it before the controller adds a priority-1 row with the
origin row id and updates `depends_on`. An underived request waits for the owner.

`complete_adapter.py` uses the existing reviewer's queue completion gate and
receipts with an acceptance evaluator that captures stdout/stderr. Its
evaluator takes the queue script's `timeout` as an explicit keyword, so a
signature change fails loudly, and bounds the check by the smaller of that and
the controller's step deadline. The adapter reports an acceptance outcome only
by a dedicated exit, and it has one exit point: 71 for a failed check, 72 for a
timed-out or unevaluated one, produced only when its own evaluator recorded
exactly one call with that state and the queue script then returned normally
with the matching status (1 or 2). The queue script's own exit status is never
passed through: a `SystemExit` of any code, any other exception it lets escape
before or after the check, no evaluation, several evaluations, a failed evaluation, or a return
that contradicts the recorded state all exit 70. A call to the evaluator that
fails at argument binding (an unknown or missing keyword) is not recorded: its
`TypeError`, unswallowed, exits 70. One that raises from its body, at any point
up to its return and even after the check's state is recorded, is recorded as
an error and exits 70 even when the queue script swallows it. The adapter
classifies only what the queue script lets it see. Out of reach are a queue
script that ends the process itself (`os._exit`), and one that swallows an
exception and then returns a status consistent with the recorded evaluations,
whatever raised it: a binding `TypeError`, an interpreter hook it installed
(`sys.settrace`, `sys.setprofile`, `sys.monitoring`), or a signal that arrives
after the evaluator returned. What the adapter observes then is identical to a
genuine outcome, so no adapter-side mechanism can tell them apart. The shipped
`scripts/run_todo_done.py` catches no `BaseException` around or after the
evaluator; its one catch there, `(SystemExit, OSError, ValueError)` around the
status write, is reached on two paths and returns 2 on either: after a
recorded `satisfied`, which the 2 contradicts, and for a row without
acceptance, with no evaluation recorded, where only 0 is permitted. Each exits
70. SIGTERM during the run unwinds
the owned groups and exits 143. run.py never searches the output to classify.
A check failure (71) spends the round and carries its output into the next
task. A timeout (72, or the controller's own deadline) retries once and
consumes no round; a second waits. Every other result is an error inside the
completion machinery itself: exit 70 (or any exit other than 0, 71 and 72), or
exit 0 with the row not `done` or the queue
unparseable. It stops the unit as `BLOCKED` after one attempt, with the error in
the row's `blocked` reason; it spends no round and starts none
(d-ah-20261010-113044).
Final acceptance failures create a new row because done rows are final.

In seated mode, the first four seats call the seat dispatch this skill carries
in `skills/grill-run/seats/scripts/` (moved there when seats stopped being a
skill, d-ah-20261014-142644), one seat per run file, using the `mutation-gap`
mode at each locus and `skills/grill-run/seats/manifest.json`.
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
  duplicated. Unknown `same_theme_as` references are refused as holes, as is a
  mark without exactly one label (left_behind, introduced or moved). A round's
  first left_behind on an item (round.py exit 14) is the controller's: it
  records an approach-change reviewer brief in `approach_changes` and history,
  passes it to the next round through the adapter, and keeps the row open. A
  second left_behind on the same root (exit 13, or a seat on a done row) makes
  the row `waiting_owner`; introduced and moved go to the next round or a new
  open row. Each launch passes `--round-offset` (rounds spent), so only loop
  round 1 spawns a writer; an outside check machinery error marks the row
  `blocked` without spending a round.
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
`integrate.sh --check-only` with `--repo` set to the main worktree of the lane's
repository (the first `git worktree list` entry, whose registry holds the row
`open_lane.py` committed on main), and requires a clean
`git merge-tree --write-tree <current-main-object> <lane-branch>`. It checks that
main and HEAD have not moved during those checks and that the worktree is still
clean after each acceptance and after the gate. As at entry, these clean checks
pass over the lane's own receipt directory `_dev/farm/receipts/<lane>/`, which the farm
writes untracked and `integrate.py`'s clean check passes over too; any other
untracked or modified path, elsewhere under `_dev/farm/` included, fails them. The Japanese ready message
includes added-row counts by origin in the JSON result.

`--commands FILE.json` replaces named subprocess commands with argv arrays for
controlled integration/testing. Production defaults call the installed tree's
tools. Tests use fake rounds, dispatch ledgers, outside agents, derivability
calls and integration gates, alongside real temporary git repos and real queue
writers. They never call herdr, codex, grok, claude, or ChatGPT.

## Hash-pinned task specs

A newly admitted unit may include this optional top-level field (one inline
JSON object, lowercase SHA-256 of the exact UTF-8 file bytes):

```text
- spec_ref: {"path": "path/to/admitted-spec.json", "sha256": "<64 lowercase hex digits>"}
```

The controller resolves the path against `--repo`, refuses escapes (including
symlinks), reads the source once at entry, hashes and lints that same byte buffer,
and snapshots it under its per-worktree git directory as `admitted-spec.json`.
Declared-existing scope is checked against the run's recorded base commit,
including directory entries, so permitted deletions and renames remain valid
on resume. Standalone lint and draft validation check the current checkout.
There is no fallback to unit text. `round_adapter.py` replaces the old assignment
instruction for these units; both independently launched workers get the exact
snapshot bytes and digest. The task carries a base64 encoding plus a readable
UTF-8 view and the snapshot path; workers must decode/read and verify the hash.
The encoding preserves exact bytes even when the shared text-delivery tool
normalizes CRLF line endings. The reviewer also gets the writer report path and
assesses the branch changes and verification evidence independently. Queue/unit
text supplies identity and governance, never additional task obligations.
Existing controller and repository safety rules continue to apply.
Independent derivability review receives the same exact spec contract for
prerequisites and seat repairs, and derives their obligations from that spec.
Units without a spec retain unit-based derivability review.

The format is [specs/schema.json](../specs/schema.json); the illustrative,
unadmitted [sample.json](../specs/sample.json) is lintable in this checkout:

```sh
python3 skills/grill-run/scripts/lint_spec.py skills/grill-run/specs/sample.json --repo .
```

`spec_contract.py` enforces the schema and cross-field/path checks without an
extra package. All fields are required; empty constraints, freedom, non_goals
and evidence_ids are permitted. `intent.owner_words`, `intent.evidence_ids` and
`intent.problem` keep owner words, evidence identifiers and the interpretation
separate. REQ/CON/ACC ids are unique, ACC `requirements` references resolve,
every REQ has coverage, and every ACC has non-empty `pass_fail` text. This text
states the owner-set observable condition, thresholds and exceptions, not a
verification recipe. The linter proves structure, not semantic adequacy.

`scope.paths` lists exact paths or subtrees ending in `/`, without globs;
`scope.existing` and `scope.new` separately list declared existing and permitted
new paths/subtrees, both contained in `scope.paths`. A bounding path alone
does not authorize an undeclared change: paths present at the run base must
match `existing`; additions must match `new`. Existing declarations must
exist when admitted. Every declaration must resolve inside the checkout. Scope
limits lasting changes; it does not limit reading. Runtime effects and temporary
verification artifacts follow requirements, constraints and environment.
Completion rechecks the admitted hash and uses a NUL-delimited, rename-disabled
git changed-path list against the run base (including staged, unstaged and
untracked lasting files, except untracked receipts in
`_dev/farm/receipts/<lane>/`), so additions, deletions and both
rename paths are checked. Controller-owned queue edits remain under the existing
queue guard; workers cannot use that exception. The checks run before row
completion and before/after final readiness checks. Changing/removing `spec_ref`
on resume also refuses the run. A scope failure is a failed verification: it
returns evidence to the existing repair-round path, or adds an open repair row
if found after all rows are done; it does not request wider owner authority. Units without `spec_ref` retain their old task,
review, acceptance and seat path.

The spec's requirements, constraints, environment, acceptance, freedom, scope
and non_goals are owner decisions. Implementation and verification procedures
belong to the writer. `spec_contract.py:task_contract` supplies the workers the
admitted authority and stopping rules: fix technical problems and inadequate
evidence within the delegation; use existing lane question artifacts when
continuing requires an undelegated correctness or product decision. The admitted
spec stays immutable and an owner answer takes a new unit. No new routing or
seat protocol is introduced here.

## Before admission: one validator

`validate_spec.py` starts one fresh bare agent through the shared
[codex-ops client](../../codex-ops/SKILL.md), using its `READ_ONLY_NETWORK`
mode for live native web search, outbound GitHub/arXiv API access and a
read-only filesystem. The invocation starts a fresh context separate from the
drafter, gives the validator no decision authority, and supplies the exact draft
bytes, owner words, affected-file names and read-only evidence. Its prompt
permits web search and read-only GitHub/arXiv APIs, and prohibits delegation.
Client pins, tool availability, depth and sandboxing remain client-owned.
For a real validation run, supply the actual owner words/evidence files and a
new output directory:

```sh
python3 skills/grill-run/scripts/validate_spec.py path/to/draft.json \
  --repo . --owner-words path/to/owner-words.txt \
  --affected-files path/to/affected.py \
  --evidence path/to/read-only-evidence.txt \
  --output /tmp/grill-validation-unique
```

The report must name the draft SHA-256 and answer these fixed questions:

- is this the right problem at the right level
- is there a removal that makes the repair unnecessary
- what assumption, if false, makes this decision wrong

The new output directory retains `draft.json` (exact bytes), `prompt.txt`, the
complete `report.json` (observations with evidence, unknowns and requests), and
`invocation.json` (hash, access mode and fresh thread id), plus `events.jsonl`
and `stderr.txt` (the complete client stream and diagnostics, for evidence of
the investigation actually performed). Invalid reports are retained and
refused, never silently repaired. This is pre-admission validation, not a writer
round or a seats run. A test stub exercises the invocation; the automated test
suite does not spend an agent allowance.
`specs/validator-stub-report.json` is its illustrative report fixture, not a real
validator report or admission evidence. `specs/sample-owner-words.txt` supplies
the explicitly illustrative sample words for an optional real invocation.

The session investigates requests read-only, keeps unanswered requests explicit
and shows the complete report to the owner without filtering. The owner decides
materiality and records each finding as addressed in the spec, accepted by an
explicit owner decision, or pending. Accepting a risk cannot leave an undefined
correctness criterion to the writer/reviewer. Every draft byte change requires
a new validation report; admission review must name the exact validated hash.
Validation exit 0 is a structurally complete report, never admission approval.
Admission review, owner dispositions and the hash-naming admission record remain
caller prerequisites, as admission already is for the controller. A comparison
ChatGPT run is optional and gates nothing. The scanner pilot is separate work.
