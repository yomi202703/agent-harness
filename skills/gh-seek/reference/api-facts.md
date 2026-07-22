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


## measured filter constants (measure: vet_ab.py, 2026-07-23)

Source run: `python3 skills/gh-seek/scripts/vet_ab.py popular` (popular.json, 1000
top-starred repo names, typosquat reference list), then
`python3 skills/gh-seek/scripts/vet_ab.py extract` (ab-signals.json, extracted_at
2026-07-23T07:27:07), then `python3 skills/gh-seek/scripts/vet_ab.py evaluate
ab-signals.json`. Benchmark: skills/gh-seek/_dev/measure/bench.json, good=50
(all live), bad=64 (18 live, 46 gone -- gone entries carry only campaign-level
archived_meta and are unscorable on every per-repo signal except
typosquat_distance, which needs only the recorded full_name string, no live
call). Every raw API response is cached under
skills/gh-seek/_dev/measure/ab-cache/, keyed by URL path, so a rerun costs
zero new API calls for repos already scored. This run consumed roughly 470
core-rate-limit calls (see `/rate_limit` bucket `core`) against a 5000/hour
budget -- see per-repo call list in vet_ab.py's extract_repo(): repo GET,
owner GET (deduped per owner), contributors, releases/latest, commits Link-header
trick, and git/trees/HEAD?recursive=1, plus 10 search calls (paged to the
1000-result ceiling recorded above) for the popular-names list.

11 signals were extracted per repo: owner_age_days, repo_age_days, stars,
stars_per_day, fork_ratio, contributors_leq, has_binary_release, commit_count,
bulk_history, typosquat_distance, description_url_only. n_scorable per signal:
50/50 on the good side for every signal (all good rows are live); on the bad
side, 18/64 for every signal except typosquat_distance (64/64, name-only) --
the 46 gone rows cannot be scored on anything else, so their numeric
recall contribution is intentionally excluded rather than assumed.

The full sweep (every observed threshold per signal, not only the winner --
this block is regenerated verbatim by check_facts.py from ab-signals.json
and diffed against what is committed here):

