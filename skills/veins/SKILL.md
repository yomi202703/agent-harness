---
name: veins
description: >-
  The bloodline of graft. Traces YouTube's related-video graph without using popularity ranking, discovers quality AI dev-tools/agent-design channels, and keeps accumulating subtitle content as Japanese retellings into a Karpathy-style LLM wiki - an early-warning radar and knowledge base. Lets the owner read the gist in Japanese without watching English videos, and the accumulation raises precision by filtering out mass-produced (SEO) content. Triggers: "veins", "動画レーダー回して", "この youtuber 取り込める?", "最近の AI 設計動画、見といて".
---

# veins

The bloodline of graft. Traces YouTube's related-video graph without using popularity ranking, discovers quality AI dev-tools/agent-design channels, and keeps accumulating subtitle content as Japanese retellings into a Karpathy-style LLM wiki - an early-warning radar and knowledge base. Lets the owner read the gist in Japanese without watching English videos, and the accumulation raises precision by filtering out mass-produced (SEO) content.

## Difference from graft

- graft = broadly skims arxiv/GitHub weekly.
- veins = crawls the related-video graph, retelling and accumulating.
- Source, speed, and output all differ - graft follows a low-latency source of new arrivals, veins follows the fruit of collaborative filtering that is the related-video graph.

## Core (inherited from graft)

- Does not use popularity ranking. Neither discovery nor sorting goes by star/trending/engagement order.
- Discovery traces the related-video graph (the fruit of collaborative filtering), logged-out and unauthenticated.

## Division of labor

- Exhaustive crawl = script (veins.py).
- Wide audition = sonnet agents (cheap classification, fanned out in parallel).
- Select gate = main (the orchestrator confirms the sonnet pass and decides which passes earn the deep opus treatment).
- Deep retelling / ingest = opus agents (narrow, only on main-selected passes).
- Ledgers = script (audition.py, wiki.py).

## Pipeline (main runs it as a loop)

The loop is three tiers: sonnet classifies wide and cheap, main confirms and selects, opus goes deep and narrow only on what main picked. Each stage's command:

1. crawl (script): `python3 veins.py --from-roster` (or `--seed <video_id>` to bootstrap from a single video) -> candidates.json. This is an accumulating pending-audition queue (merges across runs, dedups, prunes anything now in roster/rejected/hold). Expansion gate: only deep-dives into hubs (roster ∪ seed channels); unknowns are listed as candidates but never made hubs (bounded drift, never gated on title).
2. audition (sonnet, wide and cheap): fan out sonnet judges over the candidate queue in parallel batches (about a dozen candidates each). Each judge fetches the representative-video transcript via `python3 ~/.claude/skills/veins/video.py <url> <out>`, applies the two gates in `_dev/audition-rubric.md` - domain (does it contribute to building with models or drawing out what a model can do) then mechanism (is a transferable mechanism discussed) - and for a pass also emits a one-line idea. Format and novelty are recorded as notes, never as gates: the judge's output carries `observed_format` (the form it saw: talk, feature tour, course, vlog, Q&A, live demo) and `novelty_note` (prior art named, or null), and neither moves the verdict. Each batch writes its own verdict file and does not apply (applying concurrently would race the shared ledgers). Never show star/view counts to the judge. Never tell the judge what the queue is likely to hold either: a prior over the verdicts is a thumb on the scale.
3. select gate (main): aggregate the batch verdict files into one, apply it once (`python3 audition.py apply <merged.json>` -> roster/rejected/hold, prunes the applied channels from candidates.json), then REVIEW the passes (verdict + one-line idea + why) and SELECT which are worth the deep opus ingest. Main is the ROI gate that decides where opus spend goes; it may also send a genuinely borderline or hold case back for an opus re-read. This select judgment stays in main, never delegated.
4. ingest (opus, deep and narrow): only on main-selected passes. Ingest each into the vault per schema (`veins-lib/wiki/CLAUDE.md`) - a Japanese-retold summary plus entities/concepts, cross-linked. Run ingests sequentially, not in parallel: they append to shared wiki pages and concurrent appends would clobber each other. sources/ is immutable, entity/concept pages are appended.
5. digest: `python3 digest.py` produces Japanese retold highlights (an output that removes the need to watch). Roster channels' new uploads (from Phase 3's `latest_video_id`) surface here as follow-loop candidates whenever they are not yet in `ingests`; main selects which of these to deep-ingest at the select gate, same as any other candidate -- never auto-ingested. Run `python3 sync_ingests.py` after a batch of opus ingests so this section stays accurate.
6. lint: run `python3 ~/.claude/veins-lib/wiki/wiki.py lint` periodically.

