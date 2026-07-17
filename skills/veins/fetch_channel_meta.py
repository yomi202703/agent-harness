#!/usr/bin/env python3
"""
fetch_channel_meta.py -- Phase 3 metadata backfill for the veins skill.

Populates the (currently NULL) metadata columns on the `channels` table in
veins.db: description, created_at, upload_cadence, latest_upload_date,
latest_video_id, popularity_display. Public, no-auth sources only:

- the channel's uploads Atom feed (feeds/videos.xml?channel_id=...) --
  reliable, no auth. Gives latest_video_id / latest_upload_date /
  upload_cadence (derived from gaps between recent entries) and, from the
  feed's own top-level <published>, a channel-creation-date fallback for
  created_at.
- the channel's /about page ytInitialData -- best-effort, no auth.
  channelMetadataRenderer.description is a reasonably stable path and is
  used for description (also cross-checked as a created_at source is NOT
  attempted from here; the feed's <published> is preferred -- see
  fetch_channel_about). Subscriber/view counts, when present, live much
  deeper in the about-page JSON and are treated as fully best-effort.

Does NOT modify veins.py / audition.py / digest.py / migrate_to_db.py / the
wiki / the JSON ledgers. Reuses veins.py's UA header, Atom-feed URL shape,
Atom namespaces, fetch politeness delay, and the dig()/dig_any()/walk_key()
safe-nested-access helpers by import (read-only reuse, not a modification).

Popularity numbers (subscriber count, view count) are written ONLY into the
popularity_display column, as a small JSON string, and are never written
into description/created_at/upload_cadence/latest_upload_date/
latest_video_id. Nothing in this file reads popularity_display back out --
it is a write-only sink from here; no judge/audition path is wired to it.

stdlib only. Per-channel network/parse errors are caught, logged one line,
and never fatal to the run.
"""
import argparse
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local: skills/veins/db.py

# Reuse, not reimplement: UA header, feed URL shape, Atom namespaces, and the
# politeness delay all come straight from veins.py (read-only import -- this
# file never edits veins.py). Same for the safe nested-access helpers used to
# pick apart the about-page ytInitialData.
from veins import (  # local: skills/veins/veins.py
    UA,
    ATOM_NS,
    UPLOADS_FEED_URL,
    FETCH_DELAY_SEC,
    dig,
    walk_key,
)

CHANNEL_ABOUT_URL = "https://www.youtube.com/channel/{channel_id}/about"

# Cap on how many recent uploads feed into the cadence estimate -- the feed
# itself typically returns ~15 entries; more than that adds noise from old
# upload-schedule changes without improving the "current pace" estimate.
CADENCE_WINDOW = 10

STATUSES_TO_TARGET = ("roster", "hold")  # candidate/rejected are out of scope per spec

# Observed failure mode (see decisions): the uploads-feed 404/500 rate varies
# run-to-run with no channel-id correlation -- YouTube-side rate limiting,
# not a dead channel id. A short bounded retry raises single-run coverage
# without masking a genuinely dead id (that id just burns the retry budget
# once and falls through to the existing WARN + skip below).
RETRY_MAX_ATTEMPTS = 3
RETRY_BACKOFF_BASE_SEC = (1, 3, 6)  # exponential-ish backoff before retry N
RETRY_JITTER_SEC = 0.25  # small deterministic per-attempt offset -- NOT random
RETRIABLE_HTTP_CODES = (404, 500, 502, 503)


