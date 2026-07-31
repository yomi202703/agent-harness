#!/usr/bin/env python3
"""gh-pulse's deterministic discovery fetch (Task 9): watermark + velocity.

    fetch.py run [--domain ai|none] [--window-days N]
    fetch.py targets add <name> <path> [note...]
    fetch.py targets list
    fetch.py targets rm <name>

Coverage is this script's job; judgment (theming, why-now prose, consult)
is Task 10's `merge` subcommand and the reading agent -- not implemented
here. This file only discovers, vets, computes velocity against watermark
state, and writes feed.json + a stdout digest.

Anti-SNS line (binding, stated in SKILL.md's "The state line" section and
in _dev/decisions.md): the ONLY state this tool is allowed to keep is exactly
{"watermark", "repos", "targets"} -- no preference learning, no click
tracking, no read tracking, feed order never personalized. `load_state`
enforces this mechanically: an unknown top-level key is a hard refusal to
load, not a silent accept-and-drift (see STATE_KEYS below). A "target" is a
ledger entry for a later `gh-seek`-style consult step (Task 10); it never
influences what fetch discovers, what vet drops, or what order anything is
shown in.

Shared vet layer: this module imports skills/gh-seek/scripts/vet.py (and
its own ghapi.py) via sys.path, exactly per the task's controller ruling --
no vet logic or gate constant is re-derived here. `vet_items` below calls
`vet.vet_item` once per raw search item (item-only, no --deep -- gh-pulse's
bulk feed use is exactly the "stays cheap" case vet.py's own docstring
names). This is functionally identical to what `vet.batch` does internally
over a list already in memory; `vet.batch` itself is file-path-only (reads
`repos.json` off disk), which would mean writing a throwaway temp file for
data this module already holds -- `vet_items` avoids that file round-trip
while producing the exact same verdict shape, whatever vet.py's is: read the
key list off `vet.batch`'s own docstring rather than restating it here, since
a copy of it here goes stale the moment vet.py adds a field.

CONTROLLER RULING (binding): `vet_dropped.reasons_histogram` keys on each
verdict's "tripped" list (machine-stable signal names), never on "reasons"
(free text that embeds the per-row value and fragments a histogram bucket
per distinct value -- see vet.py's own docstring, same ruling). See
`vet_dropped_summary` and its tests.

Discovery floor: `DISCOVERY_FLOOR` is MEASURED, not invented (owner
directive: no unmeasured constants). The measurement, method, and full
volume table are recorded in skills/gh-seek/reference/api-facts.md's
"## discovery floor" section (that file is gh-seek's, gh-pulse borrows the
measured-facts home -- noted in the section header) and the pick's
rationale is in skills/gh-pulse/_dev/decisions.md.

AI domain arms: `AI_DOMAIN_ARMS` is a constant list of {"kind", "value"}
qualifiers (topics + one free-text keyword leg), decisions-pointer in
_dev/decisions.md. `--domain none` runs the identical floor with no arm
qualifier at all, for the standing domain-fix A/B experiment (Task 4's
topic:llm finding); it is NOT the routine schedule and is expected to pull
a much larger, less precise pool by design -- the 200-500/window budget
this task measured the floor against applies to `--domain ai`, the default.

Velocity + riser jump factor: `velocity()` and `is_riser()` are pure
functions implementing the brief's exact contract (new repo: stars/age;
seen repo: two-point delta; riser: previously-SHOWN repo whose velocity
since last shown crosses `JUMP_FACTOR` x its last-shown baseline).
`JUMP_FACTOR` is a first-pass constant (see _dev/decisions.md: provisional
until measured) -- every riser's own jump `factor` is carried in feed.json
specifically so a future task has the data to tune it without re-fetching.
"""
import argparse
import collections
import datetime as dt
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
GH_SEEK_SCRIPTS = REPO_ROOT / "skills" / "gh-seek" / "scripts"
sys.path.insert(0, str(GH_SEEK_SCRIPTS))
import ghapi   # noqa: E402
import vet     # noqa: E402

