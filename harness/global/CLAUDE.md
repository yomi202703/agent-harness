# Global working preferences

## Language policy

- Write new and substantively rewritten model-facing docs, governance ledgers, and commit messages in English. Do not bulk-translate existing Japanese docs.

## Documentation governance

| role | file | read | write | contents |
| --- | --- | --- | --- | --- |
| always-loaded knowledge | root `AGENTS.md` | at every session start | when learning a fact from outside the tree | facts no command in the tree can reproduce |
| what is next | `docs/rows/`, read through `todo_v3.py ideas` (not yet adopted) and `todo_v3.py ready` (adopted) | before choosing work and reporting completion | when deciding next work | one item per row with an observation showing completion; ideas: `todo_v3.py idea`, then `merge`, `split`, `reopen`, `rewrite` (new text) |
| why | `docs/decisions/units/` |  | when reaching a decision | one append-only fixed-field record per decision, plus relations |

- When a premise you relied on is contradicted, say so in your report to whoever you report to. Add an idea row for it with `todo_v3.py idea` only on the owner's word.
- Record a decision that changes an earlier one with its relation to that one in the same `new_decision.py unit` run, as a body line `- supersedes: ID whole|partial DESCRIPTION` (or `- constrained-by:` / `- enabled-by:` with ID DESCRIPTION). Write nothing by hand into the earlier unit. `"relation": true` in a unit means a newer one exists, which `new_decision.py show` on its id prints.

- Run `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py whoami` when you want to know who this session is in the Supervisor's registry.
