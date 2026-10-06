# 2026-07-23 stocktake retirement (and the lag-sense hook with it)

## What happened

Owner ruling: delete stocktake outright. It was added 5 days earlier
(2026-07-18, `328acbb`) and never ran once ── the SessionStart reminder it
installed fired at every session and was never acted on.

Removed with `git rm -r`: `skills/stocktake` (SKILL.md, inventory.py) and
`harness/hooks/lag_sense.py`. Its `registry.toml` entry, its
`.claude/settings.local.json` permission key (`"stocktake":
"user-invocable-only"`), and the `[[hooks]] id = "lag-sense"` block plus its
comment in `harness/config/hooks.toml` are gone.

## Why the hook went too

`lag_sense.py` was not a general sensor with several checks. Its `main()`
iterated exactly one: `for check in (stocktake_status,)`. `graft_status`, the
only other check it ever had, was dropped when graft was retired
(`2026-07-19-harvest-family`). With stocktake gone the hook would have run on
every SessionStart of both surfaces and printed nothing, forever. Retiring the
sensor half alongside the thing it sensed follows the graft precedent in that
same entry.

## Why the skill did not earn its place

Its founding split (`328acbb`) was two lag types: owned-stock lag -> stocktake,
unknown-tool lag -> graft. graft was retired the next day, so the contrast that
justified stocktake's "installed-only, discovery is out of scope" boundary
disappeared within 24 hours of its creation; the 2026-07-19 sweep only reworded
the four dangling references rather than re-examining whether the remaining
half still held. Five days of a never-acted-on reminder answered that.

Named loss: nothing now watches for a feature shipping in an already-installed
tool. `brew outdated` and `npm outdated` still answer the version half by hand;
the changelog-reading half (the actual judgment step) has no home.

Revival trigger: the owner concretely misses a feature in a tool they already
run and traces the miss to not having read its release notes.

## State removed

`~/.claude/stocktake-lib/` (its `inventory.json` census; `last-sweep.json` never
existed, which is how the hook knew it had never run). Non-committed state lane
per docs/traces.md, nothing depends on it going forward.

## Runtime retirement was done by hand, not by install

`python3 scripts/harnessctl.py --machine mac-main install` could not be run:
it fails on this branch (`migrate-agent-skills`) with

    ERROR render failed: hook script missing:
    packages/personal-ops-skill/skills/stream/scripts/hook_collect.py

`hooks.toml` still declares the personal-ops stream hook, but that skill is not
present in `packages/personal-ops-skill/skills/` on this branch (only
`self-harness` and `self-model` are). This is a pre-existing breakage from a
concurrent session's in-flight skill migration, unrelated to this retirement,
and was deliberately not fixed here.

So the two live surfaces were retired directly: `~/.claude/skills/stocktake`
(symlink) deleted, and the `lag-sense` command block removed from
`~/.claude/settings.json` (validated as JSON afterwards). The next successful
`install` re-renders both consistently, since neither is declared any more.

## Verification

`render_harness.py --check` exits 0 after the removal. No live declaration
references stocktake or lag_sense on either surface. Remaining hits are
history or caches, deliberately untouched: `~/.claude/file-history/` snapshots,
`~/.codex/sessions/` transcripts, `~/.codex/ambient-suggestions/` (a generated
suggestion cache that regenerates), and `~/.codex/process_manager/
chat_processes.json`.

## Kept as historical

`328acbb`'s commit message and `docs/decisions/2026-07-19-harvest-family.md`
are append-only history and were not edited.

## Commit scope, and one edit absorbed elsewhere

The working tree carried a concurrent session's unrelated in-flight work
(`docs/TODO.md`, `skills/rika-chan/MEMORY.md`, `skills/right-research`, two
`rika-*` directories). Staging was scoped to the stocktake paths only.

The `registry.toml` removal is NOT in this commit: while this retirement was in
progress, the concurrent session's `right-research` commit (`7a8a330`) swept the
already-modified `registry.toml` in with its own changes, so the deleted
`[skills.stocktake]` entry landed there instead. The end state is correct (no
stocktake entry at HEAD); the provenance is just split across two commits, which
is why it is written down here.
