# HuggingFace Hub API: measured facts

Measured against the live API on 2026-07-22. The API can move; a fact here that stops matching is a finding, not a doc to quietly edit.

Sections: `/api/models` and its cursor internals (why every walk sorts by `createdAt`); `filter=` and `search=` semantics; full-text search and its saturation; `expand[]`; repo visibility (401 covers both gone and private); rate limiting; population facts.

These are the measured behaviours the `hf` skill's scripts are written around. Most of the traps below do not fail loudly: the endpoint answers 200 with a result that looks correct and is not. Read this before touching the API directly, and before trusting a script that does not go through `hfapi.py`.

## `/api/models`

This is the enumerable listing endpoint, the one instrument in this skill that can be walked to exhaustion.

- `limit` caps at 1000 and clamps silently above it. Asking for `limit=5000`
  does not error; it quietly returns 1000 rows, so a caller who checks only
  "did I get an error" concludes the request was honoured when it was capped.
- There is no `X-Total-Count` header, ever. Nothing on a single page tells you
  how many rows the query matches in total; the only way to learn that is to
  walk the cursor to its end.
- The next-page cursor arrives inside a `Link` header, and the header's case
  varies with the HTTP version: `Link` over HTTP/1.1, `link` over HTTP/2. A
  case-sensitive header lookup finds nothing on an HTTP/2 connection, sees no
  next page, and stops after page 1. That reads as a small result set, not as
  a broken lookup, so the bug is invisible unless you already suspect it.
- `sort` accepts only `downloads`, `likes`, `trendingScore`, `lastModified` and
  `createdAt`. Asking for `sort=id`, which would be the natural key to reach
  for, does not fall back to something reasonable; it returns HTTP 504.

## Cursor internals: why every walk here sorts by `createdAt`

- The default sort keys the cursor on `trendingScore`. That field is recomputed
  while a walk is still running, so a model can move across the cursor
  boundary mid-walk: the same record can be returned twice, or skipped
  entirely, and neither shows up as an error. A walk under this sort can
  finish "successfully" while quietly missing or duplicating rows.
- `sort=createdAt` keys the cursor on `_id` instead, which is immutable and
  monotonic once assigned. A walk under this sort cannot have new inserts or
  score recomputation disturb records already seen, and its final watermark
  (the newest `createdAt` value observed) is meaningful for diffing two runs.
  This is the only sort this skill's scripts ever use for enumeration.

## Filters (`filter=`)

- Repeating the parameter ANDs the conditions: `filter=a&filter=b` means "has
  both a and b."
- Comma-joining a single parameter does the opposite of what it looks like it
  should: `filter=a,b` is accepted and returns `[]`. It reads as "no model
  carries both tags" when the real answer is "this is not how you AND them."
- An unknown or misspelled tag returns HTTP 200 with `[]`, exactly like a real
  tag that legitimately matches nothing. There is no signal at the API level to
  tell a typo apart from a genuine absence.
- Tags are free-form community strings, not a controlled vocabulary, so
  anything can be tried, but that also means the match is a literal string
  compare: it is case-sensitive, and case or separator variants of the same
  idea are disjoint populations that never merge. `eagle3` and `Eagle3`,
  `mtp` and `MTP`, `dflash` and `DFlash` each return their own separate,
  nonzero, and internally consistent-looking result set. Filtering on the
  lowercase form alone silently drops a real chunk of the models that would
  answer to the capitalized variant, with no indication that anything was
  left out.
- `arxiv:<paper-id>` is its own tag namespace, not a variant of any other tag,
  and behaves like an ordinary `filter=` value.
- The tag namespace is flat and collides with unrelated vocabularies. `mtp` is
  both a common community abbreviation and an ISO-639-3 language code (Wichi
  Lhamtes Nocten), so filtering on `mtp` pulls in multilingual models that
  have nothing to do with the intended topic, with no separate signal marking
  them as the wrong kind of hit.

## `search=`

