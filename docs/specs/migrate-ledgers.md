# No markdown decision record remains in agent-harness, MSprimary, TDF and ivy

## Scope

### The owner's words (verbatim)

- 2026-11-15, idea row `t-ah-20261115-022025`: 「decisionjsonをmergeした.これこのあとのやることあるんだっけ？」
- Recorded in `docs/specs/decisions-json.md` (row merged to main on
  2026-11-15, pull request #264), the owner's answers on the steps after
  that work's merge, which are this row's:
  - 2026-11-13, answering how the time between running `migrate` and the
    owner's merge is covered — agent-harness's pull request first, then,
    once the owner has merged it, `migrate` run again on agent-harness's
    main for the `.md` records that reached main meanwhile and only then on
    the other repositories: 「a」
  - 2026-11-13, answering whether each other repository's migration reaches
    its main through a pull request the owner merges, and whether each
    other repository's own tools that read or guard its `.md` decision
    records are changed in its migration pull request: 「1a」 (both
    questions)
  - 2026-11-13, answering whether agent-harness's live files that cite a
    unit by its `.md` path cite the `.json` path while records are left as
    they are: 「2 a」
  - 2026-11-14, answering whether dotfiles and xlsx-jsf are left out of the
    migration and whether ivy's migration is a branch the owner merges
    locally: 「a」
  - 2026-11-14, answering whether `migrate` is run again on agent-harness's
    main after each merge of a pull request of a lane that was open at the
    decisions-json merge, until all such lanes have landed; and whether
    these steps are a separate row whose completion is that no `.md` record
    remains in agent-harness, MSprimary, TDF and ivy: 「1a 2a」
- 2026-11-15, answering what the migration commit does with MSprimary's
  `docs/TODO.jsonl` rows whose completion command greps
  `docs/decisions/units/*.md`: 「a: *.json に書き換え (推奨)」, the option
  that rewrites `*.md` to `*.json` in those commands and changes nothing
  else.
- 2026-11-15, answering who does the work — this row's lane all of it
  (the agent-harness code change and the three other repositories'
  migration branches and pull requests, made with the lane's own
  `new_decision.py`, the owner merging those three before the lane's pull
  request, with the main session's runs of `migrate` on agent-harness's
  main kept apart from this row's completion), the lane only the code
  change, or no lane: 「a: lane が全部 (推奨)」
- 2026-11-15, answering whether live files in the other repositories that
  cite a unit by its `.md` path (TDF's
  `structured/deploy/build_dev_env_diagram.py` and
  `structured/deploy/security-phase1.md`, MSprimary's
  `scripts/leak-check/leak_scan.py`) cite the `.json` path in the migration
  commit, as in agent-harness: 「a: .json に直す (推奨)」

### Now

- agent-harness's main (`8a7623bff`) holds every unit and relation as a
  `.json` file and no `.md` record under `docs/decisions/units/` or
  `docs/decisions/relations/` besides `docs/decisions/relations/README.md`;
  `python3 scripts/new_decision.py check` exits 0 there.
  `scripts/new_decision.py migrate` and the refusal of a `.md` record in a
  ledger that holds `.json` records with a message naming `migrate` are
  described in `docs/specs/decisions-json.md` items 2 and 4.
- Lane `023659-1` (row `t-ah-20261114-023659`, `docs/specs/fold-repos.md`)
  is open; its admission commit `45c54514d` added
  `docs/decisions/units/d-ah-20261115-015305.md`. A branch lane open at the
  decisions-json merge runs `migrate` in its own tree when it merges main
  (`docs/specs/decisions-json.md` item 3). No other branch of agent-harness
  adds a `.md` record under `docs/decisions/`.
- On 2026-11-15 the main branch of each other repository equals its
  remote's (`bitbucket/main` for MSprimary and TDF, `origin/main` for ivy)
  and holds markdown records only: `~/Projects/MSprimary` 359 units and 229
  relations, `~/Projects/TDF` 323 units and 73 relations, `~/Projects/ivy`
  92 units and 35 relations, besides each `docs/decisions/README.md`.
  MSprimary and TDF land through Bitbucket pull requests (`.agent-harness.json`
  with `"service": "bitbucket"`, remote `bitbucket`, `"landing_mode": "pr"`);
  ivy has a GitHub remote `origin` and no `.agent-harness.json`, so it lands
  locally.
- `migrate` run on a clone of MSprimary and of TDF turns every record into
  its `.json` file and `check` then exits 0. On ivy, `migrate` and `check`
  both end in `repo_policy.PolicyError: repository is not configured:
  .agent-harness.json`: `scripts/check_decision_records.py` `main_base`
  calls `repo_policy.settings(top, required=True)`, which raises in a
  repository with no `.agent-harness.json`. `docs/specs/work-placement.md`
  item 1 states that the judgement of new records uses "the configured
  remote's `main`, as fetched for the judgement (the local `main` where none
  is configured)". With `main_base` reading the local `main` there, a clone
  of ivy migrates and `check` exits 0.
- The other repositories' own tools that read or guard decision records:
  - TDF `scripts/decisions_gate.py`, a Claude Code PreToolUse hook, refuses
    a write to any existing file whose path starts with
    `docs/decisions/units/` or `docs/decisions/relations/`, whatever its
    extension; its docstring names the guarded files as
    `docs/decisions/units/*.md, docs/decisions/relations/*.md`.
  - TDF `pipeline/scripts/completion_gate.py` `signoff_missing` looks for the
    sign-off text `Residual sign-off: given` in `docs/decisions/units/*.md`
    and requires that the commit that added it to that unit's path, found
    with `git log -S` on the path, is the owner's own with no
    `Co-Authored-By` trailer. No unit of TDF holds that text on 2026-11-15,
    so the function reports that no unit contains it.
  - ivy `templates/workbench.html` opens a unit as
    `docs/decisions/units/{id}.md`. ivy `scripts/todo_to_json.py` recognises
    a completion command by its path starting with `docs/decisions/units`,
    and its comment gives `grep -q 'X' docs/decisions/units/*.md` as the
    example.
  - MSprimary has no tool that reads its records. All 10 rows of its
    `docs/TODO.jsonl` carry a `done` command of the form
    `grep -q '<marker>' docs/decisions/units/*.md`, which
    `scripts/run_todo_done.py` runs; the rows carry no `id`, so the
    immutable-field guard of `scripts/check_todo.py`, which compares rows by
    `id`, does not judge a change to them. TDF's and ivy's queues hold no
    such command.
- Each other repository's `docs/decisions/README.md` names
  `docs/decisions/units/{id}.md` and `docs/decisions/relations/{id}.md` as
  where new records go; MSprimary's names its first unit
  `docs/decisions/units/d-ah-20260902-001.md`. TDF's and ivy's name the full
  format as `~/harness/agent-harness/harness/global/reference/doc-governance-detail.md`,
  a file agent-harness no longer holds; MSprimary's names
  `governance-decisions.md`, which describes the `.json` form.
  MSprimary's and TDF's `docs/decisions/relations/README.md` give the
  relation form as one file per edge, `{id}.md`; ivy has no
  `docs/decisions/relations/README.md`.
- Live files in the other repositories cite a unit by its `.md` path: TDF
  `structured/deploy/build_dev_env_diagram.py` (two source strings),
  TDF `structured/deploy/security-phase1.md` (its `Basis:` line) and
  MSprimary `scripts/leak-check/leak_scan.py` (one comment). Records cite
  `.md` paths too: failure records under `docs/failures/` in all three and
  MSprimary's `tests/EVIDENCE.jsonl`; so do test fixtures (TDF
  `scripts/tests/test_check_local_paths.py`, ivy
  `tests/todo_dashboard_repro.py`).

