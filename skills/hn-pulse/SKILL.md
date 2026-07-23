---
name: hn-pulse
description: >-
  A daily themed digest of the Hacker News discourse -- what the practitioner crowd is discussing, arguing about, and upvoting right now, as one dated markdown page. hnfetch.py sweeps the window's stories above a measured points floor, suppresses already-shown stories via a watermark (a story re-surfaces only when its points jump), and attaches the top-ranked comments for the top stories; the reading agent then judges which stories matter to the owner's AI catch-up, clusters them into themes with a why-now line each, and merges into ~/research/hn-pulse/YYYY-MM-DD.md. State is capped at watermark + story snapshots -- no preference learning, no click or read tracking. Covers discourse (discussions, blog posts, launches, incidents), which is exactly what gh-pulse (repos), arxiv (papers), and hf (models) do not. Triggers: "HN で何が話題", "hn-pulse", a scheduled run. Not for a specific question (use WebSearch), not for repo discovery (gh-seek/gh-pulse).
---

# hn-pulse

A themed feed of what Hacker News is talking about, read once and handed to the owner as one dated file. Coverage (sweep, floor, watermark, comment fetch) is `hnfetch.py`'s job; judgment (relevance, themes, why-now, which comment deserves quoting) is the reading agent's, folded by `hnrender.py`'s merge. Measured constants and their probes live in `_dev/decisions.md`; the shared HN client `hnapi.py` is owned here and also imported by gh-pulse for its repo badges.

## Division of labor

`hnfetch.py run` deterministically covers the pool: every story in the window at or above the measured points floor (see the floor table in `_dev/decisions.md`; 25 pts ~= 70 stories/day), classified new / riser / quiet against the watermark, with the top-ranked comments (Firebase order -- the only rank-ordered source, measured) attached to the top stories by points. Do not re-derive any of that by hand. Your job starts at `feed.json`: read every title (and the attached comments for the stories you feature), decide what matters, group into a handful of themes, write one why-now line per theme and a short note per story you can ground -- a story's note may carry one quoted comment line when the discussion itself is the story. The judged-clustering contract is inherited from gh-pulse verbatim: a mechanical keyword pass may PROPOSE placements, never DECIDE them, and the unclustered tail gets one full re-read before publishing.

## Run steps

1. `python3 scripts/hnfetch.py run [--window-days N] [--floor N]` -- writes `~/research/hn-pulse/feed.json` (schema: `generated_at`, `window`, `new[]`, `risers[]`; each item carries `id`, `title`, `url`, `hn_url`, `points`, `comments`, `author`, `created_at`, `why_now`, `top_comments[]`) and prints a digest.
2. Read the pool (`new` + `risers` together). Cluster into themes sized order-of-magnitude fewer than items; write why-now lines and per-story notes. Non-AI stories the owner would still care about may form their own theme; stories not worth a theme land in Unclustered by simply not being placed -- they still render (count conservation), never silently vanish.
3. Write `notes.json` (scratchpad is fine): `{"clusters": [{"theme", "why_now", "items": [{"id", "note", "quote"?}]}]}` -- `quote` is an optional single line lifted from `top_comments`, attributed by the render as a blockquote.
4. `python3 scripts/hnfetch.py merge <notes.json>` -- folds into `~/research/hn-pulse/YYYY-MM-DD.md` (dated from `generated_at`, not wall clock; a DIFFERENT feed landing on an existing date first moves the old page to `YYYY-MM-DD.superseded-HHMMSSZ.md` -- the same-day-clobber defect gh-pulse's first test drive caught, fixed here from birth). Count conservation is a hard ValueError.
5. Tell the owner the file path and a short digest (themes + counts); the file is the artifact.

## The state line (verbatim, binding)

Allowed state is watermark + story snapshots, enforced structurally in `load_state` (any other top-level key refuses to load). Never preference learning, click tracking, or read tracking; feed order never personalized.

## What a feed row is and is not

A row is a link to a public discussion; nothing beyond public JSON is ever fetched, so no vet gate runs here and none is implied. The moment a story points at a GitHub repo the owner wants to adopt or even read as a candidate, that repo goes through gh-seek's screen (`skills/gh-seek/scripts/screen.py` + `reference/screen.md`) first -- an HN front page appearance is attention, not provenance, and attention is buyable.

## Scheduling

Mirror gh-pulse: a launchd job may run the script half daily (`hnfetch.py run`); the judgment half has no daemon, so the next interactive hn-pulse run (dispatched by right-research reading this file) folds the fresh `feed.json` into the dated page. Claude Code's in-session cron is a session-scoped stopgap, never the registered schedule.

## Anti-triggers

A specific question is WebSearch's job. Repo discovery by capability is gh-seek; repo trending is gh-pulse (whose rows carry their own HN badges via `hnapi` -- that badge join is gh-pulse's, not this skill's). Papers are arxiv's.
