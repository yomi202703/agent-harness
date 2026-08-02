---
name: veins
description: >-
  Discovers quality AI dev-tools/agent-design channels by domain search plus related-graph re-sampling, never letting popularity decide quality, and keeps accumulating subtitle content as Japanese retellings into a Karpathy-style LLM wiki - an early-warning radar and knowledge base. Lets the owner read the gist in Japanese without watching English videos, and the accumulation raises precision by filtering out mass-produced (SEO) content. Triggers: "veins", "動画レーダー回して", "この youtuber 取り込める?", "最近の AI 設計動画、見といて".
---

# veins

Find AI dev-tools and agent-design channels worth following, and turn what they say into Japanese retellings that accumulate in the wiki. Popularity never decides quality: the judge never sees star or view counts.

## Source

- Discovery is a domain query first, and the related-video graph second. Both are logged-out and unauthenticated.
- A domain query carries the domain, so it holds the topic where logged-out relatedness does not: relatedness degrades toward locale-popular content, and a general-audience hub returns football, movie trailers and TV news. Hop expansion buys drift, not serendipity, so keep the graph at hop 1.
- Queries come from the wiki's own concept pages. The thicker the wiki, the better the queries: the compounding loop now reaches discovery itself.
- The related graph is kept for what it is still good at: re-sampling a confirmed-good hub's neighbourhood. A related list is a stochastic draw rather than a ranked list, so fetching the same seed repeatedly surfaces channels one fetch does not, and it widens coverage without expanding into unknown neighbourhoods.

## Core

- Popularity never decides quality. Search is used to enumerate a candidate pool; every candidate is still judged by the rubric against its transcript.
- Rank is never a signal: it is not recorded, never orders the audition queue, and the whole result set is auditioned rather than the top few.
- A time-windowed domain query is not the "new-arrivals ranking" this skill excludes. An arrivals feed is undirected (everything new); this is directed (everything new on this topic). The undirected form stays forbidden.
- Never use a trending feed, a star/view/engagement sort, or `search.list`-style relevance order as a quality signal.

## Division of labor

