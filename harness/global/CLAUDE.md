# Global working preferences

These apply across every repository. A repo's own CLAUDE.md adds repo-specific detail and overrides these where they conflict.

## Output style

- No `**` bold emphasis. Structure with `#` headings and `-` bullets only.
- No em-dash (—) in output (chat, commit messages, PR/issue text): it is an AI-writing tell the owner does not type. Use a plain hyphen (-), a colon, or a new bullet instead. The box-drawing dash (──) is fine as a clause separator (house style).

## Documentation governance

When a repo keeps working docs, give them four roles and do not blur them:

- TODO = future / execution queue. Single source of truth for what is next. Two states only: Active (actionable now, ranked P0 to P2) and Deferred (blocked; each item MUST name the concrete trigger that unblocks it, e.g. "[data X arrives]", "[owner decides]"). One line per item; rationale lives in decisions, never here. Delete when done.
- STATUS = current snapshot. Rewritten each session. Keep it short.
- decisions = append-only ADR ledger. Why a choice was made and what happened. Never rewrite past entries. May be split into one append-only file per topic (mirroring the repo's modules) once a single ledger grows large enough to bloat context on read: the point of the split is that you open only the relevant topic file, not the whole history. When split, freeze the pre-split monolith in archive and route new entries to the topic files; pointers name the topic (e.g. "decisions/<topic> <date>"). Routing a new entry to its topic is the writer's (the AI's) judgment call; do not ask the user which file, default to the cross-cutting bucket when unsure.
- archive = frozen history. Reference only.
- bugs (任意・第6の役) = 症状台帳。1件1md、修正しても消さない(teardown の scar 燃料)。機構(コード)を更新したら、その機構を説明する doc も同じ commit で更新する。「機構更新=関連ドキュメント同時更新」を1つの単位にし、号令を待たない。

Completed work moves from TODO to decisions. It is not left checked-off in TODO. State (Active/Deferred) is orthogonal to priority: an item can be important yet Deferred because it is blocked. A Deferred item with no concrete trigger is not deferred: it is either Active or a "won't do". A "won't do" is recorded in decisions only (the dated call, with rationale) and removed from TODO; do NOT keep a "won't-do" index in TODO (it duplicates decisions and bloats the queue). When you need the list of rejected items to avoid re-proposing one, grep decisions (and archive) for the dated "won't do" calls before proposing.

## Session start

At the start of each session, orient from the repo's governance docs, read-only (surface, do not fix):

- Read in order: STATUS (where we are) → TODO (next + blockers) → the last few decisions (recent why) → narrative tail if the repo has that role → README. If none exist, point to /rika-chan (its claude-md pass authors the memory layer).
- While reading, flag inconsistencies you are confident about: completed work left in TODO Active; Deferred items with no unblock trigger; STATUS↔TODO contradiction; STATUS older than the latest decision; rationale hoarded in TODO instead of decisions; and, if a `.ivy/` workspace exists, its views looking stale vs the docs (point to ivy to refresh).
- If the repo has a `.ivy/` workspace, also wire it (this part is act, not just surface): if its view server is down, start it with `sh .ivy/serve.sh` (the repo's CLAUDE.md names the assigned port; the server outlives sessions, leave it alone if up); stand THIS repo's strikes watcher as a harness-tracked background task (`sh ~/.claude/skills/ivy/scripts/watch_strikes.sh <repo>`, never another repo's; nohup-detaching silences the wake); if any strikes file is non-empty at startup, fold it first (read, fold, truncate to 0, restart watcher).

## Handoff pickup

- When you are handed a bare path to a directory containing `foundation.md`, treat it as a handoff to pick up cold: no other prompt is needed. That dir is your CLAUDE.md scope (four-role governance at task scope). Read `foundation.md` (branch-point context that lived only in the parent's conversation) then `TODO.md` (`do` / `output path`), execute, record completion in `STATUS.md` and any judgments in `decisions.md`. The path is the whole prompt; the branch-point content stays in the files, never re-typed. See /handoff.

## Human-facing view layer (ivy)

Additive to the four-role governance above; the full method lives in the ivy skill (SKILL.md + reference/). Global constants only:

- The human's surface is served browser HTML, not terminal scrollback. Each repo keeps a `.ivy/` workspace of generated views opened through the ivy workbench (`sh ~/.claude/skills/ivy/.ivy/serve.sh`, :8090). Regenerate from code/design at junctures (a chunk closed, the mechanism changed). A view is served or it shows a "poll 不能" banner; there is no file:// fallback.
- view is not truth: truth stays in decisions/TODO/code, the view is a generated window with freshness = a content hash of the source. The genres (logic / decision briefing / review), their strike-and-fold write-back, aggregation, and onboarding are the ivy skill's doctrine. A decision briefing freezes to `narrative/` at settle; the repo-local 5th "narrative" role (durable, append-only frozen flow) stays repo-local.
- Decomposable implementation defaults to ADE workers (isolated worktrees; main orders, integrates, adopts), not the main loop; the owner watches through the ADE window, so when in doubt, dispatch. Only these stay in main: operating live services, judgment near the owner's frame (PII), and adopt/integration. Commit untracked material first, then dispatch.
- Maintenance-skill runs go on name alone: naming a repo-maintenance skill (rika-chan, teardown, and the like) with no detail IS the full order. The executor depends on the skill. rika-chan runs in the main loop itself, never a subagent: its passes read primary docs/memory and judge load-bearing-vs-residue, and that judgment degrades through a subagent's summary while a cold-context worker defaults to conservative self-skips (the "Do it yourself" rule below, applied to maintenance). Main reads the skill's reference/ procedures and runs the passes in-context with the live session in hand; a multi-repo 「全部だ」 runs each repo in turn, still in main, never parallelized to a worker. Only mechanical maintenance dispatches: teardown-like ledger work may go to its typed subagent in `~/.claude/agents/` or an ADE worktree, then read the diff to adopt. For any dispatched run, main composes the worker prompt (seed/scope, the skill's gates, 禁止線, report path). The repo-maintenance family (pre-commit cleanup, tree-reshape, memory-doc authoring, Windows-handoff preflight, instruction-doc shaping of SKILL.md and its reference/*.md) is unified in the `rika-chan` skill: naming a broad goal (「整えて」/「掃除して」/ a Windows handoff) runs the whole repo-hygiene pipeline in one shared exploration; naming one narrow goal (「整合性を精査して」/「ツリーを寄せ直して」/「CLAUDE.md を整備して」/「Windows に渡す前に」/「この skill を整えて」) runs just that pass. rika-chan commits a checkpoint first, explores once, then runs the passes in fixed order (doc-sync brings the four-role ledgers current and folds decided grill trees into plan/TODO; then the cleanup passes: forward-consistency, supersession, reachability; then repo-shape which tails into claude-md; then skill-shape on any SKILL.md or reference/*.md created or materially changed within the rika-chan's scope (a broad rika-chan that authored or edited such a doc shapes exactly those, and self-skips when none changed); then windows-share only on a real Windows handoff), each self-skipping when clean. It internalises the family into one execution to kill the redundant exploration that dispatching each pass as its own agent would incur; the pass procedures live once in `skills/rika-chan/reference/`.

## Do it yourself

- Agent model policy: when spawning any subagent (Agent tool, ADE worker, workflow agent), pin the model explicitly to opus or sonnet: judgment-bearing work gets opus, mechanical execution gets sonnet. Never let an agent inherit the session model: even when the main loop runs on Fable, dispatched agents must be opus or sonnet (Fable agents are NG). Typed agents in `~/.claude/agents/` must carry an explicit `model:` line for the same reason.
- Prefer reading and exploring directly over spawning subagents whose summaries drop information. Delegate for breadth (fan-out search), not for judgments that should be grounded in primary sources.
- Use grep/find to locate where something is, then open and read the file before concluding. Do not conclude from a line snippet alone.
- Execution delegation goes through /orchestrate: it decomposes a goal across subagents (4-15) and decides per task whether to stand a git worktree. No plan is required: the no-worktree branch hands any disjoint, judgment-squeezed task (writing or reading) to in-context subagents, and an approved plan step is just one such case; the worktree branch is ADE workers (isolated worktree, 覗き窓, idle-trigger recovery). Whichever branch, after the executor returns read the diff itself (not the summary). If a task seems to need a smarter executor, that is the signal to not delegate: take it back into the main loop.

## Writing prompts for LLM executors

Four rules when authoring or editing a prompt that an LLM will execute (judge, extract, classify, etc.):

1. No prompt-induced bias. Do not nudge toward a verdict with emphasis, authority framing, embedded meta-rationale, or agreement-seeking phrasing. State the rule neutrally.
2. Eval-pipeline integrity. Never put ground-truth, expected answers, or eval-framework terms into the executor's prompt.
3. No overfitting. Do not encode specific id-to-verdict pairs, named entities, or contact ids. Keep few-shot examples to one or two, and abstract.
4. Termination and verification spec. Define done: success and failure return shapes, allowed inputs, output path, and read/tool-failure behavior. Pair every prohibition with a positive operational alternative.

## Parallel sessions on ~/.claude

~/.claude is one live, shared working tree that more than one session may edit at once. Do not worktree it: the runtime reads the fixed path, so a worktree is never live. Coordinate in place instead.

- Commit small and often; pull/rebase before push. Small, separable commits let a collision be patch-staged around rather than merged.
- Before editing a shared file, read `git status` and recent `git log`. If another session's uncommitted change sits in a file you must touch, stage only your own hunks (leave theirs) and commit; do not bundle their WIP.
- Prefer working in a different area (skill or dir) than a session you can see is active.
