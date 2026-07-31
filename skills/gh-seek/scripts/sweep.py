#!/usr/bin/env python3
"""Multi-arm sweep over GitHub repository/code search (Task 7).

    sweep.py run --arms arms.json --out recs.json --manifest manifest.json

arms.json is a JSON list of `{"kind": "topic"|"query"|"code", "value": "..."}`,
approved from mine.py's sheet. Each arm is walked as far as the measured
saturation cap allows (reference/api-facts.md "search saturation": 1000
retrievable results, page 10 at per_page=100 is the last addressable page,
page 11 always 422s), date-splitting any arm whose total_count exceeds that
cap into created-date sub-windows and recursing (reference/api-facts.md
"partition additivity": a whole-window total_count equals the sum of its
day-slice total_counts, 0 difference measured, so a date split does not
double-count or drop rows at the seam -- provided every leaf window itself
stays under the cap).

Sort finding NOT yet in api-facts.md (that file is another agent's to amend
this round; recorded here and in _dev/decisions.md instead): the interface
calls for walking each arm "sorted by created". Measured live 2026-07-23,
this task: `/search/repositories?...&sort=created&order=asc` and the same
query with `order=desc` return byte-identical item ordering (same repos, same
order, unsorted-looking dates: 07-16, 07-16, 07-15, 07-16...). GitHub's
documented `sort` values for this endpoint are stars/forks/help-wanted-issues/
updated -- `created` is not one of them, and the request is not rejected for
it; it is silently ignored, the same class of quiet no-op api-facts.md
already documents for hf's full-text search parameters (a different skill,
same failure shape). `sort=stars` IS a documented value, and api-facts.md's
own "sort stability" probe measured it stable (jaccard 1.0 across a 10s
re-run of the same query). So every walk here uses `sort=stars&order=desc`,
not `sort=created` -- the *stable cursor* the interface calls for is real,
it is just carried by the one sort mode actually measured to hold still, not
by the one named in the brief. `created_at` is still read off every row for
each arm's watermark; it is simply not what pagination orders by.

That stability measurement bounds a narrower claim than it sounds like: the
`sort_stability` probe re-ran ONE query, 3 pages, 10 seconds apart, and found
the same 239-item result set both times. It is evidence that sort=stars holds
still at a short timescale over a small (sub-cap) result set; it is not
evidence that a many-page walk of a large, oversized arm (many pages, tens of
seconds to minutes of wall time, code-search's 7s-per-page spacing pushing it
further) sees the same guarantee. Star counts are a live, mutable ordering
key -- a repo gaining or losing stars while a walk is mid-flight can reshuffle
pages, which can skip a record (it moves past the page boundary before its
page is fetched) without producing a duplicate dedup would catch. Rather than
assume the measured short-run stability generalizes, every page fetch's own
`total_count` (already returned free on every response) is compared across
the arm's own page fetches and, for a windowed arm, against the window's
pre-walk probe -- see `detect_count_drift`. A mismatch is recorded in the
manifest's `count_drift` (never silently dropped and never enough on its own
to mark the manifest partial: what was fetched is still deduped and kept,
this is a warning that something else may have been missed, not proof that
it was).

Code arms respect the measured `code_search` bucket (reference/api-facts.md
"rate limits": limit 10/min) by sleeping CODE_SEARCH_SLEEP_S between
requests and by reading X-RateLimit-Remaining/-Reset off each response to
wait out an exhausted window rather than trip the 403 retry-then-fail path
in ghapi.get. Repository-search arms sleep SEARCH_PAGE_SLEEP_S between pages
for the same reason against the `search` bucket (limit 30/min).

An arm whose (unrestricted, whole-time-range) total_count is 0 is a hard
stop (EmptyArm): a typo'd topic or query returns HTTP 200 with an empty
result, which reads as "nothing exists" rather than as a mistake, exactly
the failure mode hf's ancestor design names. An arm that cannot be split
below one calendar day and is still over the cap is not a hard stop -- it is
walked up to the cap and flagged oversized in the manifest, a marker, never
a silent truncation. Likewise, a page fetch whose own total_count disagrees
with an earlier probe or an earlier page of the same arm is not a hard stop
either -- it is named in the manifest's per-arm `count_drift`, a marker that
a mid-walk skip is *possible* (not proven: what did get fetched is still
correctly deduped), never something the manifest hides by staying silent.
A walk that dies partway (a real API error, not an
empty result) hands back every record gathered from arms that already
finished; the caller writes that out with the manifest marked partial and
exits non-zero, so a short sweep can never be mistaken downstream for a
complete one.

A record is stored as the first arm that returned it saw it: a later arm
returning the same repo id contributes only its tag to `_arms`; no field on
the stored row is ever refreshed from the later copy.

Recency bound (owner ruling 2026-07-23, measured before adoption): a sweep
may carry `--pushed-since YYYY-MM-DD` (or `--active-months N`, which
computes that date as today minus N*30 days). Every repository-search arm
then carries `pushed:>=DATE`, scoping the walk to repos maintained since
that date. The bound is on PUSHED, deliberately not on created: measured on
a live 5445-row sweep, `created:>=2026` would have cut 15 of that run's 21
CLEAR shortlist repos (gpt-researcher, deer-flow, local-deep-research...),
while `pushed:>=` floors cut only genuinely stale ones (arxiv-sanity-lite,
storm) -- the owner's "old ones are superseded by better derivatives"
intuition is exactly what a pushed floor expresses, because a superseded
repo stops being pushed while a surviving old repo is the derivative war's
winner. Measurement table in _dev/decisions.md. `pushed:` composes with the
date-split's `created:` windows without interference (different qualifiers).
Code-search arms take no `pushed:` qualifier (unsupported there); each arm
report carries `pushed_since_applied` and the manifest records the bound, so
a bounded sweep is never mistaken for an unbounded one.
"""
import argparse
import datetime as dt
import json
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ghapi