- Discovery = script (search.py primary, veins.py re-sampling secondary). Transcript fetch = script (fetch_transcripts.py), never the audition agents.
- Wide audition = sonnet agents (cheap classification, fanned out in parallel).
- Report tier = sonnet agents (a Japanese summary report for every pass; parallel-safe, each writes only its own summary page).
- Select gate = main (the orchestrator confirms the sonnet pass and decides which passes earn the deep opus treatment).
- Deep retelling / ingest = opus agents (narrow, only on main-selected passes).
- Consolidation = opus agents (concept pages with 3+ accumulated sections, incremental, per the vault schema's consolidation rules).
- Ledgers = script (audition.py, wiki.py). Curation page = script (curation.py, LLM-zero).

## Pipeline (main runs it as a loop)

The loop is a pyramid: sonnet classifies wide and cheap and leaves a report on every pass, main confirms and selects, opus goes deep and narrow only on what main picked. Each stage's command:

1. discover (script), two lanes into one accumulating candidate queue (merges across runs, dedups, prunes anything now decided):
   - primary: `python3 search.py --from-concepts 40`. Queries derive from the wiki's thickest concept pages. Freshness is the default posture: `--window` defaults to `month` (the cron early-warning lane narrows to `week`). A mechanism worth knowing gets restated by a newer video, and the wiki treats a restatement as thickening a concept page rather than as a duplicate to reject, so missing the older telling costs little. `--window all` disables the filter and is for cold-start backfill of a concept page with no sources yet. `--dry-run` reports known-precision without writing.
   - secondary: `python3 veins.py --from-roster --repeat 4` re-samples confirmed-good hubs. Keep `--max-hop 1` (the default). Hop 2 drifts off-domain. Expansion gate unchanged - only hubs (roster ∪ seed channels) are deep-dived, unknowns are listed as candidates but never made hubs, never gated on title.
2. metadata screen (script, then sonnet): `python3 screen.py --status candidate --out <dir>` pulls each candidate's full description + spoken language from the Data API (`videos.list`, 1 quota unit per 50 videos, needs `YOUTUBE_API_KEY`). Then a sonnet agent judges gate 1 only from the description, conservatively: drop only when confident, keep when unsure. Apply with `python3 audition.py screen-apply <verdict.json>`; drops land in `screened-out`, not `rejected`, because a description is the author's marketing copy and reject is reserved for a call made on the primary source. screened-out leaves the pending queue (so it is not re-screened and re-billed every run) and is reopenable via `unreject`. Most rejects fail on domain, and domain is readable from a description, so this is where the cheap cut belongs and it removes a large share of transcript fetches. Never keyword-match; an agent reads it. If the API key is absent, skip this step (the pipeline still works, just pays for every transcript).
3. fetch transcripts (script): `python3 fetch_transcripts.py --status candidate --from-screen <dir>/screen-input.json --out <dir>`. Sequential and throttled, so the request rate is a property of the pipeline rather than of how wide main fanned out. `--from-screen` requests each video's actual spoken language. Ask a Spanish or Japanese video for `en` and YouTube returns a machine-translated track instead: it reads fluently and is wrong on every proper noun, so the corruption is silent. Judges then read local files and never touch the network. Never fetch from inside an audition agent: the fan-out request rate triggers HTTP 429 and "Sign in to confirm you're not a bot".
4. audition (sonnet, wide and cheap): fan out sonnet judges over the candidate queue in parallel batches (about a dozen candidates each). Each judge reads its candidate's already-fetched transcript from disk, applies the two gates in `_dev/audition-rubric.md` - domain (does it contribute to building with models or drawing out what a model can do) then mechanism (is a transferable mechanism discussed) - and for a pass also emits a one-line idea. Format and novelty are recorded as notes, never as gates: the judge's output carries `observed_format` (the form it saw: talk, feature tour, course, vlog, Q&A, live demo) and `novelty_note` (prior art named, or null), and neither moves the verdict. Each batch writes its own verdict file and does not apply (applying concurrently would race the shared ledgers). Never show star/view counts to the judge. Never tell the judge what the queue is likely to hold either: a prior over the verdicts is a thumb on the scale.
5. apply + report (script, then sonnet): aggregate the batch verdict files into one, apply it once (`python3 audition.py apply <merged.json>`). Then fan out sonnet report agents over all passes: each writes the vault's report tier for its video (summary page with `depth: report` + the sources/ file if absent, per `veins-lib/wiki/CLAUDE.md`) - no entity/concept writes, so reports are parallel-safe. Every passed video leaves a readable Japanese retelling even if never deep-ingested.
6. select gate (main): review the passes (verdict + one-line idea + report) and select which are worth the deep opus ingest. Main is the ROI gate that decides where opus spend goes; it may also send a genuinely borderline case back for an opus re-read. This select judgment stays in main, never delegated. Prefer picks likely to accumulate onto existing concept pages (compounding is the wiki's value).
7. ingest (opus, deep and narrow): only on main-selected passes. Ingest each into the vault per schema (`veins-lib/wiki/CLAUDE.md`) - a Japanese-retold summary (`depth: deep`) plus entities/concepts, cross-linked. Run deep ingests sequentially, not in parallel: they append to shared wiki pages and concurrent appends would clobber each other. sources/ is immutable, entity/concept pages are appended.
8. consolidate (opus, incremental): concept pages touched by this session's deep ingests that now hold 3+ per-video sections get the consolidation rewrite per the vault schema's rules (attribution and disagreement survive; backup one generation; log `consolidate`). Never a full-wiki sweep. Different pages are independent, but run these sequentially too (they share log.md).
9. sync + digest + curation page: `python3 sync_ingests.py` (refresh the ingests table, including depth), `python3 digest.py` (terminal digest; roster channels' new uploads surface here as follow-loop candidates for the next select gate - never auto-ingested), then `python3 curation.py` to regenerate the served curation page (diff-first: what changed since last generation on top). The curation page is the owner's reading surface; regenerate it at the end of every processing session.
10. lint: run `python3 ~/.claude/veins-lib/wiki/wiki.py lint` periodically.

## Compounding (the mechanism that raises precision)

- The bigger the roster grows, the more hubs the next crawl has, widening reach.
- The rejected list lets known garbage flow straight past (skipped, not re-audited).
- The thicker the wiki gets, the more prior viewpoints a new video lands against. A concept page collects several readings of one idea across videos, so a restatement thickens the page instead of being cut: novelty never rejects. Prior art is recorded as a note naming the concept page it overlaps, and that note is what turns the second reading into a comparison.

## Tiering (the ROI discipline)

Do not run opus on every stage. The value split is sharp, and the pyramid keeps it honest.

- Wide classification (which candidates are off-domain drift vs plausible) is cheap: that is sonnet work. A queue carries a real share of plainly off-domain material (finance, news, hardware, music); reading those with opus is wasted spend.
- The report tier is also sonnet: every pass deserves a retelling, but a retelling does not need deep synthesis. Cheap, parallel, no shared-page writes.
- Deep synthesis (the cross-video entity/concept compounding) and consolidation are where opus earns its keep. That plus the curation page is the actual product.
- main is the boundary and holds the trade: widening the opus set buys faster wiki compounding at higher cost; narrowing saves cost but slows compounding. Main decides per run how wide to go, and confirms the sonnet pass before any opus spend.

## Lines not to touch

- Never let popularity decide quality: no trending feed, no star/view/engagement sort, no using result rank as a signal. Enumerating a candidate pool by domain query is allowed; the rubric still judges every candidate from its transcript.
- Do not keep behavioral state (nothing beyond the channel ledger, wiki, visited; no personalization).
- Never touch the owner's viewing history or account (forage logged-out).
- Output stops at retelling/suggestion (never rewrite env on its own).
- Dispatched agents must have an explicit model: wide audition + reports = sonnet, deep ingest + consolidation = opus; the select judgment stays in main. Never inherit session, Fable forbidden.
- Judgment is made from primary sources only (full transcript / actual code).
- Never commit generated artifacts (candidates, veins-wiki, state).
- Consolidation touches concept pages only, and never drops attribution or opposing claims (the vault schema's rules).
- parked is not a verdict: it exists for channels with no judgment material (no captions), and titles are still never judged.
- screened-out is not a reject: it is decided from a description alone, before any transcript exists. Never promote a screen drop to `rejected`, and never let a screen overturn a status already decided on stronger evidence.

## Scheduling

- Heartbeat (implemented, LLM-zero): daily LaunchAgent `com.ivymee.veins.daily`
  at 07:15 (same wall-clock as x-pulse) runs `veins-cron.sh` =
  search + `veins.py --from-roster` + optional `screen.py` +
  `fetch_channel_meta.py --status roster` + `sync_ingests.py` + `digest.py` +
  optional Discord notify via `report_discord.py --send`. It refreshes the
  candidate queue, roster metadata, ingests, and snapshots
  `veins-lib/latest-digest.md`. Plist:
  `~/Library/LaunchAgents/com.ivymee.veins.daily.plist`. Logs:
  `veins-lib/cron.log` (script) and `veins-lib/launchd.{log,err.log}`.
  Discord is opt-in: copy `discord-target.env.example` to
  `~/.claude/veins-lib/discord-target.env` and set `DISCORD_WEBHOOK_URL`
  (same pattern as x-pulse notify). Missing config soft-skips. Judgment stays
  interactive. Quality prep/apply and daily pick are not in the heartbeat;
  they stay operator-driven (see Quality tier + runbook).
- Processing (on demand): run the sonnet-audition -> main-select -> opus-ingest loop when the queue is worth it (the digest shows the pending count). New uploads from roster channels become the next seeds (roster update = exploration update).

## Roster campaign (exhaustive channel bootstrap)

Separate from the normal processing pyramid. Design: `_dev/plan/roster-campaign.md`.
Runner: `campaign_roster.py` + `campaign_lib.py`. Ends at roster/rejected only
(no report/deep/curation). Human gates are not part of the loop; resume via
`state.json` after external sonnet verdict batches. Do not conflate with daily
`/veins` processing.

## Quality tier (v1) + daily pick

Separate from audition status and from the roster campaign. Quality never writes
`channels.status` (no reject from this path). Rubric: `_dev/quality-rubric.md`.
Operator runbook for a full roster pass: `_dev/quality-runbook.md`.

- Quality tier pipeline: `quality_prep` → apply stubs (`auto-no-tx.json` +
  `skipped-no-rep-video.json`) → external judge batches → `quality_apply`
  → `channel_quality.tier` in {core, watch, noise}. Status stays unchanged.
- Prep is LLM-zero: resolves representative-video transcripts, writes
  `batches/batch-*.json` + matching `batch-*.prompt.md`, stubs no-transcript
  rows into `auto-no-tx.json`, and stubs no-rep-video roster rows into
  `skipped-no-rep-video.json`. Apply those stubs before or with judged verdicts
  so every no-tx / no-rep channel gets a quality row (stubs do not overlap
  judged channel_ids). Judge is external (grok batches per prompt); apply is
  the single writer into `channel_quality`.
- Daily pick: `python3 daily_pick.py [--n 3]` ranks uningested / unshown videos
  from core-tier channels and writes `~/.claude/veins-lib/daily/YYYY-MM-DD.md`
  (plus `.json` and a watermark). Not part of the daily heartbeat; run on demand
  after quality is applied (or when the owner wants today's shortlist).

Quick path (full steps in the runbook):

```
cd skills/veins
DIR=~/.claude/veins-lib/quality/run-YYYYMMDD
python3 quality_prep.py --out-dir "$DIR"
python3 quality_apply.py "$DIR/auto-no-tx.json" --judge-model prep-stub
python3 quality_apply.py "$DIR/skipped-no-rep-video.json" --judge-model prep-stub
# judge batches → verdicts/*.json
# merge + quality_apply.py "$DIR/merged.json" --judge-model grok-4.5
python3 daily_pick.py --n 3
```

## Files

- search.py: domain-query discovery (primary lane). Concept-derived queries, optional time window, `--dry-run` reports known-precision.
- veins.py: related-graph crawl engine (secondary lane). `--repeat N` re-samples a seed's stochastic related list; `--max-hop` defaults to 1.
- screen.py: Data API metadata screen (full description + defaultAudioLanguage) feeding the cheap gate-1 pre-filter. Note `contentDetails.caption` is not used: it reports uploader-supplied captions only and reads false on videos whose auto-captions fetch fine, so it cannot predict transcript availability.
- fetch_transcripts.py: sequential throttled bulk transcript fetch for the candidate queue; `--from-screen` fetches each video in its real spoken language.
- video.py: transcript fetcher (yt-dlp; veins-owned).
- audition.py: ledger writer (apply/status/unreject/park/requeue). `unreject <channel_id>...` returns named rejected channels to candidate: the door for when the rubric itself changed, since `apply` never lets a verdict overturn a standing rejection. `park <channel_id>...` moves channels with no judgment material (caption-less) to the terminal `parked` status, out of every loop. `requeue <channel_id>...` returns hold channels to candidate for the next normal audition.
- _dev/audition-rubric.md: judgment criteria.
- digest.py: terminal digest.
- report_discord.py: compact Japanese Discord heartbeat (`--send` webhook;
  config `~/.claude/veins-lib/discord-target.env`).
- curation.py: served curation page generator (diff-first, LLM-zero; writes veins-lib/curation.html).
- db.py: SQLite access layer (schema + accessors for channels/ingests/visited). All state reads/writes go through here.
- migrate_to_db.py: one-shot JSON-to-db migration (guarded against re-run once the db is live).
- fetch_channel_meta.py: channel metadata capture (non-popularity into columns; popularity isolated to popularity_display, never read into a judge path).
- sync_ingests.py: refresh the ingests table from wiki summary headers, including the pyramid depth (run after report/ingest batches).
- veins-cron.sh: LLM-zero daily heartbeat (search + roster re-sample +
  metadata + ingests sync + digest + optional Discord); LaunchAgent 07:15.
- discord-target.env.example: template for webhook notify (runtime copy only).
- campaign_roster.py / campaign_lib.py: roster exhaustive bootstrap campaign (init, phase1-prep, inject, expand, apply-wave, run, report). Runtime under `~/.claude/veins-lib/campaign/<run_id>/`.
- resolve_xpulse_yt.py: S3 inject helper (x-pulse handles → YouTube candidates; enumerate only).
- quality_prep.py: LLM-zero prep for quality-tier judging (roster targets, transcript resolve, batch + prompt files under `--out-dir`).
- quality_apply.py: single writer for quality judge verdicts → `channel_quality` (never `channels.status`).
- quality_lib.py: shared tier mapping, daily rank/render helpers (used by prep/apply/daily_pick).
- daily_pick.py: pick ≤N uningested videos from core-tier channels → `veins-lib/daily/YYYY-MM-DD.{md,json}` + watermark.
- _dev/quality-rubric.md: origin + mechanism_density criteria for the quality judge (tier derived by apply).
- _dev/quality-runbook.md: operator steps for a full roster quality pass + acceptance checks.
- veins-lib/wiki/: vault (CLAUDE.md schema, wiki.py, sources/, wiki/summaries|entities|concepts).
- state = veins-lib/veins.db (channels with status candidate|roster|rejected|hold|parked|screened-out, channel_quality with tier core|watch|noise, ingests with depth report|deep, visited). Any roster/rejected/hold/visited/candidates.json beside it is a frozen backup; never read or write it.
