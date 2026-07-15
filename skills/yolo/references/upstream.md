# Upstream baseline

This skill is derived from `obra/superpowers` Subagent-Driven Development.

- Repository: https://github.com/obra/superpowers
- Pinned commit: `d884ae04edebef577e82ff7c4e143debd0bbec99`
- Upstream skill: `skills/subagent-driven-development/`
- License: MIT; see `../LICENSE.superpowers`

The initial local version preserves the upstream execution and review loop.
Compatibility changes are intentionally small:

- rename the entry skill to `yolo`;
- use `.yolo/sdd/` for scratch state instead of `.superpowers/sdd/`;
- bundle the upstream worktree, TDD, task-review, final-review, and branch-finish
  references so the skill is self-contained;
- accept an already approved local grill/plan rather than requiring the
  upstream plan-writing skill;
- generate local Claude and Codex discovery metadata.

Do not treat later local behavior as an upstream guarantee. Compare changes
against this pinned commit when evolving the skill.
