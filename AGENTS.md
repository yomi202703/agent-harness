# agent-harness

This file records facts about this machine that no command in this tree can reproduce. Each rule with an enforcer belongs to that enforcer.

## This tree is the source of the global layer

Two symlinks outside the tree point into it, so an edit here changes what every
agent on this machine loads before it reads anything else:

- `~/.claude/CLAUDE.md` -> `harness/global/CLAUDE.md` (relative link)
- `~/.codex/AGENTS.md` -> `harness/generated/AGENTS.md` (absolute link)

`harness/generated/AGENTS.md` is rendered from `harness/global/CLAUDE.md`, not
hand-written; `scripts/render_harness.py --check` is the gate that keeps it
current. Editing the generated file directly is the mistake its first line warns
against.

## This file and its pair

- `AGENTS.md` is the real file and `CLAUDE.md` is a symlink to it, which is the
  shape every other tree on this machine that holds the pair holds too.
  `scripts/check_repo_doc_pair.py` checks this tree on the route, and checks any
  other with `--roots`; a tree holding neither file is not in violation.