- `search=` matches against repository ids only. It never looks inside the
  README or model card. A query that reads like a topical search but returns
  only id substring matches is this parameter working as designed, not a bug.

## Full-text search: `/api/search/full-text?q=&type=model`

This is the only instrument that reads model card text, and it is deliberately not treated as an enumerable index anywhere in this skill.

- `limit` is rejected above 100, not clamped to it. `limit=200` returns HTTP
  400 with `Too big: expected number to be <=100 at limit`. This is the opposite of `/api/models` above, which clamps
  silently, so a caller that assumes one behaviour on both endpoints either
  crashes here or truncates there.
- `skip` is capped at 1000; asking for `skip=1000` or beyond returns an empty
  page rather than an error, so a caller paging past that point sees
  "no more results" identically whether the query is exhausted or just
  capped.
- `estimatedTotalHits` saturates at exactly 1000. On 8 of 10 realistic queries
  measured, this field reads 1000 regardless of how many models actually match,
  so it cannot be trusted as a real count once it hits that ceiling.
- `filter=` is accepted here too, but always yields 0 hits. It looks like an
  overly strict filter matching nothing, when the real behaviour is that the
  parameter is simply broken for this endpoint.
- Every other parameter this endpoint's URL will accept beyond `q`, `type`,
  `limit` and `skip` (`pipeline_tag`, `author`, `library`, `sort`, `language`,
  `license`, `matchingStrategy`, and more) is silently ignored. Passing it does
  not error; the response is identical to the same query without it, so it
  reads as "the filter matched everything" instead of "the filter was never
  applied."
- Matching is fuzzy at the token level, not an exact phrase or substring match,
  so adding words to narrow a query does not reliably shrink the result set
  the way it would against a real search index.

Net effect: full-text search is useful for learning what vocabulary a community actually uses in its model cards, since it is the only thing that reads that text, but it cannot be walked to completeness and must never be treated as the population to enumerate.

## `expand[]`

- The valid field vocabulary is not documented up front; it is disclosed as a
  side effect of getting it wrong. Requesting an unknown `expand[]` field
  returns HTTP 400, and the error body lists the actual set of legal values.
- `safetensors` is present on only about 59% of repositories, and coverage
  drops to near zero specifically on GGUF repositories, so code that assumes
  this field is always populated will silently treat most GGUF rows as having
  no reported parameter count rather than flagging them as unusual.
- `baseModels` returns a typed relation (for example `quantized`, `finetune`,
  `adapter`) together with the parent's canonical id, resolving about 78.5% of
  models to at least one parent. There are no case collisions in this field's
  ids, unlike tag filtering, so this is the one place ids can be compared
  directly without a normalization step.

## Repo visibility: 401 on both gone and private

- A request for a repository that no longer exists returns HTTP 401, the same
  status a private repository returns to an anonymous caller. Without a token,
  these two situations are indistinguishable from the response alone: a
  deleted model and a gated one look identical. Code that treats 401 as "this
  repo is private" will misreport deleted repos as private, and vice versa.
- `mine.py` swallows 404 alongside 401 (`GONE_OR_PRIVATE`). 401 is what this
  endpoint was measured to return, but a 404 carries the same meaning for the
  only decision being made there, "is there a repo to render", and the two
  should not diverge on which status the day's routing happens to produce.
  Every other status stays an explicit failure.

## Rate limiting

- The window is 500 requests per 300 seconds. Every single response, success
  or error, carries a `ratelimit` header encoding both the remaining count
  (`r=`) and the seconds until the window resets (`t=`), so a caller can wait
  the exact remaining time instead of guessing or polling.

## Population facts

- Roughly 3,500 new models are created per day.
- About 64% of models carry no lineage tag at all (no resolvable base model
  relationship), so any lineage-folding step should expect a majority of rows
  to land in the unresolved bucket rather than treat that as an anomaly.
- About 2.8% of models have at least one like. Like counts are a very sparse
  signal and should not be read as a normal-shaped distribution.
