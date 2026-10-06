# Global working preferences

## Repository shape

```text
<repo>/
├── README.md                         orientation; for a tool, also the interface contract
├── .gitignore
├── .env.example
├── .env                              secrets; gitignored; never committed
├── data/                             required; gitignored; create when absent
│   ├── raw/                          immutable inputs from outside, when any exist
│   └── received/                     originals and conversation history, when any exist
├── docs/                             the one governance directory
│   ├── TODO.jsonl                    what is next
│   ├── TODO.policy.json              grandfathered row ids; only where the TODO policy is on
│   ├── decisions/                    why; append-only
│   │   ├── README.md                 freeze pointer, once the repo leaves the prose ledger
│   │   ├── units/                    one file per decision
│   │   └── relations/                supersedes, constrained-by, enabled-by
│   ├── failures/                     what went wrong; one record per broken premise
│   └── sources.md                    origin index; only after a sweep of outside material
├── _dev/                             drafts, only when the repo has any; never gitignored wholesale
│   ├── plan/                         settled <topic>-design.md and <topic>-impl.md
│   └── archive/                      frozen drafts
├── tests/                            may be empty
└── source/                           existing name: src/, scripts/, or module directories
```

- Seven lines of that shape are decided by one git command each and are checked by `scripts/check_repo_shape.py`, which takes `--root` to aim at any tree. An eighth, the client engagement's data directory, needs `--client` because nothing inside a tree says it is one. What the checker does not decide, and why, is in its own docstring. (d-ah-20261001-234802, d-ah-20261001-234831, superseded by d-ah-20261002-001045 and d-ah-20261002-001017, whose `_data/` naming is superseded by d-ah-20261003-090732)

## Language policy

- Model-facing docs (SKILL.md, reference/, agent definitions, executor prompts), governance ledgers, and commit messages are English. (d-ah-20260930-031815)
- Forward-only: new docs and substantive rewrites only. Do not bulk-translate existing Japanese docs. (d-ah-20260930-031815)

## Documentation governance

| role | file | when it is read | when it is written | what it holds |
| --- | --- | --- | --- | --- |
| always-loaded knowledge | the repository root `AGENTS.md` | at the start of every session, without being asked | when a fact from outside the tree is learned | facts no command in the tree can reproduce: who is inside the company, a form's printed variants, a client's convention, or an engine's quirk |
| what is next | `docs/TODO.jsonl` | before choosing what to work on, and before reporting work finished | when the next work is decided | one work item per line, each carrying the observation that shows it is done |
| why it was decided | `docs/decisions/units/` | before changing a rule, a default or a path this repository already settled | when a decision is reached | one append-only fixed-field record per decision, and the relations between them |
| what went wrong | `docs/failures/` | by leak-check `collect` on the owner's word, and when a check goes red | when a premise being relied on is contradicted | one append-only record per broken premise: the premise, its source, how it broke, the decision it realised; never the cause or the fix (d-ah-20261005-013713) |

The first three roles were settled by (d-ah-20260807-003) and their reading conditions written down on 2026-10-01 (d-ah-20261001-214241); the fourth was added on 2026-10-05 (d-ah-20261005-013713).

## Authoring a rule

- Before adding or substantively rewriting a rule in any governance document, ask: does one command decide whether this rule holds? If it does, the answer is **script**, together with the file name that will hold it. Otherwise the answer is **prose**. There is no third answer, and nothing records the question having been asked — which is why it is here and not behind a pointer. (d-ah-20261001-220350)

## Authority

- Three tiers settle a choice that comes up during delegated work. The owner settles two kinds: landing work on main (a merge, a farm integrate, a fast-forward) and any act the repository cannot undo (deleting data, force-pushing, publishing outside this machine, spending that cannot be refunded). One finding-shaped case also goes to the owner: a finding that repeats a theme an earlier fix round already addressed, because another round then preserves a questionable abstraction instead of closing an independent defect. Everything else the session decides and then reports: the next step, which fix, whether to run another round, whether a reviewer's label such as "security" or "required" widens the task (it does not), how a worker's `needs_decision` is answered. A narrower rule that names the owner for a specific act stands until a unit supersedes it; today that is only the start of a seats run (d-ah-20261005-190321). (d-ah-20261006-150646)

## When the always-loaded layer is full

- Either cap is a ceiling: the checker refuses a file or a bullet over it, and accepts one exactly at it. So the split is the author's move, made while there is still room, not something the cap performs — a layer that only splits when a commit is refused has already spent the context the cap exists to protect. Split into a conditional-read reference file and leave one `- Read` pointer in `AGENTS.md` saying when to read it. (d-ah-20261001-220350, d-ah-20261001-223631)

## Where the detail is

Each line below is read only when the job it names is in hand. Nothing here is loaded with this file. (d-ah-20261001-214241)

- Read `~/harness/agent-harness/harness/global/reference/governance-decisions.md` before writing a decision unit or a relation record, and when a field will not fill honestly. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/global/reference/governance-todo.md` before reading a repository's TODO queue to choose the next item, before writing to it, and when judging whether a line belongs on the queue at all. (d-ah-20261001-214241, d-ah-20261001-221932)
- Read `~/harness/agent-harness/harness/global/reference/governance-failures.md` when something you relied on turned out false and you are about to file it, and before collecting or reviewing failure records. (d-ah-20261005-013713)
- Read `~/harness/agent-harness/harness/global/reference/governance-faq.md` when a governance rule looks arbitrary and you want the reason, or when a repository is crossing a threshold the rule names. (d-ah-20261001-214241)
