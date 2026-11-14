# Code audit

## Scope

The tree holds no code (`.py`, `.sh`, `.js`, `.ts` files and files without a
suffix that start with `#!`, such as the hook programs in `scripts/git-hooks/`,
`scripts/git-hooks-global/` and `skills/leak-check/hooks/`, under `harness/`,
`scripts/`, `skills/`, `tests/`) and no natural-language file (`.md`) outside
`docs/decisions/` and `_dev/` that is redundant, discardable, unused, or, for
natural language, no longer true of the tree.

What counts as used:

- Code is used when something in the tree reaches it (a caller, an import, a
  route in `scripts/check.py`, a hook registration, a test, a symlink, a
  command run by path), or when a skill's `SKILL.md` or its reference manual
  documents it as an API or command, even with no caller in the tree.
- A tool that other repositories on this machine use is used, even when this
  repository no longer does. `scripts/check_todo.py`, `scripts/new_todo.py`
  and `scripts/run_todo_done.py`, which `harness/global/reference/governance-todo.md`
  names as the validator, writer and completion runner of a legacy queue,
  stay for that reason, and so does the Bitbucket hosting in
  `harness/farm/integrate.py`, `scripts/repo_policy.py`,
  `scripts/setup_repo.py` and `scripts/land_records.py`, through which a
  repository whose `.agent-harness.json` names `"service": "bitbucket"`
  lands its PRs.

Windows support is removed; it returns, if at all, with CI/CD. Removed are
`WINDOWS.md`, the `msvcrt` fallback of the failure-record lock in
`scripts/check_failure_records.py` with its test in
`tests/test_failures_json.py`, and every statement in the remaining files
that the harness runs on, or is shared to, Windows. macOS and Linux branches
stay.

The harness serves only a repository configured by `.agent-harness.json`,
which lands through PRs on its configured service. What a repository without
it does is left unhandled. Removed is what serves one: every branch taken
when `scripts/repo_policy.py` `settings` finds no `.agent-harness.json`,
with the code only such a branch reaches, and every statement in code or
`.md` that such a repository lands locally or keeps its local main as main.
The global Git hooks are not part of this: `scripts/repo_policy.py` `hook`
runs for every repository on the machine, and its unconfigured branches
(the leak pre-push scan, and skipping `main_moves` in
reference-transaction) stay. TDF and MSprimary hold a committed
`.agent-harness.json` naming Bitbucket. Among the removed:

- the local landing route of `harness/farm/integrate.py`: `main`'s
  unconfigured `land(...)` call and its local-HEAD main, `land`,
  `land_once`, `after_merge`, `finish_argv`, the `--finish-landed` entry,
  `finish_landing`, `finish_landing_records`, and `farm_landed` and
  `close_landed`, which only that route calls;
- `harness/farm/spec.py` `finish`'s commit on main when no `lane` is
  given, and `preflight`'s HEAD-must-be-main case when no judged head is
  given, whose callers go with the route above;
- `scripts/todo_v3.py` `commit_local` and its calls (in `write_input`,
  `publish`, `harness/farm/open_lane.py` and `harness/farm/close_lane.py`),
  and `landed`'s acceptance of an integration commit on the local main;
- the unconfigured branches of `harness/farm/controller.py` `finished` and
  `fetched_main`, of `skills/herdr-ops/scripts/_spec.py` `landing_input`
  and of `scripts/investigate.py` `fetched_main`;
- the statements in `harness/farm/integrate.py`, `harness/farm/spec.py`,
  `harness/farm/controller.py`, `scripts/todo_v3.py`,
  `skills/herdr-ops/scripts/round.py`, `harness/farm/registry.py`,
  `harness/farm/open_lane.py` and `scripts/records.py`.

A test this work removes loses its line in `tests/EVIDENCE.jsonl` and gains
one in `tests/DELETED.jsonl` with the revision that held it, as earlier test
removals did, so `scripts/check_test_evidence.py` names no missing test.

For each kind of such waste, the repository has a means that keeps it from
accumulating again and from surviving a redesign. Natural language is covered
as well as code.

### The review of a lane

The means common to every kind is the reviewer of each lane round, who reads
`git diff <base>..<branch>` before the lane's PR (`skills/herdr-ops/scripts/_common.py`
`compose_reviewer_brief`). No count of candidates is committed and no check
on the route of `scripts/check.py` fails on one.