CAP = 1000          # measured: reference/api-facts.md "## search saturation"
                    # -- hand-copied, not parsed from that file; re-check this
                    # number by eye if that section's own number ever moves.
PAGE = 100
MAX_PAGES = 10       # page 11 always 422s past this per-page size, measured
GH_EPOCH = "2008-01-01"   # GitHub's public launch; no repo predates this

# Must match mine.FIELD_QUALIFIER byte-for-byte. mine.py's approval sheet
# probes kind:query arms with this qualifier; walking without it describes a
# different population (measured 2026-07-29: multi-word CJK query arms can
# show non-zero on the sheet and total_count 0 on the walk). See
# _dev/decisions.md "query-arm field-qualifier mismatch".
FIELD_QUALIFIER = "in:name,description,readme"

# Spacing between requests against the two search buckets api-facts.md
# measures (`rate limits`): search=30/min, code_search=10/min. 2s and 7s
# leave headroom under 30/min and 10/min respectively.
SEARCH_PAGE_SLEEP_S = 2
CODE_SEARCH_SLEEP_S = 7


class EmptyArm(Exception):
    """An arm matched nothing. Almost always a typo, never worth continuing past."""


class SweepFailed(Exception):
    """A walk died partway. Carries what was already gathered so it is not lost."""

    def __init__(self, tag, reason, records, manifest):
        super().__init__(f"arm {tag!r} failed partway: {reason}")
        self.tag = tag
        self.reason = reason
        self.records = records
        self.manifest = manifest


# =========================================================================
# Pure part 1: the date-split decision (Step 1)
# =========================================================================

