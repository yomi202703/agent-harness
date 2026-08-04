# Research channels

Conditional detail from the global working preferences. Read this when designing a research sweep: choosing veins, allocating workers, or checking what the fleet can actually reach.

## Design rules

- Enumerate media before channels. List where evidence for the subject could live (papers, repos, forums, X, talks, videos, podcasts, paid reports, closed docs), then give each medium a vein or declare it a named hole. A channel picked because it is easy to hit is not coverage: a medium with no vein returns zero by definition, not by observation.
- Owner-named tools in a prompt are permission, not scope. "arxiv api もある" licenses a channel; it does not define the sweep.
- Zeros in a report are two different facts: "swept and found nothing" and "no vein could reach this medium". Never let the second wear the first's face. Give a completeness critic the media enumeration as its checklist, so it can ask "which medium has no vein", not only "which entity is missing".
- X contingent: a sweep that runs grok workers gives X native search a dedicated contingent of around 15 workers (split into veins, loop-until-dry), never one token vein among many API channels. The subject decides X's share of the findings; the allocation guarantees that share was measurable.
- Vein briefs name their query language. Search on X and the web is segregated by query language, so a brief that leaves it unstated inherits the session's language and silently makes a Japanese conversation produce a Japanese-skewed sweep. Upstream veins (models, frameworks, papers, corpora) default to English; local scenes (Japanese, Chinese) get dedicated veins rather than a tint; the report states the findings' language mix in one line.

## Channels

Per channel: how to reach it and what auth it needs.

- X: grok CLI workers (`grok-4.5`, reasoning effort `high`; grok rejects higher) using grok's native X search.
- arXiv: `http://export.arxiv.org/api/query` (Atom XML), plain curl, no auth. Semantic Scholar citation lookups take `S2_API_KEY` from the owner's `~/.zshenv` as the x-api-key header.
- GitHub: `api.github.com` REST (`/search/repositories`, `/repos/.../releases`, `/repos/.../commits?since=`) and GraphQL; the `gh` CLI is authenticated on this machine. Broad search queries saturate at 1000 results, so partition by date when coverage matters.
- Hacker News: `hn.algolia.com/api/v1/search` for search, `hacker-news.firebaseio.com` for items; no auth.
- Hugging Face Hub: `huggingface.co/api/models` and related Hub endpoints; no auth for public models.
- Web at large: WebSearch/WebFetch on the claude side; grok workers also web-search when their brief says so. Japanese sources (Qiita, Zenn, note, hatena, company tech blogs): web search or a dedicated grok vein.
- Reddit: a grok or web vein.

## Media with no channel

Conference talks and decks (QCon-class), podcasts and video content (a named video's transcript is fetchable ad hoc with yt-dlp, but there is no discovery layer), paid analyst reports, private and internal docs. A sweep whose subject plausibly lives in any of these declares the hole in its report, by name.
