# agent-harness

Facts about this machine that no command in this tree can reproduce.

## This tree is the source of the global layer

Two symlinks outside the tree point into it, so an edit here changes what every
agent on this machine loads before it reads anything else:

- `~/.claude/CLAUDE.md` -> `harness/global/CLAUDE.md` (relative link) (d-ah-20261001-023457)
- `~/.codex/AGENTS.md` -> `harness/generated/AGENTS.md` (absolute link) (d-ah-20261001-023457)

`harness/generated/AGENTS.md` is rendered from `harness/global/CLAUDE.md`, not
hand-written; `scripts/render_harness.py --check` is the gate that keeps it
current. Editing the generated file directly is the mistake its first line warns
against.

## This file and its pair

`AGENTS.md` is the real file and `CLAUDE.md` is a symlink to it, which is the
shape the other nine trees on this machine hold. Nothing checks the rule yet:
`docs/TODO.jsonl` row 30 carries the check that would.