def date_split_plan(window_start, window_end, total_count, cap=CAP):
    """Given a created-date window (`window_start`..`window_end`, ISO date
    strings, inclusive) and the total_count a search over it returned,
    decide whether it needs splitting to stay under the retrievable cap.

    Returns {"split": False} when total_count already fits (nothing to do),
    {"split": False, "oversized": True} when the window is already down to
    one calendar day and still over the cap (a genuine oversized arm --
    walked up to the cap and flagged, never split further, never silently
    truncated without the flag), or {"split": True, "windows": [(s1, e1),
    (s2, e2)]} naming the two contiguous sub-windows to recurse into,
    splitting the inclusive day range as evenly as day-granularity allows.
    """
    if total_count <= cap:
        return {"split": False}
    start = dt.date.fromisoformat(window_start)
    end = dt.date.fromisoformat(window_end)
    n_days = (end - start).days + 1
    if n_days <= 1:
        return {"split": False, "oversized": True}
    half = n_days // 2
    mid_end = start + dt.timedelta(days=half - 1)
    mid_start = mid_end + dt.timedelta(days=1)
    return {
        "split": True,
        "windows": [
            (window_start, mid_end.isoformat()),
            (mid_start.isoformat(), window_end),
        ],
    }


# =========================================================================
# Pure part 2: dedup preserving provenance (Step 1)
# =========================================================================

def merge_arm_records(records, items, tag):
    """Merge one arm's items into `records` (keyed by repo id), in place.

    The first arm to produce a given id owns every field on the stored row
    forever; a later arm that returns the same id contributes only `tag` to
    that row's `_arms` list. Returns (records, newly_added_ids) so a caller
    can compute this arm's own "unique" count without recomputing set
    differences itself."""
    before = set(records)
    for item in items:
        rid = item["id"]
        kept = records.setdefault(rid, dict(item, _arms=[]))
        if tag not in kept["_arms"]:
            kept["_arms"].append(tag)
    added = set(records) - before
    return records, added


# =========================================================================
# Pure part 3: count-drift detection (Fix round 1)
# =========================================================================

def detect_count_drift(totals):
    """`totals` is every total_count observed across a set of requests that
    are all supposed to describe one identical, at-rest result count: either
    the successive pages of one arm's own walk, or (for a windowed arm) the
    window's pre-walk probe alongside the pages its walk then fetched. If
    they don't all agree, the underlying result set moved between requests
    -- sort=stars is a mutable key, so this is real, measurable churn, not a
    bug in the walker (see the module docstring's stability caveat). None
    values (a page this function was never given a total for) are ignored,
    not treated as a mismatch. Returns None when every observed total
    agrees (or there are fewer than two to compare), else the sorted list
    of distinct counts actually seen -- named, not just flagged, so a reader
    can judge how big the drift was."""
    distinct = sorted({t for t in totals if t is not None})
    if len(distinct) <= 1:
        return None
    return distinct


# =========================================================================
# Arm-kind query construction
# =========================================================================

def base_query_for_arm(arm):
    kind, value = arm["kind"], arm["value"]
    if kind == "topic":
        return f"topic:{value}"
    if kind == "query":
        # Same population as mine._live_total_count for kind=query.
        return f"{value} {FIELD_QUALIFIER}"
    raise ValueError(f"base_query_for_arm does not handle kind={kind!r} "
                      "(code arms are walked by walk_code_arm, not this)")


# =========================================================================
# Repository search (topic / query arms)
# =========================================================================

def _repo_search_url(q, page, per_page=PAGE, sort="stars", order="desc"):
    params = [("q", q), ("per_page", str(per_page)), ("page", str(page))]
    if sort:
        params += [("sort", sort), ("order", order)]
    return "/search/repositories?" + urllib.parse.urlencode(params)


def _search_total_count(q, fetch=None):
    fetch = fetch or ghapi.get
    status, _headers, body = fetch(_repo_search_url(q, page=1, per_page=1, sort=None))
    if status != 200:
        raise RuntimeError(f"search failed status={status} q={q!r} body={str(body)[:200]}")
    return body.get("total_count", 0)


def _search_page(q, page, fetch=None):
    fetch = fetch or ghapi.get
    status, _headers, body = fetch(_repo_search_url(q, page=page))
    if status != 200:
        raise RuntimeError(f"search failed status={status} q={q!r} page={page} "
                           f"body={str(body)[:200]}")
    return body.get("items") or [], body.get("total_count", 0)


