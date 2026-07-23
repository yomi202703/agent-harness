#!/usr/bin/env python3
"""Shared HN client for hn-pulse (and gh-pulse's repo-badge join).

Two APIs, each measured live 2026-07-23 before adoption (probes recorded in
_dev/decisions.md), each kept to what it is actually good at:

- Algolia (`hn.algolia.com/api/v1/search_by_date`): keyless, filterable
  (`tags`, `numericFilters` on created_at_i/points, and
  `restrictSearchableAttributes=url` works). `hitsPerPage` tops out at 1000
  with `nbPages=1`, so an over-cap window date-partitions on the epoch axis
  (split in half, recurse) -- the same split-until-it-fits pattern gh-seek's
  sweep uses on created dates.
- Firebase official (`hacker-news.firebaseio.com/v0/item/<id>.json`): the
  ONLY source of HN's own comment ranking. Measured: Algolia's `children`
  come back in chronological order, Firebase `kids` in display-rank order
  (top-ranked first), and comment scores are exposed by neither -- rank is
  all there is, which is exactly what "top comments" needs.

Every fetch here is read-only JSON over public endpoints; nothing is
executed, nothing authenticated, nothing written anywhere by this module.
"""
import json
import time
import urllib.parse
import urllib.request

ALGOLIA_SEARCH = "https://hn.algolia.com/api/v1/search_by_date?{qs}"
FIREBASE_ITEM = "https://hacker-news.firebaseio.com/v0/item/{id}.json"
PAGE_CAP = 1000      # measured: hitsPerPage ceiling, nbPages stays 1
PAUSE_S = 1


def get_json(url, opener=None):
    opener = opener or urllib.request.urlopen
    with opener(url, timeout=60) as r:
        return json.load(r)


def search_url(since_i, until_i, extra_filters="", query=None,
               restrict_url=False, hits_per_page=PAGE_CAP):
    filters = f"created_at_i>={since_i},created_at_i<{until_i}"
    if extra_filters:
        filters += f",{extra_filters}"
    params = {"tags": "story", "numericFilters": filters,
              "hitsPerPage": hits_per_page}
    if query:
        params["query"] = query
    if restrict_url:
        params["restrictSearchableAttributes"] = "url"
    return ALGOLIA_SEARCH.format(qs=urllib.parse.urlencode(params))


def sweep(since_i, until_i, extra_filters="", query=None, restrict_url=False,
          fetch_json=None, sleep=None):
    """Every story in [since_i, until_i) matching the filters, complete:
    a window whose nbHits exceeds the page cap splits in half on the epoch
    axis and recurses (a one-second window still over the cap is taken
    truncated -- impossible at HN's real posting rates, guarded anyway)."""
    fetch_json = fetch_json or get_json
    sleep = sleep or time.sleep
    body = fetch_json(search_url(since_i, until_i, extra_filters, query,
                                 restrict_url))
    if body.get("nbHits", 0) > PAGE_CAP and until_i - since_i > 1:
        mid = (since_i + until_i) // 2
        sleep(PAUSE_S)
        left = sweep(since_i, mid, extra_filters, query, restrict_url,
                     fetch_json, sleep)
        sleep(PAUSE_S)
        right = sweep(mid, until_i, extra_filters, query, restrict_url,
                      fetch_json, sleep)
        return left + right
    return body.get("hits", []) or []


def top_comments(story_id, n, fetch_json=None, sleep=None):
    """The story's top-n ranked top-level comments as
    [{"author", "text"}], via Firebase (the only rank-ordered source).
    Deleted/dead/empty kids are skipped, walking further down the rank
    order until n survive or the kids run out."""
    fetch_json = fetch_json or get_json
    sleep = sleep or time.sleep
    item = fetch_json(FIREBASE_ITEM.format(id=story_id)) or {}
    out = []
    for kid in item.get("kids") or []:
        if len(out) >= n:
            break
        sleep(PAUSE_S)
        c = fetch_json(FIREBASE_ITEM.format(id=kid)) or {}
        if c.get("deleted") or c.get("dead") or not c.get("text"):
            continue
        out.append({"author": c.get("by") or "", "text": c["text"]})
    return out