# --- EVIDENCE: retry-with-backoff helper -------------------------------------
def _fetch_url(url, label, timeout=30):
    """Fetch `url` with veins.py's UA header, retrying up to
    RETRY_MAX_ATTEMPTS times on a transient failure (HTTP 404/500/502/503,
    socket timeout, or any other URLError) with exponential backoff
    (RETRY_BACKOFF_BASE_SEC) plus a small deterministic per-attempt offset
    (RETRY_JITTER_SEC -- fixed, not randomized). Each retry is logged as a
    one-line INFO showing the backoff so it is visible in run output.

    A non-retriable HTTPError (e.g. 403/400) gives up immediately with a
    WARN, no wasted retries. A retriable code that persists for all
    RETRY_MAX_ATTEMPTS also gives up with a WARN -- this is the same graceful
    "skip feed-derived fields, keep prior column value" outcome this file
    already had; the retry only makes that WARN path rarer, it does not
    remove it. A genuinely dead channel id (permanent 404) looks identical
    to a transient one at the HTTP layer, so retrying it is correct either
    way -- it just burns the retry budget once and is rare.

    Returns the raw response bytes, or None if every attempt failed."""
    last_err = None
    for attempt in range(1, RETRY_MAX_ATTEMPTS + 1):
        req = urllib.request.Request(url, headers=UA)
        try:
            return urllib.request.urlopen(req, timeout=timeout).read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code not in RETRIABLE_HTTP_CODES:
                print(f"WARN: {label} -- non-retriable HTTP {e.code}, giving up: {e}")
                return None
        except (urllib.error.URLError, socket.timeout, TimeoutError) as e:
            last_err = e
        except Exception as e:
            print(f"WARN: {label} -- unexpected fetch error, giving up: {e}")
            return None

        if attempt == RETRY_MAX_ATTEMPTS:
            break
        delay = RETRY_BACKOFF_BASE_SEC[attempt - 1] + RETRY_JITTER_SEC * attempt
        print(
            f"INFO: {label} -- attempt {attempt}/{RETRY_MAX_ATTEMPTS} failed "
            f"({last_err}), retrying in {delay:.2f}s"
        )
        time.sleep(delay)

    print(f"WARN: {label} -- all {RETRY_MAX_ATTEMPTS} attempts failed: {last_err}")
    return None


# ---------------------------------------------------------------------------
# uploads Atom feed: latest_video_id / latest_upload_date / upload_cadence /
# created_at fallback (the feed's own channel-level <published>)
# ---------------------------------------------------------------------------

def _parse_iso(ts):
    """Parse an Atom <published>/<updated> timestamp ("2026-07-16T12:14:54
    +00:00") into a datetime. Returns None on any parse failure rather than
    raising -- a single malformed timestamp must not abort the channel."""
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.strip())
    except (ValueError, TypeError):
        return None


def fetch_channel_feed(channel_id):
    """Fetch a channel's public, no-auth uploads Atom feed and return
    {"channel_published": raw str or None, "entries": [(video_id,
    published_dt, published_raw), ...]} sorted newest-first by parsed
    timestamp (entries with an unparseable/missing published or videoId are
    dropped, not just left mis-sorted). Returns None on any fetch/parse
    failure (network error, non-XML response, malformed feed) -- logs a
    one-line warning and never raises, matching veins.py's defensive fetch
    style (fetch_watch_page / fetch_channel_uploads)."""
    url = UPLOADS_FEED_URL.format(channel_id=channel_id)
    raw = _fetch_url(url, f"uploads feed for channel {channel_id}")
    if raw is None:
        return None
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        print(f"WARN: uploads feed XML parse failed for channel {channel_id}: {e}")
        return None
    except Exception as e:
        print(f"WARN: unexpected uploads feed parse error for channel {channel_id}: {e}")
        return None

    channel_published_el = root.find("atom:published", ATOM_NS)
    channel_published = (
        channel_published_el.text.strip()
        if channel_published_el is not None and channel_published_el.text
        else None
    )

    entries = []
    for entry in root.findall("atom:entry", ATOM_NS):
        vid_el = entry.find("yt:videoId", ATOM_NS)
        pub_el = entry.find("atom:published", ATOM_NS)
        if vid_el is None or not vid_el.text:
            continue
        pub_raw = pub_el.text.strip() if pub_el is not None and pub_el.text else None
        pub_dt = _parse_iso(pub_raw)
        if pub_dt is None:
            continue  # can't place it in the cadence/latest ordering -- drop it
        entries.append((vid_el.text.strip(), pub_dt, pub_raw))

    entries.sort(key=lambda e: e[1], reverse=True)  # newest first, robust to feed order
    return {"channel_published": channel_published, "entries": entries}


