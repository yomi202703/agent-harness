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


## measured filter constants (measure: vet_ab.py, 2026-07-23; re-measured 2026-07-23 for Task 4.5, fix-round-1 2026-07-23)

Source run: `python3 skills/gh-seek/scripts/vet_ab.py extract` (ab-signals.json,
extracted_at 2026-07-23T08:56:04), then `python3 skills/gh-seek/scripts/vet_ab.py
evaluate ab-signals.json`. Benchmark: skills/gh-seek/_dev/measure/bench.json,
good=75 (all live), bad=86 (31 live, 55 gone). Every raw API response is cached
under skills/gh-seek/_dev/measure/ab-cache/, keyed by URL path, so re-running
extract cost zero new API calls for the 50 good + 64 bad rows already cached
from the first Task 4 run; only the Task 4.5 additions needed fresh calls, and
gone-status rows cost zero calls regardless (extract_gone_row never touches
the network). Fix-round-1 (this section) changed no extraction and no
ab-signals.json data -- only `vet_ab.py`'s sweep/selection code changed, so
this is the same cached signal vectors, re-swept.

Task 4.5 addition (owner-directed, motivated by a real incident -- see
_dev/decisions.md): two new cohorts, selectable by a `why` prefix and enforced
by `bench.py check` (`BOUGHT_STAR_MIN`/`LOW_STAR_HONEST_MIN`):

- "bought-star" bad cohort (bench.py `BOUGHT_STAR_MIN=15`, delivered 22: 13
  live + 9 gone): repos with independently documented fake/bought stars, drawn
  from the hehao98/StarScout dataset (`domain=suspicious` rows) and Socket's
  "3.7 Million Fake GitHub Stars" report. See _dev/decisions.md for full
  per-entry sourcing.
- "low-star honest" good cohort (bench.py `LOW_STAR_HONEST_MIN=20`,
  delivered 25, all live, stars 0-13): legitimate repos verified by a basis
  independent of any vet signal (paper/arXiv reference-implementation check,
  or GitHub-org identity of a real company). See _dev/decisions.md.

Fix-round-1 (this section): the initial Task 4.5 re-measurement swept
fork_ratio in only its original ">" direction and concluded fork_ratio scored
zero recall on the bought-star cohort -- a misreading. fork_ratio =
forks/stars; the owner's hypothesis (bought stars, near-zero forks, i.e. LOW
fork_ratio) requires sweeping the "<=" direction too, and combining with a
"stars high" condition, since a lone low-fork_ratio clause also flags every
honest never-forked low-star repo. This section corrects that: fork_ratio
and stars_per_day (the two signals whose suspicious direction is not a
priori obvious once a bought-star cohort exists) are now swept in BOTH
directions, and a new 2-signal AND-compound clause shape (`stars>=X AND
fork_ratio<=Y`, and `stars_per_day>=X AND fork_ratio<=Y`) is pre-registered
and grid-swept. The bad-recall>=0.85 / good-fpr<=0.05 targets and the
conservative tie-break are UNCHANGED -- only the candidate space widened.

11 signals were extracted per repo: owner_age_days, repo_age_days, stars,
stars_per_day, fork_ratio, contributors_leq, has_binary_release, commit_count,
bulk_history, typosquat_distance, description_url_only. n_scorable per signal:
75/75 on the good side for every signal (all good rows are live); on the bad
side, 31/86 for every signal except typosquat_distance (86/86, name-only) --
the 55 gone rows cannot be scored on anything else.

The full sweep (every observed threshold per signal AND, for fork_ratio and
stars_per_day, both directions -- this block is regenerated verbatim by
check_facts.py from ab-signals.json and diffed against what is committed
here):