### Finished

1. On the main branch of MSprimary, TDF and ivy, and at the head of this
   row's lane in agent-harness when its pull request lands, no `.md` file is
   under `docs/decisions/units/` or `docs/decisions/relations/` besides
   `README.md`; every record that was markdown is the `.json` file
   `scripts/new_decision.py migrate` makes of it, and
   `scripts/new_decision.py check` of an agent-harness tree holding item 3's
   change (the lane's own tree before its pull request is merged) exits 0
   run in each: for MSprimary and TDF in a checkout of the fetched
   `bitbucket/main` as merged, for ivy in its local `main`, and for
   agent-harness in the lane's tree. A `.md` record that main brings into
   the lane's tree when the lane merges main is refused there by
   `docs/specs/decisions-json.md` item 4 and migrated in the lane's tree.
   `.md` records that reach agent-harness's main after the lane's pull
   request are outside this row's completion (Non-goals). Bringing a
   repository's own main checkout up to its merged remote main is not part
   of this work (fast-forwarding main is the owner's under the global
   Authority rule).
2. This row's lane does all of this work (owner, 2026-11-15: 「a: lane が全部
   (推奨)」): the change of item 3 in its own tree, and the migration of
   MSprimary, TDF and ivy (items 4 to 7), running `migrate` and `check` with
   its own tree's `scripts/new_decision.py`. The owner merges the three
   other repositories' migrations before the lane's own pull request.
