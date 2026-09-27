# Global working preferences

## Language policy

- Model-facing docs (SKILL.md, reference/, agent definitions, executor prompts), governance ledgers, and commit messages are English.
- Forward-only: new docs and substantive rewrites only. Do not bulk-translate existing Japanese docs.

## Documentation governance

- Four roles: TODO = what is next, STATUS = where things stand and is rewritten each session, decisions = an append-only ledger of why, archive = frozen history. Rationale lives in decisions, never in TODO. Which form a repo is on is read off the repo: `~/harness/agent-harness/harness/global/reference/doc-governance-detail.md`.
- Must-read-minimum state layer (optional, per-repo): two files opened at every session start — knowledge = durable domain facts, rulings = the owner's standing will. Their unit is the topic, never the date: a new finding merges into the line it updates instead of appending a dated entry, every line carries a pointer into decisions for the why, and there is no narrative role — background goes inside the decision entry it justifies. Hard line caps keep the layer a minimum, and the cap is the split trigger: a subject that outgrows its budget moves to a reference file, leaving a read-trigger line behind — the same two-tier pattern described in that reference file. Where the repo carries a write gate, pointer and cap rules are enforced mechanically, not by judgment. Detail: same reference file.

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
│   ├── TODO.md                       what is next: Active, or Deferred with a named trigger
│   ├── STATUS.md                     where things stand; rewritten each session
│   ├── decisions/                    why; append-only
│   │   ├── README.md                 freeze pointer, once the repo leaves the prose ledger
│   │   ├── units/                    one file per decision
│   │   └── relations/                supersedes, constrained-by, enabled-by
│   ├── archive/                      frozen history
│   ├── knowledge.md                  durable facts; only where the must-read layer is adopted
│   ├── owner-rulings.md              owner's standing will; same adoption rule
│   ├── reference/                    a subject that outgrew knowledge.md or owner-rulings.md
│   └── sources.md                    origin index; only after a sweep of outside material
├── _dev/                             drafts, only when the repo has any; never gitignored wholesale
│   ├── plan/                         settled <topic>-design.md and <topic>-impl.md
│   └── archive/                      frozen drafts
├── tests/                            may be empty
└── source/                           existing name: src/, scripts/, or module directories
```
