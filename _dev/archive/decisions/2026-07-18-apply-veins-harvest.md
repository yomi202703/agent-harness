# 2026-07-18 Apply the veins harvest to the owner's own environment

Source: veins ingested 10 AI dev-tool / agent-design videos (curation-page acceptance run, same
day) and surfaced transplantable design mechanisms. The owner picked four to apply. grill:
`_dev/archive/grill/apply-veins-harvest.md`; plan: `_dev/plan/apply-veins-harvest.md`.

Investigation first sorted the four by whether they were real for this setup:

- (3) thin CLAUDE.md = the one with real headroom. The global CLAUDE.md
  (harness/global/CLAUDE.md, symlinked to ~/.claude/CLAUDE.md) was 1950 words injected into every
  session of every repo; the project agent-harness/CLAUDE.md (25 words) and AGENTS.md (321) are
  already thin. The ETH Zurich finding (over-detailed CLAUDE.md degrades output, +20% cost) targets
  this one file.
- (4) worktree disposable sandbox = mostly already present: orchestrate uses native worktree
  isolation for conflicting writers, and native worktrees auto-clean if unchanged. Only the
  disposal discipline ("throw away the worktree, not the branch, when an approach goes wrong") was
  unstated.
- (1) model-arbitrated-permissions = largely already present: orchestrate's fresh reviewer returns
  APPROVED/REJECTED/NEEDS_DECISION and yolo runs on "git-revertable = decide yourself". Claude
  Code's auto mode itself is a built-in setting, not something the owner authors.
- (2) context prepay = a genuinely new mechanism (generate a diagram once, preload it), different
  in kind from the other three (doc/principle edits). Split to its own grill.

Decisions (owner picked all three recommendations):

- Q1 = progressive-disclosure restructure of the global CLAUDE.md. The ETH finding's real content
  is "move the conditionally-needed detail out of the always-injected core", not "make it short".
  Kept in the core: output style, language policy, four-role doc governance, session start, and
  do-it-yourself (with the model-pin rule). Moved to `harness/global/reference/` (read when the
  topic is in play, pointed to by one line each): handoff pickup, ivy view layer + maintenance-skill
  dispatch, writing prompts for LLM executors, parallel sessions on ~/.claude, and the optional
  doc-governance roles (bugs/sources) + decisions-split + "won't do" detail. Result: 1950 -> 885
  words in the always-injected core, doctrine preserved verbatim in five reference files (grep-
  verified recoverable). The symlink means ~/.claude/CLAUDE.md reflects it immediately.
- Q2 = model-arbitrated-permissions is documented as a principle, not built (it already exists).
  Added one line to the global "Do it yourself": approval judgment belongs to a context-reading
  model, naming orchestrate's fresh-reviewer verdict and yolo's git-revertable rule as its two
  existing expressions. Homed in global (cross-cutting, names both skills) rather than duplicated
  into each skill.
- Q4 (decided in grill, not a fork) = one line into orchestrate's worktree bullet: treat a worktree
  as a disposable sandbox, discard it (not the branch) when a worker's approach goes wrong.
- Q3 = context prepay deferred to its own grill (new mechanism, needs its own design: generation
  unit, generator, storage, injection). Added to docs/TODO.md Deferred.

Verification: `harnessctl.py audit` reports claude/global and codex/global as ok-link (the restructure
did not break the surface); the pre-existing drifts (codex/hooks, settings-hooks, zeitgeist agents,
mcp) are unrelated and out of scope. Word count and grep-recoverability of every moved section
confirmed.

Reversibility: all edits are git-tracked docs; the pre-edit global CLAUDE.md is backed up in the
session scratchpad. No behavior code changed.
