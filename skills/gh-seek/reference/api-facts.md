# GitHub API facts (measured)

Every number here was printed by scripts/probe.py or scripts/vet_ab.py on the
date given. A constant in vet.py or gh-pulse fetch.py that does not appear
here with its measurement does not exist. Re-run the probes before moving a
constant; do not move one from memory.

Source run: `python3 skills/gh-seek/scripts/probe.py run --out skills/gh-seek/_dev/measure/probes.json --window-days 7`, ran_at 2026-07-23T03:34:48 (probes.json field `ran_at`), measurement window 2026-07-15..2026-07-21 (probes.json field `window`). Every number below comes from this one run.

## rate limits (probe: rate_limit, 2026-07-23)

- core: limit 5000, used 7, remaining 4993
- search: limit 30, used 0, remaining 30
- code_search: limit 10, used 0, remaining 10
- graphql: limit 5000, used 2, remaining 4998

These are the resource buckets returned by `/rate_limit` at probe start. search and code_search are far smaller than core: a sweep that mixes REST search calls with core calls must budget them separately.

## search saturation (probe: saturation, 2026-07-23)

- query: `stars:>50+created:2026-07-15..2026-07-21`
- total_count: 239
- retrievable (items actually paged back): 239
- pages (per-page walk, page/status/items): 1/200/100, 2/200/100, 3/200/39, 4/200/0, 5/200/0, 6/200/0, 7/200/0, 8/200/0, 9/200/0, 10/200/0, 11/422/null
- page11_status: 422
- page11_message (body of that 422): "Only the first 1000 search results are available"

The pages trail is the load-bearing measurement: page 3 (200, 39 items) is the tail of the real 239 results; pages 4 through 10 (200, 0 items each) are valid, non-erroring pages past the real data, still inside the addressable range; only page 11 (422) is refused. So the boundary is not "no more data" (that already happens quietly at page 4 with a 200) but a hard wall at a fixed offset between page 10 and page 11 at per_page=100. GitHub's own error message names the wall directly ("Only the first 1000 search results are available"), so the 1000-result ceiling is read off the API's own words, not assumed from prior knowledge.

Consequence for design: search is a vocabulary mine and a per-partition enumerator, never a full enumerator. Any query whose total_count can approach or exceed 1000 (e.g. a broad stars threshold over a wide date range) needs a partition (see below) to stay under the ceiling; there is no page-past-1000 escape hatch, and pages past the real result count return empty-but-valid rather than erroring, so a paging loop cannot use a non-200 status as its own stopping signal.

## sort stability (probe: sort_stability, 2026-07-23)

- query: `stars:>50+created:2026-07-15..2026-07-21`, sort=stars, order=desc
- run_a: 239 items retrieved, run_b: 239 items retrieved, 10s apart
- jaccard(run_a ids, run_b ids): 1.0

Back-to-back identical queries against the same window returned the identical id set (jaccard 1.0). Consequence: for this window and threshold, sort=stars ordering did not visibly reshuffle results within a 10s gap, so a caller does not need to re-dedupe across an immediate re-run of the same query. This was measured over one 10s gap on one query; it is not evidence about longer gaps or differently-shaped queries.

## partition additivity (probe: partition_additivity, 2026-07-23)

- whole query: `stars:>10+created:2026-07-15..2026-07-21`, whole_total: 1218
- day-by-day parts_sum (same predicate, split into 7 single-day slices): 1218
- per-day total_count: 2026-07-15: 214, 2026-07-16: 233, 2026-07-17: 176, 2026-07-18: 247, 2026-07-19: 119, 2026-07-20: 143, 2026-07-21: 86

whole_total (1218) equals parts_sum (1218) exactly: 0 difference, 0% over the measured 7-day window.

Consequence: date partition is additive within tolerance 0% for this window and threshold, so a windowed sweep that slices by day and unions the results can claim per-window completeness for stars:>10-class queries at this volume, provided each day's slice itself stays under the 1000-result search ceiling above (the largest day here, 247, is well under it).

