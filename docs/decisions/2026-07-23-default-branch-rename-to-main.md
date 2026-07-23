# 2026-07-23 agent-harness: default branch renamed migrate-agent-skills to main

## Why

The repository's sole branch was `migrate-agent-skills` - a working branch name
that became the GitHub default by accident, not by choice. The mechanism is
recorded in `2026-07-16-transport-selection.md:58`: the repo was created locally
on that branch, all history accumulated on it, and when the four private repos
were pushed on 2026-07-16 it was the only branch, so GitHub made it the default.
The machine's `init.defaultBranch` was `main` throughout; the setting never had a
chance to apply because `git init` was not what produced the branch.

The rename was already queued as a P2 in TODO ("before the second machine clones
it [owner decides]"). The owner decided in this session, after asking why the
branch was not called main.

## What changed

- `git branch -m migrate-agent-skills main`, pushed with upstream tracking.
- GitHub default branch set to `main` (`gh api -X PATCH repos/... -f
  default_branch=main`), then the old remote branch deleted and `origin/HEAD`
  re-resolved to `origin/main`.
- Order matters and was followed: push the new branch, move the default, then
  delete the old one. Deleting a repository's default branch first is refused by
  GitHub, and doing it in the other order strands `origin/HEAD`.
- `docs/STATUS.md` names the branch `main`; the TODO item was removed rather than
  checked off.

Nothing in `scripts/` or the rendered surfaces referenced the branch name - the
grep found only docs. That is why the rename was mechanical rather than a
migration. Prior decisions entries that name `migrate-agent-skills` were left
untouched: the ledger is append-only, and they are accurate about their own date.

## Also this session

The 183 unpushed commits on the old branch, plus one `docs/TODO.md` edit
committed as `95c11b0`, were pushed before the rename. The stale remote branch
`fix-adopt-state-file-protected-path` was deleted after verifying with
`git merge-base --is-ancestor` that it was already contained in HEAD.

## Consequence for other clones

Any clone that still tracks `origin/migrate-agent-skills` will not follow this
automatically. It needs `git branch -m migrate-agent-skills main`, `git fetch
--prune origin`, and `git branch -u origin/main main`. Phase 5 of the transport
plan (verify clone on the second MacBook) has not run yet, so the expected count
of affected clones is zero - which is exactly why the TODO item said "before the
second machine clones it".
