# Research channels

Conditional detail from the global working preferences. Read this when designing a research sweep: choosing veins, allocating workers, or checking what the fleet can actually reach.

## Design rules

- Enumerate media before channels. List where evidence for the subject could live (papers, repos, forums, X, talks, videos, podcasts, paid reports, closed docs), then give each medium a vein or declare it a named hole. A channel picked because it is easy to hit is not coverage: a medium with no vein returns zero by definition, not by observation.
- Owner-named tools in a prompt are permission, not scope. "arxiv api もある" licenses a channel; it does not define the sweep.
- Zeros in a report are two different facts: "swept and found nothing" and "no vein could reach this medium". Never let the second wear the first's face. Give a completeness critic the media enumeration as its checklist, so it can ask "which medium has no vein", not only "which entity is missing".
- X contingent: a sweep that runs grok workers gives X native search a dedicated contingent of around 15 workers (split into veins, loop-until-dry), never one token vein among many API channels. The subject decides X's share of the findings; the allocation guarantees that share was measurable.

## Channels

Per channel: how to reach it, auth, and where the working code lives. The script layers stay inside their skills; a shared global API layer is frozen until atelier proves out (d-ah-20260804-001).

- X: grok CLI workers (`grok-4.5`, reasoning effort `high`; grok rejects higher) using grok's native X search. Never the X API. Orchestration precedents: `skills/atelier` (X-only sweep shape), `skills/x-pulse` and `skills/x-seek` (grok-facing surfaces).
- arXiv: `http://export.arxiv.org/api/query` (Atom XML), plain curl, no auth. Deep layer in `skills/arxiv`: triage plus attention annotation (Semantic Scholar batch citations, `S2_API_KEY` from the owner's `~/.zshenv`; Hugging Face daily_papers; OpenReview venue metadata by exact title, metadata only by owner ruling). OpenAlex is rejected by owner ruling and is never the fallback.
- GitHub: `api.github.com` REST (`/search/repositories`, `/repos/.../releases`, `/repos/.../commits?since=`), GraphQL for fork lineage; the `gh` CLI is authenticated on this machine. Measured limits, the 1000-result saturation of broad queries, and the advisory metadata gate live in `skills/gh-seek/reference/api-facts.md`. Before adopting or cloning a discovered repo, run gh-seek's three-tier screen (`skills/gh-seek/reference/screen.md`). Discovery skills: gh-seek (capability search), gh-pulse (trending feed).
- Hacker News: shared client `skills/hn-pulse/scripts/hnapi.py` (gh-pulse imports it for badges); sweep, floor, and watermark logic in `hnfetch.py` beside it.
- Hugging Face Hub: model discovery instruments in `skills/hf/scripts`; measured facts in `skills/hf/reference/api-facts.md`.
- YouTube: `skills/veins` scripts, logged out. `search.py` for domain queries, `fetch_transcripts.py` for throttled transcript fetch in the video's real spoken language (never fetch from inside a fan-out agent: the request rate triggers 429), `screen.py` needs `YOUTUBE_API_KEY`.
- Web at large: WebSearch/WebFetch on the claude side; grok workers also web-search when their brief says so. Japanese sources (Qiita, Zenn, note, hatena, company tech blogs) have no dedicated layer: reach them by web search or a dedicated grok vein.
- Reddit: no dedicated layer; a grok or web vein.

## Media with no channel

Conference talks and decks (QCon-class), podcasts, video essays outside YouTube transcript reach, paid analyst reports, private and internal docs. A sweep whose subject plausibly lives in any of these declares the hole in its report, by name.