# --- EVIDENCE: cadence derivation -------------------------------------------
def compute_cadence(entries):
    """Derive a short human-readable upload-cadence label from the gaps
    between the most recent entries' published timestamps (newest-first,
    already sorted by the caller). Returns None if there are fewer than 2
    usable entries. "Usable" excludes any two adjacent entries with a
    non-positive gap (duplicate/clock-skew timestamps) -- those pairs are
    dropped rather than corrupting the average."""
    window = entries[:CADENCE_WINDOW]
    gaps_days = []
    for newer, older in zip(window, window[1:]):
        delta_days = (newer[1] - older[1]).total_seconds() / 86400.0
        if delta_days > 0:
            gaps_days.append(delta_days)
    if not gaps_days:
        return None
    avg_days = sum(gaps_days) / len(gaps_days)
    if avg_days < 1.5:
        per_week = 7.0 / avg_days
        return f"~{per_week:.1f} per week"
    return f"~{avg_days:.1f} days"


# ---------------------------------------------------------------------------
# channel /about page: best-effort description (+ best-effort popularity,
# isolated to popularity_display only)
# ---------------------------------------------------------------------------

def fetch_channel_about(channel_id):
    """Fetch the channel's /about page and return its parsed ytInitialData
    dict, or None on any failure (network, missing ytInitialData, bad JSON).
    Never raises -- logs a one-line warning and returns None, matching
    veins.py's fetch_watch_page. Entirely best-effort: callers must treat
    every field pulled from this as optional."""
    url = CHANNEL_ABOUT_URL.format(channel_id=channel_id)
    raw = _fetch_url(url, f"about page for channel {channel_id}")
    if raw is None:
        return None
    html = raw.decode("utf-8", "replace")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html)
    if not m:
        print(f"WARN: ytInitialData not found on about page for channel {channel_id}")
        return None
    try:
        return json.loads(m.group(1))
    except Exception as e:
        print(f"WARN: ytInitialData JSON parse failed for channel {channel_id} about page: {e}")
        return None


def extract_description(about_data):
    """Best-effort channel description from the about-page ytInitialData.
    metadata.channelMetadataRenderer.description is the stable top-level
    path YouTube has used for channel metadata for years (unlike the
    view-model paths deeper in the page, which are far more prone to
    shifting -- see veins.py's parse_lockup comment on the same problem for
    related-video lockups)."""
    return dig(about_data, "metadata", "channelMetadataRenderer", "description")


# --- EVIDENCE: popularity isolation ------------------------------------------
def extract_popularity(about_data):
    """Best-effort subscriber/view counts from the about-page ytInitialData.
    These live inside an aboutChannelViewModel buried under the page's
    engagement-panel section list -- a much deeper and more fragile path
    than channelMetadataRenderer, so this is walk_key'd (search-anywhere)
    rather than dig()'d down one fixed path, and any failure/absence simply
    yields None fields.

    Returns a dict with only the keys that were actually found ("subscribers"
    / "views"), or None if neither was found. The caller is responsible for
    routing this into popularity_display ONLY -- this function does not
    touch any other column and this module has no code path that reads
    popularity_display back out."""
    if about_data is None:
        return None
    for vm in walk_key(about_data, "aboutChannelViewModel"):
        if not isinstance(vm, dict):
            continue
        subs = vm.get("subscriberCountText")
        views = vm.get("viewCountText")
        if subs or views:
            out = {}
            if subs:
                out["subscribers"] = subs
            if views:
                out["views"] = views
            return out
    return None


# ---------------------------------------------------------------------------
# per-channel orchestration
# ---------------------------------------------------------------------------