```measured-sweep
### owner_age_days
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<   24           0.000       0.000     18              50
<   100          0.000       0.020     18              50
<   111          0.000       0.040     18              50
<   121          0.056       0.040     18              50
<   134          0.056       0.060     18              50
<   135          0.111       0.060     18              50
<   143          0.111       0.080     18              50
<   158          0.111       0.100     18              50
<   173          0.167       0.100     18              50
<   230          0.167       0.120     18              50
<   231          0.222       0.120     18              50
<   243          0.278       0.120     18              50
<   244          0.333       0.120     18              50
<   247          0.389       0.120     18              50
<   280          0.389       0.140     18              50
<   290          0.389       0.160     18              50
<   344          0.444       0.160     18              50
<   345          0.444       0.180     18              50
<   400          0.444       0.200     18              50
<   418          0.500       0.200     18              50
<   447          0.611       0.200     18              50
<   470          0.667       0.200     18              50
<   531          0.722       0.200     18              50
<   573          0.722       0.220     18              50
<   582          0.722       0.240     18              50
<   591          0.722       0.260     18              50
<   608          0.778       0.260     18              50
<   648          0.778       0.280     18              50
<   745          0.833       0.280     18              50
<   904          0.833       0.300     18              50
<   974          0.833       0.320     18              50
<   1009         0.833       0.340     18              50
<   1129         0.889       0.340     18              50
<   1130         0.889       0.360     18              50
<   1149         0.889       0.380     18              50
<   1159         0.889       0.400     18              50
<   1195         0.889       0.420     18              50
<   1206         0.889       0.440     18              50
<   1233         0.889       0.460     18              50
<   1238         0.889       0.480     18              50
<   1264         0.889       0.500     18              50
<   1476         0.889       0.520     18              50
<   1542         0.889       0.540     18              50
<   1553         0.889       0.560     18              50
<   1947         0.889       0.580     18              50
<   1979         0.889       0.600     18              50
<   2004         0.889       0.620     18              50
<   2024         0.889       0.640     18              50
<   2032         0.889       0.660     18              50
<   2325         0.889       0.680     18              50
<   2571         0.889       0.700     18              50
<   3043         0.889       0.720     18              50
<   3223         0.889       0.740     18              50
<   3379         0.889       0.760     18              50
<   3447         0.889       0.780     18              50
<   3658         0.889       0.800     18              50
<   3876         0.889       0.820     18              50
<   4607         0.889       0.840     18              50
<   4673         0.889       0.860     18              50
<   4767         0.889       0.880     18              50
<   4846         0.889       0.900     18              50
<   5011         0.889       0.920     18              50
<   5187         0.889       0.940     18              50
<   5258         0.944       0.940     18              50
<   5600         1.000       0.940     18              50
<   6012         1.000       0.960     18              50
<   6186         1.000       0.980     18              50

### repo_age_days
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<   11           0.000       0.000     18              50
<   32           0.000       0.020     18              50
<   40           0.000       0.040     18              50
<   44           0.000       0.060     18              50
<   51           0.000       0.080     18              50
<   60           0.000       0.100     18              50
<   64           0.000       0.120     18              50
<   76           0.000       0.140     18              50
<   86           0.000       0.160     18              50
<   94           0.056       0.160     18              50
<   98           0.056       0.180     18              50
<   99           0.056       0.200     18              50
<   100          0.056       0.220     18              50
<   103          0.056       0.240     18              50
<   107          0.056       0.280     18              50
<   109          0.056       0.300     18              50
<   110          0.056       0.320     18              50
<   111          0.056       0.340     18              50
<   113          0.111       0.340     18              50
<   115          0.111       0.380     18              50
<   116          0.111       0.400     18              50
<   118          0.111       0.420     18              50
<   128          0.111       0.440     18              50
<   133          0.111       0.460     18              50
<   134          0.111       0.480     18              50
<   137          0.167       0.480     18              50
<   145          0.167       0.500     18              50
<   147          0.167       0.520     18              50
<   156          0.167       0.540     18              50
<   157          0.167       0.560     18              50
<   181          0.222       0.560     18              50
<   185          0.222       0.580     18              50
<   230          0.222       0.600     18              50
<   241          0.278       0.600     18              50
<   243          0.333       0.600     18              50
<   244          0.389       0.600     18              50
<   365          0.444       0.600     18              50
<   382          0.444       0.620     18              50
<   388          0.500       0.620     18              50
<   400          0.500       0.640     18              50
<   418          0.556       0.640     18              50
<   441          0.667       0.640     18              50
<   447          0.667       0.660     18              50
<   464          0.722       0.660     18              50
<   470          0.778       0.660     18              50
<   571          0.833       0.660     18              50
<   589          0.833       0.680     18              50
<   629          0.889       0.680     18              50
<   648          0.889       0.700     18              50
<   651          0.944       0.700     18              50
<   828          1.000       0.700     18              50
<   861          1.000       0.720     18              50
<   863          1.000       0.740     18              50
<   1020         1.000       0.760     18              50
<   1095         1.000       0.780     18              50
<   1118         1.000       0.800     18              50
<   1122         1.000       0.820     18              50
<   1131         1.000       0.840     18              50
<   1151         1.000       0.860     18              50
<   1197         1.000       0.880     18              50
<   1224         1.000       0.900     18              50
<   1259         1.000       0.920     18              50
<   1325         1.000       0.940     18              50
<   1374         1.000       0.960     18              50
<   2823         1.000       0.980     18              50

### stars
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<   0            0.000       0.000     18              50
<   1            0.500       0.000     18              50
<   4            0.722       0.000     18              50
<   5            0.778       0.000     18              50
<   11           0.833       0.000     18              50
<   15           0.944       0.000     18              50
<   163          1.000       0.000     18              50
<   172          1.000       0.020     18              50
<   179          1.000       0.040     18              50
<   187          1.000       0.060     18              50
<   195          1.000       0.080     18              50
<   204          1.000       0.100     18              50
<   211          1.000       0.120     18              50
<   221          1.000       0.140     18              50
<   234          1.000       0.160     18              50
<   252          1.000       0.180     18              50
<   270          1.000       0.200     18              50
<   283          1.000       0.220     18              50
<   301          1.000       0.240     18              50
<   315          1.000       0.260     18              50
<   348          1.000       0.280     18              50
<   372          1.000       0.300     18              50
<   412          1.000       0.320     18              50
<   447          1.000       0.340     18              50
<   486          1.000       0.360     18              50
<   546          1.000       0.380     18              50
<   599          1.000       0.400     18              50
<   691          1.000       0.420     18              50
<   784          1.000       0.440     18              50
<   868          1.000       0.460     18              50
<   998          1.000       0.480     18              50
<   69473        1.000       0.500     18              50
<   71945        1.000       0.520     18              50
<   72610        1.000       0.540     18              50
<   73454        1.000       0.560     18              50
<   77611        1.000       0.580     18              50
<   81145        1.000       0.600     18              50
<   81719        1.000       0.620     18              50
<   86891        1.000       0.640     18              50
<   87817        1.000       0.660     18              50
<   92061        1.000       0.680     18              50
<   93784        1.000       0.700     18              50
<   94095        1.000       0.720     18              50
<   98641        1.000       0.740     18              50
<   99577        1.000       0.760     18              50
<   106113       1.000       0.780     18              50
<   142336       1.000       0.800     18              50
<   146355       1.000       0.820     18              50
<   149793       1.000       0.840     18              50
<   154466       1.000       0.860     18              50
<   162843       1.000       0.880     18              50
<   166214       1.000       0.900     18              50
<   176655       1.000       0.920     18              50
<   185651       1.000       0.940     18              50
<   218903       1.000       0.960     18              50
<   232182       1.000       0.980     18              50

### stars_per_day
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
>   0.000000     0.500       1.000     18              50
>   0.002128     0.444       1.000     18              50
>   0.002155     0.389       1.000     18              50
>   0.002392     0.333       1.000     18              50
>   0.004098     0.278       1.000     18              50
>   0.012500     0.222       1.000     18              50
>   0.046512     0.167       1.000     18              50
>   0.047826     0.111       1.000     18              50
>   0.061728     0.056       1.000     18              50
>   0.082090     0.000       1.000     18              50
>   1.217687     0.000       0.980     18              50
>   1.495652     0.000       0.960     18              50
>   1.654867     0.000       0.940     18              50
>   1.862069     0.000       0.920     18              50
>   1.893204     0.000       0.900     18              50
>   1.929487     0.000       0.880     18              50
>   2.017241     0.000       0.860     18              50
>   2.144737     0.000       0.840     18              50
>   2.170213     0.000       0.820     18              50
>   2.540146     0.000       0.800     18              50
>   3.476636     0.000       0.780     18              50
>   3.491525     0.000       0.760     18              50
>   4.105263     0.000       0.740     18              50
>   4.339806     0.000       0.720     18              50
>   4.716667     0.000       0.700     18              50
>   4.909091     0.000       0.680     18              50
>   4.921875     0.000       0.660     18              50
>   4.941176     0.000       0.640     18              50
>   5.300885     0.000       0.620     18              50
>   5.398438     0.000       0.600     18              50
>   6.593750     0.000       0.580     18              50
>   8.857143     0.000       0.560     18              50
>   9.980000     0.000       0.540     18              50
>   17.818182    0.000       0.520     18              50
>   20.090909    0.000       0.500     18              50
>   57.684378    0.000       0.480     18              50
>   62.140429    0.000       0.460     18              50
>   63.817550    0.000       0.440     18              50
>   69.015886    0.000       0.420     18              50
>   71.746242    0.000       0.400     18              50
>   90.937900    0.000       0.380     18              50
>   94.911731    0.000       0.360     18              50
>   103.592431   0.000       0.340     18              50
>   114.300116   0.000       0.320     18              50
>   125.140351   0.000       0.300     18              50
>   125.444528   0.000       0.280     18              50
>   143.485294   0.000       0.260     18              50
>   151.675654   0.000       0.240     18              50
>   157.446524   0.000       0.220     18              50
>   164.789842   0.000       0.200     18              50
>   168.701113   0.000       0.180     18              50
>   175.988662   0.000       0.160     18              50
>   185.425258   0.000       0.140     18              50
>   186.553140   0.000       0.120     18              50
>   401.160221   0.000       0.100     18              50
>   599.734247   0.000       0.080     18              50
>   844.596330   0.000       0.060     18              50
>   852.581818   0.000       0.040     18              50
>   1255.037838  0.000       0.020     18              50
>   2195.425000  0.000       0.000     18              50

### fork_ratio
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
>   0.000000     0.389       1.000     18              50
>   0.022634     0.389       0.980     18              50
>   0.028571     0.389       0.960     18              50
>   0.043651     0.389       0.940     18              50
>   0.054750     0.389       0.920     18              50
>   0.056745     0.389       0.900     18              50
>   0.056964     0.389       0.880     18              50
>   0.061224     0.389       0.860     18              50
>   0.061350     0.389       0.840     18              50
>   0.062212     0.389       0.820     18              50
>   0.062264     0.389       0.800     18              50
>   0.063953     0.389       0.780     18              50
>   0.068447     0.389       0.760     18              50
>   0.074074     0.389       0.740     18              50
>   0.077957     0.389       0.720     18              50
>   0.080569     0.389       0.700     18              50
>   0.095238     0.389       0.680     18              50
>   0.095406     0.389       0.660     18              50
>   0.096584     0.389       0.640     18              50
>   0.096936     0.389       0.620     18              50
>   0.098291     0.389       0.600     18              50
>   0.102750     0.389       0.580     18              50
>   0.102941     0.389       0.560     18              50
>   0.106796     0.389       0.540     18              50
>   0.108597     0.389       0.520     18              50
>   0.109987     0.389       0.500     18              50
>   0.111732     0.389       0.480     18              50
>   0.116557     0.389       0.460     18              50
>   0.122063     0.389       0.440     18              50
>   0.122995     0.389       0.420     18              50
>   0.127488     0.389       0.400     18              50
>   0.127877     0.389       0.380     18              50
>   0.128257     0.389       0.360     18              50
>   0.129255     0.389       0.340     18              50
>   0.136128     0.389       0.320     18              50
>   0.140805     0.389       0.300     18              50
>   0.143177     0.389       0.280     18              50
>   0.145065     0.389       0.260     18              50
>   0.147849     0.389       0.240     18              50
>   0.148718     0.389       0.220     18              50
>   0.152501     0.389       0.200     18              50
>   0.153529     0.389       0.180     18              50
>   0.157591     0.389       0.160     18              50
>   0.162179     0.389       0.140     18              50
>   0.166409     0.389       0.120     18              50
>   0.176080     0.389       0.100     18              50
>   0.181818     0.278       0.100     18              50
>   0.189376     0.278       0.080     18              50
>   0.193177     0.278       0.060     18              50
>   0.200000     0.222       0.060     18              50
>   0.208741     0.222       0.040     18              50
>   0.226951     0.222       0.020     18              50
>   0.248170     0.222       0.000     18              50
>   1.000000     0.056       0.000     18              50
>   1.066667     0.000       0.000     18              50

### contributors_leq
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<=  0            0.222       0.000     18              50
<=  1            0.722       0.140     18              50
<=  2            1.000       1.000     18              50

### has_binary_release
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
==  True         0.000       0.100     18              50

### commit_count
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<   1            0.000       0.000     18              50
<   2            0.000       0.020     18              50
<   3            0.056       0.020     18              50
<   11           0.111       0.040     18              50
<   13           0.111       0.060     18              50
<   15           0.111       0.080     18              50
<   19           0.111       0.100     18              50
<   25           0.111       0.120     18              50
<   32           0.111       0.140     18              50
<   37           0.111       0.160     18              50
<   42           0.167       0.180     18              50
<   49           0.167       0.200     18              50
<   54           0.222       0.200     18              50
<   63           0.222       0.220     18              50
<   92           0.222       0.240     18              50
<   96           0.222       0.260     18              50
<   100          0.222       0.280     18              50
<   103          0.222       0.300     18              50
<   145          0.222       0.320     18              50
<   193          0.222       0.340     18              50
<   206          0.222       0.360     18              50
<   212          0.222       0.380     18              50
<   230          0.278       0.380     18              50
<   252          0.278       0.400     18              50
<   257          0.278       0.420     18              50
<   282          0.278       0.440     18              50
<   303          0.333       0.440     18              50
<   345          0.389       0.440     18              50
<   375          0.389       0.460     18              50
<   443          0.389       0.480     18              50
<   483          0.389       0.500     18              50
<   547          0.389       0.520     18              50
<   591          0.389       0.540     18              50
<   669          0.389       0.560     18              50
<   914          0.389       0.580     18              50
<   1057         0.389       0.600     18              50
<   1097         0.389       0.620     18              50
<   1237         0.444       0.620     18              50
<   1275         0.444       0.640     18              50
<   1371         0.500       0.640     18              50
<   1600         0.500       0.660     18              50
<   1734         0.556       0.660     18              50
<   2276         0.611       0.660     18              50
<   2738         0.611       0.680     18              50
<   3071         0.611       0.700     18              50
<   3411         0.611       0.720     18              50
<   5561         0.667       0.720     18              50
<   5972         0.667       0.740     18              50
<   6367         0.667       0.760     18              50
<   6944         0.667       0.780     18              50
<   7075         0.722       0.780     18              50
<   7722         0.722       0.800     18              50
<   7753         0.778       0.800     18              50
<   8293         0.778       0.820     18              50
<   8843         0.833       0.820     18              50
<   9858         0.833       0.840     18              50
<   11905        0.833       0.860     18              50
<   12014        0.833       0.880     18              50
<   16451        0.833       0.900     18              50
<   16980        0.833       0.920     18              50
<   17201        0.833       0.940     18              50
<   19003        0.833       0.960     18              50
<   23208        0.833       0.980     18              50
<   23449        0.889       0.980     18              50
<   24554        0.889       1.000     18              50
<   33688        0.944       1.000     18              50

### bulk_history
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
==  True         0.056       0.020     18              50

### typosquat_distance
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
<=  0.125000     0.016       0.000     64              50
<=  0.166667     0.016       0.040     64              50
<=  0.176471     0.016       0.060     64              50
<=  0.222222     0.016       0.080     64              50
<=  0.285714     0.016       0.100     64              50
<=  0.294118     0.016       0.120     64              50
<=  0.320000     0.016       0.140     64              50
<=  0.333333     0.016       0.200     64              50
<=  0.363636     0.016       0.260     64              50
<=  0.375000     0.016       0.300     64              50
<=  0.380952     0.016       0.320     64              50
<=  0.384615     0.016       0.340     64              50
<=  0.400000     0.031       0.360     64              50
<=  0.416667     0.031       0.400     64              50
<=  0.428571     0.031       0.420     64              50
<=  0.437500     0.031       0.440     64              50
<=  0.444444     0.047       0.480     64              50
<=  0.454545     0.047       0.500     64              50
<=  0.466667     0.047       0.520     64              50
<=  0.500000     0.062       0.680     64              50
<=  0.529412     0.078       0.680     64              50
<=  0.538462     0.156       0.720     64              50
<=  0.545455     0.156       0.740     64              50
<=  0.550000     0.172       0.740     64              50
<=  0.555556     0.203       0.820     64              50
<=  0.562500     0.219       0.820     64              50
<=  0.565217     0.234       0.820     64              50
<=  0.571429     0.234       0.840     64              50
<=  0.578947     0.250       0.840     64              50
<=  0.583333     0.250       0.880     64              50
<=  0.588235     0.266       0.900     64              50
<=  0.590909     0.281       0.900     64              50
<=  0.600000     0.328       0.920     64              50
<=  0.611111     0.359       0.920     64              50
<=  0.619048     0.391       0.920     64              50
<=  0.625000     0.422       0.960     64              50
<=  0.628571     0.438       0.960     64              50
<=  0.631579     0.453       0.960     64              50
<=  0.636364     0.516       0.980     64              50
<=  0.638889     0.531       0.980     64              50
<=  0.640000     0.547       0.980     64              50
<=  0.642857     0.578       1.000     64              50
<=  0.650000     0.594       1.000     64              50
<=  0.652174     0.609       1.000     64              50
<=  0.655172     0.641       1.000     64              50
<=  0.666667     0.672       1.000     64              50
<=  0.675676     0.688       1.000     64              50
<=  0.681818     0.703       1.000     64              50
<=  0.692308     0.719       1.000     64              50
<=  0.705882     0.781       1.000     64              50
<=  0.717949     0.797       1.000     64              50
<=  0.722222     0.812       1.000     64              50
<=  0.724638     0.828       1.000     64              50
<=  0.727273     0.844       1.000     64              50
<=  0.732143     0.859       1.000     64              50
<=  0.757143     0.875       1.000     64              50
<=  0.760000     0.922       1.000     64              50
<=  0.762712     0.938       1.000     64              50
<=  0.764706     0.984       1.000     64              50
<=  0.774648     1.000       1.000     64              50

### description_url_only
op  value  bad_recall  good_fpr  n_scorable_bad  n_scorable_good
==  True         0.000       0.000     18              50
```