```measured-sweep
### owner_age_days
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<   24           0.000       0.000     31              75
<   100          0.000       0.013     31              75
<   111          0.000       0.027     31              75
<   121          0.032       0.027     31              75
<   134          0.032       0.040     31              75
<   136          0.065       0.040     31              75
<   143          0.065       0.053     31              75
<   158          0.065       0.067     31              75
<   173          0.097       0.067     31              75
<   230          0.097       0.080     31              75
<   231          0.129       0.080     31              75
<   243          0.161       0.080     31              75
<   244          0.194       0.080     31              75
<   247          0.226       0.080     31              75
<   280          0.226       0.093     31              75
<   290          0.226       0.107     31              75
<   344          0.258       0.107     31              75
<   345          0.258       0.120     31              75
<   400          0.258       0.133     31              75
<   418          0.290       0.133     31              75
<   447          0.355       0.133     31              75
<   470          0.387       0.133     31              75
<   531          0.419       0.133     31              75
<   573          0.419       0.147     31              75
<   582          0.419       0.160     31              75
<   591          0.419       0.173     31              75
<   608          0.452       0.173     31              75
<   648          0.452       0.187     31              75
<   745          0.484       0.187     31              75
<   904          0.484       0.200     31              75
<   974          0.484       0.213     31              75
<   990          0.484       0.227     31              75
<   1009         0.516       0.227     31              75
<   1129         0.548       0.227     31              75
<   1130         0.548       0.240     31              75
<   1149         0.548       0.253     31              75
<   1159         0.548       0.267     31              75
<   1195         0.548       0.280     31              75
<   1206         0.548       0.293     31              75
<   1233         0.548       0.307     31              75
<   1238         0.548       0.320     31              75
<   1264         0.548       0.333     31              75
<   1448         0.548       0.347     31              75
<   1476         0.581       0.347     31              75
<   1543         0.581       0.360     31              75
<   1553         0.581       0.373     31              75
<   1814         0.581       0.387     31              75
<   1947         0.613       0.387     31              75
<   1979         0.613       0.400     31              75
<   2004         0.613       0.413     31              75
<   2024         0.613       0.427     31              75
<   2032         0.613       0.440     31              75
<   2155         0.613       0.453     31              75
<   2181         0.645       0.453     31              75
<   2253         0.677       0.453     31              75
<   2299         0.710       0.453     31              75
<   2325         0.742       0.453     31              75
<   2474         0.742       0.467     31              75
<   2571         0.774       0.467     31              75
<   2649         0.774       0.480     31              75
<   2849         0.806       0.480     31              75
<   3043         0.806       0.493     31              75
<   3066         0.806       0.507     31              75
<   3223         0.839       0.507     31              75
<   3379         0.839       0.520     31              75
<   3419         0.839       0.533     31              75
<   3447         0.903       0.533     31              75
<   3658         0.903       0.547     31              75
<   3736         0.903       0.560     31              75
<   3828         0.903       0.573     31              75
<   3876         0.903       0.680     31              75
<   4200         0.903       0.693     31              75
<   4607         0.903       0.747     31              75
<   4667         0.903       0.787     31              75
<   4673         0.903       0.813     31              75
<   4767         0.903       0.827     31              75
<   4846         0.903       0.840     31              75
<   5011         0.903       0.853     31              75
<   5186         0.903       0.867     31              75
<   5187         0.903       0.880     31              75
<   5258         0.935       0.880     31              75
<   5265         0.968       0.880     31              75
<   5293         0.968       0.907     31              75
<   5495         0.968       0.920     31              75
<   5600         1.000       0.920     31              75
<   5828         1.000       0.933     31              75
<   5933         1.000       0.947     31              75
<   6012         1.000       0.960     31              75
<   6186         1.000       0.973     31              75
<   6587         1.000       0.987     31              75

### repo_age_days
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<   2            0.000       0.000     31              75
<   11           0.000       0.013     31              75
<   13           0.000       0.027     31              75
<   20           0.000       0.040     31              75
<   21           0.000       0.053     31              75
<   23           0.000       0.067     31              75
<   28           0.000       0.080     31              75
<   32           0.000       0.093     31              75
<   37           0.000       0.107     31              75
<   40           0.000       0.133     31              75
<   44           0.000       0.147     31              75
<   51           0.000       0.160     31              75
<   54           0.000       0.173     31              75
<   57           0.000       0.187     31              75
<   61           0.000       0.200     31              75
<   64           0.000       0.213     31              75
<   75           0.000       0.240     31              75
<   76           0.000       0.253     31              75
<   84           0.000       0.267     31              75
<   86           0.000       0.280     31              75
<   94           0.032       0.280     31              75
<   96           0.032       0.293     31              75
<   98           0.032       0.307     31              75
<   99           0.032       0.320     31              75
<   100          0.032       0.333     31              75
<   103          0.032       0.347     31              75
<   107          0.032       0.373     31              75
<   109          0.032       0.387     31              75
<   110          0.032       0.400     31              75
<   111          0.032       0.413     31              75
<   113          0.065       0.413     31              75
<   115          0.065       0.440     31              75
<   116          0.065       0.453     31              75
<   118          0.065       0.467     31              75
<   128          0.065       0.480     31              75
<   133          0.065       0.493     31              75
<   134          0.065       0.507     31              75
<   137          0.097       0.507     31              75
<   145          0.097       0.520     31              75
<   147          0.097       0.533     31              75
<   149          0.097       0.547     31              75
<   156          0.097       0.560     31              75
<   157          0.097       0.573     31              75
<   181          0.129       0.573     31              75
<   185          0.129       0.587     31              75
<   230          0.129       0.600     31              75
<   241          0.161       0.600     31              75
<   243          0.194       0.600     31              75
<   244          0.226       0.600     31              75
<   359          0.258       0.600     31              75
<   365          0.258       0.613     31              75
<   382          0.258       0.627     31              75
<   388          0.290       0.627     31              75
<   397          0.290       0.640     31              75
<   400          0.290       0.653     31              75
<   418          0.323       0.653     31              75
<   441          0.387       0.653     31              75
<   447          0.387       0.667     31              75
<   464          0.419       0.667     31              75
<   470          0.452       0.667     31              75
<   571          0.484       0.667     31              75
<   587          0.484       0.680     31              75
<   589          0.484       0.693     31              75
<   629          0.516       0.693     31              75
<   648          0.516       0.707     31              75
<   651          0.548       0.707     31              75
<   659          0.581       0.707     31              75
<   811          0.581       0.720     31              75
<   828          0.613       0.720     31              75
<   840          0.613       0.733     31              75
<   861          0.645       0.733     31              75
<   863          0.645       0.747     31              75
<   915          0.645       0.760     31              75
<   983          0.677       0.760     31              75
<   993          0.710       0.760     31              75
<   996          0.710       0.773     31              75
<   1020         0.742       0.787     31              75
<   1095         0.742       0.800     31              75
<   1118         0.742       0.813     31              75
<   1122         0.742       0.827     31              75
<   1131         0.742       0.840     31              75
<   1151         0.742       0.853     31              75
<   1197         0.742       0.867     31              75
<   1224         0.742       0.880     31              75
<   1259         0.742       0.893     31              75
<   1325         0.742       0.907     31              75
<   1374         0.742       0.920     31              75
<   1459         0.742       0.933     31              75
<   1479         0.774       0.933     31              75
<   1523         0.806       0.933     31              75
<   1574         0.839       0.933     31              75
<   1747         0.839       0.947     31              75
<   1891         0.871       0.947     31              75
<   1984         0.903       0.947     31              75
<   2253         0.935       0.947     31              75
<   2337         0.968       0.947     31              75
<   2396         0.968       0.960     31              75
<   2568         1.000       0.960     31              75
<   2813         1.000       0.973     31              75
<   2823         1.000       0.987     31              75

### stars
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<   0            0.000       0.000     31              75
<   1            0.290       0.027     31              75
<   2            0.419       0.040     31              75
<   3            0.419       0.053     31              75
<   4            0.419       0.080     31              75
<   5            0.452       0.107     31              75
<   6            0.484       0.133     31              75
<   7            0.484       0.160     31              75
<   8            0.484       0.200     31              75
<   9            0.484       0.227     31              75
<   10           0.484       0.240     31              75
<   11           0.484       0.293     31              75
<   12           0.548       0.307     31              75
<   13           0.548       0.320     31              75
<   15           0.548       0.333     31              75
<   20           0.581       0.333     31              75
<   22           0.613       0.333     31              75
<   23           0.645       0.333     31              75
<   25           0.677       0.333     31              75
<   26           0.710       0.333     31              75
<   136          0.742       0.333     31              75
<   147          0.774       0.333     31              75
<   163          0.806       0.333     31              75
<   167          0.806       0.347     31              75
<   170          0.839       0.347     31              75
<   172          0.871       0.347     31              75
<   179          0.871       0.360     31              75
<   187          0.871       0.373     31              75
<   195          0.871       0.387     31              75
<   204          0.903       0.400     31              75
<   211          0.903       0.413     31              75
<   221          0.903       0.427     31              75
<   234          0.903       0.440     31              75
<   252          0.903       0.453     31              75
<   270          0.903       0.467     31              75
<   283          0.903       0.480     31              75
<   301          0.903       0.493     31              75
<   315          0.903       0.507     31              75
<   348          0.903       0.520     31              75
<   372          0.903       0.533     31              75
<   412          0.903       0.547     31              75
<   447          0.903       0.560     31              75
<   486          0.903       0.573     31              75
<   546          0.903       0.587     31              75
<   599          0.903       0.600     31              75
<   665          0.903       0.613     31              75
<   691          0.935       0.613     31              75
<   784          0.935       0.627     31              75
<   868          0.935       0.640     31              75
<   998          0.935       0.653     31              75
<   6864         0.935       0.667     31              75
<   8541         0.968       0.667     31              75
<   69473        1.000       0.667     31              75
<   71945        1.000       0.680     31              75
<   72610        1.000       0.693     31              75
<   73454        1.000       0.707     31              75
<   77611        1.000       0.720     31              75
<   81145        1.000       0.733     31              75
<   81719        1.000       0.747     31              75
<   86891        1.000       0.760     31              75
<   87817        1.000       0.773     31              75
<   92061        1.000       0.787     31              75
<   93784        1.000       0.800     31              75
<   94095        1.000       0.813     31              75
<   98641        1.000       0.827     31              75
<   99577        1.000       0.840     31              75
<   106113       1.000       0.853     31              75
<   142336       1.000       0.867     31              75
<   146355       1.000       0.880     31              75
<   149793       1.000       0.893     31              75
<   154466       1.000       0.907     31              75
<   162843       1.000       0.920     31              75
<   166214       1.000       0.933     31              75
<   176655       1.000       0.947     31              75
<   185651       1.000       0.960     31              75
<   218903       1.000       0.973     31              75
<   232182       1.000       0.987     31              75

### stars_per_day
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<=  0.000000     0.290       0.027     31              75
<=  0.002128     0.323       0.027     31              75
<=  0.002155     0.355       0.027     31              75
<=  0.002392     0.387       0.027     31              75
<=  0.002726     0.387       0.040     31              75
<=  0.003555     0.387       0.053     31              75
<=  0.004098     0.419       0.053     31              75
<=  0.005563     0.419       0.067     31              75
<=  0.006353     0.419       0.080     31              75
<=  0.008877     0.452       0.080     31              75
<=  0.010040     0.452       0.093     31              75
<=  0.010622     0.452       0.107     31              75
<=  0.011593     0.484       0.107     31              75
<=  0.012085     0.484       0.120     31              75
<=  0.012500     0.516       0.120     31              75
<=  0.013928     0.516       0.133     31              75
<=  0.014445     0.548       0.133     31              75
<=  0.014883     0.581       0.133     31              75
<=  0.015113     0.581       0.147     31              75
<=  0.018739     0.581       0.160     31              75
<=  0.025432     0.613       0.160     31              75
<=  0.027027     0.613       0.173     31              75
<=  0.031250     0.613       0.187     31              75
<=  0.035088     0.613       0.200     31              75
<=  0.046512     0.645       0.200     31              75
<=  0.046875     0.645       0.213     31              75
<=  0.047826     0.677       0.213     31              75
<=  0.053333     0.677       0.227     31              75
<=  0.060403     0.677       0.240     31              75
<=  0.061728     0.710       0.240     31              75
<=  0.082090     0.742       0.240     31              75
<=  0.083333     0.742       0.253     31              75
<=  0.091954     0.774       0.253     31              75
<=  0.108108     0.774       0.267     31              75
<=  0.133653     0.806       0.267     31              75
<=  0.148148     0.806       0.280     31              75
<=  0.167671     0.839       0.280     31              75
<=  0.175000     0.871       0.280     31              75
<=  0.209618     0.903       0.280     31              75
<=  0.217391     0.903       0.293     31              75
<=  0.285714     0.903       0.320     31              75
<=  0.351666     0.935       0.320     31              75
<=  0.500000     0.935       0.333     31              75
<=  1.217687     0.935       0.347     31              75
<=  1.495652     0.935       0.360     31              75
<=  1.654867     0.935       0.373     31              75
<=  1.862069     0.935       0.387     31              75
<=  1.893204     0.935       0.400     31              75
<=  1.929487     0.935       0.413     31              75
<=  2.017241     0.935       0.427     31              75
<=  2.144737     0.935       0.440     31              75
<=  2.170213     0.935       0.453     31              75
<=  2.540146     0.935       0.467     31              75
<=  2.864775     0.968       0.467     31              75
<=  3.476636     0.968       0.480     31              75
<=  3.491525     0.968       0.493     31              75
<=  4.105263     0.968       0.507     31              75
<=  4.339806     0.968       0.520     31              75
<=  4.639344     0.968       0.533     31              75
<=  4.909091     0.968       0.547     31              75
<=  4.921875     0.968       0.560     31              75
<=  4.941176     0.968       0.573     31              75
<=  5.300885     0.968       0.587     31              75
<=  5.398438     0.968       0.600     31              75
<=  6.593750     0.968       0.613     31              75
<=  8.857143     0.968       0.627     31              75
<=  9.334426     1.000       0.627     31              75
<=  9.980000     1.000       0.640     31              75
<=  17.818182    1.000       0.653     31              75
<=  20.090909    1.000       0.667     31              75
<=  57.684378    1.000       0.680     31              75
<=  62.140429    1.000       0.693     31              75
<=  63.817550    1.000       0.707     31              75
<=  69.015886    1.000       0.720     31              75
<=  71.746242    1.000       0.733     31              75
<=  90.937900    1.000       0.747     31              75
<=  94.911731    1.000       0.760     31              75
<=  103.592431   1.000       0.773     31              75
<=  114.300116   1.000       0.787     31              75
<=  125.140351   1.000       0.800     31              75
<=  125.444528   1.000       0.813     31              75
<=  143.485294   1.000       0.827     31              75
<=  151.675654   1.000       0.840     31              75
<=  157.446524   1.000       0.853     31              75
<=  164.789842   1.000       0.867     31              75
<=  168.701113   1.000       0.880     31              75
<=  175.988662   1.000       0.893     31              75
<=  185.425258   1.000       0.907     31              75
<=  186.553140   1.000       0.920     31              75
<=  401.160221   1.000       0.933     31              75
<=  599.734247   1.000       0.947     31              75
<=  844.596330   1.000       0.960     31              75
<=  852.581818   1.000       0.973     31              75
<=  1255.037838  1.000       0.987     31              75
<=  2195.425000  1.000       1.000     31              75
>   0.000000     0.710       0.973     31              75
>   0.002128     0.677       0.973     31              75
>   0.002155     0.645       0.973     31              75
>   0.002392     0.613       0.973     31              75
>   0.002726     0.613       0.960     31              75
>   0.003555     0.613       0.947     31              75
>   0.004098     0.581       0.947     31              75
>   0.005563     0.581       0.933     31              75
>   0.006353     0.581       0.920     31              75
>   0.008877     0.548       0.920     31              75
>   0.010040     0.548       0.907     31              75
>   0.010622     0.548       0.893     31              75
>   0.011593     0.516       0.893     31              75
>   0.012085     0.516       0.880     31              75
>   0.012500     0.484       0.880     31              75
>   0.013928     0.484       0.867     31              75
>   0.014445     0.452       0.867     31              75
>   0.014883     0.419       0.867     31              75
>   0.015113     0.419       0.853     31              75
>   0.018739     0.419       0.840     31              75
>   0.025432     0.387       0.840     31              75
>   0.027027     0.387       0.827     31              75
>   0.031250     0.387       0.813     31              75
>   0.035088     0.387       0.800     31              75
>   0.046512     0.355       0.800     31              75
>   0.046875     0.355       0.787     31              75
>   0.047826     0.323       0.787     31              75
>   0.053333     0.323       0.773     31              75
>   0.060403     0.323       0.760     31              75
>   0.061728     0.290       0.760     31              75
>   0.082090     0.258       0.760     31              75
>   0.083333     0.258       0.747     31              75
>   0.091954     0.226       0.747     31              75
>   0.108108     0.226       0.733     31              75
>   0.133653     0.194       0.733     31              75
>   0.148148     0.194       0.720     31              75
>   0.167671     0.161       0.720     31              75
>   0.175000     0.129       0.720     31              75
>   0.209618     0.097       0.720     31              75
>   0.217391     0.097       0.707     31              75
>   0.285714     0.097       0.680     31              75
>   0.351666     0.065       0.680     31              75
>   0.500000     0.065       0.667     31              75
>   1.217687     0.065       0.653     31              75
>   1.495652     0.065       0.640     31              75
>   1.654867     0.065       0.627     31              75
>   1.862069     0.065       0.613     31              75
>   1.893204     0.065       0.600     31              75
>   1.929487     0.065       0.587     31              75
>   2.017241     0.065       0.573     31              75
>   2.144737     0.065       0.560     31              75
>   2.170213     0.065       0.547     31              75
>   2.540146     0.065       0.533     31              75
>   2.864775     0.032       0.533     31              75
>   3.476636     0.032       0.520     31              75
>   3.491525     0.032       0.507     31              75
>   4.105263     0.032       0.493     31              75
>   4.339806     0.032       0.480     31              75
>   4.639344     0.032       0.467     31              75
>   4.909091     0.032       0.453     31              75
>   4.921875     0.032       0.440     31              75
>   4.941176     0.032       0.427     31              75
>   5.300885     0.032       0.413     31              75
>   5.398438     0.032       0.400     31              75
>   6.593750     0.032       0.387     31              75
>   8.857143     0.032       0.373     31              75
>   9.334426     0.000       0.373     31              75
>   9.980000     0.000       0.360     31              75
>   17.818182    0.000       0.347     31              75
>   20.090909    0.000       0.333     31              75
>   57.684378    0.000       0.320     31              75
>   62.140429    0.000       0.307     31              75
>   63.817550    0.000       0.293     31              75
>   69.015886    0.000       0.280     31              75
>   71.746242    0.000       0.267     31              75
>   90.937900    0.000       0.253     31              75
>   94.911731    0.000       0.240     31              75
>   103.592431   0.000       0.227     31              75
>   114.300116   0.000       0.213     31              75
>   125.140351   0.000       0.200     31              75
>   125.444528   0.000       0.187     31              75
>   143.485294   0.000       0.173     31              75
>   151.675654   0.000       0.160     31              75
>   157.446524   0.000       0.147     31              75
>   164.789842   0.000       0.133     31              75
>   168.701113   0.000       0.120     31              75
>   175.988662   0.000       0.107     31              75
>   185.425258   0.000       0.093     31              75
>   186.553140   0.000       0.080     31              75
>   401.160221   0.000       0.067     31              75
>   599.734247   0.000       0.053     31              75
>   844.596330   0.000       0.040     31              75
>   852.581818   0.000       0.027     31              75
>   1255.037838  0.000       0.013     31              75
>   2195.425000  0.000       0.000     31              75

### fork_ratio
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<=  0.000000     0.581       0.107     31              75
<=  0.013534     0.613       0.107     31              75
<=  0.022059     0.645       0.107     31              75
<=  0.022634     0.645       0.120     31              75
<=  0.027211     0.677       0.120     31              75
<=  0.028571     0.677       0.133     31              75
<=  0.043651     0.677       0.147     31              75
<=  0.054750     0.677       0.160     31              75
<=  0.056745     0.677       0.173     31              75
<=  0.056964     0.677       0.187     31              75
<=  0.061224     0.677       0.200     31              75
<=  0.061350     0.677       0.213     31              75
<=  0.061626     0.710       0.213     31              75
<=  0.062212     0.710       0.227     31              75
<=  0.062264     0.710       0.240     31              75
<=  0.063953     0.710       0.253     31              75
<=  0.068447     0.710       0.267     31              75
<=  0.074074     0.710       0.280     31              75
<=  0.077957     0.710       0.293     31              75
<=  0.080569     0.710       0.307     31              75
<=  0.090909     0.710       0.320     31              75
<=  0.094368     0.742       0.320     31              75
<=  0.095238     0.742       0.333     31              75
<=  0.095406     0.742       0.347     31              75
<=  0.096584     0.742       0.360     31              75
<=  0.096936     0.742       0.373     31              75
<=  0.098291     0.742       0.387     31              75
<=  0.102750     0.742       0.400     31              75
<=  0.102941     0.742       0.413     31              75
<=  0.106796     0.742       0.427     31              75
<=  0.108597     0.742       0.440     31              75
<=  0.109987     0.742       0.453     31              75
<=  0.111732     0.742       0.467     31              75
<=  0.116557     0.742       0.480     31              75
<=  0.122063     0.742       0.493     31              75
<=  0.122995     0.742       0.507     31              75
<=  0.125000     0.742       0.533     31              75
<=  0.127488     0.742       0.547     31              75
<=  0.127877     0.742       0.560     31              75
<=  0.128257     0.742       0.573     31              75
<=  0.129255     0.742       0.587     31              75
<=  0.136128     0.742       0.600     31              75
<=  0.140805     0.742       0.613     31              75
<=  0.142857     0.742       0.627     31              75
<=  0.143177     0.742       0.640     31              75
<=  0.145065     0.742       0.653     31              75
<=  0.147849     0.742       0.667     31              75
<=  0.148718     0.742       0.680     31              75
<=  0.150000     0.774       0.680     31              75
<=  0.152501     0.774       0.693     31              75
<=  0.153529     0.774       0.707     31              75
<=  0.157591     0.774       0.720     31              75
<=  0.162179     0.774       0.733     31              75
<=  0.166409     0.774       0.747     31              75
<=  0.176080     0.774       0.760     31              75
<=  0.181818     0.839       0.760     31              75
<=  0.189376     0.839       0.773     31              75
<=  0.193177     0.839       0.787     31              75
<=  0.200000     0.871       0.800     31              75
<=  0.208741     0.871       0.813     31              75
<=  0.226951     0.871       0.827     31              75
<=  0.248170     0.871       0.840     31              75
<=  0.250000     0.871       0.853     31              75
<=  0.285714     0.871       0.867     31              75
<=  0.300000     0.871       0.880     31              75
<=  0.333333     0.871       0.907     31              75
<=  0.400000     0.871       0.920     31              75
<=  0.428571     0.871       0.933     31              75
<=  0.500000     0.871       0.947     31              75
<=  1.000000     0.968       0.973     31              75
<=  1.066667     1.000       0.973     31              75
<=  1.100000     1.000       0.987     31              75
<=  2.200000     1.000       1.000     31              75
>   0.000000     0.419       0.893     31              75
>   0.013534     0.387       0.893     31              75
>   0.022059     0.355       0.893     31              75
>   0.022634     0.355       0.880     31              75
>   0.027211     0.323       0.880     31              75
>   0.028571     0.323       0.867     31              75
>   0.043651     0.323       0.853     31              75
>   0.054750     0.323       0.840     31              75
>   0.056745     0.323       0.827     31              75
>   0.056964     0.323       0.813     31              75
>   0.061224     0.323       0.800     31              75
>   0.061350     0.323       0.787     31              75
>   0.061626     0.290       0.787     31              75
>   0.062212     0.290       0.773     31              75
>   0.062264     0.290       0.760     31              75
>   0.063953     0.290       0.747     31              75
>   0.068447     0.290       0.733     31              75
>   0.074074     0.290       0.720     31              75
>   0.077957     0.290       0.707     31              75
>   0.080569     0.290       0.693     31              75
>   0.090909     0.290       0.680     31              75
>   0.094368     0.258       0.680     31              75
>   0.095238     0.258       0.667     31              75
>   0.095406     0.258       0.653     31              75
>   0.096584     0.258       0.640     31              75
>   0.096936     0.258       0.627     31              75
>   0.098291     0.258       0.613     31              75
>   0.102750     0.258       0.600     31              75
>   0.102941     0.258       0.587     31              75
>   0.106796     0.258       0.573     31              75
>   0.108597     0.258       0.560     31              75
>   0.109987     0.258       0.547     31              75
>   0.111732     0.258       0.533     31              75
>   0.116557     0.258       0.520     31              75
>   0.122063     0.258       0.507     31              75
>   0.122995     0.258       0.493     31              75
>   0.125000     0.258       0.467     31              75
>   0.127488     0.258       0.453     31              75
>   0.127877     0.258       0.440     31              75
>   0.128257     0.258       0.427     31              75
>   0.129255     0.258       0.413     31              75
>   0.136128     0.258       0.400     31              75
>   0.140805     0.258       0.387     31              75
>   0.142857     0.258       0.373     31              75
>   0.143177     0.258       0.360     31              75
>   0.145065     0.258       0.347     31              75
>   0.147849     0.258       0.333     31              75
>   0.148718     0.258       0.320     31              75
>   0.150000     0.226       0.320     31              75
>   0.152501     0.226       0.307     31              75
>   0.153529     0.226       0.293     31              75
>   0.157591     0.226       0.280     31              75
>   0.162179     0.226       0.267     31              75
>   0.166409     0.226       0.253     31              75
>   0.176080     0.226       0.240     31              75
>   0.181818     0.161       0.240     31              75
>   0.189376     0.161       0.227     31              75
>   0.193177     0.161       0.213     31              75
>   0.200000     0.129       0.200     31              75
>   0.208741     0.129       0.187     31              75
>   0.226951     0.129       0.173     31              75
>   0.248170     0.129       0.160     31              75
>   0.250000     0.129       0.147     31              75
>   0.285714     0.129       0.133     31              75
>   0.300000     0.129       0.120     31              75
>   0.333333     0.129       0.093     31              75
>   0.400000     0.129       0.080     31              75
>   0.428571     0.129       0.067     31              75
>   0.500000     0.129       0.053     31              75
>   1.000000     0.032       0.027     31              75
>   1.066667     0.000       0.027     31              75
>   1.100000     0.000       0.013     31              75
>   2.200000     0.000       0.000     31              75

### contributors_leq
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<=  0            0.129       0.013     31              75
<=  1            0.742       0.293     31              75
<=  2            1.000       1.000     31              75

### has_binary_release
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
==  True         0.000       0.067     31              75

### commit_count
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<   1            0.000       0.000     31              75
<   2            0.032       0.093     31              75
<   3            0.065       0.160     31              75
<   6            0.129       0.187     31              75
<   9            0.129       0.200     31              75
<   10           0.161       0.200     31              75
<   11           0.161       0.213     31              75
<   12           0.194       0.227     31              75
<   13           0.258       0.227     31              75
<   15           0.258       0.240     31              75
<   17           0.258       0.253     31              75
<   18           0.258       0.267     31              75
<   19           0.290       0.267     31              75
<   25           0.290       0.280     31              75
<   29           0.290       0.293     31              75
<   32           0.290       0.307     31              75
<   37           0.290       0.320     31              75
<   42           0.323       0.333     31              75
<   49           0.323       0.347     31              75
<   54           0.355       0.347     31              75
<   61           0.355       0.360     31              75
<   62           0.355       0.373     31              75
<   63           0.355       0.387     31              75
<   92           0.355       0.400     31              75
<   94           0.355       0.413     31              75
<   96           0.387       0.413     31              75
<   100          0.387       0.427     31              75
<   103          0.387       0.440     31              75
<   112          0.387       0.453     31              75
<   113          0.419       0.453     31              75
<   145          0.452       0.453     31              75
<   154          0.452       0.467     31              75
<   165          0.452       0.480     31              75
<   181          0.452       0.493     31              75
<   193          0.452       0.507     31              75
<   198          0.452       0.520     31              75
<   206          0.452       0.533     31              75
<   212          0.452       0.547     31              75
<   230          0.484       0.547     31              75
<   252          0.484       0.560     31              75
<   257          0.484       0.573     31              75
<   282          0.484       0.587     31              75
<   303          0.516       0.587     31              75
<   345          0.548       0.587     31              75
<   369          0.548       0.600     31              75
<   375          0.548       0.613     31              75
<   397          0.548       0.627     31              75
<   443          0.581       0.627     31              75
<   483          0.581       0.640     31              75
<   487          0.581       0.653     31              75
<   547          0.613       0.653     31              75
<   591          0.613       0.667     31              75
<   608          0.613       0.680     31              75
<   669          0.645       0.680     31              75
<   767          0.645       0.693     31              75
<   914          0.645       0.707     31              75
<   962          0.645       0.720     31              75
<   1057         0.645       0.733     31              75
<   1097         0.645       0.747     31              75
<   1237         0.677       0.747     31              75
<   1275         0.677       0.760     31              75
<   1371         0.710       0.760     31              75
<   1600         0.710       0.773     31              75
<   1734         0.742       0.773     31              75
<   2276         0.774       0.773     31              75
<   2738         0.774       0.787     31              75
<   3071         0.774       0.800     31              75
<   3411         0.774       0.813     31              75
<   5561         0.806       0.813     31              75
<   5972         0.806       0.827     31              75
<   6367         0.806       0.840     31              75
<   6944         0.806       0.853     31              75
<   7075         0.839       0.853     31              75
<   7722         0.839       0.867     31              75
<   7753         0.871       0.867     31              75
<   8293         0.871       0.880     31              75
<   8843         0.903       0.880     31              75
<   9858         0.903       0.893     31              75
<   11905        0.903       0.907     31              75
<   12014        0.903       0.920     31              75
<   16451        0.903       0.933     31              75
<   16980        0.903       0.947     31              75
<   17201        0.903       0.960     31              75
<   19003        0.903       0.973     31              75
<   23208        0.903       0.987     31              75
<   23449        0.935       0.987     31              75
<   24554        0.935       1.000     31              75
<   33688        0.968       1.000     31              75

### bulk_history
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
==  True         0.032       0.107     31              75

### typosquat_distance
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<=  0.125000     0.012       0.000     86              75
<=  0.166667     0.012       0.027     86              75
<=  0.176471     0.012       0.040     86              75
<=  0.222222     0.012       0.053     86              75
<=  0.266667     0.023       0.053     86              75
<=  0.285714     0.023       0.067     86              75
<=  0.294118     0.023       0.080     86              75
<=  0.320000     0.023       0.093     86              75
<=  0.333333     0.023       0.133     86              75
<=  0.363636     0.023       0.173     86              75
<=  0.375000     0.023       0.200     86              75
<=  0.380952     0.023       0.213     86              75
<=  0.384615     0.023       0.227     86              75
<=  0.400000     0.035       0.240     86              75
<=  0.416667     0.035       0.267     86              75
<=  0.421053     0.035       0.280     86              75
<=  0.428571     0.047       0.307     86              75
<=  0.437500     0.047       0.320     86              75
<=  0.444444     0.058       0.347     86              75
<=  0.454545     0.058       0.360     86              75
<=  0.461538     0.070       0.360     86              75
<=  0.466667     0.070       0.373     86              75
<=  0.500000     0.151       0.520     86              75
<=  0.529412     0.163       0.520     86              75
<=  0.538462     0.221       0.547     86              75
<=  0.545455     0.221       0.587     86              75
<=  0.550000     0.233       0.587     86              75
<=  0.555556     0.267       0.667     86              75
<=  0.562500     0.279       0.667     86              75
<=  0.565217     0.291       0.667     86              75
<=  0.571429     0.302       0.720     86              75
<=  0.575758     0.302       0.733     86              75
<=  0.578947     0.314       0.733     86              75
<=  0.583333     0.314       0.787     86              75
<=  0.588235     0.337       0.813     86              75
<=  0.590909     0.349       0.813     86              75
<=  0.600000     0.407       0.853     86              75
<=  0.611111     0.430       0.853     86              75
<=  0.619048     0.453       0.853     86              75
<=  0.620690     0.453       0.867     86              75
<=  0.625000     0.477       0.893     86              75
<=  0.628571     0.488       0.893     86              75
<=  0.629630     0.500       0.893     86              75
<=  0.631579     0.512       0.907     86              75
<=  0.636364     0.581       0.933     86              75
<=  0.638889     0.593       0.933     86              75
<=  0.640000     0.605       0.933     86              75
<=  0.642857     0.640       0.947     86              75
<=  0.647059     0.651       0.947     86              75
<=  0.650000     0.663       0.947     86              75
<=  0.652174     0.674       0.947     86              75
<=  0.653846     0.674       0.960     86              75
<=  0.655172     0.709       0.960     86              75
<=  0.666667     0.733       0.960     86              75
<=  0.675676     0.744       0.960     86              75
<=  0.677419     0.756       0.973     86              75
<=  0.678571     0.756       0.987     86              75
<=  0.681818     0.767       0.987     86              75
<=  0.687500     0.779       0.987     86              75
<=  0.692308     0.791       1.000     86              75
<=  0.705882     0.837       1.000     86              75
<=  0.717949     0.849       1.000     86              75
<=  0.722222     0.860       1.000     86              75
<=  0.724638     0.872       1.000     86              75
<=  0.727273     0.884       1.000     86              75
<=  0.732143     0.895       1.000     86              75
<=  0.757143     0.907       1.000     86              75
<=  0.760000     0.942       1.000     86              75
<=  0.762712     0.953       1.000     86              75
<=  0.764706     0.988       1.000     86              75
<=  0.774648     1.000       1.000     86              75

### description_url_only
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
==  True         0.129       0.000     31              75
```

