#!/usr/bin/env python3
"""
veins.py -- Phase 1 crawl engine for the veins skill.

Walks the YouTube related-video graph (logged-out, no auth, no cookies) from
seed videos, extracts channel identity alongside each related video, and
emits net-new unknown channels as audition candidates.

Does NOT audition (no transcript reads, no LLM judgment) and does NOT build
any wiki -- those are later phases. This file is self-contained stdlib-only
Python 3; it does not import from skills/graft.

Parsing lineage: the ytInitialData fetch + lockupViewModel recursive walk was
promoted from the crawl PoC (preserved at _dev/archive/poc/related_probe.py).
Channel-identity paths were confirmed by measurement in
_dev/phase0-measure.md.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local: skills/veins/db.py

UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

# Channel/candidate/visited state lives in veins.db from Phase 2 (via db.py).
# The JSON ledgers remain on disk as a stale backup but are no longer read or
# written by this crawl engine.
STATE_DIR = os.path.expanduser("~/.claude/veins-lib/")

FETCH_DELAY_SEC = 0.4  # politeness delay between HTTP fetches

UPLOADS_FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


# ---------------------------------------------------------------------------
# safe nested access (never raises on missing/None/wrong-type intermediate)
# ---------------------------------------------------------------------------

def dig(obj, *path):
    cur = obj
    for k in path:
        try:
            if isinstance(k, int):
                cur = cur[k]
            else:
                if not isinstance(cur, dict):
                    return None
                cur = cur.get(k)
        except (KeyError, IndexError, TypeError):
            return None
        if cur is None:
            return None
    return cur


def dig_any(obj, paths):
    """Try several candidate nested-key paths in order, return the first
    non-None hit. Used where the measured/spec'd path and the live-observed
    path disagree (YouTube's internal view-model shape shifts over time)."""
    for path in paths:
        v = dig(obj, *path)
        if v is not None:
            return v
    return None


def walk_key(o, key):
    """Recursively yield every value found under dict key `key`, anywhere
    in a nested dict/list structure. Same shape as related_probe.py's
    `lockups()` generalized to an arbitrary target key."""
    if isinstance(o, dict):
        if key in o:
            yield o[key]
        for v in o.values():
            yield from walk_key(v, key)
    elif isinstance(o, list):
        for v in o:
            yield from walk_key(v, key)


# ---------------------------------------------------------------------------
# fetch + parse
# ---------------------------------------------------------------------------

def fetch_watch_page(video_id):
    """Fetch ytInitialData for a watch page. Returns the parsed dict, or
    None on any failure (network, missing ytInitialData, bad JSON). Never
    raises -- logs a one-line warning and returns None instead."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    req = urllib.request.Request(url, headers=UA)
    try:
        html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    except urllib.error.URLError as e:
        print(f"WARN: fetch failed for {video_id}: {e}")
        return None
    except Exception as e:
        print(f"WARN: unexpected fetch error for {video_id}: {e}")
        return None
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html)
    if not m:
        print(f"WARN: ytInitialData not found in page for {video_id}")
        return None
    try:
        return json.loads(m.group(1))
    except Exception as e:
        print(f"WARN: ytInitialData JSON parse failed for {video_id}: {e}")
        return None


# --- EVIDENCE: uploads-feed fetch+parse -------------------------------------
def fetch_channel_uploads(channel_id, limit):
    """Fetch a channel's public, no-auth uploads Atom feed
    (feeds/videos.xml?channel_id=...) and return up to `limit` video ids,
    newest first. Returns [] on any failure (network error, non-XML
    response, malformed feed) -- logs a one-line warning and never raises,
    matching this module's existing defensive fetch style (fetch_watch_page)."""
    url = UPLOADS_FEED_URL.format(channel_id=channel_id)
    req = urllib.request.Request(url, headers=UA)
    try:
        raw = urllib.request.urlopen(req, timeout=30).read()
    except urllib.error.URLError as e:
        print(f"WARN: uploads feed fetch failed for channel {channel_id}: {e}")
        return []
    except Exception as e:
        print(f"WARN: unexpected uploads feed fetch error for channel {channel_id}: {e}")
        return []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        print(f"WARN: uploads feed XML parse failed for channel {channel_id}: {e}")
        return []
    except Exception as e:
        print(f"WARN: unexpected uploads feed parse error for channel {channel_id}: {e}")
        return []
    video_ids = []
    for entry in root.findall("atom:entry", ATOM_NS):
        vid_el = entry.find("yt:videoId", ATOM_NS)
        if vid_el is not None and vid_el.text:
            video_ids.append(vid_el.text.strip())
        if len(video_ids) >= limit:
            break
    return video_ids


# --- EVIDENCE: roster-seed derivation ----------------------------------------
def derive_roster_seeds(per_channel, visited, conn):
    """For each roster channel (channels.status='roster'), fetch its uploads
    feed and take the latest `per_channel` video ids, skipping any already in
    `visited` (the visited table) so re-runs do not re-crawl the same uploads.
    Returns a flat, order-preserved list of seed video ids across all roster
    channels. A channel whose feed fetch/parse fails, or whose latest-N are
    all already visited, contributes no seeds -- logged at info level, never
    raised, so one bad channel never aborts the whole run."""
    roster = db.channels_with_status(conn, "roster")
    seeds = []
    for channel_id, info in roster.items():
        label = info["name"] or channel_id
        video_ids = fetch_channel_uploads(channel_id, per_channel)
        time.sleep(FETCH_DELAY_SEC)
        if not video_ids:
            print(f"INFO: roster channel {label} ({channel_id}) -- uploads feed yielded no video ids, no seed this run")
            continue
        new_ids = [v for v in video_ids if v not in visited]
        if not new_ids:
            print(f"INFO: roster channel {label} ({channel_id}) -- latest {len(video_ids)} upload(s) already visited, no new seed this run")
            continue
        seeds.extend(new_ids)
    return seeds


# --- EVIDENCE: channel extraction -------------------------------------------
def parse_lockup(lv):
    """Extract (video, channel) identity from one lockupViewModel object.
    All paths are possibly-missing; dig() returns None gracefully rather
    than raising, per the confirmed-but-fragile paths in phase0-measure.md."""
    if not isinstance(lv, dict):
        return None
    md = lv.get("metadata", {})
    md = md.get("lockupMetadataViewModel", {}) if isinstance(md, dict) else {}
    video_id = lv.get("contentId")
    title = dig(md, "title", "content")
    # Spec'd path nests rendererContext under avatar.avatarViewModel; live
    # measurement (2026-07-17) shows it sits directly on
    # decoratedAvatarViewModel, sibling to "avatar". Try both, spec'd first.
    channel_id = dig_any(md, [
        ("image", "decoratedAvatarViewModel", "avatar", "avatarViewModel",
         "rendererContext", "commandContext", "onTap", "innertubeCommand",
         "browseEndpoint", "browseId"),
        ("image", "decoratedAvatarViewModel",
         "rendererContext", "commandContext", "onTap", "innertubeCommand",
         "browseEndpoint", "browseId"),
    ])
    handle = dig_any(md, [
        ("image", "decoratedAvatarViewModel", "avatar", "avatarViewModel",
         "rendererContext", "commandContext", "onTap", "innertubeCommand",
         "browseEndpoint", "canonicalBaseUrl"),
        ("image", "decoratedAvatarViewModel",
         "rendererContext", "commandContext", "onTap", "innertubeCommand",
         "browseEndpoint", "canonicalBaseUrl"),
    ])
    name = dig(
        md, "metadata", "contentMetadataViewModel", "metadataRows", 0,
        "metadataParts", 0, "text", "content",
    )
    return {
        "video_id": video_id,
        "title": title,
        "channel_id": channel_id,
        "name": name,
        "handle": handle,
    }


def find_related_lockups(data):
    """Walk contents.twoColumnWatchNextResults.secondaryResults for
    lockupViewModel objects (related_probe.py's approach, restricted to
    the secondaryResults subtree per spec)."""
    sec = dig(data, "contents", "twoColumnWatchNextResults", "secondaryResults")
    if sec is None:
        print("WARN: secondaryResults not found in ytInitialData")
        return []
    out = []
    for lv in walk_key(sec, "lockupViewModel"):
        parsed = parse_lockup(lv)
        if parsed is not None:
            out.append(parsed)
    return out


def find_owner_channel(data):
    """Identify the channel that owns the *currently playing* video (the
    seed itself), via the standard videoOwnerRenderer block on the watch
    page. This is not one of the lockupViewModel-based paths from
    phase0-measure.md (those describe *related* videos) -- it is needed
    separately so a seed's own channel can be added to the hub set."""
    for owner in walk_key(data, "videoOwnerRenderer"):
        channel_id = dig(owner, "title", "runs", 0, "navigationEndpoint", "browseEndpoint", "browseId")
        if not channel_id:
            continue
        name = dig(owner, "title", "runs", 0, "text")
        handle = dig(owner, "title", "runs", 0, "navigationEndpoint", "browseEndpoint", "canonicalBaseUrl")
        return {"channel_id": channel_id, "name": name, "handle": handle}
    return None


# ---------------------------------------------------------------------------
# crawl
# ---------------------------------------------------------------------------

class QueueItem:
    __slots__ = ("video_id", "channel_id", "hop", "seed")

    def __init__(self, video_id, channel_id, hop, seed):
        self.video_id = video_id
        self.channel_id = channel_id
        self.hop = hop
        self.seed = seed


def crawl(seeds, max_hop, max_fetches, conn, repeat=1):
    # State reads happen once up front (before any network I/O); the only db
    # writes are a single batched transaction at the end of the run.
    roster = db.channel_ids_with_status(conn, "roster")
    rejected = db.channel_ids_with_status(conn, "rejected")
    persisted_visited = db.visited_video_ids(conn)

    # --- EVIDENCE: expansion gate (hub set) ---------------------------------
    # hubs = roster channels UNION each seed video's own channel, for this run
    # only. Persistent promotion into roster is a later phase's job.
    hubs = set(roster)

    fetches_used = 0
    all_visited = set(persisted_visited)  # persisted + this run's fetched ids
    newly_expanded = []  # video ids fetched this run, added to the visited table
    queued_or_seen = set()  # dedup guard for queueing (avoid double-enqueue)

    candidates = {}  # channel_id -> candidate record (dedup, first occurrence wins)
    skipped_roster_channels = set()
    skipped_rejected_channels = set()
    skipped_hub_channels = set()  # hub but not (yet) in roster -- e.g. a seed's own channel
    max_discovered_hop = 0
    seed_channel_map = {}  # seed video_id -> channel_id (for digest / debugging)

    def register_discovery(info, hop, seed):
        """Candidate bookkeeping for one discovered (video, channel) pair.
        Does not decide expansion -- see the hub check at call sites."""
        nonlocal max_discovered_hop
        if info is None or not info.get("video_id"):
            print("WARN: discovered lockup with no contentId -- skipped")
            return
        max_discovered_hop = max(max_discovered_hop, hop)
        channel_id = info.get("channel_id")
        if not channel_id:
            print(f"WARN: no channel_id extractable for video {info['video_id']} -- skipped from candidates")
            return
        # --- EVIDENCE: roster/rejected/hub skip ---------------------------------
        if channel_id in rejected:
            skipped_rejected_channels.add(channel_id)
            return
        if channel_id in roster:
            skipped_roster_channels.add(channel_id)
            return
        if channel_id in hubs:
            # Hub but not in the roster -- this is a seed's own channel (or a
            # channel added to hubs some other way). Already known-good for
            # this run's purposes; never re-surface an already-known channel
            # as a candidate for audition. Auditioning/promoting a seed
            # channel into the roster is a later phase's job, not this one.
            skipped_hub_channels.add(channel_id)
            return
        if channel_id not in candidates:
            candidates[channel_id] = {
                "channel_id": channel_id,
                "name": info.get("name"),
                "handle": info.get("handle"),
                "representative_video_id": info["video_id"],
                "representative_title": info.get("title"),
                "discovered_via_seed": seed,
            }

    def maybe_enqueue(info, hop, seed, queue):
        """Expansion gate: only enqueue a video for further fetching if its
        channel is a hub (roster ∪ seed channels), it's within max_hop, and
        it hasn't already been visited (this run or a prior one) or queued."""
        if info is None or not info.get("video_id"):
            return
        vid = info["video_id"]
        channel_id = info.get("channel_id")
        if not channel_id:
            return
        if channel_id not in hubs:
            return  # unknown/rejected channel -- collected as candidate, not expanded
        if hop >= max_hop:
            return  # would produce hop+1 > max_hop
        if vid in all_visited or vid in queued_or_seen:
            return  # closure: already visited/queued, nothing new down this edge
        queued_or_seen.add(vid)
        queue.append(QueueItem(vid, channel_id, hop, seed))

    queue = deque()

    # --- EVIDENCE: seed precompute --------------------------------------
    # Pass 1: fetch every seed once, resolve its owner channel, and add all
    # seed channels to `hubs` BEFORE any discovery/candidate processing runs.
    # This closes a multi-seed race: without a full precompute pass, seed 2's
    # channel would not yet be in `hubs` while seed 1's related list (which
    # may contain a seed-2 video) is being processed, so a seed-2 video could
    # wrongly miss the hub-expansion gate or get registered as a candidate.
    # Each seed is still fetched exactly once (data is kept for pass 2, no
    # double-fetch).
    seed_data = {}  # seed_id -> parsed ytInitialData (or None on fetch failure)
    for seed_id in seeds:
        if fetches_used >= max_fetches:
            print(f"WARN: max-fetches ({max_fetches}) reached before seed {seed_id} could be fetched -- skipped")
            seed_data[seed_id] = None
            continue
        data = fetch_watch_page(seed_id)
        fetches_used += 1
        all_visited.add(seed_id)
        newly_expanded.append(seed_id)
        queued_or_seen.add(seed_id)
        time.sleep(FETCH_DELAY_SEC)
        seed_data[seed_id] = data
        if data is None:
            continue
        owner = find_owner_channel(data)
        if owner and owner.get("channel_id"):
            if owner["channel_id"] in rejected:
                # Self-contradictory input (a seed whose own channel is
                # rejected) -- do not let it act as a hub.
                print(f"WARN: seed {seed_id}'s channel {owner['channel_id']} is in rejected.json -- not added as a hub")
            else:
                hubs.add(owner["channel_id"])
                seed_channel_map[seed_id] = owner["channel_id"]
        else:
            print(f"WARN: could not determine owning channel for seed {seed_id} -- it will not act as a hub")

    # Pass 2: process each seed's related list now that `hubs` is complete.
    for seed_id in seeds:
        data = seed_data.get(seed_id)
        if data is None:
            continue
        related = find_related_lockups(data)
        for info in related:
            register_discovery(info, hop=1, seed=seed_id)
            maybe_enqueue(info, hop=1, seed=seed_id, queue=queue)

        # Re-sample the SAME seed. A related list is a stochastic draw, not a
        # ranked list, so repeat fetches surface channels the first draw did
        # not show. This stays at hop 1 by construction: it widens coverage of
        # a known-good neighbourhood without expanding into unknown ones.
        for _ in range(max(0, repeat - 1)):
            if fetches_used >= max_fetches:
                break
            again = fetch_watch_page(seed_id)
            fetches_used += 1
            time.sleep(FETCH_DELAY_SEC)
            if again is None:
                continue
            for info in find_related_lockups(again):
                register_discovery(info, hop=1, seed=seed_id)
                maybe_enqueue(info, hop=1, seed=seed_id, queue=queue)

    # --- BFS expansion of hub videos ----------------------------------------
    while queue and fetches_used < max_fetches:
        item = queue.popleft()
        data = fetch_watch_page(item.video_id)
        fetches_used += 1
        all_visited.add(item.video_id)
        newly_expanded.append(item.video_id)
        time.sleep(FETCH_DELAY_SEC)
        if data is None:
            continue
        related = find_related_lockups(data)
        if not related:
            continue  # closure: this branch yielded nothing new
        for info in related:
            register_discovery(info, hop=item.hop + 1, seed=item.seed)
            maybe_enqueue(info, hop=item.hop + 1, seed=item.seed, queue=queue)

    # --- persist state: one batched, atomic transaction ---------------------
    # EVIDENCE: visited persistence + candidate accumulation across crawls.
    # visited: append this run's fetched ids to the visited table.
    # candidates: accumulation is now durable in the db. An existing candidate
    # row is preserved as-is (existing discovery info wins), and a net-new
    # candidate is written as status='candidate' ONLY if the channel is not
    # already present in ANY status -- so a channel already roster/rejected/
    # hold (e.g. a hold channel that register_discovery does not skip) is never
    # clobbered into a candidate. Pruning is implicit: a channel decided since
    # (moved to roster/rejected/hold by audition) simply is not
    # status='candidate' any more, so it drops out of the pending queue without
    # an explicit delete.
    updated_visited = persisted_visited.union(newly_expanded)
    candidates_list = list(candidates.values())  # this run's net-new candidates only
    try:
        for vid in newly_expanded:
            db.add_visited(conn, vid)
        for c in candidates_list:
            cid = c.get("channel_id")
            if not cid:
                continue
            if db.get_status(conn, cid) is None:
                db.upsert_channel(
                    conn, cid, status="candidate",
                    name=c.get("name"), handle=c.get("handle"),
                    representative_video_id=c.get("representative_video_id"),
                    representative_title=c.get("representative_title"),
                    discovered_via_seed=c.get("discovered_via_seed"),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    pending_total = db.status_counts(conn)["candidate"]

    return {
        "seeds": seeds,
        "fetches_used": fetches_used,
        "unique_videos_visited_total": len(updated_visited),
        "unique_videos_visited_this_run": len(newly_expanded),
        "hop_reached": max_discovered_hop,
        "candidates_count": len(candidates_list),
        "candidates_pending_total": pending_total,
        "skipped_roster_count": len(skipped_roster_channels),
        "skipped_rejected_count": len(skipped_rejected_channels),
        "skipped_hub_count": len(skipped_hub_channels),
        "seed_channel_map": seed_channel_map,
    }


def print_digest(result):
    print("--- veins crawl digest ---")
    print(f"seeds used: {', '.join(result['seeds'])}")
    for sid, cid in result["seed_channel_map"].items():
        print(f"  seed {sid} -> channel {cid} (hub for this run)")
    print(f"total related-list fetches this run: {result['fetches_used']}")
    print(f"unique videos visited this run: {result['unique_videos_visited_this_run']}")
    print(f"unique videos visited (cumulative): {result['unique_videos_visited_total']}")
    print(f"hop reached: {result['hop_reached']}")
    print(f"candidates (net-new channels): {result['candidates_count']}")
    print(f"candidates pending after merge: {result['candidates_pending_total']}")
    print(f"skipped as roster (known-good channel): {result['skipped_roster_count']}")
    print(f"skipped as rejected (known-junk channel): {result['skipped_rejected_count']}")
    print(f"skipped as hub-not-yet-rostered (e.g. a seed's own channel): {result['skipped_hub_count']}")
    print(f"candidates persisted to db -> {db.DB_PATH} (status='candidate')")


def main():
    ap = argparse.ArgumentParser(description="veins Phase 1 crawl engine")
    ap.add_argument("--seed", action="append", help="seed video id (repeatable)")
    ap.add_argument("--from-roster", action="store_true",
                     help="also seed the crawl from each roster channel's latest "
                          "upload(s) -- makes the crawl self-perpetuating without manual --seed")
    ap.add_argument("--per-channel", type=int, default=1,
                     help="latest uploads per roster channel to use as seeds when "
                          "--from-roster is set (default 1)")
    # Default dropped 2 -> 1 on 2026-07-19. Measured: hop-2 expansion is where
    # the off-domain drift came from (football, movie trailers, TV news), because
    # logged-out related lists of general-audience hubs return locale-popular
    # content. Depth buys noise; repeated sampling of a good hub buys signal.
    ap.add_argument("--max-hop", type=int, default=1, help="max BFS expansion depth (default 1)")
    ap.add_argument("--max-fetches", type=int, default=40, help="hard cap on related-list HTTP fetches (default 40)")
    # Related lists are NON-DETERMINISTIC: the 20 shown slots are a stochastic
    # draw from a larger pool, not a ranked top-20. Measured on one video,
    # same headers, seconds apart: only 8 of 26 channels overlapped between two
    # fetches; 12 fetches yielded 50 distinct channels vs 16 from one (3.1x),
    # still not saturated. Re-sampling a known-good hub is therefore cheaper
    # and cleaner than expanding hops into unknown neighbourhoods.
    ap.add_argument("--repeat", type=int, default=1, metavar="N",
                     help="fetch each seed's related list N times, unioning the "
                          "results (default 1; related lists are a stochastic "
                          "sample, so N>1 materially widens coverage)")
    args = ap.parse_args()

    # --- EVIDENCE: neither-flag error ---------------------------------------
    if not args.seed and not args.from_roster:
        ap.error("no seed source given -- pass --seed <video_id> (repeatable) and/or "
                  "--from-roster; refusing to crawl nothing")

    os.makedirs(STATE_DIR, exist_ok=True)

    conn = db.connect()
    db.init_db(conn)
    try:
        # de-dup --seed args, preserve first-occurrence order (fix: repeated
        # --seed X --seed X should not fetch X twice or inflate visited counts)
        manual_seeds = list(dict.fromkeys(args.seed)) if args.seed else []

        roster_seeds = []
        if args.from_roster:
            persisted_visited = db.visited_video_ids(conn)
            roster_seeds = derive_roster_seeds(args.per_channel, persisted_visited, conn)

        # union --seed and --from-roster seeds, deduped, first-occurrence order
        # preserved (manual seeds first, then roster-derived ones not already
        # present).
        seeds = list(dict.fromkeys(manual_seeds + roster_seeds))

        result = crawl(seeds, args.max_hop, args.max_fetches, conn, repeat=args.repeat)
    finally:
        conn.close()
    print_digest(result)


if __name__ == "__main__":
    main()