sys.path.insert(0, str(HERE))
import hn      # noqa: E402


# =========================================================================
# constants -- every one documented, measured ones point at the record
# =========================================================================

# Measured 2026-07-23 (skills/gh-seek/reference/api-facts.md "## discovery
# floor"): stars>=10, domain=ai, deduped union over a 14-day window = 510
# repos -- the closest fit to the 200-500/window budget among the five
# candidate floors the owner directive named (0, 1, 2, 5, 10). See
# _dev/decisions.md for the full table and pick rationale.
DISCOVERY_FLOOR = 10

# Both the runtime default and the window the floor above was measured
# against (see _dev/decisions.md for why they are kept equal).
DEFAULT_WINDOW_DAYS = 14

# AI domain arms: topic qualifiers + one free-text keyword leg, walked as
# separate search queries (GitHub cannot OR multiple `topic:` qualifiers in
# one query) and unioned by full_name. Picked from the same vocabulary
# Task 4's domain A/B already found precision-relevant (topic:llm) plus
# adjacent agent/RAG/MCP topics named by the owner; NOT re-mined from a
# fresh mine.py sweep this task -- see _dev/decisions.md.
AI_DOMAIN_ARMS = [
    {"kind": "topic", "value": "llm"},
    {"kind": "topic", "value": "agents"},
    {"kind": "topic", "value": "rag"},
    {"kind": "topic", "value": "mcp"},
    {"kind": "topic", "value": "ai-agents"},
    {"kind": "query", "value": 'llm OR agentic OR chatbot OR "large language model"'},
]

# Riser jump factor: first-pass constant, NOT yet measured against real
# velocity-jump distributions (see _dev/decisions.md -- provisional until a
# future task has enough feed.json history, with real per-riser `factor`
# values already being recorded below specifically to make that
# measurement possible later).
JUMP_FACTOR = 3

# A repo must have been shown at least this many hours ago before a new
# star delta is trusted as a velocity "jump" -- a numerical safety guard
# against a near-zero time-since-shown amplifying tiny star noise into a
# spurious riser on a quick rerun, not a measured threshold.
MIN_RISER_HOURS = 1

# State retention: prune a repo snapshot once unseen for this many days.
# Policy choice, not a measured filter constant (see _dev/decisions.md).
KEEP_DAYS = 60

# Numerical safety floors, not measured thresholds: avoid ZeroDivisionError
# on a same-instant age or a same-instant re-run without inventing a fake
# velocity value.
MIN_HOURS = 0.01
MIN_VELOCITY = 1e-6

PAGE = 100                 # /search/repositories per_page ceiling
SEARCH_SLEEP_S = 2         # search bucket 30/min (api-facts.md rate limits)

STATE_HOME = Path(os.environ.get("GH_PULSE_HOME", "~/research/gh-pulse")).expanduser()
STATE_PATH = STATE_HOME / "state.json"
FEED_PATH = STATE_HOME / "feed.json"

STATE_KEYS = {"watermark", "repos", "targets"}


# =========================================================================
# datetime helpers
# =========================================================================

def _parse_dt(s):
    if not s:
        return None
    return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def _hours_between(later, earlier):
    """later/earlier are ISO strings (naive or aware, but consistent with
    each other in a given call -- callers never mix the two)."""
    if not later or not earlier:
        return None
    return (_parse_dt(later) - _parse_dt(earlier)).total_seconds() / 3600


# =========================================================================
# pure functions: velocity, riser, prune -- the brief's exact contract
# =========================================================================

