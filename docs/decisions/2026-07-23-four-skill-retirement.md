# 2026-07-23 four-skill retirement: claude-desktop, cn-search, webcheck, transplant

## What happened

Owner ruling during an unused-skill audit: 「その4ついらないわ」.

The audit measured explicit `/skill` invocations across the 10,121 records in
`~/.claude/history.jsonl` and cross-checked skill creation dates. These four
were the only skills added on 2026-07-15 (8 days earlier) with zero explicit
invocations and no output artifacts on disk. Skills added on or after 07-21 were
excluded as too new to judge; `matlab-editor` was excluded because
`/Applications/MATLAB_R2026a.app` is installed; `recall` was excluded because
four other skills depend on it; `leak-check` was excluded because it fires as an
installed git hook rather than by invocation.

Removed with `git rm -r`: `skills/claude-desktop`, `skills/cn-search`,
`skills/webcheck`, `skills/transplant`, plus their four `registry.toml` blocks.
Untracked leftovers went with them via `git clean -fdx` (a 16MB pyobjc venv
under claude-desktop, and the two `_dev` ledgers). Runtime symlinks under
`~/.claude/skills/` were removed by hand, matching the 07-23 retirement
precedent where `harnessctl install` could not be relied on mid-migration.

The empty `skills/study-problems/` directory was swept in the same pass. It held
no files and was never registered.

Live references rewired in the same commit:

- `README.md`: cmux/ghostty config are no longer described as carried by
  transplant, only as unmanaged by `harnessctl`.
- `WINDOWS.md`: the claude-desktop "does not run on Windows" bullet is dropped;
  the Tabby-on-Windows mapping table now points at this entry instead of the
  deleted `skills/transplant/reference/windows.md`.
- `self-model/references/surfaces.md`: the Claude Desktop section no longer
  instructs the agent to use a capability that does not exist.

Frozen `_dev/archive/` grill trees and prior `docs/decisions/` entries keep
their mentions as history, per the append-only convention.

Gitignored `_dev/decisions.md` ledgers for cn-search and transplant moved to
`docs/archive/skill-retirement-2026-07/{cn-search,transplant}/`, following the
catchup and zeitgeist precedent.

## Why

- cn-search: the owner had already called it unnecessary in the re-transplant
  grill tree 「cn-searchも正直あまり必要がないですね。使っていないので。」 and
  `_dev/plan/harvest-family.md` deferred the removal to a separate decision.
  This is that decision.
- webcheck: no reference anywhere in the tree except its own registry block.
- claude-desktop: the only live caller was one line of self-model reference
  prose, which now states the coverage gap directly instead of pointing at a
  capability.
- transplant: flagged to the owner before removal as the one case where zero
  invocations is expected rather than damning ── it packages a whole-machine
  setup migration, which runs once per new machine, not weekly. The owner
  confirmed the removal with that stated. Recovery is a `git show` away if a
  machine move comes up.

## What this costs

The whole-machine capture and restore procedure (Brewfile, dotfiles, Tabby
config, redaction gate) now exists only in git history. A future machine move
either recovers it from history or is done by hand. Nothing else in the tree
depended on it.
