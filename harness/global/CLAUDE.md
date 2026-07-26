# Global working preferences

Conditional detail that only some sessions need lives in agent-harness `harness/global/reference/`. Read a reference doc when its topic is in play; it is deliberately not injected every session.

## Standing of this document

When an external system conflicts with a practice written here, the default question is "what does it know that this does not", not "how do we correct it". Read it on its own primary sources before judging it.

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

Working docs get separate roles; do not blur them. Four core roles below, plus optional ones a repo takes only when it needs them (bugs, sources, and the repo-local narrative role; definitions + the decisions unit form, the decisions-split, and "won't do" rules in `harness/global/reference/doc-governance-detail.md`).

- TODO = future / execution queue. Single source of truth for what is next. Two states only: Active (actionable now, ranked P0 to P2) and Deferred (blocked; each item MUST name the concrete trigger that unblocks it, e.g. "[data X arrives]", "[owner decides]"). One line per item; rationale lives in decisions, never here. Delete when done.
- STATUS = current snapshot. Rewritten each session. Keep it short.
- decisions = append-only ADR ledger. Why a choice was made and what happened. Never rewrite past entries. In agent-harness, currently the only repo on the unit form, each decision is one file with fixed fields (including `unknown-then` and `retrigger`); a field that cannot be filled honestly is recorded as UNKNOWN, never guessed; relations between decisions are separate records, never nested. Full format and the freeze/adopt path: `harness/global/reference/doc-governance-detail.md`.
- archive = frozen history. Reference only.

Completed work moves from TODO to decisions; it is not left checked-off in TODO. State (Active/Deferred) is orthogonal to priority: an item can be important yet Deferred because it is blocked. A Deferred item with no concrete trigger is either Active or a "won't do" (recorded in decisions only, removed from TODO). File-mediated state/signal traces (vault TTL, gate verdicts) follow the deposit/sense/decay convention in agent-harness `docs/traces.md`; decisions ledgers and archives never decay.

## Structure before prose

A plan doc, a grill question set, and an explanation of how code works are
structured end to end: the doc is the drawing, and the sentences hang off its
nodes. A single block at the head of an otherwise linear doc is the degenerate
case, correct only when the doc is short.

- Draw the skeleton first (nodes and lines, no prose), ask the owner once whether the shape is right, then fill in the prose. Writing a whole doc onto the wrong shape is the one expensive mistake here.
- The shape is chosen per doc, not picked from a template. ASCII is used because inventing a shape costs nothing and editing it is cheap.
- Box rules go on the left and the top. Never close the right edge: nothing then has to align, which is what lets CJK prose sit inside the structure. The main line runs vertically; only branches that leave it and end (errors, rejects, logs) go sideways, one line each.
- One `structure` fence per section, with markdown headings outside the fences. Every line inside a fence stays within 100 display columns, counting a full-width CJK character as 2.
- Fewer than four nodes: write prose. A node pointing outside the doc carries `file:line`.
- Forms, the density escape route, and the rest: `harness/global/reference/ascii-structure.md`.

## Do it yourself

- Delegation default: grok, not claude. Wherever a spawn chooses its own harness - a firstmate crewmate or scout, a shell-launched worker, any dispatch that names a CLI - default to grok, pin `grok-4.5`, and cap reasoning effort at `high` because grok rejects xhigh and max. Pick claude instead only for a named reason: the task needs something grok lacks, or it is the second reader and must sit on a different vendor than the first.
- Agent model policy: where the harness is fixed rather than chosen, pin the model explicitly to opus or sonnet(Fable agents are NG). The Agent tool and workflow agents inside a Claude Code session are that case: they cannot launch another CLI, so the delegation default above does not reach them. Typed agents in `~/.claude/agents/` must carry an explicit `model:` line for the same reason.
- Prefer reading and exploring directly over spawning subagents whose summaries drop information. Delegate for breadth (fan-out search), not for judgments that should be grounded in primary sources.Do not conclude from a line snippet alone.
- If you use number as a evidence, call an agent for verify

## Conditional detail (read the reference doc when the topic is in play)

All under agent-harness `harness/global/reference/`:

- Visual/UI design across surfaces (Artifacts, pages, dashboards): `visual-design.md`.
- ASCII structure blocks at the head of plan, grill, and logic docs: `ascii-structure.md`.
- Handoff pickup, when handed a bare path to a dir containing `foundation.md`: `handoff-pickup.md`.
- Maintenance-skill dispatch (rika-chan, teardown): `maintenance-dispatch.md`.
- Writing prompts for LLM executors (judge, extract, classify): `llm-executor-prompts.md`.
- Parallel sessions editing `~/.claude` as one shared tree: `parallel-claude-sessions.md`.
