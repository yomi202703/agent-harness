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

- Run `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py whoami` when you want to know who this session is in the Supervisor's registry. (d-ah-20261104-211852)
