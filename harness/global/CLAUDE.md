# Global working preferences

## Language policy

- Model-facing natural language is English: SKILL.md and reference/ docs, agent definitions, prompts for LLM executors, governance ledgers (STATUS, TODO, decisions, sources), commit messages. English is native to any model's training corpus and to agent-to-agent handoffs.
- Forward-only: new docs and substantive rewrites only. Do not bulk-translate existing Japanese docs.

## Documentation governance

- TODO = future / execution queue, the single source of truth for what is next. Active (ranked P0 to P2) or Deferred, and a Deferred item names the concrete trigger that unblocks it. One line per item, rationale in decisions, delete when done.
- STATUS = current snapshot. Rewritten each session. Keep it short.
- decisions = append-only ADR ledger. Why a choice was made and what happened. Never rewrite past entries. Which form a repo is on is read off the repo, never assumed: `harness/global/reference/doc-governance-detail.md`.
- archive = frozen history. Reference only.

## Do it yourself

- Agent model policy: never use Fable models for agents.
- Delegate for breadth (fan-out search), not for judgments that should be grounded in primary sources. Do not conclude from a line snippet alone.
- If you use number as a evidence, call an agent for verify
- Read a tool's config or state directory by named file, never by glob. Credential stores sit beside ordinary config under the same dot-directory with ordinary names, so a config glob prints them into the transcript, which is retained and already sent to the provider. `leak-check` does not reach this: it guards what leaves in a commit, not what enters context. Treat an exposed credential as exfiltrated and rotate it.