def fetch_and_update_one(conn, channel_id, label):
    """Fetch feed + about-page metadata for one channel and write whatever
    was obtained via db.update_channel_metadata. Never raises -- any
    exception is caught by the caller's per-channel try/except so one bad
    channel never aborts the run; this function additionally never lets a
    missing/flaky about-page fetch block the feed-derived (must-have)
    fields from being written."""
    cols = {}

    feed = fetch_channel_feed(channel_id)
    time.sleep(FETCH_DELAY_SEC)
    if feed is None:
        print(f"WARN: {label} ({channel_id}) -- uploads feed unavailable, skipping feed-derived fields")
    elif not feed["entries"]:
        print(f"INFO: {label} ({channel_id}) -- uploads feed has no entries, skipping feed-derived fields")
        if feed["channel_published"]:
            cols["created_at"] = feed["channel_published"]
    else:
        newest_video_id, _, newest_pub_raw = feed["entries"][0]
        cols["latest_video_id"] = newest_video_id
        cols["latest_upload_date"] = newest_pub_raw
        cadence = compute_cadence(feed["entries"])
        if cadence:
            cols["upload_cadence"] = cadence
        if feed["channel_published"]:
            cols["created_at"] = feed["channel_published"]

    about = fetch_channel_about(channel_id)
    time.sleep(FETCH_DELAY_SEC)
    if about is None:
        print(f"INFO: {label} ({channel_id}) -- about page unavailable, leaving description NULL")
    else:
        desc = extract_description(about)
        if desc:
            cols["description"] = desc
        else:
            print(f"INFO: {label} ({channel_id}) -- no description found on about page")
        pop = extract_popularity(about)
        if pop:
            # EVIDENCE: popularity isolation -- this is the only column
            # popularity data is ever assigned to in this file.
            cols["popularity_display"] = json.dumps(
                {**pop, "as_of": date.today().isoformat()}, ensure_ascii=False
            )

    if not cols:
        print(f"WARN: {label} ({channel_id}) -- nothing fetched, no update")
        return False

    db.update_channel_metadata(conn, channel_id, **cols)
    conn.commit()
    fields = ", ".join(sorted(cols))
    print(f"OK: {label} ({channel_id}) -- updated {fields}")
    return True


def main():
    ap = argparse.ArgumentParser(
        description="veins Phase 3 channel-metadata backfill (public, no-auth sources)"
    )
    ap.add_argument(
        "--status", default="roster,hold",
        help="comma-separated channel statuses to target (default roster,hold)",
    )
    ap.add_argument(
        "--limit", type=int, default=None,
        help="cap on number of channels processed this run (default: no cap)",
    )
    args = ap.parse_args()

    statuses = [s.strip() for s in args.status.split(",") if s.strip()]
    for s in statuses:
        if s not in db.VALID_STATUSES:
            ap.error(f"invalid --status value {s!r}; must be one of {db.VALID_STATUSES}")

    conn = db.connect()
    db.init_db(conn)
    try:
        targets = []
        seen = set()
        for status in statuses:
            for channel_id, row in db.channels_with_status(conn, status).items():
                if channel_id in seen:
                    continue
                seen.add(channel_id)
                targets.append((channel_id, row["name"] or channel_id))
        if args.limit is not None:
            targets = targets[: args.limit]

        print(f"--- fetch_channel_meta: {len(targets)} channel(s) targeted (status in {statuses}) ---")
        updated = 0
        for channel_id, label in targets:
            try:
                if fetch_and_update_one(conn, channel_id, label):
                    updated += 1
            except Exception as e:
                # Belt-and-suspenders on top of each fetch helper's own
                # try/except: nothing about one channel's failure may abort
                # the run.
                print(f"WARN: {label} ({channel_id}) -- unexpected error, skipped: {e}")
                conn.rollback()
        print(f"--- done: {updated}/{len(targets)} channel(s) updated ---")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