## field inventory (probe: field_inventory, 2026-07-23)

- search_item_keys (fields present on a `/search/repositories` item): 83 keys, including stargazers_count, forks_count, open_issues_count, created_at, pushed_at, updated_at, language, license, topics, archived, has_wiki/has_issues/has_discussions/has_pages/has_projects, default_branch, owner.
- repo_get_extra_keys (present on `/repos/{owner}/{repo}` but not on the search item): 3 keys only: network_count, subscribers_count, temp_clone_token.
- owner_keys_of_interest (from `/users/{owner}` on the sample owner karpathy): created_at 2010-04-10T17:55:32Z, followers 211852, public_repos 63, type User.

Consequence: which vet signals are free (in the search item), which cost one extra call per repo, which cost one extra call per owner. Nearly every commonly wanted repo-level signal (stars, forks, open issues, license, topics, timestamps, wiki/issue/discussion/pages/projects flags) is already present on the search result item at zero extra cost. A per-repo `/repos/{owner}/{repo}` call only buys network_count, subscribers_count, and temp_clone_token: none of these are typical vet inputs, so a filter pipeline built only from search-item fields spends zero extra core-rate-limit calls per candidate. Owner-level signals (account age, followers, public_repos, account type) require one extra call per distinct owner and are not free.

## per-repo deep calls (probes: starred_at, commit_count, code_search, 2026-07-23)

- starred_at: `GET /repos/{owner}/{repo}/stargazers?per_page=100` with `Accept: application/vnd.github.star+json`, sample repo simonw/llm: status 404, starred_at_present false, link_header empty.
- commit_count: `GET /repos/{owner}/{repo}/commits?per_page=1`, sample repo karpathy/nanoGPT: status 200, Link header carries `rel="last"` pointing at page=210 -- the commit-count trick (per_page=1, read the last-page number off the Link header) yields 210 as the total commit count for one extra call, no pagination needed.
- code_search: `GET /search/code`, q=`"model_context_protocol" language:python`: status 200, elapsed_s 2.9, total_count 517, ratelimit_limit 10, ratelimit_remaining 9 (one call consumed one unit of the 10/min code_search bucket from rate limits above).

The starred_at 404 was re-verified by hand (outside probe.py, not itself a probes.json number) against three different repositories (simonw/llm, torvalds/linux, karpathy/nanoGPT) and against gh's own `gh api` client, all returning the identical 404 with real GitHub response headers (server: github.com, x-github-request-id present) rather than a repo-specific or transport-layer fault; an unauthenticated request to the same endpoint fails with an authentication-required error instead of the public 404. Consequence: starred_at is not obtainable via this endpoint with the current token in this environment; any design that wants star-velocity timestamps must not assume this call succeeds, and the assumption needs re-measurement (a different token type, or a scope/permission check) before any filter depends on it. The commit-count trick and code_search both work as expected and are cheap (1 call each).

## graphql batch cost (probe: graphql_batch, 2026-07-23)

- batch_size: 3 repos (karpathy/nanoGPT, simonw/llm, ggml-org/llama.cpp) in one query, requesting per repo: stargazerCount, forkCount, createdAt, pushedAt, diskUsage, owner.createdAt, defaultBranchRef commit history totalCount (first 1).
- cost: 1 point of the 5000-point graphql bucket, remaining 4997 after the call; errors: null.
- sample_r0 (karpathy/nanoGPT) returned all requested fields including owner.createdAt (2010-04-10T17:55:32Z) and defaultBranchRef.target.history.totalCount (210, matching the REST commit_count trick's 210 for the same repo).

Consequence: batching 3 repos plus their owner createdAt and commit-history totalCount into a single GraphQL query costs only 1 point, versus a minimum of 3+ separate REST calls (repo, owner, commits-Link-header) at 1 core-rate-limit unit each for the equivalent data. Owner createdAt does batch successfully inside the same query (no separate per-owner call needed when using GraphQL). This is a strong argument for doing per-repo deep enrichment via GraphQL batches rather than per-repo REST calls once search-item fields are exhausted.
