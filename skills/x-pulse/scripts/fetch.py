#!/usr/bin/env python3
"""x-pulse: classify acquired X posts against a watermark.

    fetch.py run --posts PATH [--floor N] [--window-days N]
    fetch.py merge <notes.json> [--feed PATH] [--out-dir DIR]

Coverage after acquire is this script's job: validate posts, apply the
likes floor, classify new/riser/quiet against state, write feed.json.
Acquire itself is a grok worker bound by acquire_prompt.md -- never the
X API (forbidden permanently). Judgment (themes, why-now prose) is the
reading agent's merge input; see render.py.

State is capped at exactly {"watermark", "posts"}. load_state refuses any
other top-level key. No preference learning, no click/read tracking, feed
order never personalized. No consult/targets ledger.

Provisional constants (DISCOVERY_FLOOR_LIKES, JUMP_FACTOR) are labeled in
_dev/decisions.md; every riser carries its real factor for later tuning.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Provisional until measured -- see _dev/decisions.md
DISCOVERY_FLOOR_LIKES = 50
DEFAULT_WINDOW_DAYS = 1
JUMP_FACTOR = 3
MIN_RISER_HOURS = 1
KEEP_DAYS = 60

# Retired keyword arms (pre-dictionary acquire). Kept only so old fixtures and
# historical feed.json still round-trip. Dictionary mode sets arms=[] and puts
# handles under payload["dictionary"]. See _dev/decisions.md 2026-07-31.
LEGACY_KEYWORD_ARMS = [
    "LLM",
    "Claude Code",
    "MCP",
    "agent skill",
    "Codex",
    "AI agent",
]
AI_DOMAIN_ARMS = LEGACY_KEYWORD_ARMS  # alias; do not use for new acquires

STATE_HOME = Path(os.environ.get("X_PULSE_HOME", "~/research/x-pulse")).expanduser()
STATE_PATH = STATE_HOME / "state.json"
FEED_PATH = STATE_HOME / "feed.json"

STATE_KEYS = {"watermark", "posts"}

REQUIRED_POST_FIELDS = ("post_id", "url", "handle", "text", "created_at", "likes")


def _parse_dt(s):
    return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def load_state(path):
    """Missing file -> empty default. Any top-level key outside
    {watermark, posts} is a hard ValueError naming the offenders."""
    p = Path(path)
    if not p.exists():
        return {"watermark": None, "posts": {}}
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"state.json at {p} must be an object")
    extra = sorted(set(data.keys()) - STATE_KEYS)
    if extra:
        raise ValueError(
            f"state.json at {p} carries unknown top-level key(s) {extra} -- "
            "x-pulse state is capped at exactly watermark+posts (no "
            "preference learning, no click/read tracking); refusing to load")
    return {"watermark": data.get("watermark"),
            "posts": data.get("posts") or {}}


def save_state(path, state):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=1, ensure_ascii=False) + "\n",
                 encoding="utf-8")


def prune(posts, now, keep_days=KEEP_DAYS):
    now_dt = _parse_dt(now)
    cutoff = now_dt - dt.timedelta(days=keep_days)
    out = {}
    for pid, snap in posts.items():
        last_seen = snap.get("last_seen") if isinstance(snap, dict) else None
        if last_seen and _parse_dt(last_seen) >= cutoff:
            out[pid] = snap
    return out


def validate_posts(raw_posts):
    """Return (ok_posts, invalid_records). URL-less and field-missing rows
    never enter the pool."""
    ok, bad = [], []
    if not isinstance(raw_posts, list):
        raise ValueError("acquired payload 'posts' must be a list")
    for i, raw in enumerate(raw_posts):
        if not isinstance(raw, dict):
            bad.append({"index": i, "reason": "not an object"})
            continue
        # likes may be 0; treat missing key / null / empty only
        missing = []
        for f in REQUIRED_POST_FIELDS:
            if f not in raw or raw[f] is None or raw[f] == "":
                missing.append(f)
        if missing:
            bad.append({"index": i, "post_id": raw.get("post_id"),
                        "reason": f"missing {missing}"})
            continue
        url = str(raw["url"]).strip()
        if not url.startswith("http"):
            bad.append({"index": i, "post_id": raw.get("post_id"),
                        "reason": "url not http(s)"})
            continue
        try:
            likes = int(raw["likes"])
        except (TypeError, ValueError):
            bad.append({"index": i, "post_id": raw.get("post_id"),
                        "reason": "likes not int"})
            continue
        post = {
            "post_id": str(raw["post_id"]),
            "url": url,
            "handle": str(raw["handle"]).lstrip("@"),
            "text": str(raw["text"]),
            "created_at": str(raw["created_at"]),
            "likes": likes,
            "reposts": int(raw["reposts"]) if raw.get("reposts") is not None else None,
            "replies": int(raw["replies"]) if raw.get("replies") is not None else None,
        }
        ok.append(post)
    return ok, bad


def classify_post(post, prior, now, jump_factor=JUMP_FACTOR,
                  min_riser_hours=MIN_RISER_HOURS):
    """(result, new_snapshot). never seen -> new; seen without likes jump
    -> quiet; seen with likes >= jump_factor * last_shown_likes -> riser.
    factor is always carried on risers for later measurement."""
    pid = str(post["post_id"])
    likes = int(post["likes"])
    base = {
        "post_id": pid,
        "url": post["url"],
        "handle": post["handle"],
        "text": post["text"],
        "created_at": post["created_at"],
        "likes": likes,
        "reposts": post.get("reposts"),
        "replies": post.get("replies"),
    }
    if prior is None:
        snap = {
            "likes": likes,
            "reposts": post.get("reposts"),
            "handle": post["handle"],
            "created_at": post["created_at"],
            "last_seen": now,
            "first_seen": now,
            "last_shown_likes": likes,
            "last_shown_at": now,
        }
        result = dict(base, kind="new", first_seen=now, factor=None,
                      why_now=f"new: {likes} likes")
        return result, snap

    snap = dict(prior)
    snap["likes"] = likes
    snap["reposts"] = post.get("reposts")
    snap["last_seen"] = now
    shown = prior.get("last_shown_likes")
    shown_at = prior.get("last_shown_at")
    hours_ok = True
    if shown_at:
        try:
            delta_h = (_parse_dt(now) - _parse_dt(shown_at)).total_seconds() / 3600.0
            hours_ok = delta_h >= min_riser_hours
        except (TypeError, ValueError):
            hours_ok = True
    riser = (shown is not None and shown > 0 and hours_ok
             and likes >= jump_factor * shown)
    if riser:
        factor = likes / shown
        snap["last_shown_likes"] = likes
        snap["last_shown_at"] = now
        result = dict(
            base, kind="riser", factor=round(factor, 2),
            first_seen=prior.get("first_seen") or now,
            why_now=(f"riser: {shown} -> {likes} likes "
                     f"({factor:.1f}x) since last shown"))
        return result, snap
    return (dict(base, kind="quiet", factor=None,
                 first_seen=prior.get("first_seen") or now, why_now=""),
            snap)


def run_from_posts(payload, floor=DISCOVERY_FLOOR_LIKES,
                   state_path=None, feed_path=None, now=None,
                   jump_factor=JUMP_FACTOR):
    """Classify an acquired payload into feed.json + state. Does not call
    the network. Hard-fails if payload is not an object with a posts list."""
    if not isinstance(payload, dict):
        raise ValueError("acquired payload must be a JSON object")
    if "posts" not in payload:
        raise ValueError("acquired payload missing 'posts'")
    if not isinstance(payload["posts"], list):
        raise ValueError("acquired payload 'posts' must be a list")

    state_path = Path(state_path) if state_path else STATE_PATH
    feed_path = Path(feed_path) if feed_path else FEED_PATH
    now = now or dt.datetime.now(dt.timezone.utc).isoformat()

    ok, invalid = validate_posts(payload["posts"])
    above, below = [], []
    for p in ok:
        (above if p["likes"] >= floor else below).append(p)

    state = load_state(state_path)
    posts_state = dict(state["posts"])
    new_rows, riser_rows = [], []
    for post in above:
        pid = post["post_id"]
        result, snap = classify_post(
            post, posts_state.get(pid), now, jump_factor=jump_factor)
        posts_state[pid] = snap
        if result["kind"] == "new":
            new_rows.append(result)
        elif result["kind"] == "riser":
            riser_rows.append(result)

    posts_state = prune(posts_state, now)
    save_state(state_path, {"watermark": now, "posts": posts_state})

    window = payload.get("window") or {}
    if "days" not in window:
        window = dict(window, days=payload.get("window_days", DEFAULT_WINDOW_DAYS))

    feed = {
        "generated_at": payload.get("generated_at") or now,
        "window": window,
        "domain": payload.get("domain") or "ai",
        # empty list is valid (dictionary mode); only default when key absent
        "arms": (
            list(payload["arms"])
            if "arms" in payload
            else list(LEGACY_KEYWORD_ARMS)
        ),
        "mode": payload.get("mode") or (
            "dictionary" if payload.get("dictionary") else "legacy_keyword"
        ),
        "dictionary": payload.get("dictionary"),
        "floor": {"metric": "likes", "value": floor},
        "acquisition": {
            "runtime": "grok",
            "ladder": payload.get("ladder") or [],
            "notes": payload.get("notes") or "",
        },
        "floor_dropped": len(below),
        "invalid_dropped": len(invalid),
        "new": new_rows,
        "risers": riser_rows,
    }
    feed_path.parent.mkdir(parents=True, exist_ok=True)
    feed_path.write_text(json.dumps(feed, indent=1, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    print_digest(feed, gross=len(ok), invalid=len(invalid))
    return feed


def print_digest(feed, gross, invalid=0):
    fl = feed["floor"]["value"]
    print(f"[x-pulse] floor>={fl} likes gross_valid={gross} "
          f"invalid={invalid} floor_dropped={feed.get('floor_dropped', 0)} "
          f"-> new={len(feed['new'])} risers={len(feed['risers'])}")
    pool = list(feed["new"]) + list(feed["risers"])
    pool.sort(key=lambda r: r["likes"], reverse=True)
    print(f"--- top {min(10, len(pool))} by likes (of {len(pool)} shown) ---")
    for r in pool[:10]:
        handle = r.get("handle") or "?"
        text = (r.get("text") or "").replace("\n", " ")[:60]
        print(f"{r['kind'].upper():5} {r['likes']:5d} likes  @{handle}  {text}")


def cmd_run(args):
    posts_path = Path(args.posts)
    if not posts_path.exists():
        print(f"[x-pulse] posts file not found: {posts_path}", file=sys.stderr)
        return 2
    try:
        payload = json.loads(posts_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[x-pulse] posts JSON broken: {exc}", file=sys.stderr)
        return 2
    home = Path(os.environ.get("X_PULSE_HOME", str(STATE_HOME))).expanduser()
    state_path = home / "state.json"
    feed_path = home / "feed.json"
    if args.state:
        state_path = Path(args.state)
    if args.feed:
        feed_path = Path(args.feed)
    try:
        run_from_posts(payload, floor=args.floor,
                       state_path=state_path, feed_path=feed_path)
    except ValueError as exc:
        print(f"[x-pulse] refuse: {exc}", file=sys.stderr)
        return 2
    return 0


def cmd_merge(args):
    import render as render_mod
    return render_mod.cmd_merge(args)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser(
        "run",
        help="classify acquired posts.json against watermark, write feed.json")
    r.add_argument(
        "--posts", required=True,
        help="path to acquired posts payload (from grok + acquire_prompt.md)")
    r.add_argument("--floor", type=int, default=DISCOVERY_FLOOR_LIKES)
    r.add_argument("--window-days", type=int, default=DEFAULT_WINDOW_DAYS,
                   dest="window_days")
    r.add_argument("--state", default=None)
    r.add_argument("--feed", default=None)
    r.set_defaults(func=cmd_run)

    m = sub.add_parser("merge", help="fold notes.json into the dated page")
    m.add_argument("notes")
    m.add_argument("--feed", default=None)
    m.add_argument("--out-dir", default=None, dest="out_dir")
    m.set_defaults(func=cmd_merge)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