Two-and-three-signal OR combinations of the strongest single-signal clauses
(also regenerated and diffed by check_facts.py):

```measured-combinations
['stars', 'stars_per_day']: bad_recall=0.419 good_fpr=0.040 n_scorable_bad=31 n_scorable_good=75
['stars', 'stars_per_day', 'contributors_leq']: bad_recall=0.419 good_fpr=0.053 n_scorable_bad=31 n_scorable_good=75
```

New: the stars-vs-fork_ratio AND-compound grid sweep (pre-registered
this fix round, also regenerated and diffed by check_facts.py) -- a single
clause of the shape `(primary_signal primary_op X) AND (secondary_signal
secondary_op Y)`, grid-swept over every observed threshold pair, selected by
the identical rule (meet the target and pick least-aggressive-on-both-legs;
else max recall under the cap):

```measured-and-combo
### stars>=X_AND_fork_ratio<=Y
winner: stars >= 22 AND fork_ratio <= 0.027211 -- bad_recall=0.323 good_fpr=0.013 n_scorable_bad=31 n_scorable_good=75

### stars_per_day>=X_AND_fork_ratio<=Y
winner: stars_per_day >= 0.046512 AND fork_ratio <= 0.022059 -- bad_recall=0.194 good_fpr=0.040 n_scorable_bad=31 n_scorable_good=75
```