def walk_repo_query(q, fetch=None, sleep=None):
    """Walk one already-fully-qualified repository search query to
    exhaustion within the measured cap. Caller guarantees total_count<=cap
    (checked by the windowed walk before this is ever invoked) or accepts
    the oversized truncation (walk_arm_windowed's oversized-window path).

    Returns (items, totals) -- totals is every page's own total_count, in
    fetch order, so the caller can run detect_count_drift over it (and, for
    a windowed arm, fold in the pre-walk probe's total too)."""
    sleep = sleep or time.sleep
    items = []
    totals = []
    for page in range(1, MAX_PAGES + 1):
        page_items, total = _search_page(q, page, fetch=fetch)
        totals.append(total)
        items.extend(page_items)
        if len(page_items) < PAGE:
            break
        if page < MAX_PAGES:
            sleep(SEARCH_PAGE_SLEEP_S)
    return items, totals


def walk_arm_windowed(base_query, fetch=None, sleep=None, window=None):
    """Recursively date-split `base_query` (a topic:/free-text query with no
    created: qualifier of its own) until every leaf window's total_count fits
    the cap, then walk each leaf and concatenate.

    Returns (items, split_occurred, oversized_windows, count_drift).
    oversized_windows is a list of (window_start, window_end, total_count)
    for any leaf that could not be split below one day and was still over
    the cap (walked up to the cap, flagged, not silently truncated).
    count_drift is a list of {"window": [ws, we], "counts": [...]} entries,
    one per leaf window whose pre-walk probe total_count disagreed with any
    of its own page fetches' total_count -- see detect_count_drift."""
    sleep = sleep or time.sleep
    window = window or (GH_EPOCH, dt.date.today().isoformat())
    ws, we = window
    q = f"{base_query} created:{ws}..{we}"
    total = _search_total_count(q, fetch=fetch)
    plan = date_split_plan(ws, we, total, cap=CAP)
    if not plan["split"]:
        items, page_totals = walk_repo_query(q, fetch=fetch, sleep=sleep)
        oversized = [(ws, we, total)] if plan.get("oversized") else []
        drifted = detect_count_drift([total] + page_totals)
        count_drift = [{"window": [ws, we], "counts": drifted}] if drifted else []
        return items, False, oversized, count_drift
    all_items, oversized, count_drift = [], [], []
    for sub_window in plan["windows"]:
        sub_items, _split, sub_oversized, sub_drift = walk_arm_windowed(
            base_query, fetch=fetch, sleep=sleep, window=sub_window)
        all_items.extend(sub_items)
        oversized.extend(sub_oversized)
        count_drift.extend(sub_drift)
    return all_items, True, oversized, count_drift


# =========================================================================
# Code search (code arms)
# =========================================================================

def _code_search_url(q, page, per_page=PAGE):
    params = [("q", q), ("per_page", str(per_page)), ("page", str(page))]
    return "/search/code?" + urllib.parse.urlencode(params)


def code_rate_sleep(headers, sleep=None):
    """Sleep enough to respect the measured code_search bucket (10/min).
    If the response says the bucket is nearly exhausted, wait out the
    reset instead of the flat per-call spacing."""
    sleep = sleep or time.sleep
    headers = headers or {}
    try:
        remaining = int(headers.get("X-RateLimit-Remaining", 1))
    except (TypeError, ValueError):
        remaining = 1
    reset = headers.get("X-RateLimit-Reset")
    if remaining <= 1 and reset:
        try:
            wait = max(0, int(reset) - int(time.time())) + 1
        except (TypeError, ValueError):
            wait = CODE_SEARCH_SLEEP_S
        sleep(min(wait, 65))
    else:
        sleep(CODE_SEARCH_SLEEP_S)


