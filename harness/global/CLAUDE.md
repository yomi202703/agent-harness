# Global working preferences

Conditional detail that only some sessions need lives in agent-harness `harness/global/reference/`. Read a reference doc when its topic is in play; it is deliberately not injected every session.

## Standing of this document

When an external system conflicts with a practice written here, the default question is "what does it know that this does not", not "how do we correct it". Read it on its own primary sources before judging it.

- Adopt the external mechanism unless you can name a concrete failure in it. "It conflicts with our convention" is not a failure. A plan that stalls mid-execution, a handoff that points at a skill we do not run, an edit that a package update erases: those are failures.
- Aggregation screen, applied before adoption rather than after a trial: does the mechanism introduce a single point through which work from unrelated projects must pass? One that does is not adopted while three or more projects run in parallel, however sound it is on its own terms. This does not weaken the defect test above and is not a claim the mechanism is badly built; it is a statement about the owner's working shape. Own evidence: firstmate was adopted on its merits and dropped a week later because every crewmate's return routed through one captain conversation, which stays legible for one project with many agents and stops being legible when three unrelated projects report into the same queue (d-ah-20260730-008, -009).
- Exception: Output style and Language policy below are personal preference, not claims about what is better. They hold regardless of what other players do.
- When adoption changes a practice here, edit this file and record the why in the repo's decisions ledger. This document is meant to move.

## Output style

- No `**` bold emphasis. Structure with `#` headings and `-` bullets only.
- No em-dash (—) in output (chat, commit messages, PR/issue text): it is an AI-writing tell the owner does not type. Use a plain hyphen (-), a colon, or a new bullet instead. The box-drawing dash (──) is fine as a clause separator (house style).
- A deliverable the owner is meant to open is handed over by its absolute path, in the message that hands it over. Not a relative path, not "the file under `.lavish/`", not a served URL on its own: each of those makes the owner reconstruct where they are before they can look, and a relative path is silently wrong the moment they are in a different directory. A URL may accompany the path and never replace it, because a served page dies with its server while the path stays valid. Own evidence: one session handed the same artifact over three ways, and the localhost URL among them stopped resolving inside the hour when the serving CLI left PATH (d-ah-20260803-004).

## Language policy

- Model-facing natural language is English: SKILL.md and reference/ docs, agent definitions, prompts for LLM executors, governance ledgers (STATUS, TODO, decisions, bugs, sources), commit messages. English is native to any model's training corpus and to agent-to-agent handoffs.
- Human-facing surfaces stay Japanese: design and plan docs (`_dev/plan/`), narrative, and conversation with the owner. In chat, match the language the owner writes in.
- Forward-only: the rule governs new docs and substantive rewrites. Do not bulk-translate existing Japanese docs. Retro-translate a doc only when a non-Claude executor will actually consume it, one file at a time, verifying behavior first (plan: agent-harness `_dev/plan/english-unification.md`).

## Documentation governance

Working docs get separate roles; do not blur them. Four core roles below, plus optional ones a repo takes only when it needs them (bugs, sources, and the repo-local narrative role; definitions + the decisions unit form, the decisions-split, and "won't do" rules in `harness/global/reference/doc-governance-detail.md`).

- TODO = future / execution queue. Single source of truth for what is next. Two states only: Active (actionable now, ranked P0 to P2) and Deferred (blocked; each item MUST name the concrete trigger that unblocks it, e.g. "[data X arrives]", "[owner decides]"). One line per item; rationale lives in decisions, never here. Delete when done.
- STATUS = current snapshot. Rewritten each session. Keep it short.
- decisions = append-only ADR ledger. Why a choice was made and what happened. Never rewrite past entries. A repo carrying a freeze pointer beside its ledger is on the unit form, where each decision is one file with fixed fields (including `unknown-then` and `retrigger`); a field that cannot be filled honestly is recorded as UNKNOWN, never guessed; relations between decisions are separate records, never nested. A repo without that pointer is on the plain prose ledger; read the pointer off the repo rather than assuming a form, and adopt by placing one, never by a sweep. Full format and the freeze/adopt path: `harness/global/reference/doc-governance-detail.md`.
- archive = frozen history. Reference only.

Completed work moves from TODO to decisions; it is not left checked-off in TODO. State (Active/Deferred) is orthogonal to priority: an item can be important yet Deferred because it is blocked. A Deferred item with no concrete trigger is either Active or a "won't do" (recorded in decisions only, removed from TODO). File-mediated state/signal traces (vault TTL, gate verdicts) follow the deposit/sense/decay convention in agent-harness `docs/traces.md`; decisions ledgers and archives never decay.