Selection rule (unchanged from Task 4, fixed before this and every re-run):
choose the smallest gate with bad-recall >= 0.85 at good-fpr <= 0.05 on
scorable rows; else the max-recall gate under the fpr cap, shortfall recorded
honestly. Among thresholds/candidates that already clear that bar, the rule
prefers the LEAST aggressive one; see _dev/decisions.md's 2026-07-23
fix-round-1 (Task 4) entry for why. The candidate pool this run spans plain
single-signal clauses (now including both fork_ratio/stars_per_day
directions), 2-3 signal OR-of-singles combinations, the AND-compound clause
alone, and the AND-compound clause OR'd with the strongest single-signal
clause -- all evaluated under the same rule, side by side.

Result: still SHORTFALL under the strict rule, but the owner's fork
intuition is now directionally CONFIRMED, and a combined gate comes very
close to the target. `stars < 2` remains the formal winner among
ELIGIBLE (good-fpr<=0.05) candidates (bad_recall=0.419, good_fpr=0.040
pooled) because every stronger candidate exceeds the fpr cap. The single
AND-compound clause `stars>=22 AND fork_ratio<=0.027` alone reaches
bad_recall=0.323 pooled at good_fpr=0.013 -- modest pooled recall, but on
the bought-star cohort alone this single compound clause reaches
bad_recall=0.769 (10/13), dramatically higher than fork_ratio's own
0.000 in the wrong direction and higher than `stars<2`'s 0.000 on the same
cohort. This is the owner's hypothesis, measured correctly: bought-star
repos really do separate on "stars without forks" once direction and a
stars-high condition are both accounted for.

