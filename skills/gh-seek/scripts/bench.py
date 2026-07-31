#!/usr/bin/env python3
"""Build and validate the labelled benchmark set for filter A/B (Task 4).

bench.json = {"good": [entry...], "bad": [entry...]}
entry = {"full_name", "why", "source_url", "status": "live"|"gone"}
A "gone" entry (repo returned 404/451 on lookup) may additionally carry
"archived_meta": whatever metadata the advisory that named it recorded
(stars, age, ...), since the live API can no longer supply it.

Good entries additionally carry stargazers_count, created_at, and
owner_login, captured at seed time from the /search/repositories item
(api-facts.md: these are already in the search item at zero extra API
cost). Bad entries are hand-assembled from research, not from this
search, so they are not held to that requirement.

`seed` writes the good side deterministically from a live search (and
preserves whatever "bad" array is already in --out, if any -- it never
clobbers hand-assembled bad-side research); the bad side itself is
assembled by hand (agent research), not by this script -- see reference
for the method. `check` validates schema, cross-side overlap, in-side
duplicates, and the minimum counts the benchmark needs to be usable in
Task 4.
"""
import argparse
import datetime as dt
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ghapi

REQUIRED_FIELDS = ("full_name", "why", "source_url", "status")
GOOD_EXTRA_FIELDS = ("stargazers_count", "created_at", "owner_login")
VALID_STATUS = ("live", "gone")

GOOD_MIN = 50
BAD_MIN = 30
BAD_LIVE_MIN = 15

# Task 4.5: two cohorts selectable by a why-prefix (see reference/api-facts.md
# and _dev/decisions.md for what each measures). A cohort is any entry whose
# "why" starts with the given prefix -- no separate side-channel list, so a
# future edit that silently drops cohort entries fails this check instead of
# only being caught by eyeballing bench.json.
BOUGHT_STAR_PREFIX = "bought-star"
BOUGHT_STAR_MIN = 15
LOW_STAR_HONEST_PREFIX = "low-star honest"
LOW_STAR_HONEST_MIN = 20


def _cohort_count(entries, prefix):
    return sum(1 for e in entries if str(e.get("why", "")).startswith(prefix))


def validate_entry(entry, side):
    errors = []
    for f in REQUIRED_FIELDS:
        if f not in entry:
            errors.append(f"{side} entry missing field {f!r}: {entry}")
    if side == "good":
        for f in GOOD_EXTRA_FIELDS:
            if f not in entry:
                errors.append(
                    f"good entry missing free-metadata field {f!r}: {entry}")
    status = entry.get("status")
    if status is not None and status not in VALID_STATUS:
        errors.append(
            f"{side} entry {entry.get('full_name')!r} has invalid status "
            f"{status!r} (must be one of {VALID_STATUS})")
    return errors


def _duplicates(names):
    return sorted(n for n, c in Counter(names).items() if c > 1)


