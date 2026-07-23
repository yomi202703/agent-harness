# 2026-07-23 Global git hook dispatcher for leak-check

## What happened

While committing in `lab_akatsuki_pipeline`, every commit and the push printed
`leak-check: leak_scan.sh 不在 ── skip`. The repo's `.git/hooks/pre-commit` and
`pre-push` were copies taken before 2026-07-21, when leak-check was still part of
rika-chan. They searched only `skills/rika-chan/reference/leak_scan.sh` and
`$HOME/.claude/skills/rika-chan/reference/leak_scan.sh`. leak-check has since
moved to its own skill, and `rika-chan/reference/` no longer contains the
scanner, so neither candidate resolved.

The old copies treated "scanner not found" as `exit 0`. The gate was therefore
not merely stale, it was open: the three commits and the push made that day went
through with no scan at all. No leak resulted, because the scan was run by hand
before each commit, but that was luck rather than mechanism.

This is the second instance of the same failure. `scripts/git-hooks/` in this
repo carries comments describing the identical break, which is why its copies had
already been changed to fail closed.

## Why a dispatcher

Per-repo copies of a hook do not follow the source when it moves. That is the
defect, and copying the corrected hook into each repo again would only reset the
clock on the next move.

A global `core.hooksPath` fixes the drift but introduces a worse property: it is
exclusive. Once set, git stops reading each repo's own `.git/hooks` entirely, so
any repo that arrives with its own hooks (husky, pre-commit framework, lefthook)
has them silently disabled the moment it is cloned. No such repo exists locally
today, which makes this a future hazard rather than a present break.

Adopted: a global `core.hooksPath` pointing at `scripts/git-hooks-global/`, whose
hooks run the machine-wide leak-check gate and then chain to the repo's own
`.git/hooks/<name>` if one is executable. Single source of truth for the gate,
and per-repo hooks still run.

Three properties the scripts depend on, each verified rather than assumed:

- A repo-local `core.hooksPath` overrides the global one. `agent-harness` keeps
  its own `scripts/git-hooks` and its render-staleness gate untouched.
- `git rev-parse --git-path hooks` resolves to `core.hooksPath` when one is set,
  so a dispatcher that used it to find the repo hook would re-invoke itself
  forever. The scripts use `--git-dir` and append `/hooks`.
- `pre-push` receives its ref list on stdin, which can be consumed only once. The
  dispatcher buffers it and replays it to both the gate and the chained hook.

## Verification

Six cases in a throwaway repo wired to the dispatcher: clean commit passes and
the repo-local hook runs; a planted non-placeholder AWS key blocks the commit and
the repo-local hook does not run; a repo-local hook returning non-zero blocks the
commit; a clean push passes and the repo-local pre-push receives the ref; a push
carrying a secret is blocked and the remote ref does not advance; and an
unreachable scanner (`HOME` pointed elsewhere) exits 1 rather than 0.

One earlier probe appeared to show the gate passing a planted key. The probe was
invalid: it used `AKIAIOSFODNN7EXAMPLE`, the AWS documentation example key, and
`leak_scan.sh` deliberately suppresses values matching `example|dummy|sample|...`
as placeholders. Re-run with a non-placeholder key, the gate blocked correctly.

## Follow-through

- The redundant leak-check copies in `lab_akatsuki_pipeline/.git/hooks` and
  `ivy/.git/hooks` were deleted. They would otherwise double-scan, and they are
  the exact artifact this change exists to stop producing.
- Wiring is a machine-level git config, not a rendered surface, so it is not yet
  covered by `harnessctl install`. A fresh machine needs the one-line
  `git config --global core.hooksPath ...` by hand. Folding it into install is
  worth doing and is left as a TODO rather than done here.
- Revert with `git config --global --unset core.hooksPath`.