NEAR_TARGET_COMBINED_GATE: OR'ing `stars<2` with this AND-compound
clause (`stars<2 OR (stars>=22 AND fork_ratio<=0.027)`) reaches
bad_recall=0.742 at good_fpr=0.053 pooled -- close to, but not clearing, the
target (0.85 recall) and just outside the fpr cap (0.053 > 0.05, by 3 good
rows out of 75). Per-cohort false-positive split (4 flagged good rows total,
matching 4/75=0.053): top-tier 0/25, mid-tier 1/25 (`GizClaw/flowcraft`,
486 stars/11 forks -- flagged solely by the AND-compound leg, since
`stars<2` cannot fire on a 486-star repo), low-star-honest 3/25
(`facebookresearch/hst-bench`, `facebookresearch/SaliMory`,
`apple/ml-calibatt` -- all three already misflagged by `stars<2` alone,
0/1/0 stars respectively; the AND-compound leg contributes none of these
three). Correction: an earlier version of this section claimed the
AND-compound leg "adds zero further false positives among top/mid-tier";
that was wrong -- `GizClaw/flowcraft` is a real, AND-compound-attributable
mid-tier false positive. See _dev/decisions.md's dated correction entry.
Adoption status: this combined gate IS the deployed measured-gate below,
by explicit owner ruling (recorded in _dev/decisions.md and
docs/decisions/), which waived the pre-registered good-fpr<=0.05 cap in
favor of the measured 0.053. The selection rule itself never cleared it:
under the un-waived rule the formal winner remains `stars<2` alone, and
that distinction is preserved in the sweep tables so the waiver stays
visible as a waiver, never dressed as a rule-pass. The remaining shortfall
(pooled recall 0.742 vs the 0.85 target) keeps the block advisory_only;
the concrete leads for closing it (a less aggressive AND-compound
threshold, more bought-star/low-star-honest rows) are recorded in
_dev/decisions.md.

