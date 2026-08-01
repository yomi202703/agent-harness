#!/usr/bin/env python3
"""Resolve x-pulse handles to YouTube channel candidates (enumerate only).

Maps handles from x-pulse roster/handles.txt to YouTube channel ids via
logged-out search. Enumeration only: never rank by popularity, never invent
channel ids. Exact handle match (/@H) is preferred when present; otherwise
every channel id on the first result page is kept as a candidate.

  python3 resolve_xpulse_yt.py --handles ~/research/x-pulse/roster/handles.txt \\
      --out candidates.json
  python3 resolve_xpulse_yt.py --handles ... --out candidates.json --apply

--apply upserts status=candidate only when the channel is unknown
(get_status is None). Roster/rejected/hold/etc. are never overwritten.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import db  # local: skills/veins/db.py
import veins

FETCH_DELAY_SEC = 4


# ---------------------------------------------------------------------------
# handles file
# ---------------------------------------------------------------------------

def load_handles(path: str) -> list[str]:
    """Load handles from handles.txt: one per line, skip blank and # comments.

    Strips a leading @ if present so callers can use either form. Preserves
    order; does not dedupe (caller may want duplicate lines as a signal).
    """
    out: list[str] = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if s.startswith("@"):
                s = s[1:]
            if s:
                out.append(s)
    return out


# ---------------------------------------------------------------------------
# handle matching
# ---------------------------------------------------------------------------

def _norm_handle(h: str | None) -> str:
    """Normalize a handle or canonicalBaseUrl to bare lowercase text."""
    if not h:
        return ""
    s = str(h).strip()
    if s.startswith("/@"):
        s = s[2:]
    elif s.startswith("@"):
        s = s[1:]
    elif s.startswith("/"):
        s = s[1:]
    return s.lower()


def prefer_exact(rows: list[dict], handle: str) -> list[dict]:
    """If any row's handle equals /@H (case-insensitive), return only those.

    Otherwise return all rows in the given order (enumerate, do not pick
    'best'). Empty input stays empty.
    """
    target = _norm_handle(handle)
    if not target:
        return list(rows)
    exact = [r for r in rows if _norm_handle(r.get("handle")) == target]
    return exact if exact else list(rows)


# ---------------------------------------------------------------------------
# search fetch + parse (mirrors search.py search_page, adds handle + channel)
# ---------------------------------------------------------------------------

def _fetch_yt_initial_data(query: str) -> dict | None:
    """Logged-out YouTube search HTML -> ytInitialData dict, or None on failure."""
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers=veins.UA)
    try:
        html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    except Exception as e:
        print(f"WARN: search failed for {query!r}: {e}", flush=True)
        return None
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html)
    if not m:
        print(f"WARN: ytInitialData not found for query {query!r}", flush=True)
        return None
    try:
        return json.loads(m.group(1))
    except Exception as e:
        print(f"WARN: ytInitialData parse failed for {query!r}: {e}", flush=True)
        return None


def fetch_search_raw(query: str) -> list[dict]:
    """Return raw channel rows from the PRIMARY search results list only.

    Mirrors search.search_page: only itemSectionRenderer contents, not
    sidebar shelves. Emits one dict per channel-bearing item:

      channel_id, name, handle (canonicalBaseUrl like /@foo),
      representative_video_id (from videoRenderer only)

    channelRenderer cards (common for @handle queries) and videoRenderer
    owner channels both contribute. Page order is preserved; duplicates
    across items are left for parse_search_channels to collapse.
    """
    data = _fetch_yt_initial_data(query)
    if not data:
        return []
    sections = veins.dig(
        data, "contents", "twoColumnSearchResultsRenderer",
        "primaryContents", "sectionListRenderer", "contents",
    ) or []
    out: list[dict] = []
    for sec in sections:
        for item in (veins.dig(sec, "itemSectionRenderer", "contents") or []):
            ch = item.get("channelRenderer")
            if ch:
                cid = ch.get("channelId") or veins.dig(
                    ch, "navigationEndpoint", "browseEndpoint", "browseId"
                )
                if not cid:
                    continue
                handle = veins.dig(
                    ch, "navigationEndpoint", "browseEndpoint", "canonicalBaseUrl"
                )
                name = veins.dig(ch, "title", "simpleText")
                if name is None:
                    name = veins.dig(ch, "title", "runs", 0, "text")
                out.append({
                    "channel_id": cid,
                    "name": name,
                    "handle": handle,
                    "representative_video_id": None,
                })
                continue

            r = item.get("videoRenderer")
            if not r:
                continue
            cid = veins.dig(
                r, "ownerText", "runs", 0,
                "navigationEndpoint", "browseEndpoint", "browseId",
            )
            if not cid:
                continue
            handle = veins.dig(
                r, "ownerText", "runs", 0,
                "navigationEndpoint", "browseEndpoint", "canonicalBaseUrl",
            )
            out.append({
                "channel_id": cid,
                "name": veins.dig(r, "ownerText", "runs", 0, "text"),
                "handle": handle,
                "representative_video_id": r.get("videoId"),
            })
    return out


def parse_search_channels(raw_rows: list[dict]) -> list[dict]:
    """Normalize raw search rows to candidate shape; dedupe by channel_id.

    Keeps first occurrence (page order). Drops rows with no channel_id.
    Output keys: channel_id, name, handle?, representative_video_id?,
    source_handle? (passed through if present on the raw row).
    Never invents channel ids.
    """
    seen: set[str] = set()
    out: list[dict] = []
    for raw in raw_rows or []:
        if not isinstance(raw, dict):
            continue
        cid = raw.get("channel_id")
        if not cid or not isinstance(cid, str):
            continue
        cid = cid.strip()
        if not cid or cid in seen:
            continue
        seen.add(cid)
        rec: dict = {
            "channel_id": cid,
            "name": raw.get("name"),
        }
        handle = raw.get("handle")
        if handle:
            rec["handle"] = handle
        vid = raw.get("representative_video_id")
        if vid:
            rec["representative_video_id"] = vid
        src = raw.get("source_handle")
        if src:
            rec["source_handle"] = src
        out.append(rec)
    return out


# ---------------------------------------------------------------------------
# resolve one handle
# ---------------------------------------------------------------------------

def resolve_handle(handle: str) -> list[dict]:
    """Search @H, then fallback 'H AI agent' if zero channel ids.

    Returns preferred/enumerated candidate rows with source_handle set.
    Empty list means unresolved (caller records to unresolved.json).
    """
    raw = fetch_search_raw(f"@{handle}")
    rows = parse_search_channels(raw)
    if not rows:
        time.sleep(FETCH_DELAY_SEC)
        raw = fetch_search_raw(f"{handle} AI agent")
        rows = parse_search_channels(raw)
    if not rows:
        return []
    picked = prefer_exact(rows, handle)
    for r in picked:
        r["source_handle"] = handle
    return picked


# ---------------------------------------------------------------------------
# db enqueue (safe: unknown ids only)
# ---------------------------------------------------------------------------

def enqueue_candidates(conn, rows: list[dict], source_tag: str) -> int:
    """Upsert status=candidate only when get_status is None.

    Does not overwrite roster/rejected/hold/parked/candidate/screened-out.
    discovered_via_seed is xpulse:<handle> from the row's source_handle when
    present, else xpulse:<source_tag>. Returns count of rows actually written.
    """
    n = 0
    for row in rows or []:
        cid = row.get("channel_id")
        if not cid:
            continue
        if db.get_status(conn, cid) is not None:
            continue
        src = row.get("source_handle") or source_tag
        if isinstance(src, str) and src.startswith("xpulse:"):
            seed = src
        else:
            seed = f"xpulse:{src}"
        db.upsert_channel(
            conn, cid, status="candidate",
            name=row.get("name"),
            handle=row.get("handle"),
            representative_video_id=row.get("representative_video_id"),
            discovered_via_seed=seed,
        )
        n += 1
    return n


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Resolve x-pulse handles to YouTube channel candidates",
    )
    ap.add_argument(
        "--handles", required=True,
        help="path to handles.txt (one handle per line, # comments ok)",
    )
    ap.add_argument(
        "--out", required=True,
        help="write resolved candidates JSON here",
    )
    ap.add_argument(
        "--apply", action="store_true",
        help="upsert unknown channel ids as status=candidate (never overwrite)",
    )
    ap.add_argument(
        "--limit", type=int, default=None,
        help="resolve only the first N handles (smoke / partial runs)",
    )
    ap.add_argument(
        "--workers", type=int, default=1,
        help="parallel resolve workers (default 1; try 6-12 for large lists)",
    )
    args = ap.parse_args(argv)

    handles_path = os.path.expanduser(args.handles)
    handles = load_handles(handles_path)
    if args.limit is not None:
        handles = handles[: args.limit]
    if not handles:
        print(f"no handles in {handles_path}", flush=True)
        return 1

    workers = max(1, int(args.workers or 1))
    print(
        f"resolving {len(handles)} handles with workers={workers} "
        f"delay={FETCH_DELAY_SEC}s/query",
        flush=True,
    )

    def _one(index_handle: tuple[int, str]) -> tuple[int, str, list[dict]]:
        i, h = index_handle
        rows = resolve_handle(h)
        # per-handle delay so a worker does not hammer back-to-back
        time.sleep(FETCH_DELAY_SEC)
        return i, h, rows

    results: list[tuple[int, str, list[dict]]] = []
    indexed = list(enumerate(handles, 1))
    if workers == 1:
        for pair in indexed:
            results.append(_one(pair))
            i, h, rows = results[-1]
            if not rows:
                print(f"[{i}/{len(handles)}] UNRESOLVED  @{h}", flush=True)
            else:
                exact_n = sum(
                    1 for r in rows if _norm_handle(r.get("handle")) == _norm_handle(h)
                )
                print(
                    f"[{i}/{len(handles)}] {len(rows):2d} channels"
                    f" (exact={exact_n})  @{h}",
                    flush=True,
                )
    else:
        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(_one, pair) for pair in indexed]
            for fut in as_completed(futs):
                i, h, rows = fut.result()
                results.append((i, h, rows))
                done += 1
                if not rows:
                    print(f"[{done}/{len(handles)}] UNRESOLVED  @{h}", flush=True)
                else:
                    exact_n = sum(
                        1 for r in rows
                        if _norm_handle(r.get("handle")) == _norm_handle(h)
                    )
                    print(
                        f"[{done}/{len(handles)}] {len(rows):2d} channels"
                        f" (exact={exact_n})  @{h}",
                        flush=True,
                    )

    # stable order by original handle index
    results.sort(key=lambda t: t[0])

    all_candidates: list[dict] = []
    unresolved: list[str] = []
    # channel_id -> first record (global dedupe across handles)
    by_cid: dict[str, dict] = {}

    for i, h, rows in results:
        if not rows:
            unresolved.append(h)
            continue
        for r in rows:
            cid = r["channel_id"]
            if cid not in by_cid:
                by_cid[cid] = r
                all_candidates.append(r)

    out_path = os.path.expanduser(args.out)
    out_dir = os.path.dirname(os.path.abspath(out_path)) or "."
    os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(all_candidates, f, ensure_ascii=False, indent=2)
        f.write("\n")

    unresolved_path = os.path.join(out_dir, "unresolved.json")
    with open(unresolved_path, "w", encoding="utf-8") as f:
        json.dump(unresolved, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(
        f"\nresolved channels: {len(all_candidates)}  "
        f"unresolved handles: {len(unresolved)}",
        flush=True,
    )
    print(f"wrote {out_path}", flush=True)
    print(f"wrote {unresolved_path}", flush=True)

    if not args.apply:
        print("--apply not set: nothing written to db", flush=True)
        return 0

    conn = db.connect()
    db.init_db(conn)
    try:
        n = enqueue_candidates(conn, all_candidates, source_tag="xpulse")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"--apply: {n} net-new candidates upserted to {db.DB_PATH}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
