---
name: gh-pulse
description: >-
  A scheduled, themed digest of what is moving on GitHub right now -- a discovery feed for a question you have not asked yet, not a search for one you have. fetch.py discovers a day-partitioned candidate pool against a measured floor, vets it through gh-seek's shared gate, and computes velocity against a watermark so a repo already shown is only re-surfaced when it jumps; the reading agent then clusters the surviving pool into a handful of coherent themes, writes a why-now line per theme and a short note per repo, and merges that judgment into one dated markdown page in ~/research/gh-pulse/. Fork items always show their upstream. State is capped at watermark + previous snapshot + a target ledger -- no preference learning, no click or read tracking, feed order never personalized. Triggers: "最近何が来てる", "gh-pulse", a scheduled run. Not for a specific question (use WebSearch) and not for a stated capability want -- "find repos that can X" is gh-seek's job, not this skill's.
---

# gh-pulse

A themed markdown feed of what is new or rising on GitHub, read once and handed to the owner as one dated file. Discovery, vetting, and velocity are `fetch.py`'s job; theming, why-now prose, and per-repo notes are the reading agent's job, folded together by `render.py`'s `merge` step. The feed.json schema is stated inline in run step 1 below; measured constants live in gh-seek's `reference/api-facts.md`, design history in `_dev/decisions.md`.

## Division of labor: coverage is the script, judgment is the LLM

Inherited from zeitgeist verbatim. `fetch.py run` deterministically covers the candidate pool: day-partitioned search against a measured floor (`DISCOVERY_FLOOR`, see the "discovery floor" section of `skills/gh-seek/reference/api-facts.md`), the shared `vet.py` gate, and velocity computed against watermark state -- all of it network-bound and reproducible, none of it a judgment call. Do not become a fetch pipeline yourself: reading `feed.json` end to end and re-deriving what it already computed wastes context for zero gain. Your job starts once `feed.json` exists: read the pool's titles and descriptions, group them into coherent themes, and write one line of why each theme matters right now. That judgment has no mechanical substitute -- it is why this skill has a reading agent at all, not just a cron job.

## Run steps

1. `python3 scripts/fetch.py run [--domain ai|none] [--window-days N]` -- writes `~/research/gh-pulse/feed.json` (schema: `generated_at`, `window`, `new[]`, `risers[]`, `vet_dropped`; each item carries `full_name`, `url`, `description`, `stars`, `velocity`, `why_now`, `first_seen`, `fork`, `parent`, `hn`) and prints a digest. `hn` is an attention mark from a keyless Algolia HN sweep over the same window (`{points, comments, stories, hn_url}` for the repo's best github-URL story, else null -- a submission linking the project's own site instead of GitHub is a known, accepted miss); it weights presentation only, never discovery, vetting, velocity, or state, and a failed sweep ships the feed without marks rather than failing the run. `fork`/`parent` are already resolved by `fetch.py` -- carry them through, never re-derive.
2. Read every title and description in `feed.json`'s `new` + `risers` pool (both together are "the pool" to cluster -- a riser is exactly as theme-worthy as a new repo). Group them into a handful of coherent themes (aim for order-of-magnitude fewer themes than items -- a 500-item pool wants roughly 6-12 themes, not 50 one-item clusters and not 2 catch-all buckets). Write one why-now line per theme (why this cluster matters this window, not a repeated restatement of what it is) and a short per-repo note for as many items as you can ground -- prioritize the top items by velocity within each theme; a brief note is fine for the long tail, but every item you can say something true about should get one. An item you genuinely have nothing to add on is fine to leave noteless -- it still renders (see the contract below), just without a `note` line.

   A mechanical keyword/substring pass may PROPOSE a theme for each item as a bookkeeping aid (500 items is a lot to hold in one theme scheme by hand) -- it may never DECIDE one. Confirm or move every single item's placement yourself; a proposal you silently accept for hundreds of items without having actually read them is not judgment, it is the script deciding with your name on it (a real failure caught by review once: a keyword pass alone left far too many items in "unclustered" purely because no rule fired, and a fully-avoidable substring collision -- `"ide"` matching inside `"provide"`/`"guide"`/`"evidence"` -- silently misrouted dozens of unrelated repos into one theme). Re-read the unclustered tail once, in full, before publishing: an item landing there because it genuinely does not cohere with anything else is fine; an item landing there because no keyword happened to fire is a bug in your own pass, not a property of the item.
