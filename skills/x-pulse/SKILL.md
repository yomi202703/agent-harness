---
name: x-pulse
description: >-
  A themed digest of what is moving on X right now for AI/agent discourse -- a
  discovery feed for a question you have not asked yet, not a search for one you
  have. A grok worker acquires posts under a fixed protocol (no X API, ever);
  fetch.py applies a likes floor and watermark so a post already shown is only
  re-surfaced when engagement jumps; the reading agent clusters the pool into
  themes with why-now lines and merges into ~/research/x-pulse/YYYY-MM-DD.md.
  State is capped at watermark + post snapshots -- no preference learning, no
  click or read tracking. Triggers: "最近 X で何が", "x-pulse", a scheduled
  acquire+classify. Not for claim origin tracing (x-seek), not for a specific
  question (WebSearch), not for repos/HN/papers (gh-pulse/hn-pulse/arxiv).
  Acquire requires grok X search; a Claude session must launch a grok worker for
  that half rather than faking coverage.
---

# x-pulse

A themed markdown feed of what is new or rising on X in the AI/agent lane,
handed to the owner as one dated file. Acquisition is a **grok worker** bound by
`scripts/acquire_prompt.md` (X search only; **never the X API**). Classification
and merge are `fetch.py` / `render.py`. Judgment (themes, why-now, per-post notes)
is the reading agent's job.

## Division of labor

- **Acquire (grok):** walk AI-domain arms over a disjoint time ladder; emit one
  posts JSON payload. No theming. No WebSearch. No write actions on X.
- **Classify (script):** `fetch.py run --posts <payload.json>` validates rows,
  drops URL-less and below-floor posts, classifies new/riser/quiet against
  state, writes `feed.json`. Do not re-derive that by hand.
- **Judge (you):** read every title/text in `new` + `risers`, cluster, write
  `notes.json`. A keyword pass may PROPOSE placements; it may never DECIDE them.
  Re-read the unclustered tail once before merge. **Japanese is mandatory** for
  `theme`, `why_now`, and each `note` (owner-facing report). Post `text` stays
  as transcribed from X (any language).
- **Merge (script):** `fetch.py merge notes.json` folds into the dated page with
  hard count conservation. Report chrome (headers, kind labels) is Japanese by
  default in `render.py`.

## Run steps

1. **Acquire.** If this session has no X search, launch a grok worker and pass
   `scripts/acquire_prompt.md` in prose (do not open with a slash skill name in
   headless mode). Save the worker's JSON to a path, e.g.
   `~/research/x-pulse/acquired.json`. Window default is 1 day, domain=ai arms
   as listed in the prompt.
2. **Classify.**

   ```bash
   python3 scripts/fetch.py run --posts ~/research/x-pulse/acquired.json
   ```

   Writes `~/research/x-pulse/feed.json` and updates `state.json`. Override home
   with `X_PULSE_HOME`. Schema highlights: `new[]`, `risers[]`, each item has
   `post_id`, `url`, `handle`, `text`, `likes`, `why_now`, `factor` (risers).
3. **Cluster (Japanese).** Read the full pool (`new` + `risers`). Aim for
   order-of-magnitude fewer themes than items. Write one why-now line per theme
   and a short note per post you can ground. **All of `theme` / `why_now` /
   `note` must be Japanese.** English notes are a bug, not a style choice.
   Scratchpad `notes.json`:

   ```json
   {"clusters": [{"theme": "日本語のテーマ", "why_now": "いまこの束が要る理由",
                  "items": [{"post_id": "...", "note": "日本語の短いメモ"}]}]}
   ```

4. **Merge.**

   ```bash
   python3 scripts/fetch.py merge notes.json
   ```

   Output: `~/research/x-pulse/YYYY-MM-DD.md` (date from `generated_at`). Page
   shell is Japanese (タイトル・窓・件数・再浮上・未分類・メモ). A different feed
   on the same calendar day first moves the old page to
   `YYYY-MM-DD.superseded-HHMMSSZ.md`. Lost items are a hard error, not a gap.
5. Tell the owner the file path and a ~10-line digest **in Japanese** (top
   themes + counts). Do not paste the whole page into chat.

## The state line (verbatim, binding)

Allowed state is watermark + post snapshots. Never preference learning, click
tracking, or read tracking. Feed order is never personalized. Enforced in
`fetch.load_state`: any top-level key outside `{watermark, posts}` refuses to
load.

## What a feed row is and is not

A row is a public X post that cleared the likes floor and was transcribed with a
URL. Nothing beyond grok X search is fetched. Engagement numbers are as the
acquire worker reported them; they are not independently verified. This is a
digest, not an origin investigation -- use **x-seek** when the question is who
said something first.

## Scheduling

Optional: run acquire+classify on a daily cadence (script half only). Judgment
has no daemon; the next interactive x-pulse run folds a fresh `feed.json`.
Claude Code in-session cron is a stopgap, never the durable schedule. Launchd
is not registered in v1.

## Anti-triggers

- Specific question you already have -> WebSearch
- Claim origin / what is circulating about a claim on X -> x-seek
- Repo trending -> gh-pulse; HN discourse -> hn-pulse; papers -> arxiv
- Anything that requires leaving X during acquire -> not this skill
