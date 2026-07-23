#!/usr/bin/env python3
"""hn-pulse's deterministic discourse fetch: watermark + points-jump risers.

    hnfetch.py run [--window-days N] [--floor N]
    hnfetch.py merge <notes.json>

Coverage is this script's job; judgment (which stories are AI-relevant,
theming, why-now prose) is the reading agent's, folded in by `merge`
(render.py). Same division of labor as gh-pulse, same anti-SNS state cap
made structural: state.json is exactly {"watermark", "stories"} and
`load_state` refuses anything else. No preference learning, no click or
read tracking, feed order never personalized.

Measured constants (probes recorded in _dev/decisions.md, 2026-07-23):

- DISCOVERY_FLOOR_POINTS = 25: story volume by floor over a live day was
  p>=0:1209 / p>=5:294 / p>=10:122 / p>=25:70 / p>=50:52 / p>=100:30; 70
  stories/day is a pool one reading pass can actually judge, and the floor
  is applied at fetch time so a story that crosses it later is picked up by
  the next run's window (and the riser path below).
- Comment ranking comes from Firebase only (Algolia children are
  chronological -- measured); see hnapi.top_comments.

Policy constants (choices, not measurements, named as such):

- TOP_COMMENT_STORIES / TOP_COMMENTS_PER: comments are fetched for the
  top stories by points only -- the comment fetch is n+1 requests per
  story, and the judgment half quotes at most a line or two.
- POINTS_JUMP_FACTOR = 2: a previously-shown story re-surfaces when its
  points at least double. Provisional until measured, exactly like
  gh-pulse's JUMP_FACTOR was: every riser carries its real `factor` in
  feed.json so a future pass can tune this from data instead of taste.

No vet gate runs here: a feed row is a link to a discussion, and nothing
is fetched beyond public JSON. A story that points at a GitHub repo you
want to adopt goes through gh-seek's screen before anything is read as a
candidate -- stated in SKILL.md, restated here because this file is where
a shortcut would be tempting.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hnapi   # noqa: E402

DISCOVERY_FLOOR_POINTS = 25   # measured (module docstring + _dev/decisions.md)
DEFAULT_WINDOW_DAYS = 1
POINTS_JUMP_FACTOR = 2        # provisional until measured; factor recorded per riser
TOP_COMMENT_STORIES = 10      # policy: comment fetch budget, top by points
TOP_COMMENTS_PER = 3          # policy: quotes are seasoning, not the meal
KEEP_DAYS = 60                # policy: state retention, matches gh-pulse

STATE_HOME = Path(os.environ.get("HN_PULSE_HOME", "~/research/hn-pulse")).expanduser()
STATE_PATH = STATE_HOME / "state.json"
FEED_PATH = STATE_HOME / "feed.json"

STATE_KEYS = {"watermark", "stories"}


def _parse_dt(s):
    return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))


def load_state(path):
    """Missing file -> empty default. Any top-level key outside
    {watermark, stories} is a hard ValueError naming the offenders -- the
    anti-SNS cap is structural here exactly as in gh-pulse's load_state."""
    p = Path(path)
    if not p.exists():
        return {"watermark": None, "stories": {}}
    data = json.loads(p.read_text())
    extra = sorted(set(data.keys()) - STATE_KEYS)
    if extra:
        raise ValueError(
            f"state.json at {p} carries unknown top-level key(s) {extra} -- "
            "hn-pulse state is capped at exactly watermark+stories (no "
            "preference learning, no click/read tracking); refusing to load")
    return {"watermark": data.get("watermark"),
            "stories": data.get("stories", {})}


def save_state(path, state):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=1, ensure_ascii=False))


def prune(stories, now, keep_days=KEEP_DAYS):
    now_dt = _parse_dt(now)
    cutoff = now_dt - dt.timedelta(days=keep_days)
    out = {}
    for sid, snap in stories.items():
        last_seen = snap.get("last_seen") if isinstance(snap, dict) else None
        if last_seen and _parse_dt(last_seen) >= cutoff:
            out[sid] = snap
    return out