3. Optional: consult. Only ever runs on items the owner or this run explicitly names -- never a blanket sweep over the whole pool. Look up the target with `fetch.py targets list` (add one first with `fetch.py targets add <name> <path> [note]` if it is not registered yet), then read the hit's own primary source (its README, but also its actual code if the question is "does this fit my project" -- README distrust is inherited from gh-seek: never judge fit from the README alone) and the target repo's relevant code before writing a consult note. Record each as `{"full_name", "target", "note"}` in notes.json's `consult` list.
4. Write `notes.json` (scratchpad is fine, it is consumed once):

   ```json
   {"clusters": [{"theme": "...", "why_now": "...",
                  "items": [{"full_name": "owner/name", "note": "..."}]}],
    "consult": [{"full_name": "owner/name", "target": "ledger-name",
                 "note": "..."}]}
   ```

5. `python3 scripts/fetch.py merge <notes.json>` -- folds `feed.json` + `notes.json` into `~/research/gh-pulse/YYYY-MM-DD.md` (the date comes from `feed.json`'s own `generated_at`, not wall clock, so re-running merge after fixing a typo in `notes.json` overwrites the same file rather than drifting to a new one; if the dated file already holds a DIFFERENT feed's page -- a second fetch+merge landing on the same date -- the earlier page is first moved aside to `YYYY-MM-DD.superseded-HHMMSSZ.md` instead of being clobbered). The render enforces count conservation: every `feed.json` item lands in exactly one theme cluster, the `Risers` section (a riser you did not theme, shown there rather than silently dropped), or the `Unclustered` tail -- a lost item is a hard `ValueError`, not a silent gap. The header always carries `vet_dropped`'s count and its reasons histogram.
6. Tell the owner the file path and a roughly-10-line digest (top themes by item count, one line each, plus total new/risers/vet_dropped) -- do not paste the whole rendered page into the chat, the file is the artifact.

## The state line (verbatim, binding)

Allowed state is watermark + previous snapshot + target ledger. Never preference learning, click tracking, or read tracking. Feed order is never personalized. This is enforced structurally in `fetch.py`'s `load_state` (a state.json carrying any key outside `{watermark, repos, targets}` fails to load, loudly), not only documented here.

## Scheduling

The durable daily schedule is a launchd job that runs the script half only:

    ~/Library/LaunchAgents/com.gh-pulse.fetch.plist
    ProgramArguments: python3 <repo>/skills/gh-pulse/scripts/fetch.py run --domain ai
    StartCalendarInterval: Hour 6, Minute 47

A script-only run writes `feed.json` and updates the watermark but bakes no themed page: the judgment half has no daemon. The next interactive gh-pulse run (dispatched by right-research reading this file, or a scheduled judgment prompt doing the same) sees the fresh `feed.json` and folds it into the dated markdown page (run steps 2-5). Claude Code's in-session cron can stand in for the launchd job while a session is alive, but it is session-scoped and expires in days -- treat it as a stopgap, never the registered schedule. Whichever scheduler fires, the state cap and the judged-clustering contract above are unchanged.

## What a feed listing is not

A feed appearance means only that a repo cleared the measured discovery floor and the shared `vet.py` gate -- advisory-only metadata whose current clauses, measured recall, and known misses live in the `measured-gate` block of `skills/gh-seek/reference/api-facts.md`. A pass there is not proof of cleanliness and a drop is not proof of malice. gh-pulse never fetches, screens, or clones anything, so NO payload, lifecycle, or fork-lineage screen has run on any item in `feed.json`. Before adopting or cloning a feed item, run it through gh-seek's screen: `skills/gh-seek/scripts/screen.py` plus the tier-1/tier-2/tier-3 verdict flow in `skills/gh-seek/reference/screen.md`.

## Anti-triggers

A specific question you already have in mind is WebSearch's job, not this skill's -- gh-pulse has no query, it surfaces whatever the floor and velocity happen to select this window. A stated capability want ("find repos that can do X") is gh-seek's job -- gh-seek walks approved arms to exhaustion for a named need; gh-pulse never takes a topic argument beyond the standing `--domain` split.