def walk_code_arm(value, fetch=None, sleep=None):
    """Walk a code-search arm up to the measured cap. Code search's own
    saturation point is not independently measured in api-facts.md (only one
    single-page probe was run); this reuses the repository-search cap
    defensively (same MAX_PAGES ceiling, same page-11-shaped caution) rather
    than assuming an unmeasured, possibly larger or smaller, limit. Returns
    (repo_rows, total, oversized, count_drift) -- repo_rows are the
    `repository` sub-object of each code hit (the thing sweep dedups by
    id), not the file-level hit itself; count_drift is
    detect_count_drift(...) run over every page's own total_count (a
    non-empty [...] naming the distinct counts seen, or None)."""
    fetch = fetch or ghapi.get
    sleep = sleep or time.sleep
    hits = []
    page_totals = []
    for page in range(1, MAX_PAGES + 1):
        status, headers, body = fetch(_code_search_url(value, page))
        if status != 200:
            raise RuntimeError(f"code search failed status={status} "
                               f"q={value!r} page={page} body={str(body)[:200]}")
        page_totals.append(body.get("total_count", 0))
        page_hits = body.get("items") or []
        hits.extend(page_hits)
        if page < MAX_PAGES:
            code_rate_sleep(headers, sleep=sleep)
        if len(page_hits) < PAGE:
            break
    total = page_totals[0] if page_totals else 0
    repo_rows = []
    for hit in hits:
        repo = hit.get("repository")
        if repo:
            repo_rows.append(repo)
    drifted = detect_count_drift(page_totals)
    count_drift = [{"window": None, "counts": drifted}] if drifted else []
    return repo_rows, total, total > CAP, count_drift


# =========================================================================
# Per-arm dispatch + the sweep
# =========================================================================

def sweep_arm(arm, fetch=None, sleep=None, pushed_since=None, min_stars=None):
    kind, value = arm["kind"], arm["value"]
    tag = f"{kind}:{value}"
    if kind == "code":
        items, total, oversized, count_drift = walk_code_arm(
            value, fetch=fetch, sleep=sleep)
        if total == 0:
            raise EmptyArm(
                f"arm {tag!r} matched nothing (total_count=0) -- check for a "
                "typo before assuming no code matches this")
        return items, {"split": False,
                        "oversized_windows": [(None, None, total)] if oversized else [],
                        "count_drift": count_drift,
                        # code search takes neither pushed: nor stars: -- a
                        # bounded sweep's code arms are walked UNbounded on both
                        # counts, and the manifest says so rather than implying
                        # otherwise.
                        "pushed_since_applied": False,
                        "min_stars_applied": False}
    base_q = base_query_for_arm(arm)
    if pushed_since:
        base_q = f"{base_q} pushed:>={pushed_since}"
    # A READING-BUDGET bound, not a quality claim and not a scam signal. It sits
    # here rather than in vet.py for three reasons: vet's `stars < 2` clause is
    # a MEASURED constant parsed from api-facts.md's measured-gate block, so a
    # budget number written there would corrupt a measured artifact; gh-pulse
    # imports vet.py and would inherit a bound it never asked for; and a drop
    # for "I can only read N" is a different fact from a drop for "this looks
    # like a scam", which the report must not conflate. Applied at sweep time
    # like pushed:>=, so it also cuts the fetch cost.
    #
    # Measured cost, recorded so nobody re-derives it: on the two vaults that
    # carry known-adopted repos, cutting the pool to ~30 candidates needs a
    # floor of 3419 stars on agent-debate (keeping 0 of the 13 repos whose
    # mechanisms were actually taken) and 774 on ascii-logic-view (keeping 2 of
    # 7). At equal pool sizes no other available signal did better -- topic
    # rarity kept 2 of 13 and 1 of 7 -- because every candidate reads
    # self-declared metadata while what decided those adoptions lived in the
    # trees (a BOUNCE-PROTOCOL.md, an atomic_write_text). So this bound buys
    # depth per candidate and pays for it in discovery yield, at a rate the
    # owner set deliberately (docs/decisions).
    if min_stars:
        base_q = f"{base_q} stars:>={min_stars}"
    total0 = _search_total_count(base_q, fetch=fetch)
    if total0 == 0:
        bounds = []
        if pushed_since:
            bounds.append(f"pushed:>={pushed_since}")
        if min_stars:
            bounds.append(f"stars:>={min_stars}")
        hint = (f" (query carried {' '.join(bounds)}; an arm that is alive but "
                "outside those bounds also reads as empty here)"
                if bounds else "")
        raise EmptyArm(
            f"arm {tag!r} matched nothing (total_count=0) -- a typo'd topic "
            "or query returns HTTP 200 with an empty result, which reads as "
            f"'nothing exists' rather than as a mistake{hint}")
    items, split_occurred, oversized_windows, count_drift = walk_arm_windowed(
        base_q, fetch=fetch, sleep=sleep)
    return items, {"split": split_occurred, "oversized_windows": oversized_windows,
                    "count_drift": count_drift,
                    "pushed_since_applied": bool(pushed_since),
                    "min_stars_applied": bool(min_stars)}


