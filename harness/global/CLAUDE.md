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
│   ├── TODO.jsonl                    what is next: exactly body, p, and done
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
| always-loaded knowledge | the repository root `AGENTS.md` | every time | when a fact from outside the tree is learned | facts no command in the tree can reproduce: who is inside the company, a form's printed variants, a client's convention, or an engine's quirk |
| what is next | `docs/TODO.jsonl` | when needed | when the next work is decided | one JSON object per line with exactly `body`, `p`, and `done` |
| why it was decided | `docs/decisions/units/` | when needed | when a decision is reached | the fixed-field record written by `scripts/new_decision.py` |

- Read `harness/global/reference/doc-governance-detail.md` before writing or splitting the always-loaded layer or the TODO queue. (d-ah-20260930-031753)
