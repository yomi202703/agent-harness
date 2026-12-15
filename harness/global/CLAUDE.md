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

## Asking the owner

- Do not ask the owner whether to record an idea row. Record what you would have offered as one yourself, as a row of status `candidate` with `python3 ~/harness/agent-harness/scripts/todo_v3.py candidate --root MAIN --summary TEXT` (MAIN is the main checkout), and say in your report that you did. A candidate becomes an idea row only on the owner's word, through `/main sort`; the rule that an idea row is added only on the owner's word (d-ah-20261213-193546) stands for idea rows.
- Remove what you yourself made once it has served, without asking, and say in your report that you did.
- A session whose working directory is a repository's main checkout and that is not an investigate agent reads `~/harness/agent-harness/harness/global/main-handbook.md`.

## Confirmation questions

- When a decision needs the owner's word, state a recommended option. With AskUserQuestion, put it first with "(Recommended)"; while the terminal window is not focused, it may time out after 10 minutes (`askUserQuestionTimeout`), submitting the options the owner had selected. With a question in plain text, end the message with a line `[確認待ち] 推奨: <the option>`; the Stop hook `~/.claude/hooks/await-confirm.sh` wakes the session if the owner sends nothing for 10 minutes.
- On such a timeout, take it as no objection, proceed with the options the owner had selected or else the recommended option, and say so in the report. A landing, an irreversible act, a recurrence and a change to a Spec still wait for the owner's word.
