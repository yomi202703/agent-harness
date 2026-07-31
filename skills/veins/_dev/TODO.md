# veins TODO

Plans of record: `_dev/plan/curation-page.md` (2026-07-17 pivot, stages 1-6 done, decisions
2026-07-18) and `_dev/plan/query-lane.md` (2026-07-18, partly overtaken by the 2026-07-19/20
discovery run -- needs re-cutting before its remaining stages are executed).

## Active

- P1: run roster exhaustive bootstrap campaign end-to-end (`campaign_roster.py run` + sonnet
  verdict batches + apply-wave until REPORT.md). Design/plan: `_dev/plan/roster-campaign.md`
  and `docs/superpowers/plans/2026-07-31-veins-roster-campaign.md`. Remove this line when the
  real campaign completes and a decisions entry is appended.
- P1: re-cut query-lane against what now exists. Its entry mechanism (YouTube search enumeration)
  landed as the radar's discovery lane, but its video-level judging, queries / query_videos
  tables, query-rubric and topic dossier did not. Decide which stages survive. Plan: query-lane.md.
- P1: decide the fate of the related-graph BFS expansion. At the new default `--max-hop 1` the
  queue is never populated, so the expansion loop and QueueItem are inert; hop 2 is what this
  run measured as the drift source.
- P2: per-hub yield is now computable (discovered_via_seed survives a verdict) but nothing reads
  it. Rank the candidate queue by the yield of the hub that surfaced it, and demote zero-yield
  roster channels out of the hub set while keeping them in roster.
- P2: fold the 4 single-section stragglers into their consolidated pages
  (token-throughput-bottleneck, reinforcement-learning-environments, llm-knowledge-base,
  eval-driven-development).
- P2: the wiki has no ask layer. The schema over-specifies collect and compile and says nothing
  about querying the compiled vault; disagreement is preserved but marked visibly on only 9 of
  129 concept pages, and convergence has no convention at all. Promote the de facto
  `> 不一致:` blockquote to schema and add a convergence marker.
- P2: this vault carries document type by directory, not a `type:` field, so an OKF-conformant
  agent cannot query it by type; it also lacks the per-folder indexes OKF expects.
- P2: veins.py digest line "candidates (net-new): N" overcounts hold and pre-existing
  rediscoveries. Display only; db writes are correct.
- P2: channel_id extraction is lost on some Shorts and mix-shelf lockups during crawl (graceful
  skip, but candidate loss). Add a second extraction path.
- P2: the vault schema doc (~/.claude/veins-lib/wiki/CLAUDE.md) is gitignored with the runtime
  vault, so the pyramid/consolidation schema amendments are not version-controlled. Decide whether
  to track the schema doc separately from runtime data.
- P2: `curation.py:47 count_sources()` is defined and never called.

## Deferred

- Multi-day new-channel emergence rate, to set the heartbeat cadence. [trigger: the heartbeat has
  run for several weeks]
- Deep paging past the first search results page (needs continuation tokens). [trigger: concept-
  derived queries stop yielding net-new candidates at one page each]