# =========================================================================
# Budget probe: turn "how many candidates can I read" into a star floor
# =========================================================================

# Rungs the probe walks. Coarse on purpose: the owner is choosing a reading
# budget, not calibrating an instrument, and each extra rung costs one search
# call per arm against a 30/min bucket.
FLOOR_LADDER = (0, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000)


def probe_budget(arms, target, fetch=None, sleep=None, pushed_since=None,
                 ladder=FLOOR_LADDER):
    """For each rung, how many rows would the sweep fetch?

    `total_count` is exact and carries no 1000-result ceiling (only ITEM
    retrieval is capped -- reference/api-facts.md, "search saturation"), so a
    floor can be chosen before paying for a walk.

    The returned counts are GROSS, summed across arms without dedup: GitHub
    cannot OR several `topic:` qualifiers into one query, so each arm is its own
    call and a repo carrying two approved topics is counted twice. On the one
    run measured, gross 7353 deduped to a union of 6369, about 13 per cent
    lower, so a floor picked off this table lands slightly under its target
    rather than over. Code arms take no `stars:` qualifier and are reported
    separately rather than folded into a total the bound never touched.

    Cost: len(ladder) * (repo-search arms) calls, paced at SEARCH_PAGE_SLEEP_S
    like every other search walk here. Six arms over the default ladder is 78
    calls against a 30/min bucket.
    """
    fetch = fetch or ghapi.get
    sleep = sleep or time.sleep
    repo_arms = [a for a in arms if a["kind"] != "code"]
    code_arms = [a for a in arms if a["kind"] == "code"]
    rungs = []
    for floor in ladder:
        per_arm = {}
        for arm in repo_arms:
            q = base_query_for_arm(arm)
            if pushed_since:
                q = f"{q} pushed:>={pushed_since}"
            if floor:
                q = f"{q} stars:>={floor}"
            per_arm[f"{arm['kind']}:{arm['value']}"] = _search_total_count(q, fetch=fetch)
            sleep(SEARCH_PAGE_SLEEP_S)
        rungs.append({"min_stars": floor, "gross": sum(per_arm.values()),
                      "per_arm": per_arm})
    # The least aggressive rung that fits. Raising a floor never adds rows, so
    # the ladder is monotonically non-increasing and the first fitting rung is
    # the one that discards least. A rung yielding ZERO is not a fit: it
    # satisfies the arithmetic and answers the wrong question, and recommending
    # it would hand back a floor that sweeps nothing. When only such rungs fit,
    # the arms are wrong for the budget and the caller is told so instead.
    chosen = next((r for r in rungs if 0 < r["gross"] <= target), None)
    return {"target": target, "rungs": rungs,
            "recommended_min_stars": chosen["min_stars"] if chosen else None,
            "recommended_gross": chosen["gross"] if chosen else None,
            "unbounded_code_arms": [f"code:{a['value']}" for a in code_arms]}


def _manifest(arm_reports, gross, records, partial=None, pushed_since=None,
              min_stars=None):
    manifest = {
        "arms": arm_reports,
        "gross": gross,
        "union": len(records),
        "pushed_since": pushed_since,
        "min_stars": min_stars,
    }
    if partial:
        tag, reason = partial
        manifest["partial"] = True
        manifest["failed_arm"] = tag
        manifest["failure"] = reason
    return manifest