- The reviewer's rule (`REVIEW_RULE`, and `SPEC_REVIEW_RULE` built from it)
  asks, beside correctness, whether the change adds any kind of waste this
  Spec names: an old version or a `.md` description the change replaced
  but left, a reader of an older record format, a parameter, flag or
  environment variable no caller passes, code nothing reaches, a defence
  of a case no record shows happening, a check or test that checks
  nothing, or work written twice. This takes the place of the rule's
  present last sentence on duplication, needless branches and abstraction.
  The rule's opening, that only concrete defects with a reachable trigger
  are findings and hypothetical states are not, applies to defects; waste
  is a finding of its own kind, shown by the tree (what reaches the code,
  what passes the parameter, which record shows the case, what the
  duplicate repeats) rather than by a trigger or a failing test. For the
  fixing reviewer it is neither a spec mismatch nor a bug, and it is
  removed without a reproducing test.
  The rule reaches both reviewers `compose_reviewer_brief` builds. The
  round's fixing reviewer (`FIXING_REVIEWER`) removes the waste it finds
  within the row's requirements, as it fixes any other finding, and reports
  as a finding only what it leaves; the read-only reviewer, which callers
  outside the round use, reports waste as findings in its report's present
  shape and limits, as it reports defects.
- The reviewer is handed, as material, the candidates
  `skills/deadcode/scripts/deadcode.py scan` reports on the branch and not
  on its base: both trees are scanned, and a candidate on the branch that
  `rescan_matches` in the same file pairs with one on the base (same path,
  symbol and unit, the line allowed to shift) is left out. The reviewer judges whether each is real or a false
  positive; nothing is marked or exempted in the code.

### A work order read as the current description

A Spec is the work order of one row. Once the row is done or dropped, or
once another Spec replaces it whole, it describes the tree as it was meant
to be at one point; left in `docs/specs/` beside live Specs, it is read as
the current description.

- A Spec leaves the working tree when its row is done or dropped: every
  change that brings a row's done or dropped state record under
  `docs/rows/` into the tree deletes that row's Spec file in the same
  change. These are:
  - the lane's record commit (`harness/farm/integrate.py`
    `record_commit`), for every row whose done or dropped record it
    carries: the landed row, each next-step row its DONE reconciliation
    marks done, and each old row its reconciliation drops
    (`scripts/todo_v3.py` `reconcile`, `close_replaced_rows`);
  - `scripts/records.py` `carry`, which copies stored records into the
    session's records PR. It deletes, in that PR, the Spec of each row
    whose done or dropped record the PR carries (an owner's
    `scripts/todo_v3.py` `drop` among them), and every other Spec still in
    the tree whose row is done or dropped on the fetched main, whatever
    change brought the record. This is how this Spec leaves: the record
    commit of this work's own lane is built by the farm code on main
    before this work lands.

  This work itself deletes every Spec in the tree whose row is done or
  dropped on main when the work is made. A row another lane finishes on
  main while this one is open gets its record commit from the farm code
  before this work, which deletes no Spec; that Spec, like this one, leaves
  at the next records PR's `carry`. It also deletes
  `docs/specs/todo-v3.md`, the TODO v3 design that no row names: the
  behaviour it describes is that of `scripts/todo_v3.py` and its checks,
  and the writer rules it holds move into the investigate brief (below).
  It also deletes `docs/specs/leak-scan-no-writes.json`, the JSON Spec of
  row t-ah-20261009-015746, which is done. After this work `docs/specs/`
  holds only the Markdown Specs of live rows.

  A removed Spec's text stays readable in Git (`git show <rev>:<path>`). No
  relation between Specs is recorded and no command looks a Spec up: once
  only live Specs remain in the tree there is nothing to confuse them with.
  The docstring of `harness/farm/spec.py` `finish` no longer speaks of Spec
  edits, which it does not make.
- A Spec path is used once. Once a Spec has left the tree, its row's state
  records still name its path, so `scripts/investigate.py start` refuses a
  NAME whose `docs/specs/NAME.md` is absent from the tree while a row's
  state record names it, as it refuses a NAME whose investigation
  directory exists today; the owner gives another name. This refusal does
  not change what `start` does with a NAME whose Spec is still in the
  tree.