## Compounding (the mechanism that raises precision)

- The bigger the roster grows, the more hubs the next crawl has, widening reach.
- The rejected list lets known garbage flow straight past (skipped, not re-audited).
- The thicker the wiki gets, the more prior viewpoints a new video lands against. A concept page collects several readings of one idea across videos, so a restatement thickens the page instead of being cut: novelty never rejects. Prior art is recorded as a note naming the concept page it overlaps, and that note is what turns the second reading into a comparison.

## Tiering (the ROI discipline)

Do not run opus on every stage. The value split is sharp.

- Wide classification (which candidates are off-domain drift vs plausible) is cheap: that is sonnet work. A queue carries a real share of plainly off-domain material (finance, news, hardware, music); reading those with opus is wasted spend.
- Deep synthesis (the Japanese retelling and the cross-video concept compounding) is where opus earns its keep. That is the actual product.
- main is the boundary and holds the trade: auto-ingesting every pass buys faster wiki compounding (denser concept pages, so the next video lands against more prior viewpoints) at higher cost; narrowing the opus set to main's picks saves cost but slows compounding. Main decides per run how wide to go, and confirms the sonnet pass before any opus spend.

## Lines not to touch

- Never source from popularity ranking.
- Do not keep behavioral state (nothing beyond roster, rejected list, hold, wiki, visited; no personalization).
- Never touch the owner's viewing history or account (forage logged-out).
- Output stops at retelling/suggestion (never rewrite env on its own).
- Dispatched agents must have an explicit model: wide audition = sonnet, deep ingest = opus; the select judgment stays in main. Never inherit session, Fable forbidden.
- Judgment is made from primary sources only (full transcript / actual code).
- Never commit generated artifacts (candidates, veins-wiki, state).

## Scheduling

- Heartbeat (implemented, LLM-zero): a weekly crontab runs `veins-cron.sh` = `veins.py --from-roster` + `fetch_channel_meta.py --status roster` + `sync_ingests.py` + `digest.py`. It refreshes the candidate queue from roster channels' new uploads, refreshes roster metadata (latest_video_id, so the follow-loop stays current), syncs the ingests table, and snapshots the digest to `veins-lib/latest-digest.md`. The candidate queue accumulates across heartbeats in the db, so nothing found between processing sessions is lost. Discovery is free, so the cadence can be raised; the expensive tiers stay on demand.
- Processing (on demand): run the sonnet-audition -> main-select -> opus-ingest loop when the queue is worth it (the digest shows the pending count). New uploads from roster channels become the next seeds (roster update = exploration update).

## Files

- veins.py: crawl engine.
- video.py: transcript fetcher (yt-dlp; veins-owned, no graft dependency).
- audition.py: ledger writer (apply/status/unreject). `unreject <channel_id>...` returns named rejected channels to candidate: the door for when the rubric itself changed, since `apply` never lets a verdict overturn a standing rejection.
- _dev/audition-rubric.md: judgment criteria.
- digest.py: retelling.
- db.py: SQLite access layer (schema + accessors for channels/ingests/visited). All state reads/writes go through here.
- migrate_to_db.py: one-shot JSON-to-db migration (guarded against re-run once the db is live).
- fetch_channel_meta.py: channel metadata capture (non-popularity into columns; popularity isolated to popularity_display, never read into a judge path).
- sync_ingests.py: refresh the ingests table from wiki summary headers (run after opus ingests).
- veins-cron.sh: LLM-zero weekly heartbeat (crawl --from-roster + metadata refresh + ingests sync + digest).
- veins-lib/wiki/: vault (CLAUDE.md schema, wiki.py, sources/, wiki/summaries|entities|concepts).
- state = veins-lib/veins.db (channels with status candidate|roster|rejected|hold, ingests, visited). The old roster/rejected/hold/visited/candidates.json are frozen backup from the pre-db migration.
