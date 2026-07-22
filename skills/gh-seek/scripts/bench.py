#!/usr/bin/env python3
"""Build and validate the labelled benchmark set for filter A/B (Task 4).

bench.json = {"good": [entry...], "bad": [entry...]}
entry = {"full_name", "why", "source_url", "status": "live"|"gone"}
A "gone" entry (repo returned 404/451 on lookup) may additionally carry
"archived_meta": whatever metadata the advisory that named it recorded
(stars, age, ...), since the live API can no longer supply it.

`seed` writes the good side deterministically from a live search; the bad
side is assembled by hand (agent research), not by this script -- see
reference for the method. `check` validates schema, cross-side overlap,
and the minimum counts the benchmark needs to be usable in Task 4.
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ghapi

REQUIRED_FIELDS = ("full_name", "why", "source_url", "status")
VALID_STATUS = ("live", "gone")

GOOD_MIN = 50
BAD_MIN = 30
BAD_LIVE_MIN = 15


def validate_entry(entry, side):
    errors = []
    for f in REQUIRED_FIELDS:
        if f not in entry:
            errors.append(f"{side} entry missing field {f!r}: {entry}")
    status = entry.get("status")
    if status is not None and status not in VALID_STATUS:
        errors.append(
            f"{side} entry {entry.get('full_name')!r} has invalid status "
            f"{status!r} (must be one of {VALID_STATUS})")
    return errors


def check(data):
    """Return (errors, counts). errors == [] means the benchmark is usable."""
    errors = []
    good = data.get("good", [])
    bad = data.get("bad", [])

    for e in good:
        errors += validate_entry(e, "good")
    for e in bad:
        errors += validate_entry(e, "bad")

    good_names = {e["full_name"] for e in good if "full_name" in e}
    bad_names = {e["full_name"] for e in bad if "full_name" in e}
    overlap = good_names & bad_names
    if overlap:
        errors.append(f"full_name appears on both sides: {sorted(overlap)}")

    if len(good) < GOOD_MIN:
        errors.append(f"good count {len(good)} < minimum {GOOD_MIN}")
    if len(bad) < BAD_MIN:
        errors.append(f"bad count {len(bad)} < minimum {BAD_MIN}")

    bad_live = sum(1 for e in bad if e.get("status") == "live")
    if bad_live < BAD_LIVE_MIN:
        errors.append(f"bad live count {bad_live} < minimum {BAD_LIVE_MIN}")

    counts = {
        "good": len(good),
        "bad": len(bad),
        "bad_live": bad_live,
        "bad_gone": len(bad) - bad_live,
        "good_live": sum(1 for e in good if e.get("status") == "live"),
        "good_gone": sum(1 for e in good if e.get("status") == "gone"),
    }
    return errors, counts


# --- seed (good side, live API) ---------------------------------------

def gh_date(days_ago):
    return (dt.date.today() - dt.timedelta(days=days_ago)).isoformat()


def search_all(q, sort="stars", max_pages=10):
    """Page a /search/repositories query to exhaustion (or max_pages),
    matching probe.py's measured search behavior: a short page means
    real results are exhausted; sleep(2) between pages to respect the
    search rate bucket (see reference/api-facts.md)."""
    items = []
    for page in range(1, max_pages + 1):
        status, hdr, body = ghapi.get(
            f"/search/repositories?q={q}&sort={sort}&order=desc"
            f"&per_page=100&page={page}")
        if status != 200:
            raise RuntimeError(f"search failed: {status} {body!r} (query {q!r})")
        page_items = body["items"]
        items += page_items
        if len(page_items) < 100:
            break
        time.sleep(2)
    return items


def seed_top_tier(n=25):
    items = search_all("topic:llm+stars:>5000", max_pages=1)
    picked = items[:n]
    return [
        {"full_name": i["full_name"], "why": "top-tier sample",
         "source_url": i["html_url"], "status": "live"}
        for i in picked
    ]


def seed_mid_tier(n=25):
    cutoff = gh_date(180)
    q = f"topic:llm+stars:100..1000+created:<{cutoff}"
    items = search_all(q, max_pages=5)
    stride = max(1, len(items) // n)
    picked = items[::stride][:n]
    return [
        {"full_name": i["full_name"], "why": "mid-tier sample",
         "source_url": i["html_url"], "status": "live"}
        for i in picked
    ]


def build_seed():
    return {"good": seed_top_tier(25) + seed_mid_tier(25), "bad": []}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    seed_p = sub.add_parser("seed", help="write the good side from a live search")
    seed_p.add_argument("--out", required=True)

    check_p = sub.add_parser("check", help="validate an existing bench.json")
    check_p.add_argument("path")

    args = ap.parse_args()

    if args.cmd == "seed":
        data = build_seed()
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=1))
        print(f"[bench] wrote {out}: good={len(data['good'])} bad={len(data['bad'])}")
        return

    if args.cmd == "check":
        data = json.loads(Path(args.path).read_text())
        errors, counts = check(data)
        print(json.dumps(counts, indent=1))
        if errors:
            for e in errors:
                print(f"[bench] FAIL: {e}", file=sys.stderr)
            sys.exit(1)
        print("[bench] OK")


if __name__ == "__main__":
    main()
