#!/usr/bin/env python3
"""Measure what the GitHub API actually provides.

Every number in reference/api-facts.md comes from a run of this file.
Nothing in vet.py or fetch.py may cite a number this file did not print."""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ghapi


def day_slices(start, end):
    s = dt.date.fromisoformat(start)
    e = dt.date.fromisoformat(end)
    out = []
    while s <= e:
        d = s.isoformat()
        out.append((d, d))
        s += dt.timedelta(days=1)
    return out


def jaccard(a, b):
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def search_ids(q, sort=None, pages=10, trail=None, stop_when_short=True):
    """trail, if given, is a list this appends {"page", "status", "items"}
    to for every page actually requested -- lets a caller (probe_saturation)
    record the real per-page walk instead of only the aggregate.

    stop_when_short=False disables the early-break-on-partial-page
    optimization, so the walk continues through all `pages` even once a
    short page is seen -- needed to measure whether pages past the real
    result count are empty-but-valid (200) or refused (422), which the
    early-break behavior would otherwise hide."""
    ids, total = [], None
    for page in range(1, pages + 1):
        qs = f"/search/repositories?q={q}&per_page=100&page={page}"
        if sort:
            qs += f"&sort={sort}&order=desc"
        status, hdr, body = ghapi.get(qs)
        if status != 200:
            if trail is not None:
                trail.append({"page": page, "status": status, "items": None})
            return ids, total, {"status": status, "page": page, "body": str(body)[:200]}
        total = body["total_count"]
        items = body["items"]
        if trail is not None:
            trail.append({"page": page, "status": status, "items": len(items)})
        ids += [(i["id"], i["full_name"]) for i in items]
        if len(items) < 100 and stop_when_short:
            break
        time.sleep(2)  # search quota is per-minute; measured in probe_rate_limit
    return ids, total, None


def probe_rate_limit():
    _, _, body = ghapi.get("/rate_limit")
    return {k: v for k, v in body["resources"].items()
            if k in ("core", "search", "code_search", "graphql")}


def probe_saturation(window_start, window_end):
    q = f"stars:>50+created:{window_start}..{window_end}"
    trail = []
    ids, total, err = search_ids(q, pages=10, trail=trail, stop_when_short=False)
    status_p11, _, body_p11 = ghapi.get(f"/search/repositories?q={q}&per_page=100&page=11")
    msg_p11 = body_p11.get("message") if isinstance(body_p11, dict) else str(body_p11)[:200]
    trail.append({"page": 11, "status": status_p11, "items": None})
    return {"query": q, "total_count": total, "retrievable": len(ids), "pages": trail,
            "page11_status": status_p11, "page11_message": msg_p11, "error": err}


def probe_sort_stability(window_start, window_end):
    q = f"stars:>50+created:{window_start}..{window_end}"
    a, _, _ = search_ids(q, sort="stars", pages=3)
    time.sleep(10)
    b, _, _ = search_ids(q, sort="stars", pages=3)
    return {"query": q, "run_a": len(a), "run_b": len(b),
            "jaccard": jaccard({i for i, _ in a}, {i for i, _ in b})}


def probe_partition_additivity(window_start, window_end):
    whole_q = f"stars:>10+created:{window_start}..{window_end}"
    _, whole_total, _ = search_ids(whole_q, pages=1)
    parts = []
    for s, e in day_slices(window_start, window_end):
        _, t, _ = search_ids(f"stars:>10+created:{s}..{e}", pages=1)
        parts.append({"day": s, "total_count": t})
        time.sleep(2)
    return {"whole_total": whole_total, "parts": parts,
            "parts_sum": sum(p["total_count"] or 0 for p in parts)}


def probe_field_inventory(sample="karpathy/nanoGPT"):
    _, _, search_body = ghapi.get(
        f"/search/repositories?q=repo:{sample.replace('/', '%2F')}")
    item = search_body["items"][0] if search_body.get("items") else {}
    _, _, full = ghapi.get(f"/repos/{sample}")
    _, _, owner = ghapi.get(f"/users/{sample.split('/')[0]}")
    return {"search_item_keys": sorted(item.keys()),
            "repo_get_extra_keys": sorted(set(full.keys()) - set(item.keys())),
            "owner_keys_of_interest": {k: owner.get(k) for k in
                                       ("created_at", "followers", "public_repos", "type")}}


