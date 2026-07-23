#!/usr/bin/env python3
"""HN attention sweep for gh-pulse: which feed repos hit Hacker News.

Probed live 2026-07-23 before writing (owner doctrine; record in
_dev/decisions.md): the Algolia HN API is free and keyless;
`restrictSearchableAttributes=url` works (github.com/karpathy -> 74
stories, NanoGPT 1532 pts); `hitsPerPage` caps at 1000 with `nbPages=1`,
so a window whose story count exceeds 1000 is date-partitioned on
`created_at_i` ranges -- the same split-until-it-fits pattern as gh-seek's
sweep. One measured miss class, accepted and documented: an HN submission
that links the project's own site instead of GitHub is invisible to a URL
join (gpt-researcher's Show HN used gptr.dev, so github.com/assafelovic/
gpt-researcher finds nothing). This is an annotation layer -- a miss means
no mark on the row, never a dropped row -- so the false negative costs a
missing badge, not data.

Attention weights, never decides (same line as the vet gate being
advisory): HN presence changes how a feed row is presented, never whether
it appears, and never feeds back into discovery, vetting, or ordering
state. Nothing here touches state.json.
"""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hn-pulse" / "scripts"))
import hnapi   # noqa: E402  (shared HN client, owned by the hn-pulse skill)

GH_URL_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)", re.I)


def repo_from_url(url):
    """github.com/<owner>/<name>[/anything] -> "owner/name" (lowercased for
    join; GitHub full_names are case-insensitive), else None."""
    m = GH_URL_RE.match(url or "")
    if not m:
        return None
    owner, name = m.group(1), m.group(2)
    name = name.removesuffix(".git")
    return f"{owner}/{name}".lower()


def sweep_stories(since_i, until_i, fetch_json=None, sleep=None):
    """Every HN story in [since_i, until_i) whose url is a github.com link.
    The sweep machinery (URL-restricted query, over-cap date partition)
    lives in hnapi.sweep, owned by the hn-pulse skill -- this wrapper only
    fixes the github.com/url-restricted parameters."""
    return hnapi.sweep(since_i, until_i, query="github.com",
                       restrict_url=True, fetch_json=fetch_json, sleep=sleep)


def best_by_repo(stories):
    """{lowercased full_name: {points, comments, stories, hn_url}} keeping
    the highest-points story per repo and counting the rest."""
    out = {}
    for s in stories:
        full = repo_from_url(s.get("url"))
        if not full:
            continue
        cur = out.get(full)
        row = {
            "points": s.get("points") or 0,
            "comments": s.get("num_comments") or 0,
            "stories": (cur["stories"] + 1) if cur else 1,
            "hn_url": f"https://news.ycombinator.com/item?id={s.get('objectID')}",
        }
        if cur and cur["points"] >= row["points"]:
            cur["stories"] = row["stories"]
        else:
            out[full] = row
    return out


def annotate(items, hn_map):
    """Set item["hn"] on every feed item (the match dict or None). Items
    are mutated in place and returned; no item is ever added or removed."""
    for it in items:
        it["hn"] = hn_map.get((it.get("full_name") or "").lower())
    return items


def window_sweep(window_days, now_i=None, fetch_json=None, sleep=None):
    """The one entry point fetch.py calls: github.com HN stories over the
    trailing window, folded to per-repo best rows. Failures degrade to an
    empty map with a stderr note -- attention never crashes the fetch run
    (lesson learned live from an S2 429 killing a sibling annotator)."""
    now_i = now_i if now_i is not None else int(time.time())
    since_i = now_i - window_days * 86400
    try:
        stories = sweep_stories(since_i, now_i, fetch_json=fetch_json, sleep=sleep)
    except Exception as exc:
        print(f"hn sweep failed ({exc}) -- feed ships without HN marks this "
              "run, rows unaffected", file=sys.stderr)
        return {}
    return best_by_repo(stories)
