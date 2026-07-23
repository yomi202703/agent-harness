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
a silent truncation. A walk that dies partway (a real API error, not an
empty result) hands back every record gathered from arms that already
finished; the caller writes that out with the manifest marked partial and
exits non-zero, so a short sweep can never be mistaken downstream for a
complete one.

A record is stored as the first arm that returned it saw it: a later arm
returning the same repo id contributes only its tag to `_arms`; no field on
the stored row is ever refreshed from the later copy.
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

CAP = 1000          # measured: reference/api-facts.md "search saturation"
PAGE = 100
MAX_PAGES = 10       # page 11 always 422s past this per-page size, measured
GH_EPOCH = "2008-01-01"   # GitHub's public launch; no repo predates this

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

def slices_needed(total_count, cap=CAP):
    """How many equal partitions would be needed to bring each under `cap`,
    assuming a roughly even distribution -- partition additivity is measured
    additive within tolerance for date-based splits (api-facts.md's
    partition_additivity probe: 0 difference over a 7-day window at this
    query shape). Pure arithmetic; callers doing an actual split use
    date_split_plan, which knows the window has a floor (one calendar day)."""
    if total_count <= cap:
        return 1
    return -(-total_count // cap)  # ceil division, stdlib only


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
# Arm-kind query construction
# =========================================================================

def base_query_for_arm(arm):
    kind, value = arm["kind"], arm["value"]
    if kind == "topic":
        return f"topic:{value}"
    if kind == "query":
        return value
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
    the oversized truncation (walk_arm_windowed's oversized-window path)."""
    sleep = sleep or time.sleep
    items = []
    for page in range(1, MAX_PAGES + 1):
        page_items, _total = _search_page(q, page, fetch=fetch)
        items.extend(page_items)
        if len(page_items) < PAGE:
            break
        if page < MAX_PAGES:
            sleep(SEARCH_PAGE_SLEEP_S)
    return items


def walk_arm_windowed(base_query, fetch=None, sleep=None, window=None):
    """Recursively date-split `base_query` (a topic:/free-text query with no
    created: qualifier of its own) until every leaf window's total_count fits
    the cap, then walk each leaf and concatenate.

    Returns (items, split_occurred, oversized_windows) -- oversized_windows
    is a list of (window_start, window_end, total_count) for any leaf that
    could not be split below one day and was still over the cap (walked up
    to the cap, flagged, not silently truncated)."""
    sleep = sleep or time.sleep
    window = window or (GH_EPOCH, dt.date.today().isoformat())
    ws, we = window
    q = f"{base_query} created:{ws}..{we}"
    total = _search_total_count(q, fetch=fetch)
    plan = date_split_plan(ws, we, total, cap=CAP)
    if not plan["split"]:
        items = walk_repo_query(q, fetch=fetch, sleep=sleep)
        oversized = [(ws, we, total)] if plan.get("oversized") else []
        return items, False, oversized
    all_items, oversized = [], []
    for sub_window in plan["windows"]:
        sub_items, _split, sub_oversized = walk_arm_windowed(
            base_query, fetch=fetch, sleep=sleep, window=sub_window)
        all_items.extend(sub_items)
        oversized.extend(sub_oversized)
    return all_items, True, oversized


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
    (repo_rows, oversized) -- repo_rows are the `repository` sub-object of
    each code hit (the thing sweep dedups by id), not the file-level hit
    itself."""
    fetch = fetch or ghapi.get
    sleep = sleep or time.sleep
    hits = []
    total = None
    for page in range(1, MAX_PAGES + 1):
        status, headers, body = fetch(_code_search_url(value, page))
        if status != 200:
            raise RuntimeError(f"code search failed status={status} "
                               f"q={value!r} page={page} body={str(body)[:200]}")
        if total is None:
            total = body.get("total_count", 0)
        page_hits = body.get("items") or []
        hits.extend(page_hits)
        if page < MAX_PAGES:
            code_rate_sleep(headers, sleep=sleep)
        if len(page_hits) < PAGE:
            break
    total = total or 0
    repo_rows = []
    for hit in hits:
        repo = hit.get("repository")
        if repo:
            repo_rows.append(repo)
    return repo_rows, total, total > CAP


# =========================================================================
# Per-arm dispatch + the sweep
# =========================================================================

def sweep_arm(arm, fetch=None, sleep=None):
    kind, value = arm["kind"], arm["value"]
    tag = f"{kind}:{value}"
    if kind == "code":
        items, total, oversized = walk_code_arm(value, fetch=fetch, sleep=sleep)
        if total == 0:
            raise EmptyArm(
                f"arm {tag!r} matched nothing (total_count=0) -- check for a "
                "typo before assuming no code matches this")
        return items, {"split": False, "oversized_windows":
                        [(None, None, total)] if oversized else []}
    base_q = base_query_for_arm(arm)
    total0 = _search_total_count(base_q, fetch=fetch)
    if total0 == 0:
        raise EmptyArm(
            f"arm {tag!r} matched nothing (total_count=0) -- a typo'd topic "
            "or query returns HTTP 200 with an empty result, which reads as "
            "'nothing exists' rather than as a mistake")
    items, split_occurred, oversized_windows = walk_arm_windowed(
        base_q, fetch=fetch, sleep=sleep)
    return items, {"split": split_occurred, "oversized_windows": oversized_windows}


def _manifest(arm_reports, gross, records, partial=None):
    manifest = {
        "arms": arm_reports,
        "gross": gross,
        "union": len(records),
    }
    if partial:
        tag, reason = partial
        manifest["partial"] = True
        manifest["failed_arm"] = tag
        manifest["failure"] = reason
    return manifest


def sweep(arms, fetch=None, sleep=None):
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
            items, info = sweep_arm(arm, fetch=fetch, sleep=sleep)
        except EmptyArm:
            raise
        except Exception as exc:
            reason = f"{type(exc).__name__}: {exc}"
            manifest = _manifest(arm_reports, gross, records, partial=(tag, reason))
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
        })

    return records, _manifest(arm_reports, gross, records)


# =========================================================================
# CLI
# =========================================================================

def _write_sweep(out_path, manifest_path, records, manifest):
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(list(records.values()), fh, ensure_ascii=False, indent=1)
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)


def cmd_run(args):
    arms = json.loads(open(args.arms, encoding="utf-8").read())
    try:
        records, manifest = sweep(arms)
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
    for a in manifest["arms"]:
        flags = " OVERSIZED" if a["oversized_windows"] else ""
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
    r.set_defaults(func=cmd_run)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