- What a row's `## Replaces` says is kept in its state records, so that a
  replacing row dropped before it finishes keeps its old row withheld
  until the owner's `drop` or `戻す` after its Spec has left: `admit`
  writes the replaced row's id and the owner's words into the row's state
  record as a field, and `scripts/todo_v3.py` `replacements`,
  `replacement_holds` and `close_replaced_rows` read that field, not the
  Spec. No earlier record needs the field: on 2026-11-13 the two rows
  whose Spec has `## Replaces` (t-ah-20261104-211852, t-ah-20261105-190743)
  are done or dropped and their old rows are dropped. No row dropped by
  REMAINDER or CONSOLIDATE has `## Replaces`, so the branch of
  `replacements` that follows such a row's recorded survivor is removed.
- `docs/specs/spec-writing.md` is removed. In every repository a Spec is
  written only through an investigation, whose agent receives the rules
  through the brief `scripts/investigate.py` builds. In agent-harness
  `harness/hooks/spec_guard.py` refuses a session writing `docs/specs/*.md`
  in the main checkout; in another repository nothing refuses it. What
  `scripts/todo_v3.py` enforces (the one required heading `Scope`, the form
  of `## Next step of` and `## Replaces`: one row id in backticks, and for
  `## Replaces` nonempty words after it) and what describes the behaviour
  of `scripts/todo_v3.py` and the controller rather than a writing rule are
  not carried. The writer rules no script enforces are written in that
  brief itself:
  - Scope states the finished behaviour and names the relevant files, not
    steps; their order is the agent's plan unless the order is itself a
    contract of the finished work.
  - A Spec has no Phase, Forbidden changes, Verification, Authority or
    ownership section, and names no test case for the work: no Acceptance
    section, and no test runner, test file or test name the work adds or
    is judged by. A test the work removes is named as a removal. Every
    lane is judged by `python3 scripts/check.py`. The brief's fixed
    prohibition (`scripts/investigate.py`, "Write no test case in the
    Spec") is narrowed in the same words.
  - When the work must be done by an existing row's lane as its next step,
    the Spec has `## Next step of` naming that row.
  - When the owner says the work replaces an existing row, the Spec has
    `## Replaces` naming that row, and the words after the id are the
    owner's words copied verbatim.
  - When an owner decision changes, the Spec states the current decision
    only.
  - A Spec that replaces something names its removal (below).
- The rule carried from `docs/specs/todo-v3.md` (d-ah-20261018-042132), that
  an agent adds no behaviour the Spec or an existing contract does not lead
  to, including unrequested exception handling, retries, fallbacks,
  automatic recovery and input limits, and that a failure is not hidden, is
  written in the brief `scripts/investigate.py` builds and in the brief
  `scripts/todo_v3.py` `worker_brief` gives the agent that implements a
  row. That brief no longer asks the agent to run Acceptance.
- `harness/global/CLAUDE.md` no longer names `docs/specs/spec-writing.md`;
  its line for `docs/specs/` says that it holds the Specs of live rows and
  that a Spec is written only through an investigation.
  `harness/generated/AGENTS.md` is rendered again from it.
- A comment or document that cites a Spec path as the reason for something
  keeps the citation after the Spec leaves; the path is resolved in Git.
- `scripts/todo_v3.py` reads only the Specs present in the working tree
  (`validate_rows` and every other reader). A done or dropped row whose Spec
  has left is read as having no `## Next step of`; a next step of it still
  open reads its own Spec, which is present and names it. Its
  `## Replaces` is read from its state records (above).
- No existing decision record is changed by this work. Where this work
  ends a decision the owner made, a new decision unit records the owner's
  choice with a `supersedes` relation to the unit that recorded the
  earlier one (below); where the earlier choice is recorded only in a
  Spec, the new unit has no relation. Such units are written for
  `admit --hold` leaving (the owner's 2026-10-29 choice that a Spec held
  without an investigation may wait in the queue ends, and a Spec is
  written only through an investigation) and for IRREVERSIBLE and
  RECURRENCE leaving (the owner's choice that a recurrence of a fixed
  defect goes back to the owner as a request ends, and the owner decides
  irreversible acts directly).

### Replaced, but the old version remains

When code or text replaces something, the old version stays unless someone
removes it; nothing that runs on every change notices that it stays.

- The review of a lane catches the old version a change leaves (above).
- A Spec that replaces existing code, text or behaviour states in its Scope
  that the old version is removed, naming it, and names every `.md` file
  outside `docs/decisions/` and `_dev/` that describes the old version, to be
  rewritten or removed in the same work. This rule is written in the brief
  `scripts/investigate.py` builds, beside the other writer rules.
- No check is added that compares what a `.md` file states with the tree;
  `scripts/check_doc_pointers.py` and `scripts/check_superseded_citations.py`
  stay. `scripts/check_superseded_citations.py` no longer excludes the Spec
  a terminal row names (`terminal_rows`, `closed_specs`), since once this
  work deletes today's and each record commit deletes later ones such a
  Spec stays only until the next records PR's `carry`. This Spec cites no
  superseded decision. A Spec finished by older farm code while this work
  is open that cites one turns the check red until that `carry`; that case
  is left unhandled. Its docstring no longer calls such Specs
  history kept in the tree; its exclusion of pinned digests stays.
- The `.md` statements the tree contradicts today, or that describe what
  has since been replaced or removed, are rewritten or removed, and a
  passage that restates another file is replaced by a pointer to it. Among
  them: `harness/global/reference/governance-todo.md`, which names a later
  `run.py` that does not exist, and
  `harness/global/reference/absorbed-agency-agents.md`, which states that
  `harnessctl` renders to three surfaces.

### Code that reads records in an older format

When a record format changes and the existing records are left as they
were, the reader gains a branch for the old format, and that branch can go
only once no old record is left.

- A record kept in this repository is one file, written once and never
  rewritten (`docs/rows/`, `docs/human-input/`, `docs/lanes/`,
  `docs/failures/records/`, `docs/decisions/`; `scripts/check_records.py`,
  `scripts/check_decision_records.py`). Its format is not changed; a field
  may be added, required only of records dated on or after the day it was
  added, as `scripts/check_decision_records.py` does today
  (`VERSIONED_UNIT_FIELDS` and the other dated requirements). Those dated
  branches stay.
- A record kept in a place a tool prepared (`~/.local/state/` and the other
  places `docs/specs/work-placement.md` names), or in a gitignored work
  directory of this repository that is removed when its row ends
  (`_dev/farm/rounds/`, as `docs/specs/work-placement.md` item 2 ties it to
  the row), keeps no compatibility. The
  reader knows the new format only, and an older record there is left
  unread.
- Records committed in another repository are read as that repository
  keeps them: a reader of their forms, such as the `failures.jsonl` and
  markdown failure forms `scripts/check_failure_records.py` reads, is a tool
  other repositories use and stays.
- The branches that read older records kept in a place a tool prepared or
  in a gitignored work directory are removed on these terms.
  Among them: the pre-G7 ledger branches of herdr-ops
  (`skills/herdr-ops/scripts/_reports.py`, `_common.py`, `_run_state.py`,
  `pending.py`, `deliver.py`), the old-record migrations and defaults in
  `skills/herdr-ops/scripts/round.py` (`stop_state`, `loop_round`,
  `LEGACY_ROLES`, `wait_seq` rebuilt from the ledger), the compatibility of
  `child_event` in `skills/herdr-ops/scripts/_worker_failure.py`,
  and the `owner_resolved` and `owner_action_required` fields of chatgpt-app
  attempt receipts (`skills/chatgpt-app/scripts/ask.py`, `agent.py`).
- `legacy_writer` and its handling in `harness/supervisor/supervisor.py`
  `read_queue` stay: they give an origin to a human-input item committed
  under `docs/human-input/items/` in the older writer's form, a `session`
  with no `runtime`, such as `20261110-005810-00598.json`.
- Where records are kept is not changed by this work.

### A parameter, flag or variable no caller passes

A parameter, a command-line flag or an environment variable added for a use
that never came stays, because the function or command it belongs to is
used.

- The ones no caller, hook, `SKILL.md` or reference manual passes are
  removed. Among them: `copy_mode` of `scripts/skillctl.py` `install` with
  its `shutil.copytree` branch, and `AGENT_SKILLS_STATE` in the same file;
  `--self-test` and `--json` of `scripts/check_always_loaded.py`; `--staged`
  of `scripts/check_skill_lifecycle.py`; and the parameters of
  `skills/chatgpt-app/scripts/ask.py` and `scripts/todo_v3.py` that no
  caller passes.
- No check counts them. The brief's rule that an agent adds no behaviour the
  Spec or an existing contract does not lead to keeps them out, and the
  review of a lane catches one a change adds.
- One found later, added after that rule, is filed as a failure whose
  premise is that rule (`docs/specs/todo-v3.md`, d-ah-20261018-042132).

### A file or function nothing reaches

- The review of a lane, with the deadcode candidates the branch adds,
  keeps them from accumulating; a `.md` file is kept out also by the rule
  that a Spec replacing something names the `.md` files that describe it.
- The ones that exist today are removed, among them the whole files
  `scripts/governance_gate.py`, `scripts/hook_probe.py`,
  `scripts/check_leak_wiring.py`, `harness/verify/vault_check.py` and
  `skills/herdr-ops/scripts/tests/fake_core.py`, and the `.md` files no file
  in the tree reaches or that describe only what is gone, such as
  `WINDOWS.md` and the terminal Specs that leave under the rule above.
  `scripts/governance_gate.py` has had no caller since the global pre-commit
  hook moved to `scripts/repo_policy.py` and that file's governance gate was
  removed (d-ah-20261109-141610); `scripts/check.py` runs
  `scripts/check_decision_records.py` itself.
- A command documented only in a Spec is not documented once that Spec
  leaves the tree, and no one runs the `scripts/todo_v3.py` commands
  `land`, `after`, `release`, `stale-inputs`, `resolve-input`,
  `withdraw-input` and `acceptance-missing` by hand. Their command-line
  entries are removed, and the refusals in `scripts/todo_v3.py` that tell
  the reader to run `withdraw-input`, `resolve-input` or `after --row` no
  longer name a command; they still refuse. The functions `resolve_input`, `withdraw_input`
  (called by `harness/farm/controller.py`) and `stale_inputs` (called by
  `harness/supervisor/supervisor.py`) stay. The functions `land`, `after`
  and `release`, which no code calls, are removed with `admit`'s `--hold`,
  which no caller passes, and the module
  docstring no longer says the controller uses `after`.
- The human-input types IRREVERSIBLE and RECURRENCE are removed: no
  committed record under `docs/human-input/`, `docs/rows/` or `docs/lanes/`
  holds either, and with `resolve-input` gone nothing would close one.
  `INPUT_TYPES` in `scripts/todo_v3.py` is LANDING alone, and
  `waiting_owner` is only LANDING, which committed rows still hold; the
  readmission comment on a request only the owner closes goes.
- No LANDING request is written any more: the lane's PR is the landing
  report. The `input` command and `register_input`, with its duplicate
  refusal, are removed (its one caller, the unconfigured branch of
  `skills/herdr-ops/scripts/_spec.py` `landing_input`, goes as above); the module
  docstring no longer says the controller uses `input`. Reading, answering
  and withdrawing the LANDING items already committed stay. `harness/supervisor/supervisor.py` and
  `skills/herdr-ops/scripts/round.py` stop naming the two types, and
  `worker_brief` stops saying the owner decides irreversible acts and
  recurrence. A Spec of a live row that describes the two types is
  corrected. The owner decides irreversible acts
  directly, as global `CLAUDE.md` states.

### A defence of an exceptional case

Code reached only to handle an unusual case or combination, against the
first principle in `AGENTS.md`, stays because the path it guards is used.

- A case a record shows happening is the normal path, and its handling
  stays. Such a record is a failure record under `docs/failures/records/`
  (for example f-ah-20261110-170103 for the lock probe in
  `harness/supervisor/supervisor.py`), a decision record, or a comment
  beside the handling that gives the date and result of a measurement of
  the case (for example the normalisation in
  `skills/leak-check/leak_scan.py`, measured 2026-07-30). A defence of a
  case no such record shows is removed. Among those today: the
  `/dev/null` default of `skills/leak-check/leak_scan.py` when no path is
  given, the guards and fallback for a missing `idea_row` in
  `scripts/investigate.py` `adopt`, the regular-expression scan of contract
  text for a row id in `scripts/todo_v3.py` `active_contracts`, and the
  fallback of `skills/herdr-ops/scripts/outside_check.py` to reading a
  decision unit.
- No check counts them. The brief's rule that an agent adds no unrequested
  exception handling, retries, fallbacks, automatic recovery or input
  limits keeps them out, and the review of a lane catches one a change
  adds.
- One found later, added after that rule, is filed as a failure whose
  premise is that rule (`docs/specs/todo-v3.md`, d-ah-20261018-042132).

### A check or test that checks nothing

A check on the route of `scripts/check.py`, or a test, can keep running
after what it guarded is gone, and passes because there is nothing left to
fail on.

- The ones that exist today are removed, among them
  `scripts/check_plan_citations.py` with its entry in `scripts/check.py`,
  which checks line citations in plans under `_dev/plan/` although designs
  are written under `docs/specs/` (MSprimary and TDF still add plans under
  their own `_dev/plan/`, but no repository runs this checker), and the `--staged-only` flag of
  `scripts/check_decision_records.py`, which is on by default and changes
  nothing when given.
- Nothing deletes a check or test automatically. `scripts/prune_tests.py`,
  which nothing runs, is removed with `tests/KEEP.jsonl`, which only it
  reads, and so is `scripts/deleted_tests.py`, which reruns a test recorded
  in `tests/DELETED.jsonl` and which nothing runs either;
  `tests/DELETED.jsonl` stays as a record, and a deleted test is looked at
  again by writing its file from the revision recorded there
  (`git show <rev>:<path>`) into a checkout of the current code and running
  it there by hand, so a bug coming back still shows. This ends the owner's
  2026-11-08 choice that `prune` deletes tests with no recorded failure
  after 14 days: a new decision unit, actor owner, records that nothing
  deletes a test automatically, with a `supersedes` relation to that
  choice's unit. The owner's choice of the same day that a deleted test
  can be rerun against current code stays; only its means changes: a
  second new decision unit, actor owner, records that the by-hand step
  above replaces `scripts/deleted_tests.py run`, with a `supersedes`
  relation to that choice's unit.
- What keeps new ones from accumulating is the brief's rule that an agent
  adds no behaviour the Spec or an existing contract does not lead to, the
  rule that a Spec replacing something names what it removes, and the
  review of a lane.

### The same work written twice

- The duplicates that exist today are folded into one: within a file (the
  lock, load and row lookup that `scripts/todo_v3.py` repeats in the
  functions that remain, such as `update` and `drop`; the repeated `landing()` in
  `harness/farm/controller.py` `drive_loop`; the repeated command test in
  `scripts/harnessctl.py` `main`), and across files where one already
  imports the other's module (helpers such as `git()`, `atomic_write()`, an
  importlib loader, `_repo_root` and `lexists` written again beside an
  existing one).
