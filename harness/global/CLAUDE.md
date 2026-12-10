# Global working preferences

## Language policy

- Write new and substantively rewritten model-facing docs, governance ledgers, and commit messages in English. Do not bulk-translate existing Japanese docs. (d-ah-20260930-031815)

## Documentation governance

| role | file | read | write | contents |
| --- | --- | --- | --- | --- |
| always-loaded knowledge | root `AGENTS.md` | at every session start | when learning a fact from outside the tree | facts no command in the tree can reproduce (d-ah-20261001-214241) |
| what is next | `docs/rows/`, read through `todo_v3.py ideas` (not yet adopted) and `todo_v3.py ready` (adopted) | before choosing work and reporting completion | when deciding next work | one item per row with an observation showing completion; ideas: `todo_v3.py idea`, then `merge`, `split`, `reopen`; text never rewritten |
| why | `docs/decisions/units/` | through `new_decision.py show <id>` before changing a settled rule, default or path | when reaching a decision | one append-only fixed-field record per decision, plus relations |
| what went wrong | `docs/failures/records/` | through `todo_v3.py failures` before a merge, and when a check goes red | before the fix, when a premise you relied on (a manual line, script default, plan, expectation, your report) is contradicted; a guard's stop is none (d-ah-20261112-132149) | premise, source, how it broke, decision it realised; never cause or fix (d-ah-20261005-013713) |

- Record a decision that changes an earlier one with its relation to that one in the same `new_decision.py unit` run, as a body line `- supersedes: ID whole|partial DESCRIPTION` (or `- constrained-by:` / `- enabled-by:` with ID DESCRIPTION). Write nothing by hand into the earlier unit or beside a citation of it. `"relation": true` in a unit means a newer one exists, which `new_decision.py show` on its id prints. (d-ah-20261204-144150)

## Authoring a rule

- Before adding or substantively rewriting a governance rule, ask whether one command can decide if it holds. If yes, implement it in a script and name the file; otherwise use prose. (d-ah-20261001-220350)

## Authority

- The farm merges a finished lane's PR (d-ah-20261205-005612). The owner decides every other landing on main (merge, farm integrate, fast-forward, pushing main) and irreversible acts (deleting data, branches or refs, force-pushing, killing processes, abandoning a lane with `close_lane --abandon`, and non-refundable spending). `setup_repo.py` creates a new local repository's initial commit on main or merges a setup PR into existing local main. For hosted repositories, it merges the setup PR on the configured service and fast-forwards local main. The items of a Spec's `## Narrow path` reach main without a lane: the Supervisor lands them, by one PR it merges, at the Spec's adoption on the owner's `/inv adopt`, before its lane opens (docs/specs/narrow-path.md). The session decides and reports everything else. (d-ah-20261108-070047)

## When the always-loaded layer is full

- Split before reaching a cap: move detail into a conditional-read reference and leave one `- Read` pointer in `AGENTS.md` stating when to read it. (d-ah-20261001-223631)

## Where the detail is

- Read `~/harness/agent-harness/harness/global/reference/governance-decisions.md` before writing a decision unit or relation record, and when a field cannot be filled honestly. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/global/reference/governance-failures.md` before filing a contradicted premise, merging failures, or discarding failures. (d-ah-20261005-013713)
- Read `~/harness/agent-harness/harness/global/reference/governance-faq.md` when a governance rule needs explanation or a repository crosses a threshold it names. (d-ah-20261001-214241)
- Read `~/harness/agent-harness/harness/leak-check/README.md` before scanning for private content or choosing which public surface to protect. (d-ah-20261112-190524)

- Run `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py whoami` when you want to know who this session is in the Supervisor's registry. (d-ah-20261104-211852)