def sweep(arms, fetch=None, sleep=None, pushed_since=None, min_stars=None):
    """Walk every arm. Returns (records, manifest). Raises EmptyArm before
    any request when arms is empty, and lets an individual arm's EmptyArm
    propagate as a hard stop (no partial manifest -- there is nothing
    salvageable about a run that never proved its own vocabulary exists).
    Raises SweepFailed (carrying the partial result) when a walk dies
    partway from a real error."""
    arms = list(arms)
    if not arms:
        raise EmptyArm(
            "no arms to walk. An empty arms.json produces a fully rendered "
            "report of nothing, which reads as 'the topic is empty' rather "
            "than as a missing input. arms.json is a JSON list of "
            "{\"kind\": \"topic\"|\"query\"|\"code\", \"value\": \"...\"} objects.")

    records = {}
    arm_reports = []
    gross = 0
    for arm in arms:
        tag = f"{arm['kind']}:{arm['value']}"
        try:
            items, info = sweep_arm(arm, fetch=fetch, sleep=sleep,
                                    pushed_since=pushed_since, min_stars=min_stars)
        except EmptyArm:
            raise
        except Exception as exc:
            reason = f"{type(exc).__name__}: {exc}"
            manifest = _manifest(arm_reports, gross, records, partial=(tag, reason),
                                 pushed_since=pushed_since, min_stars=min_stars)
            raise SweepFailed(tag, reason, records, manifest)

        before = set(records)
        records, _added = merge_arm_records(records, items, tag)
        added = set(records) - before
        watermark = ""
        for item in items:
            created = item.get("created_at") or ""
            if created > watermark:
                watermark = created
        gross += len(items)
        arm_reports.append({
            "tag": tag, "kind": arm["kind"], "value": arm["value"],
            "total": len(items), "unique": len(added), "watermark": watermark,
            "split": info["split"],
            "oversized_windows": info["oversized_windows"],
            "count_drift": info["count_drift"],
            "pushed_since_applied": info["pushed_since_applied"],
            "min_stars_applied": info["min_stars_applied"],
        })

    return records, _manifest(arm_reports, gross, records,
                              pushed_since=pushed_since, min_stars=min_stars)


# =========================================================================
# CLI
# =========================================================================

def _write_sweep(out_path, manifest_path, records, manifest):
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(list(records.values()), fh, ensure_ascii=False, indent=1)
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)


def resolve_pushed_since(pushed_since, active_months, today=None):
    """One recency bound from the two CLI spellings. `--pushed-since` is an
    absolute ISO date (validated, passed through); `--active-months N`
    computes today minus N*30 days (a deliberate 30-day month -- the bound
    is a coarse scope cut, not calendar arithmetic). Both given is a usage
    error; neither given returns None (unbounded sweep)."""
    if pushed_since and active_months:
        raise ValueError("--pushed-since and --active-months are two spellings "
                         "of the same bound; pass one, not both")
    if pushed_since:
        dt.date.fromisoformat(pushed_since)  # validate, raises ValueError
        return pushed_since
    if active_months is not None:
        if active_months < 1:
            raise ValueError("--active-months must be >= 1")
        today = today or dt.date.today()
        return (today - dt.timedelta(days=30 * active_months)).isoformat()
    return None


def cmd_budget(args):
    arms = json.loads(open(args.arms, encoding="utf-8").read())
    try:
        pushed_since = resolve_pushed_since(args.pushed_since, args.active_months)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    if args.target < 1:
        print("REFUSED: --target must be >= 1", file=sys.stderr)
        return 2
    res = probe_budget(arms, args.target, pushed_since=pushed_since)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, ensure_ascii=False, indent=1)
    print(f"target {res['target']} candidates"
          + (f", pushed:>={pushed_since}" if pushed_since else ""))
    print(" min-stars |    gross | (summed across arms, NOT deduped)")
    for r in res["rungs"]:
        mark = "  <- recommended" if r["min_stars"] == res["recommended_min_stars"] else ""
        print(f"  {r['min_stars']:8d} | {r['gross']:8d} |{mark}")
    if res["recommended_min_stars"] is None:
        print("\nno rung reaches the target. The arms are too broad for this "
              "budget: narrow them rather than inventing a higher floor, since "
              "a floor past the top rung keeps only the few most-starred repos "
              "in the field and discards the rest of the want.", file=sys.stderr)
        return 1
    print(f"\n--min-stars {res['recommended_min_stars']} "
          f"(gross {res['recommended_gross']}; the deduped union lands lower, "
          "about 13 per cent on the one run measured)")
    if res["unbounded_code_arms"]:
        print("code arms take no stars: qualifier and stay unbounded: "
              + ", ".join(res["unbounded_code_arms"]))
    return 0