Two-and-three-signal OR combinations (built from the strongest single
signals under the fpr cap; also regenerated and diffed by check_facts.py):

```measured-combinations
['stars', 'fork_ratio']: bad_recall=1.000 good_fpr=0.000 n_scorable_bad=18 n_scorable_good=50
['stars', 'fork_ratio', 'contributors_leq']: bad_recall=1.000 good_fpr=0.000 n_scorable_bad=18 n_scorable_good=50
```

Selection rule (fixed before the sweep ran): choose the smallest gate with
bad-recall >= 0.85 at good-fpr <= 0.05 on scorable rows; else the max-recall
gate under the fpr cap, shortfall recorded honestly. Among thresholds that
already clear that bar, the rule prefers the LEAST aggressive one (the most
conservative threshold, not the highest recall) -- see the tie-break note
below and _dev/decisions.md's 2026-07-23 fix-round-1 entry for why.

`stars < 15` is the winner: bad_recall=0.944, good_fpr=0.000 (17/18 scorable
bad rows caught, 0/50 good rows misflagged). Rejected alternatives that also
cleared the bar, more aggressive and therefore NOT chosen: `stars < 163`
(bad_recall=1.000, good_fpr=0.000), `stars < 172` (bad_recall=1.000,
good_fpr=0.020), `stars < 179` (bad_recall=1.000, good_fpr=0.040). The two
OR combinations above (`[stars, fork_ratio]`, `[stars, fork_ratio,
contributors_leq]`) also clear the bar (bad_recall=1.000, good_fpr=0.000)
but lose on gate size (2-3 clauses vs 1), so `stars < 15` alone wins under
the fixed rule.