def classify_story(hit, prior, now, jump_factor=POINTS_JUMP_FACTOR):
    """(result, new_snapshot). Never seen -> kind="new", shown. Seen and
    points have not jumped -> kind="quiet", state updates, not re-shown
    (the watermark suppression). Seen and points >= jump_factor x the
    points it was last shown at -> kind="riser", re-shown, real factor
    carried for future tuning."""
    sid = str(hit.get("objectID") or hit.get("story_id"))
    points = hit.get("points") or 0
    comments = hit.get("num_comments") or 0
    base = {
        "id": sid,
        "title": hit.get("title") or "",
        "url": hit.get("url"),
        "hn_url": f"https://news.ycombinator.com/item?id={sid}",
        "points": points,
        "comments": comments,
        "author": hit.get("author") or "",
        "created_at": hit.get("created_at") or "",
    }
    if prior is None:
        snap = {"points": points, "last_seen": now, "first_seen": now,
                "last_shown_points": points, "last_shown_at": now}
        result = dict(base, kind="new",
                      why_now=f"new: {points} pts, {comments} comments")
        return result, snap

    snap = dict(prior)
    snap["points"] = points
    snap["last_seen"] = now
    shown = prior.get("last_shown_points")
    riser = shown is not None and shown > 0 and points >= jump_factor * shown
    if riser:
        factor = points / shown
        snap["last_shown_points"] = points
        snap["last_shown_at"] = now
        result = dict(base, kind="riser", factor=round(factor, 2),
                      why_now=(f"riser: {shown} -> {points} pts "
                               f"({factor:.1f}x) since last shown"))
        return result, snap
    return dict(base, kind="quiet", why_now=""), snap


def attach_comments(rows, top_stories=TOP_COMMENT_STORIES,
                    per=TOP_COMMENTS_PER, fetch_json=None, sleep=None):
    """Top-ranked comments for the top rows by points, via Firebase. A
    failed story degrades to no comments with a stderr note -- the feed
    never dies for a quote."""
    ranked = sorted(rows, key=lambda r: r["points"], reverse=True)[:top_stories]
    for r in ranked:
        try:
            r["top_comments"] = hnapi.top_comments(
                r["id"], per, fetch_json=fetch_json, sleep=sleep)
        except Exception as exc:
            print(f"comments for {r['id']} failed ({exc}) -- story ships "
                  "without quotes", file=sys.stderr)
    for r in rows:
        r.setdefault("top_comments", [])
    return rows


def run(window_days, floor, state_path=None, feed_path=None,
        fetch_json=None, sleep=None, now_i=None):
    state_path = Path(state_path) if state_path else STATE_PATH
    feed_path = Path(feed_path) if feed_path else FEED_PATH
    now_i = now_i if now_i is not None else int(time.time())
    now = dt.datetime.fromtimestamp(now_i, dt.timezone.utc).isoformat()

    state = load_state(state_path)
    hits = hnapi.sweep(now_i - window_days * 86400, now_i,
                       extra_filters=f"points>={floor}",
                       fetch_json=fetch_json, sleep=sleep)

    stories_state = dict(state["stories"])
    new_rows, riser_rows = [], []
    for hit in hits:
        sid = str(hit.get("objectID") or hit.get("story_id"))
        result, snap = classify_story(hit, stories_state.get(sid), now)
        stories_state[sid] = snap
        if result["kind"] == "new":
            new_rows.append(result)
        elif result["kind"] == "riser":
            riser_rows.append(result)

    attach_comments(new_rows + riser_rows, fetch_json=fetch_json, sleep=sleep)

    stories_state = prune(stories_state, now)
    save_state(state_path, {"watermark": now, "stories": stories_state})

    feed = {
        "generated_at": now,
        "window": {"days": window_days, "floor_points": floor},
        "new": new_rows,
        "risers": riser_rows,
    }
    feed_path.parent.mkdir(parents=True, exist_ok=True)
    feed_path.write_text(json.dumps(feed, indent=1, ensure_ascii=False))
    print_digest(feed, gross=len(hits))
    return feed


def print_digest(feed, gross):
    win = feed["window"]
    print(f"[hn-pulse] window={win['days']}d floor>={win['floor_points']}pts "
          f"gross={gross} -> new={len(feed['new'])} risers={len(feed['risers'])}")
    pool = feed["new"] + feed["risers"]
    pool.sort(key=lambda r: r["points"], reverse=True)
    print(f"--- top {min(10, len(pool))} by points (of {len(pool)} shown) ---")
    for r in pool[:10]:
        print(f"{r['kind'].upper():5} {r['points']:5d} pts {r['comments']:5d} cmts  "
              f"{r['title'][:70]}")


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="sweep window, classify vs watermark, write feed.json")
    r.add_argument("--window-days", type=int, default=DEFAULT_WINDOW_DAYS,
                   dest="window_days")
    r.add_argument("--floor", type=int, default=DISCOVERY_FLOOR_POINTS)

    m = sub.add_parser("merge", help="fold notes.json into the dated page -- "
                                     "thin passthrough to render.py")
    m.add_argument("notes")
    m.add_argument("--feed", default=None)
    m.add_argument("--out-dir", default=None, dest="out_dir")

    args = ap.parse_args(argv)
    if args.cmd == "run":
        run(args.window_days, args.floor)
        return 0
    if args.cmd == "merge":
        import hnrender
        return hnrender.cmd_merge(argparse.Namespace(
            notes=args.notes, feed=args.feed, out_dir=args.out_dir))


if __name__ == "__main__":
    sys.exit(main())