def velocity(stars, prev, age_hours, hours_since_prev):
    """New repo (prev is None): stars / age_hours. Seen repo: two-point
    delta (stars - prev) / hours_since_prev. Both denominators are floored
    at MIN_HOURS to avoid a divide-by-zero on a same-instant measurement
    rather than raising or inventing an unbounded value silently."""
    if prev is None:
        hours = age_hours if age_hours and age_hours > 0 else MIN_HOURS
        return stars / hours
    hours = hours_since_prev if hours_since_prev and hours_since_prev > 0 else MIN_HOURS
    return (stars - prev) / hours


def is_riser(stars, state, jump_factor, base_velocity, hours):
    """A previously-SHOWN repo (state carries "last_shown_stars") is a
    riser when its velocity since last shown (two-point delta over `hours`)
    is at least `jump_factor` times `base_velocity` (the velocity recorded
    at the moment it was last shown). A repo with no last_shown_stars (never
    shown before) or a non-positive `hours` cannot be a riser -- there is no
    baseline to jump from."""
    prev_shown = state.get("last_shown_stars")
    if prev_shown is None or not hours or hours <= 0:
        return False
    current = (stars - prev_shown) / hours
    return current >= jump_factor * base_velocity


def prune(repos, now, keep_days):
    """Drop any repo snapshot last seen more than `keep_days` before `now`.
    A snapshot missing `last_seen` entirely is dropped defensively (it is
    malformed, not a legitimate long-lived entry) rather than kept forever."""
    now_dt = _parse_dt(now)
    cutoff = now_dt - dt.timedelta(days=keep_days)
    out = {}
    for name, snap in repos.items():
        last_seen = snap.get("last_seen") if isinstance(snap, dict) else None
        seen_dt = _parse_dt(last_seen) if last_seen else None
        if seen_dt is not None and seen_dt >= cutoff:
            out[name] = snap
    return out


# =========================================================================
# state: exactly {watermark, repos, targets} -- the three-item cap, structural
# =========================================================================

def load_state(path):
    """Missing file -> the empty default state. A file present but carrying
    ANY top-level key outside {watermark, repos, targets} is a hard refusal
    (ValueError naming every offending key), never a silent accept -- this
    is the anti-SNS state cap made structural, not just documented."""
    p = Path(path)
    if not p.exists():
        return {"watermark": None, "repos": {}, "targets": []}
    data = json.loads(p.read_text())
    extra = sorted(set(data.keys()) - STATE_KEYS)
    if extra:
        raise ValueError(
            f"state.json at {p} carries unknown top-level key(s) {extra} -- "
            "gh-pulse state is capped at exactly watermark+repos+targets "
            "(no preference learning, no click/read tracking); refusing to "
            "load rather than silently accepting drift past the cap")
    return {
        "watermark": data.get("watermark"),
        "repos": data.get("repos", {}),
        "targets": data.get("targets", []),
    }


def save_state(path, state):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=1, ensure_ascii=False))


# =========================================================================
# target ledger: add/list/rm -- consult-only, never touches fetch/vet/order
# =========================================================================

def targets_add(path, name, target_path, note=""):
    state = load_state(path)
    targets = [t for t in state["targets"] if t["name"] != name]
    targets.append({"name": name, "path": target_path, "note": note})
    state["targets"] = targets
    save_state(path, state)


def targets_list(path):
    return load_state(path)["targets"]


def targets_rm(path, name):
    state = load_state(path)
    state["targets"] = [t for t in state["targets"] if t["name"] != name]
    save_state(path, state)


# =========================================================================
# vet integration: item-only batch over the shared gh-seek gate
# =========================================================================

def vet_items(items, popular_entries=None):
    """Every raw search item through vet.vet_item (item-only, no --deep --
    see module docstring for why this stays cheap for a bulk feed).
    Functionally identical to vet.batch's own per-item loop; no gate logic
    is re-derived here."""
    popular_entries = popular_entries if popular_entries is not None else vet.load_popular_entries()
    return [vet.vet_item(it, popular_entries, deep=False) for it in items]


