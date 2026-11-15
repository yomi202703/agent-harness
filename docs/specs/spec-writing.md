# How a spec is written

## Scope

A spec under `docs/specs/` states the behaviour the finished work must have:
what is added, changed or removed, and the observable result that shows it is
complete. Scope is concrete enough to check. For a changed behaviour, it names
the relevant condition and the resulting behaviour so implementation and review
can judge the same outcome.

Steps and their order are the agent's plan unless an order is itself a contract
of the finished work. A spec has no Phase, Forbidden changes, Verification or
Authority section.

A spec has one required heading: Scope. Scope names the relevant
repository files. A spec has no ownership list: only a lane contract's
forbidden paths limit what a lane changes, and lanes that touch the same file
meet at the PR (d-ah-20261112-150202). An `## Owned paths` heading left in an
older spec is a record and changes nothing. A spec names no test case: no Acceptance
section, test runner, test file or test name. Every lane is judged by the
repository's common check, `python3 scripts/check.py`
(d-ah-20261108-054540). No script looks for test names in a spec; the rule
is kept by the spec's writer. Non-goals is included only
when a particular exclusion needs stating, and holds exclusions only: what the
work does not do. New specs omit Agent discretion; existing specs containing
either optional section remain valid.

Work the owner decides, while a Spec is investigated, to do after that Spec's
work lands is stated in `## Follow-ups`: one top-level `- ` list item per
piece of later work, whose text, its continuation lines joined by single
spaces, is the investigate agent's own sentence stating what that later work
is asked to do. A Spec with no later work has no `## Follow-ups`. Its items
are not the work of the lane that implements the Spec: neither that lane's
worker nor any check of that lane judges the lane by them. The admission
makes one `after` row per item (`docs/specs/todo-v3.md` section 3.7).

When the work must be done by an existing row's lane as its next step, the
Spec's writer adds `## Next step of` at hand-off, with exactly that row's id
in backticks. Keep the later work in its own Spec with its own adoption. `admit` records the dependency with the row; linking an
already admitted row by readmission needs no new `/adopt` arguments. An unknown,
done or dropped earlier row is refused. A running lane is not extended;
a late next step is carried by its following CONTINUE lane, as described in
`docs/specs/todo-v3.md` section 3.8.

When the owner says this work replaces an existing row, add `## Replaces`.
Its first nonblank line is exactly that row's id in backticks; the following
text is the session's nonempty reason for the replacement.
`scripts/todo_v3.py validate` checks syntax, existence and self-replacement;
`admit` also refuses a terminal target or one with an open lane or carried by one. Terminal targets
remain valid after reconciliation. The section does not create a dependency.

`ready_rows` withholds the old row while its current replacement is unfinished.
A row dropped by REMAINDER or CONSOLIDATE before those outcomes were removed
(d-ah-20261112-144903) transfers replacement through its recorded survivor
without rewriting the section; a recorded consolidation back into the old row
releases it.
When the replacement is done, `reconcile` drops the old row with the original
words and the done row's judged head in its reason, moves unfinished
dependants to that done row, and makes direct next steps ordinary rows whose
state records name their origin. This includes carried and previously done
replacements. A relinked next step's new parent, or none, is the
`next_step_of` field of its state record, which wins over its Spec's
`## Next step of`; no reconciliation edits another row's Spec.

A row's state is one record file under `docs/rows/`, written new for each
change and never rewritten; its current state is its newest record
(`docs/specs/local-main-pr-only.md` item 2). Human-input items, answers and
withdrawals are files under `docs/human-input/`, lanes' open and close records
under `docs/lanes/`, and failure records under `docs/failures/`. A
reconciliation note, and the origin of a relinked next step, is a field of the
state record it writes, not a note in a Spec's Execution notes.

When replacement ends unfinished without a survivor, the controller asks the
owner once to answer `drop` or `戻す`, retaining the original words and current
row's evidence. It acts on the stripped whole answer itself: drop the old row
through the queue writer, or release it to normal. Another answer leaves it
withheld and asks once more; another invalid answer to that re-ask releases it.
Questions are identified by the old and original replacing rows across Spec
changes and never exceed two items per pair. See `docs/specs/todo-v3.md`
sections 3.5–3.8 for the complete dispatch and reconciliation behavior.

The harness-wide behaviour rule in `docs/specs/todo-v3.md` applies to every
spec. Implementation choices stay within the behaviour led to by the spec or
an existing contract.

A request for a spec describes the desired behaviour and supplies the relevant
existing contracts and context. It asks for the finished outcome and a concrete
Scope. Existing implementation details are context;
they become requirements only when the adopted spec or an existing contract
leads to them. The request leaves implementation steps to the agent unless
their order is itself a required behaviour.

When an owner decision changes, the current spec reflects that decision so
agents do not have to reconcile old and new decisions. These writing rules
carry out d-ah-20261018-042132.

An open lane's contract is not extended. If a worker reports that the hand-off
is wrong, correct the spec and rerun `admit` on it (d-ah-20261019-012614).
A readmission of a Spec whose row an open lane holds, revised outside Execution
notes since its last admission, closes that lane
itself, on the owner's `/adopt`: its unlanded commits and uncommitted changes are
discarded, a pending LANDING request naming the row is withdrawn, and the
controller opens a fresh lane from main (`docs/specs/todo-v3.md` section 5.4).

## Owned paths

- `docs/specs/spec-writing.md`

## Execution notes

Reconciliation eea54b378540b16777e79ef95e6098549bebb365 t-ah-20261018-020732 CONSOLIDATE: Carried into t-ah-20261018-042227 per d-ah-20261018-042132 Target: t-ah-20261018-042227.