- No check counts duplicates. The brief's rule and the review of a lane
  keep them from accumulating.

## Execution notes

- 2026-11-14, lane 183545-1: implemented. `python3 scripts/check.py`
  CHECK-SUMMARY 25/25, the same as before the change.
- Every Spec under `docs/specs/` except this one was deleted in bfd94665b;
  the owner restored them in 9c072cfcd and split their removal into a
  separate lane. With them back, `check_superseded_citations.py` keeps
  excluding the Spec a terminal row names (f2a021d34), or `scripts/check.py`
  is red. On the owner's answer (option 1, round 4), `records.carry` and
  `integrate.record_commit` delete no Spec either: every Spec deletion goes
  to that lane (t-ah-20261114-043504), and global `CLAUDE.md` no longer says
  `docs/specs/` holds only live rows' Specs.
- `## Replaces` moved into the row's state field `replaces: {row, words}`;
  a readmission rewrites the field from the readmitted Spec (564773982).
- The Scope's `skills/herdr-ops/scripts/` and `skills/leak-check/` paths
  were applied at `harness/workers/scripts/` and `harness/leak-check/`, where
  that code has lived since 2026-11-12.
- `tests/DELETED.jsonl` is excluded from `check_superseded_citations.py` as a
  record, because its lines name deleted tests and the Specs they came from.
- `skills/chatgpt-app/scripts/ask.py` skips an attempt record whose outcome
  is not a current one; one `owner_resolved` record on this machine is left
  unread.
- `deliver.py --reviewer` adds the branch's new deadcode candidates. The two
  scans take about 35 s for each delivery.