def vet_dropped_summary(vetted):
    """CONTROLLER RULING: histogram keys on each dropped verdict's
    "tripped" signal-name list, never on "reasons" (free text that embeds
    the per-row value and would fragment one signal into many buckets)."""
    dropped = [v for v in vetted if v.get("verdict") == "drop"]
    hist = collections.Counter()
    for v in dropped:
        for sig in v.get("tripped", []):
            hist[sig] += 1
    return {"count": len(dropped), "reasons_histogram": dict(hist)}


# =========================================================================
# search: day-partitioned window, domain arms, union + dedup
# =========================================================================

def day_slices(window_days, end=None):
    end = end or dt.date.today()
    start = end - dt.timedelta(days=window_days - 1)
    out, d = [], start
    while d <= end:
        out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def base_query(day_start, day_end, floor):
    return f"created:{day_start}..{day_end} stars:>={floor}"


def build_arm_query(base, arm):
    if arm["kind"] == "topic":
        return f"{base} topic:{arm['value']}"
    return f"{base} {arm['value']}"


def dedup_items(items):
    """Keep the first occurrence of each full_name, in encounter order --
    a repo surfaced by two day-slices or two arms is one candidate, not two."""
    seen = {}
    order = []
    for it in items:
        fn = it["full_name"]
        if fn not in seen:
            seen[fn] = it
            order.append(fn)
    return [seen[fn] for fn in order]


def _search_url(q, page, per_page=PAGE):
    return "/search/repositories?" + urllib.parse.urlencode(
        {"q": q, "per_page": per_page, "page": page})


def search_all_pages(q, fetch, sleep_s=SEARCH_SLEEP_S):
    items = []
    page = 1
    while True:
        status, _hdr, body = fetch(_search_url(q, page))
        if status != 200:
            raise RuntimeError(f"search failed status={status} q={q!r} body={str(body)[:200]}")
        page_items = body.get("items") or []
        items.extend(page_items)
        if len(page_items) < PAGE or page >= 10:  # page 11 always 422s (api-facts.md)
            break
        page += 1
        time.sleep(sleep_s)
    return items


def queries_for_window(window_days, domain, floor):
    """Every query this run will issue, day-partitioned -- exposed
    separately from the network call so the plan itself is inspectable/
    testable without hitting the network."""
    queries = []
    for day in day_slices(window_days):
        base = base_query(day, day, floor)
        if domain == "none":
            queries.append(base)
        else:
            for arm in AI_DOMAIN_ARMS:
                queries.append(build_arm_query(base, arm))
    return queries


def fetch_candidates(window_days, domain, floor, fetch=None, sleep_s=SEARCH_SLEEP_S):
    fetch = fetch or ghapi.get
    all_items = []
    for q in queries_for_window(window_days, domain, floor):
        all_items.extend(search_all_pages(q, fetch, sleep_s))
        time.sleep(sleep_s)
    return dedup_items(all_items)


# =========================================================================
# fork/parent resolution: batched GraphQL, fork items only
# =========================================================================

def batch_resolve_parents(full_names, graphql, batch_size=25):
    """{full_name: parent_full_name_or_None}, one GraphQL query per
    `batch_size` repos (api-facts.md's graphql batch cost measurement: 3
    repos in one query costs 1 of the 5000-point graphql bucket -- batching
    is strictly cheaper than a REST call per repo, and the OWNER DIRECTIVE
    is explicit that parent naming is batched for fork items only, never
    per-item)."""
    out = {}
    names = list(full_names)
    for i in range(0, len(names), batch_size):
        chunk = names[i:i + batch_size]
        parts = []
        for j, fn in enumerate(chunk):
            owner, name = fn.split("/", 1)
            parts.append(
                f'r{j}: repository(owner: {json.dumps(owner)}, '
                f'name: {json.dumps(name)}) '
                '{ nameWithOwner isFork parent { nameWithOwner } }'
            )
        query = "query {\n" + "\n".join(parts) + "\n}"
        resp = graphql(query) or {}
        data = resp.get("data") or {}
        for j, fn in enumerate(chunk):
            node = data.get(f"r{j}")
            if node and node.get("isFork") and node.get("parent"):
                out[fn] = node["parent"]["nameWithOwner"]
            else:
                out[fn] = None
    return out