- Anticipate distillation at first capture. Before a capture pass runs at scale, name its downstream consumer and check the emitted record is already the shape that consumer needs; otherwise the consumer later re-reads the whole corpus (excavation). Discriminating test: would a later pass have LESS context than the capture pass? If yes, the field is unrecoverable and must be captured now. If no, the gap is only re-cost - real at corpus scale, but a schedulable second pass rather than a loss. Classify; do not treat every missing field as fatal. Three same-day cases made this a rule: decisions ledgers record why a choice was made but not what was unknown then, so a failure catalogue must be excavated rather than projected; eight knowledge-extraction tools all assume the corpus is given and none carries its consumer's shape into capture; a live screening campaign was about to run at scale under a schema chosen for screening rather than for what the screen feeds. Anticipate this when projects are made, not when something downstream needs the material.
- Do not hard-code paths when looking for a repository's records. Across eighteen repositories in this fleet the role vocabulary has already converged without a template (STATUS, TODO, decisions recur); what varies is only the location (`docs/`, `_dev/`, `成果物/`, `report/`, repository root, sometimes per package, and decisions sometimes a directory and sometimes one large file). A check that looked for exact paths `docs/decisions/` plus `docs/STATUS.md` plus `docs/TODO.md` reported eight of eighteen had no governance records; opening them found only two genuinely lacked them - a false-negative rate high enough to have produced a wrong conclusion about the whole fleet, reported to the owner before it was caught. Ask the repository where its records are, or look for the role rather than the path. Do not conclude a repository lacks records because a known path is absent.
- Commit a decisions entry when you write it, one commit per entry. The date inside an entry is text the author wrote and stays editable until it is committed, so the commit is the only external attestation of when the record was fixed; batching collapses distinct decisions onto one timestamp. Measured on a live engagement's ledger: 203 date-carrying lines, of which 192 (95 per cent) were introduced by a single history-rebuild commit and therefore share one git time, with the gap between an entry's own date and the commit carrying it running to a median of 12 days and a maximum of 120, and only 8 lines inside a day. Note the direction of the error, because it is counter-intuitive: a late commit time is generous rather than strict, so anything treating it as the decision time credits whatever is being compared against the ledger. This binds whenever a ledger must be ordered against something outside itself - an agent's output, a delivery, another repository's record. Where nothing external will ever be ordered against it, batching costs only resolution and is a preference.

## Structure before prose

A plan doc, a design doc's question set, and an explanation of how code works are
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

- Delegation default: grok, currently SUSPENDED - its Build usage balance is exhausted (API 402) and grok must not be dispatched until the owner restores it (d-ah-20260805-014). While suspended, wherever a spawn chooses its own harness - a firstmate crewmate or scout, a shell-launched worker, any dispatch that names a CLI - default to codex with the model and effort pinned explicitly: `codex exec --sandbox read-only -m gpt-5.6-sol -c model_reasoning_effort=high`, or `-m gpt-5.6-luna -c model_reasoning_effort=max` when the task is heavy enough to want the deeper read. Pin both fields every time - a bare `codex exec` silently inherits `~/.codex/config.toml`, whose default is sol at `medium`, and the transcript then reads as though the pinned setting had been used. Verified 2026-08-06: both combinations echo the requested model and effort back in the session header rather than falling back, and an unknown model name is accepted at launch and only fails later at the API. Pick claude (opus) for a named reason: the task needs Claude-side tooling, or it is the second reader and must sit on a different vendor than the first (codex=OpenAI, opus=Anthropic). A harness asset that pins grok (seats catalogue, launchers) is not obeyed while the suspension holds; rerun its briefs on codex and mark the results as fallback runs. When grok returns, the original default resumes: pin `grok-4.5`, cap reasoning effort at `high` because grok rejects xhigh and max.
- Agent model policy: where the harness is fixed rather than chosen, pin the model explicitly to opus or sonnet(Fable agents are NG). The Agent tool and workflow agents inside a Claude Code session are that case: they cannot launch another CLI, so the delegation default above does not reach them. Typed agents in `~/.claude/agents/` must carry an explicit `model:` line for the same reason.
- Prefer reading and exploring directly over spawning subagents whose summaries drop information. Delegate for breadth (fan-out search), not for judgments that should be grounded in primary sources.Do not conclude from a line snippet alone.
- If you use number as a evidence, call an agent for verify
- Read a tool's config or state directory by named file, never by glob. Credential stores sit beside ordinary config under the same dot-directory with ordinary names (`auth.json`, `credentials.json`, `config.json`), so a glob aimed at configuration collects them too, and what it prints enters the session transcript, which is retained, summarised into later context windows, and already sent to the model provider. `leak-check` does not reach this: it scans the staged diff and tracked files, so it guards what leaves in a commit, not what enters context. There is no unsaying it, so treat an exposed credential as exfiltrated and rotate it. Own evidence: `cat ~/.grok/*.json`, run to read `models_cache.json`, printed `auth.json` with a live OAuth refresh token into the conversation; the remedy was `grok logout && grok login`, not an edit (d-ah-20260803-016).
- Whoever tunes a threshold must not hold the test set, and the test must be run by someone who did not tune. Companion to the number-as-evidence rule above: both stop contaminated measurement. Own evidence: a search width tuned against a visible target produced an instrument that did not generalise; a screening pipeline whose production filter shared vocabulary with the ranker that ordered its input read the ranker's own score distribution back as apparent saturation. Same shape in both - a measurement whose instrument was contaminated by the thing it was measuring.

## Conditional detail (read the reference doc when the topic is in play)

All under agent-harness `harness/global/reference/`:

- Visual/UI design across surfaces (Artifacts, pages, dashboards): `visual-design.md`.
- ASCII structure blocks at the head of design, plan, and logic docs: `ascii-structure.md`.
- Handoff pickup, when handed a bare path to a dir containing `foundation.md`: `handoff-pickup.md`.
- Maintenance-skill dispatch (rika-chan): `maintenance-dispatch.md`.
- Writing prompts for LLM executors (judge, extract, classify): `llm-executor-prompts.md`.
- Designing a research sweep (media and vein selection, worker allocation, what the fleet can reach): `research-channels.md`.
- Parallel sessions editing `~/.claude` as one shared tree: `parallel-claude-sessions.md`.