3. `scripts/check_decision_records.py` `main_base` uses the local `main`
   (`refs/heads/main`) in a repository with no `.agent-harness.json`, as
   `docs/specs/work-placement.md` item 1 states, instead of raising
   `repo_policy.PolicyError`; in a repository with `.agent-harness.json` it
   reads the configured remote's main branch as now.
4. The lane migrates MSprimary, TDF and ivy while agent-harness's main holds
   no `.md` record under `docs/decisions/units/` or
   `docs/decisions/relations/`: the other repositories come after the
   `.md` records that reached agent-harness's main since the decisions-json
   run have been migrated there (owner, 2026-11-13: 「a」). Each migration
   is one commit on a branch cut from that repository's main branch that
   runs `migrate` and makes the changes of items 5 to 7. MSprimary's and
   TDF's branches are pushed to `bitbucket` and opened as Bitbucket pull
   requests (owner, 2026-11-13: 「1a」); ivy's branch stays local (owner,
   2026-11-14: 「a」). The owner merges each.
5. Each repository's own tools read and guard the `.json` records with the
   results they give the `.md` ones today (owner, 2026-11-13: 「1a」):
   - TDF `pipeline/scripts/completion_gate.py` `signoff_missing` looks for
     the sign-off in `docs/decisions/units/*.json`, and its owner-commit
     check reads the history of that `.json` path; since no unit holds the
     sign-off before the migration, the migration commit adds no sign-off
     text to any path, and a sign-off the owner writes later is a `.json`
     unit added by the owner's own commit.
   - TDF `scripts/decisions_gate.py`, whose refusal already covers any
     existing file under the two directories, names the guarded files as
     `docs/decisions/units/*.json` and `docs/decisions/relations/*.json` in
     its docstring.
   - ivy `templates/workbench.html` opens a unit as
     `docs/decisions/units/{id}.json`, and the example in ivy
     `scripts/todo_to_json.py`'s comment greps
     `docs/decisions/units/*.json`.
   - Every `done` command in MSprimary's `docs/TODO.jsonl` that greps
     `docs/decisions/units/*.md` greps `docs/decisions/units/*.json`; no
     other part of those rows changes (owner, 2026-11-15: 「a」).
6. Each other repository's `docs/decisions/README.md` states the `.json`
   form as agent-harness's does (`docs/specs/decisions-json.md` item 11),
   and so do MSprimary's and TDF's `docs/decisions/relations/README.md`,
   which name one file per edge as `{id}.json` where they name `{id}.md`
   (`docs/specs/decisions-json.md` Non-goals, step 2, under the owner's
   「1a」 of 2026-11-13). Each `docs/decisions/README.md`:
   it names `docs/decisions/units/{id}.json` and
   `docs/decisions/relations/{id}.json` where it names `{id}.md` as where
   new records go, a path it cites to a record (MSprimary's first unit)
   names the `.json` file, it names the full format as
   `~/harness/agent-harness/harness/global/reference/governance-decisions.md`,
   and it states that a decision is read with
   `python3 ~/harness/agent-harness/scripts/new_decision.py show <id>`.
7. The live files named in Now that cite a unit by its `.md` path cite its
   `.json` path: TDF `structured/deploy/build_dev_env_diagram.py` and
   `structured/deploy/security-phase1.md`, and MSprimary
   `scripts/leak-check/leak_scan.py` (owner, 2026-11-15: 「a」). The records
   and test fixtures named in Now that cite a `.md` path are left as they
   are, as in agent-harness (owner, 2026-11-13: 「2 a」).

## Non-goals

- Running `migrate` again on agent-harness's main for `.md` records that
  reach it, such as the adoption units of lanes open at the decisions-json
  merge, after each merge of such a lane's pull request until all of them
  have landed (owner, 2026-11-14: 「1a」), is the main session's, each run
  opened as a pull request the owner merges; it is not part of this row's
  lane or of this row's completion (owner, 2026-11-15: 「a: lane が全部
  (推奨)」). Until such a pull request is merged, `python3 scripts/check.py`
  on main fails on those records (`docs/specs/decisions-json.md` item 4).

- `~/dotfiles` and `~/harness/xlsx-jsf` are not migrated (owner,
  2026-11-14: 「a」).
- A branch of MSprimary, TDF or ivy that adds a `.md` record and merges
  main after its repository's migration meets the refusal of
  `docs/specs/decisions-json.md` item 4, whose message names `migrate`;
  nothing more is decided for it.
- The frozen prose ledgers (MSprimary `docs/decisions/decisions.md`, TDF
  `_dev/archive/decisions.md`, ivy `_dev/archive/decisions/decisions.md`,
  agent-harness `_dev/archive/decisions/`) are not touched.
- Failure records stay as they are; this work touches only decision units
  and relations.
