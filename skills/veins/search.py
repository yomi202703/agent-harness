#!/usr/bin/env python3
"""veins search discovery -- the primary discovery tier.

Why this exists, measured rather than assumed (2026-07-19):

  related-graph crawl  18-20% pass rate, heavy off-domain drift
  search, no time filter   85% known-precision
  search, this-week filter 78% known-precision

The related-video graph was veins' original discovery mechanism because
YouTube removed search.list's relatedToVideoId on 2023-08-07, leaving no
official relatedness API. But logged-out relatedness degrades toward
LOCALE-POPULAR content: a hub with a general audience (a big brand channel)
returns football, movie trailers and TV news, while a niche practitioner
hub stays in the neighbourhood. That is what produced the drift.

A domain query does not have that failure mode: the query itself carries the
domain, so gate 1 passes far more often.

On the popularity line. veins must never let popularity decide QUALITY. This
module uses search to ENUMERATE a candidate pool; every candidate is still
judged by the rubric against its transcript. To keep rank from leaking in as
a signal:

  - rank is never recorded and never used to order the audition queue
  - the whole result set is taken, not the top few

(Deeper paging past the first result page needs continuation tokens and is
not implemented yet; one page is ~15-20 results per query, and breadth
currently comes from running many concept-derived queries instead.)

A time-filtered domain query is also not a "new-arrivals ranking" in the
sense SKILL.md excludes: an arrivals feed is undirected (everything new),
this is a domain query with a time bound (everything new ON THIS TOPIC).

  python3 search.py --from-concepts 40                 # default: last month
  python3 search.py --from-concepts 25 --window week   # early-warning lane
  python3 search.py --query "context engineering" --window all   # backfill

Sort-by-upload-date (sp=CAI%3D) is silently IGNORED by this scraped path --
verified, it returns the unfiltered relevance order. Only the time-RANGE
filters below actually take effect.
"""
import argparse
import json
import os
import re
import time
import urllib.parse
import urllib.request

import db
import veins

# Measured to take effect. Sort-by-date does not; see module docstring.
WINDOWS = {
    "hour": "EgQIARAB",
    "today": "EgQIAhAB",
    "week": "EgQIAxAB",
    "month": "EgQIBBAB",
    "year": "EgQIBRAB",
}
CONCEPTS_DIR = os.path.expanduser("~/.claude/veins-lib/wiki/wiki/concepts")
FETCH_DELAY_SEC = 4


def search_page(query, window=None):
    """Return [(channel_id, name, video_id, title)] from the PRIMARY results
    list only, in page order.

    Deliberately not veins.walk_key('videoRenderer'): that also sweeps up the
    sidebar/'people also watched' shelves, which mixes unrelated videos into
    the result set and destroys ordering.
    """
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    if window:
        url += "&sp=" + WINDOWS[window]
    req = urllib.request.Request(url, headers=veins.UA)
    try:
        html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    except Exception as e:
        print(f"WARN: search failed for {query!r}: {e}")
        return []
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html)
    if not m:
        print(f"WARN: ytInitialData not found for query {query!r}")
        return []
    try:
        data = json.loads(m.group(1))
    except Exception as e:
        print(f"WARN: ytInitialData parse failed for {query!r}: {e}")
        return []

    sections = veins.dig(
        data, "contents", "twoColumnSearchResultsRenderer",
        "primaryContents", "sectionListRenderer", "contents",
    ) or []
    out = []
    for sec in sections:
        for item in (veins.dig(sec, "itemSectionRenderer", "contents") or []):
            r = item.get("videoRenderer")
            if not r:
                continue
            cid = veins.dig(r, "ownerText", "runs", 0,
                            "navigationEndpoint", "browseEndpoint", "browseId")
            if not cid:
                continue
            out.append((
                cid,
                veins.dig(r, "ownerText", "runs", 0, "text"),
                r.get("videoId"),
                veins.dig(r, "title", "runs", 0, "text"),
            ))
    return out