# =========================================================================
# classify: new / riser / quiet decision + state update (network-free)
# =========================================================================

def classify_repo(item, prior, now, jump_factor, min_riser_hours=MIN_RISER_HOURS):
    """Pure over `item` (a raw search result) + `prior` (this repo's
    previous state.repos snapshot, or None if never seen) + `now` (this
    run's timestamp). Returns (result, new_snapshot):

    - never seen before (`prior` is None): kind="new", velocity=stars/age,
      shown immediately (last_shown_* set to this run).
    - seen before, velocity has NOT jumped >= jump_factor x its last-shown
      baseline: kind="quiet" -- state updates (stars/last_seen) but
      last_shown_* is left untouched, so it is NOT re-shown. This is the
      watermark-suppression mechanism: a repo fetched again but with
      nothing new to report simply produces no feed row.
    - seen before, velocity HAS jumped: kind="riser" -- last_shown_* is
      refreshed to this run, and the jump `factor` (current velocity /
      recorded baseline) is carried on the result so a future task has the
      real data to tune JUMP_FACTOR without re-fetching anything.

    `fork`/`parent` are carried straight from the item (`parent` is always
    None here -- resolving it is a network operation the caller batches
    separately, per the OWNER DIRECTIVE, only for items whose `fork` is
    True)."""
    full_name = item["full_name"]
    stars = item.get("stargazers_count") or 0
    created_at = item.get("created_at")
    age_hours = _hours_between(now, created_at) if created_at else None
    fork = bool(item.get("fork"))
    url = item.get("html_url") or f"https://github.com/{full_name}"
    description = item.get("description") or ""

    if prior is None:
        vel = velocity(stars, prev=None, age_hours=age_hours, hours_since_prev=None)
        new_state = {
            "stars": stars,
            "last_seen": now,
            "first_seen": now,
            "last_shown_stars": stars,
            "last_shown_velocity": vel,
            "last_shown_at": now,
        }
        result = {
            "kind": "new",
            "full_name": full_name,
            "url": url,
            "description": description,
            "stars": stars,
            "velocity": vel,
            "first_seen": now,
            "fork": fork,
            "parent": None,
            "why_now": (f"new: {stars} stars, {vel:.2f}/h since creation"
                        + (f" ({age_hours:.1f}h old)" if age_hours is not None else "")),
        }
        return result, new_state

    prev_stars = prior.get("stars")
    hours_since_prev = _hours_between(now, prior.get("last_seen"))
    vel = velocity(stars, prev=prev_stars, age_hours=age_hours, hours_since_prev=hours_since_prev)

    riser = False
    factor = None
    last_shown_stars = prior.get("last_shown_stars")
    last_shown_velocity = prior.get("last_shown_velocity")
    hours_since_shown = _hours_between(now, prior.get("last_shown_at"))

    if (last_shown_stars is not None and last_shown_velocity is not None
            and hours_since_shown is not None and hours_since_shown >= min_riser_hours):
        riser = is_riser(stars, {"last_shown_stars": last_shown_stars}, jump_factor,
                          last_shown_velocity, hours_since_shown)
        if riser:
            current_since_shown = velocity(stars, prev=last_shown_stars, age_hours=None,
                                            hours_since_prev=hours_since_shown)
            factor = current_since_shown / (last_shown_velocity or MIN_VELOCITY)

    new_state = dict(prior)
    new_state["stars"] = stars
    new_state["last_seen"] = now
    if riser:
        new_state["last_shown_stars"] = stars
        new_state["last_shown_velocity"] = vel
        new_state["last_shown_at"] = now

    result = {
        "kind": "riser" if riser else "quiet",
        "full_name": full_name,
        "url": url,
        "description": description,
        "stars": stars,
        "velocity": vel,
        "first_seen": prior.get("first_seen"),
        "fork": fork,
        "parent": None,
    }
    if riser:
        result["factor"] = round(factor, 3)
        result["why_now"] = (f"riser: velocity jumped {factor:.1f}x its last-shown baseline "
                              f"({last_shown_velocity:.2f}->{current_since_shown:.2f}/h "
                              f"over {hours_since_shown:.1f}h)")
    else:
        result["why_now"] = ""
    return result, new_state


