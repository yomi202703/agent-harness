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

def sweep_arm(arm, fetch=None, sleep=None, pushed_since=None):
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
                        # code search has no pushed: qualifier -- a bounded
                        # sweep's code arms are walked UNbounded, and the
                        # manifest says so rather than implying otherwise.
                        "pushed_since_applied": False}
    base_q = base_query_for_arm(arm)
    if pushed_since:
        base_q = f"{base_q} pushed:>={pushed_since}"
    total0 = _search_total_count(base_q, fetch=fetch)
    if total0 == 0:
        hint = (f" (query carried pushed:>={pushed_since}; an arm alive but "
                "unmaintained since then also reads as empty here)"
                if pushed_since else "")
        raise EmptyArm(
            f"arm {tag!r} matched nothing (total_count=0) -- a typo'd topic "
            "or query returns HTTP 200 with an empty result, which reads as "
            f"'nothing exists' rather than as a mistake{hint}")
    items, split_occurred, oversized_windows, count_drift = walk_arm_windowed(
        base_q, fetch=fetch, sleep=sleep)
    return items, {"split": split_occurred, "oversized_windows": oversized_windows,
                    "count_drift": count_drift,
                    "pushed_since_applied": bool(pushed_since)}


def _manifest(arm_reports, gross, records, partial=None, pushed_since=None):
    manifest = {
        "arms": arm_reports,
        "gross": gross,
        "union": len(records),
        "pushed_since": pushed_since,
    }
    if partial:
        tag, reason = partial
        manifest["partial"] = True
        manifest["failed_arm"] = tag
        manifest["failure"] = reason
    return manifest


def sweep(arms, fetch=None, sleep=None, pushed_since=None):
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
                                    pushed_since=pushed_since)
        except EmptyArm:
            raise
        except Exception as exc:
            reason = f"{type(exc).__name__}: {exc}"
            manifest = _manifest(arm_reports, gross, records, partial=(tag, reason),
                                 pushed_since=pushed_since)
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
        })

    return records, _manifest(arm_reports, gross, records, pushed_since=pushed_since)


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


def cmd_run(args):
    arms = json.loads(open(args.arms, encoding="utf-8").read())
    try:
        pushed_since = resolve_pushed_since(args.pushed_since, args.active_months)
    except ValueError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    try:
        records, manifest = sweep(arms, pushed_since=pushed_since)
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
    for a in manifest["arms"]:
        flags = ""
        if a["oversized_windows"]:
            flags += " OVERSIZED"
        if a["count_drift"]:
            flags += " COUNT_DRIFT"
        if pushed_since and not a.get("pushed_since_applied"):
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
    r.add_argument("--arms", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--manifest", required=True)
    r.add_argument("--pushed-since", default=None, dest="pushed_since",
                   help="recency bound: add pushed:>=DATE (ISO) to every "
                        "repo-search arm; code arms are unaffected and flagged")
    r.add_argument("--active-months", type=int, default=None, dest="active_months",
                   help="same bound, spelled as a rolling window: today minus "
                        "N*30 days (mutually exclusive with --pushed-since)")
    r.set_defaults(func=cmd_run)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
