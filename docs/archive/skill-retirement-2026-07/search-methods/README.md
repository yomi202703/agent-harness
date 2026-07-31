# search-methods, retired 2026-07-31

Frozen history. The decision is `docs/decisions/units/d-ah-20260731-001.md`.

`search-methods` walked calendar months across three surfaces (`git`, `x`,
`paper`), had grok workers collect search methods into an append-only ledger,
and closed a generation when K consecutive windows added nothing. It ran one
generation and was retired without a second.

## What is here

- `ledger/` ── the pilot generation's corpus, 2026-07 generation 1. Its own
  README states what the ledger holds and the defect it carries; read that
  before reading any count in it. Until this commit the only copy was untracked
  under `~/Projects/query-construction/_dev/corpus/2026-07-g1/`, which is
  gitignored; this is now the tracked copy and the authoritative one. The
  untracked working copy is the same bytes as of 2026-07-31 and may be deleted.
- `_dev-MOVED.md` ── the note that stood in the skill directory, pointing at
  where the skill's development material went on 2026-07-29.

## What is not here

The skill source. `SKILL.md`, `reference/` and `scripts/` (14 modules, 13 test
files, 35 tracked files) were deleted rather than copied, because they are
tracked and reachable at `71a0c8b`, the last commit that touched them:

    git show 71a0c8b:skills/search-methods/SKILL.md
    git checkout 71a0c8b -- skills/search-methods

The decision records stay in `docs/decisions/`. That ledger is append-only with
relation edges to units outside this line, so it is not moved into an archive.