def queries_from_concepts(limit):
    """The wiki's own concept slugs as the query vocabulary.

    This is the compounding loop reaching discovery: the thicker the wiki
    gets, the better the queries that find the next videos.
    """
    if not os.path.isdir(CONCEPTS_DIR):
        return []
    slugs = [f[:-3] for f in os.listdir(CONCEPTS_DIR) if f.endswith(".md")]
    # Thickest pages first: a concept many sources already discuss is a
    # better-established search term than a one-off page.
    def weight(slug):
        try:
            body = open(os.path.join(CONCEPTS_DIR, slug + ".md"),
                        encoding="utf-8", errors="replace").read()
        except OSError:
            return 0
        n = len(re.findall(r"^## .*より", body, re.M))
        m = re.search(r"^- sources:\s*(\d+)", body, re.M)
        return n + (int(m.group(1)) if m else 0)
    slugs.sort(key=weight, reverse=True)
    return [s.replace("-", " ") for s in slugs[:limit]]


def main():
    ap = argparse.ArgumentParser(description="veins search discovery")
    ap.add_argument("--query", action="append", default=[], help="search query (repeatable)")
    ap.add_argument("--from-concepts", type=int, metavar="N",
                    help="use the N thickest wiki concept pages as queries")
    # Freshness is the default posture, not an option. On YouTube a mechanism
    # worth knowing gets restated by a newer video, and the wiki treats a
    # restatement as something that THICKENS a concept page rather than as a
    # duplicate to reject -- so missing the older telling costs little. Deep
    # backfill is the exception (`--window all`), used when a concept page is
    # cold and needs its first sources.
    ap.add_argument("--window", choices=sorted(WINDOWS) + ["all"], default="month",
                    help="time-range filter (default month; 'all' disables it "
                         "for cold-start backfill)")
    ap.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    args = ap.parse_args()

    window = None if args.window == "all" else args.window
    queries = list(args.query)
    if args.from_concepts:
        queries += queries_from_concepts(args.from_concepts)
    queries = list(dict.fromkeys(queries))
    if not queries:
        ap.error("no queries -- pass --query and/or --from-concepts")

    conn = db.connect()
    db.init_db(conn)

    found = {}
    for i, q in enumerate(queries, 1):
        rows = search_page(q, window)
        for cid, name, vid, title in rows:
            # First query to surface a channel owns its provenance. Recorded
            # as the seed so per-hub/per-query yield stays computable.
            found.setdefault(cid, {
                "channel_id": cid, "name": name,
                "representative_video_id": vid, "representative_title": title,
                "discovered_via_seed": f"search:{q}" + (f"@{window}" if window else ""),
            })
        print(f"[{i}/{len(queries)}] {len(rows):2d} results  {q!r}", flush=True)
        time.sleep(FETCH_DELAY_SEC)

    known = {"roster": 0, "rejected": 0, "hold": 0, "parked": 0, "candidate": 0,
             "screened-out": 0}
    new = []
    for cid, rec in found.items():
        st = db.get_status(conn, cid)
        if st is None:
            new.append(rec)
        else:
            known[st] = known.get(st, 0) + 1

    print(f"\ndistinct channels: {len(found)}")
    print(f"  already known: {known}")
    print(f"  net-new candidates: {len(new)}")
    lab = known["roster"] + known["rejected"]
    if lab:
        print(f"  known-precision: {known['roster'] / lab * 100:.0f}% "
              f"(roster {known['roster']} vs rejected {known['rejected']})")

    if args.dry_run:
        print("\n--dry-run: nothing written")
        return
    for rec in new:
        db.upsert_channel(
            conn, rec["channel_id"], status="candidate",
            name=rec["name"],
            representative_video_id=rec["representative_video_id"],
            representative_title=rec["representative_title"],
            discovered_via_seed=rec["discovered_via_seed"],
        )
    conn.commit()
    print(f"\n{len(new)} candidates persisted to {db.DB_PATH}")


if __name__ == "__main__":
    main()
