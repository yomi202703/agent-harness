# Global working preferences

## Language policy

- Model-facing docs (SKILL.md, reference/, agent definitions, executor prompts), governance ledgers, and commit messages are English.
- Forward-only: new docs and substantive rewrites only. Do not bulk-translate existing Japanese docs.

## Documentation governance

- Four roles: TODO = what is next, STATUS = where things stand and is rewritten each session, decisions = an append-only ledger of why, archive = frozen history. Rationale lives in decisions, never in TODO. Which form a repo is on is read off the repo: `harness/global/reference/doc-governance-detail.md`.

## Do it yourself

- Delegation default: grok, not claude. Wherever a spawn chooses its own harness — a shell-launched worker, any dispatch that names a CLI — default to grok, pin `grok-4.5`, and cap reasoning effort at `high` because grok rejects xhigh and max. Pick another runtime only for a named reason: the task needs something grok lacks, or it is the second reader and must sit on a different vendor than the first. Dispatching codex instead means pinning model and effort at the dispatch site, never leaving them to the host — a bare `codex exec` inherits `~/.codex/config.toml` and the transcript then reads as though the pin had been used (d-ah-20260806-007).
- Agent model policy: never use Fable models for agents.
- Delegate for breadth (fan-out search), not for judgments that should be grounded in primary sources. Do not conclude from a line snippet alone.
- Do not report a number you measured once. Re-derive it by a second route before it becomes evidence.
- Read a tool's config or state directory by named file, never by glob. Credential files sit beside ordinary config under the same dot-directory with ordinary names, and a glob prints them into the transcript. `leak-check` does not reach this: it guards what leaves in a commit, not what enters context. Treat an exposed credential as exfiltrated and rotate it.
