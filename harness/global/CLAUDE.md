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
├── .env                              KEY=value environment variables; gitignored; never committed
├── .secrets/                         credential files such as keys, JSON and connection notes; gitignored; never committed
├── data/                             gitignored; holds README.md, received/ and processed/ only
│   ├── README.md                     `Originals exchanged with people, received or sent, kept by the day of the exchange in received/YYYYMMDD/.`
│   ├── received/                     originals exchanged with people; one directory per day of exchange
│   │   └── <YYYYMMDD>/               the day counted in the local time of the machine where the material is placed; holds:
│   │                                   - files and folders handed to or from people that day outside an exchange a service holds, as handed over; a file made in the repository is kept as a byte-identical copy, and the made file stays where it was made
│   │                                   - the notes or transcript of a meeting or call held that day
│   │                                   - a copy of each exchange a service holds (a mail, a mail thread, a chat, a shared document edited in place, a file in a folder shared with people) whose latest writing or change by either side was that day, taken when it is placed and as it stands then, with every file attached to the exchange beside it, whatever day that file was attached; placing it again after a later change adds a new copy under that later day and leaves the earlier one
│   │                                   an original whose day of exchange is not known goes under the day it is placed
│   └── processed/                    text copies of the originals in the received/ directory of the same date
│       └── <YYYYMMDD>/               no original requires a copy; names and layout inside are free
├── outputs/                          untracked results that the repository's code and agents make, other than what the main session places in data/ and what another drawn entry holds; gitignored
├── contracts/                        one TOML per farm lane
├── docs/                             the one governance directory
│   ├── rows/                         what is next; one record per row
│   ├── lanes/opened/                 lane registry; one record per opened lane
│   ├── decisions/                    why; append-only
│   │   ├── README.md                 freeze pointer
│   │   ├── units/                    one file per decision
│   │   └── relations/                supersedes, constrained-by, enabled-by
│   ├── failures/                     what went wrong; records/, one file per failure (older trees: markdown)
│   ├── specs/                        Specs; a Spec is written only through an investigation
│   └── sources.md                    origin index of outside material
├── _dev/                             drafts; never gitignored wholesale
│   ├── archive/                      frozen drafts
│   └── explore/                      disposable exploration; ignored by git; never lands
├── tests/                            kept tests (guards)
│   └── EVIDENCE.jsonl                one line per kept test: its ground and its RED/GREEN evidence
└── source/                           existing name: src/, scripts/, or module directories
```

- An OS file, `.DS_Store` or a name beginning `._`, may stand in `data/`, `received/` and `processed/` beside what they hold. (d-ah-20261207-233150)
- `data/`, text copies included, is the main checkout's own: only the main session writes files into it. Any other session or lane may read it, directly or through a worktree it is linked into, but writes no file into it, a repository a test makes for itself aside. (d-ah-20261207-233150)
- Right after writing into a repository's `data/`, the main session runs `~/harness/agent-harness/scripts/check_repo_shape.py --data --root`, naming the repository. It moves each entry the check names that it has itself just placed to where the tree draws it, and nothing else; runs the check again; and tells the owner of each entry that second run names, or that the check could not run or ended in an error. (d-ah-20261207-132555, d-ah-20261207-233150)

Make a new repository, or one set up only in part, ready with `~/harness/agent-harness/scripts/setup_repo.py --root PATH --hosting local|github|bitbucket`; `--bitbucket WORKSPACE/REPO_SLUG` names an existing Bitbucket repository the root has no remote for. (d-ah-20261014-140538)

## Language policy

- Write new and substantively rewritten model-facing docs, governance ledgers, and commit messages in English. Do not bulk-translate existing Japanese docs. (d-ah-20260930-031815)

## Documentation governance

| role | file | read | write | contents |
| --- | --- | --- | --- | --- |
| always-loaded knowledge | root `AGENTS.md` | at every session start | when learning a fact from outside the tree | facts no command in the tree can reproduce (d-ah-20261001-214241) |
| what is next | `docs/rows/`, read through `todo_v3.py ideas` (not yet adopted) and `todo_v3.py ready` (adopted) | before choosing work and reporting completion | when deciding next work | one item per row with an observation showing completion; ideas: `todo_v3.py idea`, then `merge`, `split`, `reopen`; text never rewritten |
| why | `docs/decisions/units/` | through `new_decision.py show <id>` before changing a settled rule, default or path | when reaching a decision | one append-only fixed-field record per decision, plus relations |
| what went wrong | `docs/failures/records/` | through `todo_v3.py failures` before a merge, and when a check goes red | when a relied-on premise is contradicted | premise, source, how it broke, decision it realised; never cause or fix. Six fields only; the owner and the main session gather failures to investigate into an idea row with `todo_v3.py merge --failure`. (d-ah-20261005-013713) |

- Record a decision that changes an earlier one with its relation to that one in the same `new_decision.py unit` run, as a body line `- supersedes: ID whole|partial DESCRIPTION` (or `- constrained-by:` / `- enabled-by:` with ID DESCRIPTION). Write nothing by hand into the earlier unit or beside a citation of it. `"relation": true` in a unit means a newer one exists, which `new_decision.py show` on its id prints. (d-ah-20261204-144150)

## Failures

- A failure is a premise you relied on that reality contradicted: a manual line, a script default, a plan, an unwritten expectation, or your own report. File it as soon as you or the owner see it was wrong, before moving on to the fix. A guard or check that stopped the operation is protection working, not a failure to file. (d-ah-20261112-132149)

## Authoring a rule

- Before adding or substantively rewriting a governance rule, ask whether one command can decide if it holds. If yes, implement it in a script and name the file; otherwise use prose. (d-ah-20261001-220350)

## Authority

- The farm merges a finished lane's PR (d-ah-20261205-005612). The owner decides every other landing on main (merge, farm integrate, fast-forward, pushing main) and irreversible acts (deleting data, branches or refs, force-pushing, killing processes, abandoning a lane with `close_lane --abandon`, and non-refundable spending). `setup_repo.py` creates a new local repository's initial commit on main or merges a setup PR into existing local main. For hosted repositories, it merges the setup PR on the configured service and fast-forwards local main. The items of a Spec's `## Narrow path` reach main without a lane: the Supervisor lands them, by one PR it merges, at the Spec's adoption, which follows a review that found nothing in the Spec, before its lane opens (docs/specs/narrow-path.md). The session decides and reports everything else. (d-ah-20261108-070047)

## When the always-loaded layer is full

- Split before reaching a cap: move detail into a conditional-read reference and leave one `- Read` pointer in `AGENTS.md` stating when to read it. (d-ah-20261001-223631)

## Where the detail is

- Read `~/harness/agent-harness/harness/global/reference/governance-decisions.md` before writing a decision unit or relation record, and when a field cannot be filled honestly. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/global/reference/governance-failures.md` before filing a contradicted premise, merging failures, or discarding failures. (d-ah-20261005-013713)
- Read `~/harness/agent-harness/harness/global/reference/governance-faq.md` when a governance rule needs explanation or a repository crosses a threshold it names. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/leak-check/README.md` before scanning for private content or choosing which public surface to protect. (d-ah-20261112-190524)

- Run `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py whoami` when you want to know who this session is in the Supervisor's registry. (d-ah-20261104-211852)
