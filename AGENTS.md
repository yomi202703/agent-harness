# agent-harness

Facts about this machine that no command in this tree can reproduce, and the first principle below. That is the whole scope: a rule with an enforcer belongs to the enforcer, not here (d-ah-20260807-003, d-ah-20261109-030817).

## First principle

Do not design for exceptional cases. A Spec, a tool or a check handles the normal path only; an unusual combination is left undecided and unhandled, not refused (d-ah-20261109-030817).

## This tree is the source of the global layer

Two symlinks outside the tree point into it, so an edit here changes what every
agent on this machine loads before it reads anything else:

- `~/.claude/CLAUDE.md` -> `harness/global/CLAUDE.md` (relative link) (d-ah-20261001-023457)
- `~/.codex/AGENTS.md` -> `harness/generated/AGENTS.md` (absolute link) (d-ah-20261001-023457)

`harness/generated/AGENTS.md` is rendered from `harness/global/CLAUDE.md`, not
hand-written; `scripts/render_harness.py --check` is the gate that keeps it
current. Editing the generated file directly is the mistake its first line warns
against (d-ah-20261001-023457).

## This file and its pair

- `AGENTS.md` is the real file and `CLAUDE.md` is a symlink to it, which is the
  shape every other tree on this machine that holds the pair holds too.
  `scripts/check_repo_doc_pair.py` checks this tree on the route, and checks any
  other with `--roots`; a tree holding neither file is not in violation
  (d-ah-20261001-124002, d-ah-20261001-231846).