# =========================================================================
# public item shape: {full_name, url, description, stars, velocity, why_now,
# first_seen, fork, parent, hn} (+ factor for risers) -- description rides
# along because SKILL.md step 2 has the reading agent cluster from titles AND
# descriptions; it is a free field on every search item (api-facts.md), so
# dropping it here would force one extra API call per item downstream. hn is
# hn.py's attention mark ({points, comments, stories, hn_url} or null) --
# presentation weight only, never an input to anything upstream.
# =========================================================================

def _public_item(r):
    out = {
        "full_name": r["full_name"], "url": r["url"],
        "description": r.get("description", ""), "stars": r["stars"],
        "velocity": round(r["velocity"], 3), "why_now": r["why_now"],
        "first_seen": r["first_seen"], "fork": r["fork"], "parent": r["parent"],
        "hn": r.get("hn"),
    }
    if "factor" in r:
        out["factor"] = r["factor"]
    return out


# =========================================================================
# run: the orchestrator (network + state I/O; everything above is pure)
# =========================================================================

def run(window_days, domain, state_path=None, feed_path=None, fetch=None, graphql=None):
    state_path = Path(state_path) if state_path else STATE_PATH
    feed_path = Path(feed_path) if feed_path else FEED_PATH
    fetch = fetch or ghapi.get
    graphql = graphql or ghapi.graphql

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    state = load_state(state_path)

    raw_items = fetch_candidates(window_days, domain, DISCOVERY_FLOOR, fetch=fetch)
    vetted = vet_items(raw_items)
    vet_by_name = {v["full_name"]: v for v in vetted}
    passed = [it for it in raw_items if vet_by_name[it["full_name"]]["verdict"] == "pass"]

    repos_state = dict(state["repos"])
    new_rows, riser_rows = [], []
    for item in passed:
        prior = repos_state.get(item["full_name"])
        result, new_snap = classify_repo(item, prior, now, JUMP_FACTOR, MIN_RISER_HOURS)
        repos_state[item["full_name"]] = new_snap
        if result["kind"] == "new":
            new_rows.append(result)
        elif result["kind"] == "riser":
            riser_rows.append(result)

    fork_names = sorted({r["full_name"] for r in (new_rows + riser_rows) if r["fork"]})
    if fork_names:
        parents = batch_resolve_parents(fork_names, graphql)
        for r in new_rows + riser_rows:
            if r["fork"]:
                r["parent"] = parents.get(r["full_name"])

    # HN attention marks (hn.py): weights presentation only -- never touches
    # discovery, vet, velocity, or state. A failed sweep degrades to no
    # marks, loudly on stderr, never a dead run.
    hn.annotate(new_rows + riser_rows, hn.window_sweep(window_days))

    repos_state = prune(repos_state, now, KEEP_DAYS)
    save_state(state_path, {"watermark": now, "repos": repos_state, "targets": state["targets"]})

    feed = {
        "generated_at": now,
        "window": {"days": window_days, "domain": domain, "floor": DISCOVERY_FLOOR},
        "new": [_public_item(r) for r in new_rows],
        "risers": [_public_item(r) for r in riser_rows],
        "vet_dropped": vet_dropped_summary(vetted),
    }
    feed_path.parent.mkdir(parents=True, exist_ok=True)
    feed_path.write_text(json.dumps(feed, indent=1, ensure_ascii=False))
    print_digest(feed, gross=len(raw_items))
    return feed


