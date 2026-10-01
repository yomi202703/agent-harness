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

- `AGENTS.md` is the real file and `CLAUDE.md` is a symlink to it, which is the
  shape the other nine trees on this machine hold. Nothing checks the rule yet;
  the queue row that would is the one whose `done` is
  `test -f scripts/check_repo_doc_pair.py`. Name it that way, not by its
  position: it was written as `docs/TODO.jsonl` row 30 when the queue held
  exactly 30 rows, and the queue is appended by several sessions
  (d-ah-20261001-124002).
