# Global working preferences

## Repository shape

```text
<repo>/
├── README.md                         orientation; for a tool, also the interface contract
├── AGENTS.md                         this repository's facts; CLAUDE.md is a symlink to it
├── TEAM.md                           the team: one `| name | role |` table, role in plain words
├── CONTRIBUTING.md                   branch and PR, one work per PR, AI user reviews, no secrets or real data
├── .gitignore
├── .env.example
├── .env                              secrets; gitignored; never committed
├── data/                             inputs from outside; gitignored
│   ├── raw/                          immutable inputs from outside
│   └── received/                     originals and conversation history
├── contracts/                        one TOML per farm lane
│   └── lanes.jsonl                   lane registry
├── docs/                             the one governance directory
│   ├── rows/                         what is next; one record per row (older trees: TODO.jsonl)
│   ├── TODO.policy.json              grandfathered row ids
│   ├── decisions/                    why; append-only
│   │   ├── README.md                 freeze pointer
│   │   ├── units/                    one file per decision
│   │   └── relations/                supersedes, constrained-by, enabled-by
│   ├── failures/                     what went wrong; agent-harness uses records/, one file per failure
│   ├── specs/                        Specs; a Spec is written only through an investigation
│   └── sources.md                    origin index of outside material
├── _dev/                             drafts; never gitignored wholesale
│   ├── archive/                      frozen drafts
│   └── explore/                      disposable exploration; ignored by git; never lands
├── tests/                            kept tests (guards)
│   └── EVIDENCE.jsonl                one line per kept test: its ground and its RED/GREEN evidence
└── source/                           existing name: src/, scripts/, or module directories
```

Make a new repository, or one set up only in part, ready with `~/harness/agent-harness/scripts/setup_repo.py --root PATH --hosting local|github|bitbucket`; `--bitbucket WORKSPACE/REPO_SLUG` names an existing Bitbucket repository the root has no remote for. (d-ah-20261014-140538)

## Language policy

- Write new and substantively rewritten model-facing docs, governance ledgers, and commit messages in English. Do not bulk-translate existing Japanese docs. (d-ah-20260930-031815)

## Documentation governance

| role | file | read | write | contents |
| --- | --- | --- | --- | --- |
| always-loaded knowledge | root `AGENTS.md` | at every session start | when learning a fact from outside the tree | facts no command in the tree can reproduce (d-ah-20261001-214241) |
| what is next | `docs/rows/`, read through `todo_v3.py ready`; `docs/TODO.jsonl` in a tree without `docs/rows/` | before choosing work and reporting completion | when deciding next work | one item per row with an observation showing completion |
| why | `docs/decisions/units/` | through `new_decision.py show <id>` before changing a settled rule, default or path | when reaching a decision | one append-only fixed-field record per decision, plus relations |
| what went wrong | `docs/failures/records/` here; markdown elsewhere | through `todo_v3.py failures` before a merge, and when a check goes red | when a relied-on premise is contradicted | premise, source, how it broke, decision it realised; never cause or fix. Six fields only; the owner and the main session gather failures to investigate into an idea row with `todo_v3.py merge --failure`. (d-ah-20261005-013713) |

## Failures

- A failure is a premise you relied on that reality contradicted: a manual line, a script default, a plan, an unwritten expectation, or your own report. File it as soon as you or the owner see it was wrong, before moving on to the fix. A guard or check that stopped the operation is protection working, not a failure to file. (d-ah-20261112-132149)

## Authoring a rule

- Before adding or substantively rewriting a governance rule, ask whether one command can decide if it holds. If yes, implement it in a script and name the file; otherwise use prose. (d-ah-20261001-220350)

## Authority

- The owner decides landing on main (merge, farm integrate, fast-forward, pushing main) and irreversible acts (deleting data, branches or refs, force-pushing, killing processes, abandoning a lane with `close_lane --abandon`, and non-refundable spending). `setup_repo.py` creates a new local repository's initial commit on main or merges a setup PR into existing local main. For hosted repositories, it merges the setup PR on the configured service and fast-forwards local main. The session decides and reports everything else. (d-ah-20261108-070047)

## When the always-loaded layer is full

- Split before reaching a cap: move detail into a conditional-read reference and leave one `- Read` pointer in `AGENTS.md` stating when to read it. (d-ah-20261001-223631)

## Where the detail is

- Read `~/harness/agent-harness/harness/global/reference/governance-decisions.md` before writing a decision unit or relation record, and when a field cannot be filled honestly. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/global/reference/governance-todo.md` before reading a TODO queue to choose work, before writing to it, and when judging whether a line belongs on it. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/global/reference/governance-failures.md` before filing a contradicted premise, merging failures, or discarding failures. (d-ah-20261005-013713)
- Read `~/harness/agent-harness/harness/global/reference/governance-faq.md` when a governance rule needs explanation or a repository crosses a threshold it names. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/leak-check/README.md` before scanning for private content or choosing which public surface to protect. (d-ah-20261112-190524)

- Run `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py whoami` when you want to know who this session is in the Supervisor's registry. (d-ah-20261104-211852)
