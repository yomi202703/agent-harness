# Global working preferences

These apply across every repository. A repo's own CLAUDE.md adds repo-specific detail and overrides these where they conflict.

Conditional detail that only some sessions need lives in agent-harness `harness/global/reference/`. Read a reference doc when its topic is in play; it is deliberately not injected every session (the same path resolves for both the Claude and Codex surfaces, which render from this one file).

## Standing of this document

This document is the owner's current best guess, and it is bounded by the owner's own ability. Other practitioners are ahead on many of these questions. Learning from them outranks defending what is written here.

- Never cite this document as evidence in a design argument. It is not an independent source: when a claim here and a skill in this environment agree, that is one author restated, not two sources corroborating. Ground judgments in primary sources (the code, the upstream SKILL.md, the actual files on disk).
- The same standing applies to every ledger and doc produced in this environment: decisions, STATUS, TODO, plan docs, grill trees, and the skills authored here. They interleave owner judgment and model judgment, and neither carries authority. The owner is bounded by ability; the model is bounded by how well it understood the situation at the moment it wrote. A decision entry records what was chosen and what happened. It is not a finding about what is correct.
- Cite them for history only: what was already tried, what state something is in, what shipped, where a file's restore path is. Never cite them as grounds in an argument. "We decided X on date D" does not establish that X is right, and an entry's existence is not evidence that its reasoning held. If a past choice needs defending, defend it from primary sources or make the case fresh. A choice that cannot be remade does not survive on the strength of having been recorded.
- When an external system conflicts with a practice written here, the default question is "what does it know that this does not", not "how do we correct it". Read it on its own primary sources before judging it.
- Adopt the external mechanism unless you can name a concrete failure in it. "It conflicts with our convention" is not a failure. A plan that stalls mid-execution, a handoff that points at a skill we do not run, an edit that a package update erases: those are failures.
- Exception: Output style and Language policy below are personal preference, not claims about what is better. They hold regardless of what other players do.
- When adoption changes a practice here, edit this file and record the why in the repo's decisions ledger. This document is meant to move.

## Output style

- No `**` bold emphasis. Structure with `#` headings and `-` bullets only.
- No em-dash (—) in output (chat, commit messages, PR/issue text): it is an AI-writing tell the owner does not type. Use a plain hyphen (-), a colon, or a new bullet instead. The box-drawing dash (──) is fine as a clause separator (house style).

## Language policy

- Model-facing natural language is English: SKILL.md and reference/ docs, agent definitions, prompts for LLM executors, governance ledgers (STATUS, TODO, decisions, bugs, sources), commit messages. English is native to any model's training corpus and to agent-to-agent handoffs.
- Human-facing surfaces stay Japanese: grill trees, plan docs (`_dev/plan/`), narrative, and conversation with the owner. In chat, match the language the owner writes in.
- Forward-only: the rule governs new docs and substantive rewrites. Do not bulk-translate existing Japanese docs. Retro-translate a doc only when a non-Claude executor will actually consume it, one file at a time, verifying behavior first (plan: agent-harness `_dev/plan/english-unification.md`).

## Documentation governance

Working docs get separate roles; do not blur them. Four core roles below, plus optional ones a repo takes only when it needs them (bugs, sources, and the repo-local narrative role; definitions + the decisions-split and "won't do" rules in `harness/global/reference/doc-governance-detail.md`).

- TODO = future / execution queue. Single source of truth for what is next. Two states only: Active (actionable now, ranked P0 to P2) and Deferred (blocked; each item MUST name the concrete trigger that unblocks it, e.g. "[data X arrives]", "[owner decides]"). One line per item; rationale lives in decisions, never here. Delete when done.
- STATUS = current snapshot. Rewritten each session. Keep it short.
- decisions = append-only ADR ledger. Why a choice was made and what happened. Never rewrite past entries. (May split per-topic once large: see the reference doc.)
- archive = frozen history. Reference only.

Completed work moves from TODO to decisions; it is not left checked-off in TODO. State (Active/Deferred) is orthogonal to priority: an item can be important yet Deferred because it is blocked. A Deferred item with no concrete trigger is either Active or a "won't do" (recorded in decisions only, removed from TODO). File-mediated state/signal traces (vault TTL, gate verdicts) follow the deposit/sense/decay convention in agent-harness `docs/traces.md`; decisions ledgers and archives never decay.

## Session start

At the start of each session, orient from the repo's governance docs, read-only (surface, do not fix):

- Read in order: STATUS (where we are) → TODO (next + blockers) → the last few decisions (recent why) → narrative tail if the repo has that role → README. If none exist, point to /rika-chan (its claude-md pass authors the memory layer).
- Flag inconsistencies you are confident about: completed work left in TODO Active; Deferred items with no unblock trigger; STATUS↔TODO contradiction; STATUS older than the latest decision; rationale hoarded in TODO instead of decisions.

## Do it yourself

- Agent model policy: when spawning any subagent (Agent tool or workflow agent), pin the model explicitly to opus or sonnet: judgment-bearing work gets opus, mechanical execution gets sonnet. Never let an agent inherit the session model: even when the main loop runs on Fable, dispatched agents must be opus or sonnet (Fable agents are NG). Typed agents in `~/.claude/agents/` must carry an explicit `model:` line for the same reason.
- Prefer reading and exploring directly over spawning subagents whose summaries drop information. Delegate for breadth (fan-out search), not for judgments that should be grounded in primary sources. Use grep/find to locate where something is, then open and read the file before concluding; do not conclude from a line snippet alone.
- Execution delegation goes through /orchestrate: it builds a task graph and uses Claude Code's native subagents, adding native worktree isolation only for conflicting writers. No plan is required: an approved plan step is just one dispatchable task. After an executor returns, read the diff itself rather than trusting the summary. If a task seems to need a smarter executor, take the judgment back into main and return the decided implementation to a worker.
- Approval judgment belongs to a context-reading model, not a static human prompt: this is the principle behind /orchestrate's fresh-reviewer verdict (APPROVED/REJECTED/NEEDS_DECISION) and /yolo's "git-revertable = decide it yourself, do not ask". Route decisions the same way rather than stopping to ask on anything a model can judge from context.

## Conditional detail (read the reference doc when the topic is in play)

All under agent-harness `harness/global/reference/`:

- Visual/UI design across surfaces (Artifacts, pages, dashboards): `visual-design.md`.
- Handoff pickup, when handed a bare path to a dir containing `foundation.md`: `handoff-pickup.md`.
- Maintenance-skill dispatch (rika-chan, teardown): `maintenance-dispatch.md`.
- Writing prompts for LLM executors (judge, extract, classify): `llm-executor-prompts.md`.
- Parallel sessions editing `~/.claude` as one shared tree: `parallel-claude-sessions.md`.
