# 2026-07-23 zeitgeist, harvest, harvest-gh retirement

## What happened

Owner ruling: retire zeitgeist, harvest, and harvest-gh now. Their successors,
gh-pulse and gh-seek, are live and validated (gh-pulse's launchd job
`com.gh-pulse.fetch` ran cleanly today: 512 candidates gross, 0 vet-dropped, 1
new, 24 risers, log clean). `skills/zeitgeist`, `skills/harvest`, and
`skills/harvest-gh` were removed with `git rm -r`; their three `registry.toml`
entries, the typed `zeitgeist` agent (`harness/agents/claude/zeitgeist.md`,
`harness/agents/codex/zeitgeist.toml`), and the runtime symlinks on both
surfaces (`~/.claude/skills/*`, `~/.agents/skills/*`, `~/.claude/agents/*`,
`~/.codex/agents/*`) are gone. `WINDOWS.md`'s Windows-portable skill list
dropped `zeitgeist`. `skills/gh-seek/reference/screen.md`'s lineage sentence
was reworded from "harvest is slated for retirement" to "harvest was retired
(2026-07-23)" now that the event has actually happened.

## Absorption map

- zeitgeist -> gh-pulse. Complete superior per owner: gh-pulse's day-partitioned
  candidate pool, measured floor, shared gh-seek gate, and watermark-based
  velocity cover the job zeitgeist did. zeitgeist's multi-source firehose (11
  sources: HN, GH, arxiv, Hatena, lobste.rs, V2EX, Zenn, Qiita, Lemmy, Bluesky,
  HuggingFace) was overspec ── the owner only ever read the GitHub-repo slice
  of it in practice.
- harvest-gh -> gh-seek. The screen (3-tier payload/lifecycle/lineage gate) and
  the adoption deep-read ("read the skeleton, not the README") are absorbed;
  the source-available reverse-engineering flow now lives in gh-seek's SKILL
  flow, grounded in `skills/gh-seek/reference/screen.md`.
- harvest -> gh-seek, partial. Only the git/GitHub path was ported: the 3-tier
  screen moved verbatim-in-meaning into `skills/gh-seek/reference/screen.md`,
  which already stated (before this retirement) that it outlives harvest and
  is the permanent home for that content, not a summary of it.

## Named loss (knowingly not absorbed)

harvest's closed-app/binary seam-finding lane (`reference/seams.md`, the
general-medium reverse-engineering core beyond the git/GitHub screen) is lost,
not migrated anywhere. gh-seek is GitHub-only; nothing in the current skill
tree does seam-finding on a closed app or a bare binary donor.

Revival trigger: a closed-app/binary reverse-engineering need recurs and the
owner names a concrete target.

## Archived ledgers

zeitgeist was the only one of the three with a live, gitignored `_dev/`
(`decisions.md`, `reddit_subs.md`) that `git rm -r` would otherwise have
destroyed outright (it was already fully covered by
`docs/archive/zeitgeist/` from the 2026-07-18 retirement/restoration cycle,
byte-identical, so nothing had changed since). Both files are additionally
copied into `docs/archive/skill-retirement-2026-07/zeitgeist/` (tracked) as
this retirement's own copy. `harvest` and `harvest-gh` never grew a `_dev/`
in this incarnation, so there was nothing to preserve for either. Generated
zeitgeist artifacts (`feed.html`, `feed.json`, `.cache/`) were disposable and
deleted with the skill, not archived.

`~/.claude/harvest-lib/ledger.jsonl` (harvest's donor ledger, external state
outside this repo) is left untouched: it is a frozen historical record of past
harvest runs, not an in-repo `_dev/` ledger, and nothing depends on it being
written to going forward.

## gh-pulse launchd install (folded in here, not a separate entry)

The `docs/TODO.md` Deferred line "Install the durable gh-pulse launchd
schedule" is deleted: the controller installed
`~/Library/LaunchAgents/com.gh-pulse.fetch.plist` (daily 06:47) and it ran
live today, producing a clean `~/research/gh-pulse/launchd.log` and a dated
digest (`~/research/gh-pulse/2026-07-23.md`). The session cron stopgap this
item referred to is superseded.

## Verification

`python3 scripts/harnessctl.py --machine mac-main install` re-run after
removal; `~/.claude/skills/{zeitgeist,harvest,harvest-gh}` and
`~/.agents/skills/{zeitgeist,harvest,harvest-gh}` confirmed gone, `gh-seek`
and `gh-pulse` symlinks on both surfaces confirmed healthy. Full test suite
(`python3 -m unittest discover -s tests` scope plus
`skills/gh-seek/_dev/tests/` and `skills/gh-pulse/_dev/tests/`) green, nothing
imports from the removed paths. `leak_scan.sh` clean on the archived ledger
files and on the full staged commit.

## Kept as historical (not touched)

`docs/decisions/2026-07-18-zeitgeist-retirement.md`,
`2026-07-18-zeitgeist-restoration.md`, `2026-07-19-harvest-family.md`, the
`docs/harvest/*.md` donor-run reports, and every incidental "harvest"/
"zeitgeist" mention inside test fixtures, unrelated `harvest`-named CLI
subcommands (`hf`, `gh-seek`, `gh-pulse` all keep a `mine.py harvest`
subcommand ── an unrelated verb, not a reference to this skill), and prose
using "harvest" as an ordinary English word. These are append-only history or
incidental word reuse, not live claims that the retired skills still exist.