def check(data):
    """Return (errors, counts). errors == [] means the benchmark is usable."""
    errors = []
    good = data.get("good", [])
    bad = data.get("bad", [])

    for e in good:
        errors += validate_entry(e, "good")
    for e in bad:
        errors += validate_entry(e, "bad")

    good_name_list = [e["full_name"] for e in good if "full_name" in e]
    bad_name_list = [e["full_name"] for e in bad if "full_name" in e]

    good_dups = _duplicates(good_name_list)
    if good_dups:
        errors.append(f"duplicate full_name within good side: {good_dups}")
    bad_dups = _duplicates(bad_name_list)
    if bad_dups:
        errors.append(f"duplicate full_name within bad side: {bad_dups}")

    overlap = set(good_name_list) & set(bad_name_list)
    if overlap:
        errors.append(f"full_name appears on both sides: {sorted(overlap)}")

    if len(good) < GOOD_MIN:
        errors.append(f"good count {len(good)} < minimum {GOOD_MIN}")
    if len(bad) < BAD_MIN:
        errors.append(f"bad count {len(bad)} < minimum {BAD_MIN}")

    bad_live = sum(1 for e in bad if e.get("status") == "live")
    if bad_live < BAD_LIVE_MIN:
        errors.append(f"bad live count {bad_live} < minimum {BAD_LIVE_MIN}")

    bought_star_count = _cohort_count(bad, BOUGHT_STAR_PREFIX)
    if bought_star_count < BOUGHT_STAR_MIN:
        errors.append(
            f"bought-star cohort count {bought_star_count} < minimum "
            f"{BOUGHT_STAR_MIN} (bad entries whose why starts with "
            f"{BOUGHT_STAR_PREFIX!r})")

    low_star_honest_count = _cohort_count(good, LOW_STAR_HONEST_PREFIX)
    if low_star_honest_count < LOW_STAR_HONEST_MIN:
        errors.append(
            f"low-star honest cohort count {low_star_honest_count} < minimum "
            f"{LOW_STAR_HONEST_MIN} (good entries whose why starts with "
            f"{LOW_STAR_HONEST_PREFIX!r})")

    counts = {
        "good": len(good),
        "bad": len(bad),
        "bad_live": bad_live,
        "bad_gone": len(bad) - bad_live,
        "good_live": sum(1 for e in good if e.get("status") == "live"),
        "good_gone": sum(1 for e in good if e.get("status") == "gone"),
        "bought_star_cohort": bought_star_count,
        "low_star_honest_cohort": low_star_honest_count,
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


def _good_entry(item, why):
    """Fold in the free metadata: api-facts.md's field-inventory probe
    measured stargazers_count/created_at/owner already present on every
    /search/repositories item at zero extra API cost, so seed captures
    them here instead of Task 4 having to pay for a second call."""
    return {
        "full_name": item["full_name"], "why": why,
        "source_url": item["html_url"], "status": "live",
        "stargazers_count": item["stargazers_count"],
        "created_at": item["created_at"],
        "owner_login": item["owner"]["login"],
    }


def seed_top_tier(n=25):
    items = search_all("topic:llm+stars:>5000", max_pages=1)
    picked = items[:n]
    return [_good_entry(i, "top-tier sample") for i in picked]


def seed_mid_tier(n=25):
    """Mid-tier cohort exists to stress-test newness-based vet signals with
    YOUNG-but-legit repos: stars:100..1000 (established enough to be real)
    crossed with created:>cutoff (created WITHIN the last 180 days, i.e.
    young), not older than it -- an inverted query here would sample old
    repos and defeat the cohort's purpose."""
    cutoff = gh_date(180)
    q = f"topic:llm+stars:100..1000+created:>{cutoff}"
    items = search_all(q, max_pages=5)
    stride = max(1, len(items) // n)
    picked = items[::stride][:n]
    return [_good_entry(i, "mid-tier sample") for i in picked]


def build_good():
    return seed_top_tier(25) + seed_mid_tier(25)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    seed_p = sub.add_parser("seed", help="write the good side from a live search")
    seed_p.add_argument("--out", required=True)
    seed_p.add_argument("--force-good", action="store_true", dest="force_good",
                        help="overwrite an existing good side (hand-added cohorts are lost)")

    check_p = sub.add_parser("check", help="validate an existing bench.json")
    check_p.add_argument("path")

    args = ap.parse_args()

    if args.cmd == "seed":
        out = Path(args.out)
        existing_bad = []
        existing_good = []
        if out.exists():
            # A file that is there but unreadable is not the same fact as no
            # file, and the two must not resolve to the same empty lists. They
            # did: the good-side guard below reads `existing_good` and would
            # see an empty list for a corrupt file exactly as for a missing
            # one, then overwrite; and the bad side has no guard at all, so it
            # would be dropped while the closing line still said "bad
            # preserved from existing file". Refuse instead, and name which of
            # the two happened.
            try:
                prior = json.loads(out.read_text())
            except (json.JSONDecodeError, OSError) as exc:
                sys.exit(
                    f"[bench] refusing: {out} exists but could not be read "
                    f"({type(exc).__name__}: {exc}). Seeding now would treat "
                    "it as absent and overwrite both cohorts. Repair or move "
                    "the file, then seed.")
            existing_bad = prior.get("bad", [])
            existing_good = prior.get("good", [])
        if existing_good and not args.force_good:
            sys.exit(
                f"[bench] refusing: {out} already holds {len(existing_good)} good "
                "entries (hand-added cohorts would be lost; the auto seed can never "
                "rebuild the low-star-honest cohort the check requires). "
                "Pass --force-good to overwrite the good side anyway.")
        data = {"good": build_good(), "bad": existing_bad}
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=1))
        print(f"[bench] wrote {out}: good={len(data['good'])} "
              f"bad={len(data['bad'])} (bad preserved from existing file)")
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
