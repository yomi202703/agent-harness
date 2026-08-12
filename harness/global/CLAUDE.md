# Global working preferences

## Language policy

- Model-facing docs (SKILL.md, reference/, agent definitions, executor prompts), governance ledgers, and commit messages are English.
- Forward-only: new docs and substantive rewrites only. Do not bulk-translate existing Japanese docs.

## Documentation governance

- Four roles: TODO = what is next, STATUS = where things stand and is rewritten each session, decisions = an append-only ledger of why, archive = frozen history. Rationale lives in decisions, never in TODO. Which form a repo is on is read off the repo: `harness/global/reference/doc-governance-detail.md`.

## Do it yourself

- Delegation default: grok, not claude. Wherever a spawn chooses its own harness — a shell-launched worker, any dispatch that names a CLI — default to grok, pin `grok-4.5`, and cap reasoning effort at `high` because grok rejects xhigh and max. Pick another runtime only for a named reason: the task needs something grok lacks, or it is the second reader and must sit on a different vendor than the first. Dispatching codex instead means pinning model and effort at the dispatch site, never leaving them to the host — a bare `codex exec` inherits `~/.codex/config.toml` and the transcript then reads as though the pin had been used.
- Agent model policy: never use Fable models for agents.
- Delegate for breadth (fan-out search), not for judgments that should be grounded in primary sources. Do not conclude from a line snippet alone.
- Do not report a number you measured once. Re-derive it by a second route before it becomes evidence.
- Read a tool's config or state directory by named file, never by glob. Credential files sit beside ordinary config under the same dot-directory with ordinary names, and a glob prints them into the transcript. `leak-check` does not reach this: it guards what leaves in a commit, not what enters context. Treat an exposed credential as exfiltrated and rotate it.

## Grok manual

- The manual is `harness/global/reference/grok-manual.md`; its §0 is a hot-path operator card and §4 is the wiring chapter. Read it before sizing a grok dispatch, before wiring one, and before diagnosing a run that looks like it failed. Every claim below is argued and measured there - take the detail from the manual, not from memory.
- Do not hand grok a task down a tier because it is grok. It leads a vendor-reported long-horizon benchmark, sits inside noise of the top on Terminal-Bench 2.1, and resolves a task for ~4x fewer output tokens than Opus 4.8. It does trail on SWE-Bench Pro, so claim token efficiency and terminal-shaped loops, not blanket long-horizon dominance. "Simple tasks only" is unsupported by any measurement; the one defensible caution is a single-shot hard reasoning problem with no execution loop.
- Never assert grok lacks a capability, and never assume a tool's arguments - enumerate its tools and read the contract instead. It draws, searches X, and schedules; the CLI's own docs describe 8 of its 32 tools, so absence from the docs is not absence from the CLI.
- Launch shape: `grok -p <prompt> -m grok-4.5 --effort high --json-schema <schema>`, with no `--permission-mode` flag - it silently cancels the work while still exiting 0. Read the answer from `structuredOutput`, never from `text`. Containment is `--deny`, not `--tools`: one unrecognized `--tools` token voids the whole allow-list on exit 0 with empty stderr and fails toward more permission, not less. Pass it at the dispatch site every time. This machine's `~/.grok/config.toml` puts every grok in always-approve whether or not the dispatch says so, and a deny rule committed to a repo is silently inert until the folder is trusted, for which 1.0.0 has no flag.
- A grok run that ended in a second or two with nothing to show is a permission cancel until proven otherwise, not a model failure: 728 of the 810 cancelled turns in this machine's history are that one caller-side cause. A run that stopped after one short turn is usually `--max-turns`. Check both before reading the transcript.
- Cost has a 200K cliff that doubles the rate on the whole request, so chunk to stay under it. This machine runs grok on a SuperGrok Heavy OAuth pool, so `total_cost_usd` is notional. Never make `--system-prompt-override` a default: it permanently destroys a prompt cache that carries ~88% of daily input tokens.
- A bare grok run reads this file. grok scans claude's directories by default, so on every run from any directory it loads `~/.claude/Claude.md` (this file, by symlink), one MCP server, 12 of its 14 hooks, and claude-sourced skills. Claude's 40 permission rules load too and no switch removes them, so a `deny` nobody at the dispatch site wrote can beat what the dispatch passes. Strip the rest per dispatch with `GROK_<CLAUDE|CURSOR>_<SKILLS|RULES|AGENTS|MCPS|HOOKS>_ENABLED=false`, and read what actually loaded with `grok inspect`, which costs no model call. grok is therefore equipped unless a dispatch stripped it: output missing house style is evidence about the dispatch shape, not about the model.