def probe_starred_at(sample="simonw/llm"):
    status, hdr, body = ghapi.get(f"/repos/{sample}/stargazers?per_page=100",
                                  accept="application/vnd.github.star+json")
    has_ts = bool(body and isinstance(body, list) and body[0].get("starred_at"))
    return {"status": status, "starred_at_present": has_ts,
            "link_header": hdr.get("Link", "")[:300]}


def probe_code_search():
    t0 = time.time()
    status, hdr, body = ghapi.get('/search/code?q=%22model_context_protocol%22+language:python&per_page=10')
    return {"status": status, "elapsed_s": round(time.time() - t0, 1),
            "total_count": body.get("total_count") if isinstance(body, dict) else None,
            "ratelimit_limit": hdr.get("X-RateLimit-Limit"),
            "ratelimit_remaining": hdr.get("X-RateLimit-Remaining")}


def probe_commit_count(sample="karpathy/nanoGPT"):
    status, hdr, body = ghapi.get(f"/repos/{sample}/commits?per_page=1")
    return {"status": status, "link_header_gives_count": hdr.get("Link", "")[:300]}


def probe_graphql_batch(samples):
    parts = []
    for i, full in enumerate(samples):
        o, n = full.split("/")
        parts.append(
            f'r{i}: repository(owner: "{o}", name: "{n}") '
            "{ stargazerCount forkCount createdAt pushedAt diskUsage "
            "owner { login ... on User { createdAt } ... on Organization { createdAt } } "
            "defaultBranchRef { target { ... on Commit { history(first: 1) { totalCount } } } } }")
    q = "query { " + " ".join(parts) + " rateLimit { cost remaining } }"
    body = ghapi.graphql(q)
    return {"batch_size": len(samples),
            "cost": body.get("data", {}).get("rateLimit"),
            "errors": body.get("errors"),
            "sample_r0": body.get("data", {}).get("r0")}


def failed_probes(results):
    """Names of probe entries that recorded a real error.

    Presence of the "error" key alone is not enough: probe_saturation
    always includes it, None on success (a non-fatal per-page status
    check), so only a non-None value counts as failure."""
    skip = {"ran_at", "window"}
    return [name for name, value in results.items()
            if name not in skip and isinstance(value, dict)
            and value.get("error") is not None]


PROBES_LIVE = {
    "rate_limit": probe_rate_limit,
    "field_inventory": probe_field_inventory,
    "starred_at": probe_starred_at,
    "code_search": probe_code_search,
    "commit_count": probe_commit_count,
}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--out", required=True)
    run.add_argument("--window-days", type=int, default=7)
    args = ap.parse_args()

    end = dt.date.today() - dt.timedelta(days=2)
    start = end - dt.timedelta(days=args.window_days - 1)
    ws, we = start.isoformat(), end.isoformat()

    results = {"ran_at": dt.datetime.now().isoformat(), "window": [ws, we]}
    jobs = dict(PROBES_LIVE)
    jobs["saturation"] = lambda: probe_saturation(ws, we)
    jobs["sort_stability"] = lambda: probe_sort_stability(ws, we)
    jobs["partition_additivity"] = lambda: probe_partition_additivity(ws, we)
    jobs["graphql_batch"] = lambda: probe_graphql_batch(
        ["karpathy/nanoGPT", "simonw/llm", "ggml-org/llama.cpp"])
    for name, fn in jobs.items():
        try:
            results[name] = fn()
        except Exception as e:  # a dead probe is data, not a crash
            results[name] = {"error": repr(e)}
        print(f"[probe] {name}: done", file=sys.stderr)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(results, indent=1))
    print(json.dumps(results, indent=1)[:4000])

    failed = failed_probes(results)
    if failed:
        print(f"[probe] failed: {', '.join(failed)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