CAVEAT (read before reusing this gate): the Task-4 population-coverage
problem (good-fpr=0.000 was a benchmark-construction-floor artifact) remains
fixed, confirmed by measurement (adding the low-star-honest cohort collapsed
`stars<15`'s good-fpr from 0.000 to 0.333). The bought-star gap this fix
round set out to close is NARROWED, not closed: the single deployed clause
(`stars<2`) still has zero recall on the bought-star cohort, but a
now-measured, correctly-directed compound signal (stars-high AND
forks-low) reaches 0.769 recall on that same cohort at a low 0.013 pooled
fpr standalone, and 0.742 pooled recall at 0.053 fpr combined with the
near-zero-star clause -- 3 good-side false positives away from clearing the
cap under this exact benchmark. Do not deploy `stars<2` alone as protection
against a bought-star/reputation-farming threat model; it provides none.
Since the owner adoption, the AND-compound clause is part of the deployed
measured-gate below, so a consumer of that block gets the bought-star
coverage without a separate manual check. See _dev/decisions.md for the
full per-cohort measurement and the concrete next-step trigger for
revisiting this gate's remaining shortfall.

A named non-stars 3-clause OR reference gate
(`contributors_leq<=1 OR fork_ratio>0.2 OR commit_count<11`,
`vet_ab.NONSTARS_REFERENCE_GATE`) reaches bad_recall=0.774 at good_fpr=0.453
on this run's full bad/good sets. On the bought-star cohort alone it reaches
bad_recall=0.769 (10/13) -- markedly better per-cohort recall than fork_ratio
alone gives that cohort (0.000), because contributors_leq and commit_count
are doing the work, not fork_ratio -- but at good_fpr=0.453 it is far too
aggressive to deploy; recorded as a measured negative result, not a
recommendation.

```measured-gate
{"measured_on": "2026-07-23", "gate": [{"signal": "stars", "op": "<", "value": 2, "flags": "near-zero-star scam clause; recall_bought_star_cohort_alone 0.000 (0/13) -- contributes none of the bought-star coverage this gate now has, see clause 2 for that; retained because it alone still catches the near-zero-star scam profile clause 2 cannot reach"}, {"signal": "stars", "op": ">=", "value": 22, "combine_with": {"signal": "fork_ratio", "op": "<=", "value": 0.027210884353741496}, "flags": "bad-recall 0.742, good-fpr 0.053 (pooled, whole gate, both clauses ORed); bought-star-cohort-alone recall 0.769 (10/13) contributed by this AND-compound leg alone; owner-adopted 2026-07-23 waiving the pre-registered good-fpr<=0.05 cap in favor of this measured 0.053 (4 named good-repo false positives, all visible drops -- see _dev/decisions.md 2026-07-23 adoption entry)"}], "shortfall": "target bad-recall 0.85 not reached under good-fpr<=0.05 by any candidate, including this adopted combined gate (0.742 recall at 0.053 fpr, just over the pre-registered cap, waived by owner ruling): best ELIGIBLE (fpr<=0.05) candidate under the un-waived rule is stars<2 alone at bad-recall 0.419", "advisory_only": true, "advisory_reason": "owner-adopted 2026-07-23 waiving the pre-registered good-fpr<=0.05 cap in favor of the measured 0.053 (the fpr cost is 4 named good repos rendered as visible drops, never silent -- see _dev/decisions.md); pooled bad-recall is 0.742, still below the 0.85 target, so a PASS verdict is not proof of cleanliness and a DROP verdict is not proof of malice -- this gate is the only measured gate with real recall (10/13) on the bought-star threat profile, the owner's actual past incident; see _dev/decisions.md 2026-07-23 adoption entry for the full per-cohort breakdown and the 4 named false-positive repos", "adopted_by": "owner 2026-07-23"}
```

## discovery floor (measured 2026-07-23, gh-pulse Task 9)

This section belongs to gh-pulse, not gh-seek -- gh-pulse borrows this file
as the shared measured-facts home rather than starting a second one (its own
`skills/gh-pulse/reference/` does not carry a competing api-facts.md).

Owner directive: gh-pulse's discovery `stars:>=FLOOR` constant must be
measured, not invented. Method: `_dev/measure/floor_probe.py`
(gh-pulse's own `_dev/`, gitignored -- not committed, same convention as
gh-seek's own probe.py -> api-facts.md relationship) read `total_count` for
each of the five owner-named candidate floors (0, 1, 2, 5, 10), over the
last 14 days, with no domain qualifier ("none") and per AI-domain arm
("ai", gross = arms summed, NOT deduped -- GitHub cannot OR multiple
`topic:` qualifiers in one query, so each arm is its own call).
`total_count` alone needs no day-partitioning (only ITEM retrieval is
capped at 1000 per the "search saturation" measurement above; `total_count`
itself is exact and uncapped), so this cost 5 domain=none calls + 5*6
domain=ai arm calls = 35 calls total, well under the 30/min search bucket
with 2s spacing.

Window: 2026-07-10..2026-07-23 (14 days, ending today).

```measured-floor-volume
floor  domain=none total_count   domain=ai gross total_count (arms summed, un-deduped)
0      3777820                   97941
1      139460                    14883
2      26340                     5253
5      7007                      1533
10     3047                      767
```

Per-arm breakdown at floor=5 and floor=10 (domain=ai), for the record:

```measured-floor-arms
floor=5:  llm=190  agents=28  rag=31   mcp=140  ai-agents=211  keyword-leg=933
floor=10: llm=110  agents=17  rag=13   mcp=67   ai-agents=115  keyword-leg=445
```

Gross is an upper bound (arms overlap: a repo tagged both `topic:llm` and
`topic:ai-agents` counts twice, and the loose keyword-OR leg overlaps
heavily with every topic arm). Because the 200-500/window budget target is
about the REAL candidate count a live run produces, not the gross estimate,
`_dev/measure/floor_dedup_check.py` (same gitignored `_dev/`) actually paged
through every arm's real items at the two floors close to budget (5 and 10)
and unioned them by `full_name`:

```measured-floor-dedup
floor=5:  deduped union=1056 repos (336 repos hit by >1 arm)
floor=10: deduped union=510 repos (176 repos hit by >1 arm)
```

Pick: `DISCOVERY_FLOOR = 10`. Among the five owner-mandated candidate
floors, floor=10's domain=ai deduped union (510 repos/14-day window) is the
closest fit to the stated "roughly 200-500 candidate repos per window"
budget -- floor=5 deduped to 1056, roughly double the top of the band; every
floor below 5 is one to three orders of magnitude over. 510 sits a few
repos past the band's own upper edge (not fully inside 200-500), which is
disclosed here rather than rounded away: it is the closest available fit
among the floors the owner directive fixed in advance, not a number chosen
to land inside the band after the fact. See `skills/gh-pulse/_dev/decisions.md`
for the full pick rationale and the honest caveat about `domain=none`'s much
larger, deliberately-unrestricted volume at the same floor (3047/14 days --
expected and acceptable, since `--domain none` is the standing A/B
experiment path, not the routine schedule the budget target governs).

## repository search excludes forks by default (measured 2026-07-29)

GitHub's `/search/repositories` omits forks unless the query carries
`fork:true` (or `fork:only`). gh-seek's topic/query arms never add that
qualifier, so every repo-search arm returns a fork-free population by
construction. Measured same day on a live sweep (vault
`~/research/gh/ai-tone-lint/`): 1657 unique repos collected, 0 of them had
`fork=true`, so `report.py parents` resolved 0 parents. Direct probe:

- `topic:ai-slop` -> 213
- `topic:ai-slop fork:true` -> 216
- `topic:ai-slop fork:only` -> 3

Consequence: report.py's fork-lineage fold is structurally inert for
repo-search arms. "0 fork rows" means the instrument does not look at
forks, NOT that no derivation exists. In domains where derivation happens
by copy-paste rather than GitHub fork (one live issue tracker showed a
repo harvesting another's patterns with no fork edge), lineage silence is
expected and must not be read as evidence of independence. Adding
`fork:true` would silently change the population of every future sweep;
that is an owner call, not a silent default change.