def print_digest(feed, gross):
    win = feed["window"]
    vd = feed["vet_dropped"]
    print(f"[gh-pulse] window={win['days']}d domain={win['domain']} floor>={win['floor']} "
          f"gross={gross} vet_dropped={vd['count']} "
          f"-> new={len(feed['new'])} risers={len(feed['risers'])}")
    if vd["reasons_histogram"]:
        hist = " ".join(f"{k}={v}" for k, v in
                         sorted(vd["reasons_histogram"].items(), key=lambda kv: -kv[1]))
        print(f"[gh-pulse] vet_dropped histogram (by tripped signal): {hist}")
    pool = [dict(it, _kind="NEW") for it in feed["new"]] + \
           [dict(it, _kind="RISER") for it in feed["risers"]]
    pool.sort(key=lambda it: it["velocity"], reverse=True)
    print(f"--- top {min(10, len(pool))} by velocity (of {len(pool)} shown) ---")
    for it in pool[:10]:
        print(f"{it['_kind']:6} {it['velocity']:7.2f}/h  {it['full_name']:40s} "
              f"{it['stars']:6d}★  {it['why_now']}")


# =========================================================================
# CLI
# =========================================================================

def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="discover, vet, compute velocity, write feed.json")
    run_p.add_argument("--domain", choices=["ai", "none"], default="ai")
    run_p.add_argument("--window-days", type=int, default=DEFAULT_WINDOW_DAYS, dest="window_days")

    merge_p = sub.add_parser(
        "merge", help="fold notes.json (agent-authored clusters/why-now/notes) into "
                      "feed.json's dated markdown page -- thin passthrough to render.py")
    merge_p.add_argument("notes")
    merge_p.add_argument("--feed", default=None, help="default: <GH_PULSE_HOME>/feed.json")
    merge_p.add_argument("--out-dir", default=None, dest="out_dir",
                          help="default: <GH_PULSE_HOME> (~/research/gh-pulse)")

    targets_p = sub.add_parser("targets", help="consult-only ledger; never influences fetch/vet/order")
    targets_sub = targets_p.add_subparsers(dest="action", required=True)
    add_p = targets_sub.add_parser("add")
    add_p.add_argument("name")
    add_p.add_argument("path")
    add_p.add_argument("note", nargs="*", default=[])
    targets_sub.add_parser("list")
    rm_p = targets_sub.add_parser("rm")
    rm_p.add_argument("name")

    args = ap.parse_args(argv)

    if args.cmd == "targets":
        if args.action == "add":
            targets_add(STATE_PATH, args.name, os.path.abspath(os.path.expanduser(args.path)),
                        " ".join(args.note))
            print(f"added target: {args.name} -> {args.path}")
        elif args.action == "list":
            targets = targets_list(STATE_PATH)
            if not targets:
                print("no targets registered. fetch.py targets add <name> <path> [note]")
            for t in targets:
                note = f"  -- {t['note']}" if t.get("note") else ""
                print(f"{t['name']}\t{t['path']}{note}")
        elif args.action == "rm":
            targets_rm(STATE_PATH, args.name)
            print(f"removed target: {args.name}")
        return 0

    if args.cmd == "run":
        run(args.window_days, args.domain)
        return 0

    if args.cmd == "merge":
        # Lazy import so `fetch.py run`/`targets` never pay render.py's
        # import cost, and so the two modules stay one-directional (render
        # never needs to import fetch). Judgment (clustering, why-now,
        # notes) lives in the reading agent's notes.json, not in this
        # module -- render.py only folds it with feed.json into the dated
        # markdown page (Task 10's division of labor, see render.py's own
        # module docstring).
        import render
        return render.cmd_merge(argparse.Namespace(
            notes=args.notes, feed=args.feed, out_dir=args.out_dir))


if __name__ == "__main__":
    sys.exit(main())
