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
│   ├── decisions/                    why; append-only
│   │   ├── README.md                 freeze pointer, once the repo leaves the prose ledger
│   │   ├── units/                    one file per decision
│   │   └── relations/                supersedes, constrained-by, enabled-by
│   └── sources.md                    origin index; only after a sweep of outside material
├── _dev/                             drafts, only when the repo has any; never gitignored wholesale
│   ├── plan/                         settled <topic>-design.md and <topic>-impl.md
│   └── archive/                      frozen drafts
├── tests/                            may be empty
└── source/                           existing name: src/, scripts/, or module directories
```

## Language policy

- Model-facing docs (SKILL.md, reference/, agent definitions, executor prompts), governance ledgers, and commit messages are English. (d-ah-20260930-031815)
- Forward-only: new docs and substantive rewrites only. Do not bulk-translate existing Japanese docs. (d-ah-20260930-031815)

## Documentation governance

| role | file | when it is read | when it is written | what it holds |
| --- | --- | --- | --- | --- |
| always-loaded knowledge | the repository root `AGENTS.md` | at the start of every session, without being asked | when a fact from outside the tree is learned | facts no command in the tree can reproduce: who is inside the company, a form's printed variants, a client's convention, or an engine's quirk |
| what is next | `docs/TODO.jsonl` | before choosing what to work on, and before reporting work finished | when the next work is decided | one work item per line, each carrying the observation that shows it is done |
| why it was decided | `docs/decisions/units/` | before changing a rule, a default or a path this repository already settled | when a decision is reached | one append-only fixed-field record per decision, and the relations between them |

## Authoring a rule

- Before adding or substantively rewriting a rule in any governance document, ask: does one command decide whether this rule holds? If it does, the answer is **script**, together with the file name that will hold it. Otherwise the answer is **prose**. There is no third answer, and nothing records the question having been asked — which is why it is here and not behind a pointer. (d-ah-20261001-220350)

## Where the detail is

Each line below is read only when the job it names is in hand. Nothing here is loaded with this file.

- Read `~/harness/agent-harness/harness/global/reference/doc-governance-detail.md` before writing a decision unit or a relation record, and when a field will not fill honestly. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/global/reference/governance-todo.md` before reading a repository's TODO queue to choose the next item, before writing to it, and when judging whether a line belongs on the queue at all. (d-ah-20261001-214241, d-ah-20261001-221932)
- Read `~/harness/agent-harness/harness/global/reference/governance-always-loaded.md` when an always-loaded layer is at its cap, when splitting one, and when adding a conditional-read pointer. (d-ah-20260930-031753)
- Read `~/harness/agent-harness/harness/global/reference/governance-faq.md` when a governance rule looks arbitrary and you want the reason, or when a repository is crossing a threshold the rule names. (d-ah-20261001-214241)