def cmd_run(args):
    arms = json.loads(open(args.arms, encoding="utf-8").read())
    try:
        pushed_since = resolve_pushed_since(args.pushed_since, args.active_months)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    if args.min_stars is not None and args.min_stars < 0:
        print("REFUSED: --min-stars must be >= 0", file=sys.stderr)
        return 2
    try:
        records, manifest = sweep(arms, pushed_since=pushed_since,
                                  min_stars=args.min_stars)
    except EmptyArm as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    except SweepFailed as exc:
        _write_sweep(args.out, args.manifest, exc.records, exc.manifest)
        print(f"PARTIAL sweep: {exc}", file=sys.stderr)
        print(f"{len(exc.records)} records from {len(exc.manifest['arms'])} "
              f"completed arms written to {args.out}; {args.manifest} marks "
              "the manifest partial. Do not treat this as a complete sweep; "
              "rerun it.", file=sys.stderr)
        return 1
    _write_sweep(args.out, args.manifest, records, manifest)
    if pushed_since:
        print(f"recency bound: pushed:>={pushed_since} on every repo-search arm")
    if args.min_stars:
        print(f"budget bound: stars:>={args.min_stars} on every repo-search arm "
              "-- a reading-budget cut, not a quality or scam judgment")
    for a in manifest["arms"]:
        flags = ""
        if a["oversized_windows"]:
            flags += " OVERSIZED"
        if a["count_drift"]:
            flags += " COUNT_DRIFT"
        if ((pushed_since and not a.get("pushed_since_applied"))
                or (args.min_stars and not a.get("min_stars_applied"))):
            flags += " UNBOUNDED(code-arm)"
        print(f"{a['tag']:<32} total={a['total']:<6} unique={a['unique']:<6} "
              f"split={a['split']} watermark={a['watermark'][:10]}{flags}")
    print(f"gross={manifest['gross']} union={manifest['union']}")
    return 0


def main():
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="walk approved arms to exhaustion")
    b = sub.add_parser("budget", help="pick --min-stars from a reading budget")
    b.set_defaults(func=cmd_budget)
    b.add_argument("--arms", required=True)
    b.add_argument("--target", type=int, required=True,
                   help="how many candidates can actually be read deeply")
    b.add_argument("--out", default=None)
    b.add_argument("--pushed-since", default=None, dest="pushed_since")
    b.add_argument("--active-months", type=int, default=None, dest="active_months")

    r.add_argument("--arms", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--manifest", required=True)
    r.add_argument("--pushed-since", default=None, dest="pushed_since",
                   help="recency bound: add pushed:>=DATE (ISO) to every "
                        "repo-search arm; code arms are unaffected and flagged")
    r.add_argument("--min-stars", type=int, default=None, dest="min_stars",
                   help="stars:>=N on every repo-search arm. A READING-BUDGET "
                        "bound: it says how many candidates can be judged "
                        "deeply, never that a repo below it is bad. No default "
                        "-- a silent one would bake a guess into every run. "
                        "Recorded in the manifest and surfaced in the report "
                        "header, like the recency bound. Code arms cannot take "
                        "it and are flagged UNBOUNDED(code-arm).")
    r.add_argument("--active-months", type=int, default=None, dest="active_months",
                   help="same bound, spelled as a rolling window: today minus "
                        "N*30 days (mutually exclusive with --pushed-since)")
    r.set_defaults(func=cmd_run)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