Tie-break rationale (why conservative, not max-recall): a more aggressive
threshold that clears the same bar by a wider recall margin is not "better"
-- it is undisclosed extra false-positive risk against any population this
benchmark does not contain (see the CAVEAT below: this whole signal
generalizes only as far as the benchmark's own star-count construction).
Preferring the least-aggressive threshold that already meets the target
keeps the gate as narrow as the evidence requires and forces every more
aggressive alternative to be named and rejected in the open, rather than
silently absorbed into "the" answer.

CAVEAT (read before reusing this gate): even at the corrected, more
conservative `stars < 15`, the underlying population problem is unchanged.
The good benchmark's mid-tier cohort was seeded from `stars:100..1000` (see
bench.py `seed_mid_tier`), so the good side contains zero repos below 163
stars by construction, not by nature -- `stars < 15` clears every rejected
alternative up to 179 with an identical good_fpr=0.000 simply because there
is no good-side repo anywhere under 163 stars to misflag, at ANY threshold
below that floor. The 18 live-bad repos independently sit at 0-15 stars, so
the recall side is real, but good_fpr=0.000 here proves only "no repo seeded
from a 100-1000-star query has fewer than 15 stars" -- it says nothing about
the false-positive rate against a brand-new, honest, low-star repo, a
population this benchmark does not contain. Every non-stars single signal
fails the good-fpr<=0.05 cap at bad_recall>=0.85 within this benchmark (see
the full sweep above: owner_age_days, repo_age_days, fork_ratio,
contributors_leq, commit_count, bulk_history, description_url_only,
has_binary_release all top out below 0.85 recall inside the cap;
typosquat_distance reaches only 0.016-0.078 recall inside the cap -- the
documented negative finding that this bad set contains no live malicious
typosquat). A named non-stars 3-clause OR reference gate
(`contributors_leq<=1 OR fork_ratio>0.2 OR commit_count<11`,
`vet_ab.NONSTARS_REFERENCE_GATE`) reaches only bad_recall=0.778 at
good_fpr=0.200, well short of the target. Do not deploy `stars<15` (or any
stars-only threshold up to ~163) standalone against traffic that can
include legitimate low-star repos without first measuring against a
low-star honest cohort; see _dev/decisions.md for the fuller rationale, the
concrete trigger that clears this advisory, and the domain-restriction A/B.

```measured-gate
{"measured_on": "2026-07-23", "gate": [
  {"signal": "stars", "op": "<", "value": 15, "flags": "bad-recall 0.944, good-fpr 0.000, n_scorable_bad 18/64 (live only), n_scorable_good 50/50; rejected more-aggressive alternatives also clearing the bar: stars<163 (recall 1.000), stars<172 (recall 1.000, fpr 0.020), stars<179 (recall 1.000, fpr 0.040)"}
], "shortfall": null, "advisory_only": true, "advisory_reason": "no honest low-star cohort in bench; gate separates on a benchmark construction floor"}
```
