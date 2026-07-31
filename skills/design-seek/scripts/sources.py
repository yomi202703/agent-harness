#!/usr/bin/env python3
"""Pull candidates from the tier-A sources in reference/sources.md.

Three subcommands:

    arena <query>     search Are.na channels, then read their contents for live site URLs
    feed <name|all>   pull a tier-A RSS feed and print its items
    probe             re-check every recorded source and print status beside the recorded one

Stdlib only, no key, no install. Every command prints one record per line as JSON so the
caller can filter without parsing prose. A source that fails prints a record with "error"
rather than dying, because a run that loses one feed should still return the others.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/144.0 Safari/537.36"
)
ARENA = "https://api.are.na/v2"

# name -> (url, what it is). Tier A only; tier B is reached with WebSearch, not here.
FEEDS = {
    "muuuuu": ("https://muuuuu.org/feed", "JP + overseas, tagged"),
    "onepagelove": ("https://onepagelove.com/feed", "one-page sites"),
    "saaslandingpage": ("https://saaslandingpage.com/feed/", "B2B SaaS landing pages"),
    "minimal": ("https://minimal.gallery/feed/", "minimal end"),
    "sankou": ("https://sankoudesign.com/feed/", "JP sites"),
    "nngroup": ("https://www.nngroup.com/feed/rss/", "UX principles"),
}

# Rows probe re-checks. (name, url, recorded status on 2026-07-31)
RECORDED = [
    ("arena.search", ARENA + "/search/channels?q=landing+page&per=1", "200"),
    ("arena.contents", ARENA + "/channels/web-landing-page-9yf71fgk5lu/contents?per=1", "200"),
    ("arena.v3", "https://api.are.na/v3/search?q=test", "401"),
] + [(f"feed.{n}", u, "200") for n, (u, _) in FEEDS.items()] + [
    ("walled.land-book", "https://land-book.com/", "403"),
    ("walled.lapa", "https://www.lapa.ninja/", "403"),
    ("walled.refero", "https://refero.design/", "200 empty shell"),
]


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def get_json(url, retries=1):
    """Are.na answered a transient 403 once during the survey; retry once before believing it."""
    last = RuntimeError("no attempt ran")
    for attempt in range(retries + 1):
        try:
            _, body = get(url)
            return json.loads(body.decode("utf-8", "replace"))
        except Exception as exc:  # noqa: BLE001 - any failure is reported, never raised
            last = exc
            if attempt < retries:
                time.sleep(2)
    raise last


IMAGE_URL = re.compile(r"\.(png|jpe?g|gif|webp|avif)(\?|$)", re.I)


def emit(record):
    print(json.dumps(record, ensure_ascii=False))


def cmd_arena(args):
    q = urllib.parse.quote_plus(args.query)
    try:
        found = get_json("%s/search/channels?q=%s&per=%d" % (ARENA, q, args.channels))
    except Exception as exc:  # noqa: BLE001
        emit({"error": "arena search failed", "query": args.query, "detail": str(exc)})
        return 1
    channels = [c for c in found.get("channels", []) if (c.get("length") or 0) >= args.min_length]
    if not channels:
        emit({"note": "no channel above min-length", "query": args.query,
              "seen": [(c.get("slug"), c.get("length")) for c in found.get("channels", [])]})
        return 0
    for ch in channels:
        slug = ch.get("slug")
        try:
            contents = get_json("%s/channels/%s/contents?per=%d&direction=desc"
                                % (ARENA, urllib.parse.quote(slug), args.per))
        except Exception as exc:  # noqa: BLE001
            emit({"error": "channel read failed", "channel": slug, "detail": str(exc)})
            continue
        for b in contents.get("contents", []) or []:
            src = (b.get("source") or {}).get("url") or ""
            if not src:
                continue  # a block with no source is a note or an upload with no provenance
            record = {
                "source": "arena",
                "channel": ch.get("title"),
                "channel_slug": slug,
                "channel_length": ch.get("length"),
                "title": b.get("title"),
                "url": src,
                # UX channels are largely uploaded screenshots: the image IS the reference, and
                # there is no live page to go and open. Say which one this is rather than
                # dropping it, so the caller knows whether step 5 can run on it.
                "kind": "image" if IMAGE_URL.search(src) else "site",
            }
            if args.thumbs:
                record["thumb"] = ((b.get("image") or {}).get("display") or {}).get("url")
            emit(record)
    return 0


ITEM = re.compile(r"<item[ >].*?</item>|<item>.*?</item>", re.S)
ENTRY = re.compile(r"<entry[ >].*?</entry>", re.S)


def _tag(chunk, name):
    m = re.search(r"<%s[^>]*>(.*?)</%s>" % (name, name), chunk, re.S)
    if not m:
        return ""
    text = m.group(1).strip()
    text = re.sub(r"^<!\[CDATA\[|\]\]>$", "", text).strip()
    return re.sub(r"<[^>]+>", "", text).strip()


def cmd_feed(args):
    names = list(FEEDS) if args.name == "all" else [args.name]
    rc = 0
    for name in names:
        if name not in FEEDS:
            emit({"error": "unknown feed", "name": name, "known": list(FEEDS)})
            rc = 1
            continue
        url = FEEDS[name][0]
        try:
            _, body = get(url)
            text = body.decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            emit({"error": "feed failed", "feed": name, "url": url, "detail": str(exc)})
            rc = 1
            continue
        chunks = ITEM.findall(text) or ENTRY.findall(text)
        if not chunks:
            emit({"error": "feed returned no items", "feed": name, "url": url, "bytes": len(text)})
            rc = 1
            continue
        for chunk in chunks[: args.limit]:
            link = _tag(chunk, "link")
            if not link:
                m = re.search(r'<link[^>]*href="([^"]+)"', chunk)
                link = m.group(1) if m else ""
            tags = [re.sub(r"^<!\[CDATA\[|\]\]>$", "", t).strip()
                    for t in re.findall(r"<category[^>]*>(.*?)</category>", chunk, re.S)]
            emit({
                "source": name,
                "title": _tag(chunk, "title"),
                "url": link,
                "tags": tags,
                "date": _tag(chunk, "pubDate") or _tag(chunk, "updated"),
            })
    return rc


def cmd_probe(_args):
    for name, url, recorded in RECORDED:
        try:
            status, body = get(url, timeout=15)
            now = str(status)
            extra = {"bytes": len(body)}
        except urllib.error.HTTPError as exc:
            now = str(exc.code)
            extra = {}
        except Exception as exc:  # noqa: BLE001
            now = "error"
            extra = {"detail": str(exc)}
        record = {"name": name, "url": url, "recorded": recorded, "now": now,
                  "match": recorded.split()[0] == now}
        record.update(extra)
        emit(record)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Pull candidates from the tier-A design sources.")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("arena", help="search Are.na channels and read their contents")
    a.add_argument("query")
    a.add_argument("--channels", type=int, default=3, help="channels to open (default 3)")
    a.add_argument("--per", type=int, default=12, help="blocks per channel (default 12)")
    a.add_argument("--min-length", type=int, default=5,
                   help="skip channels with fewer blocks than this (default 5)")
    a.add_argument("--thumbs", action="store_true",
                   help="include thumbnail URLs (long; only useful when handing them to the owner)")
    a.set_defaults(func=cmd_arena)

    f = sub.add_parser("feed", help="pull a tier-A feed ('all' for every one)")
    f.add_argument("name", help="one of: %s, or all" % ", ".join(FEEDS))
    f.add_argument("--limit", type=int, default=10)
    f.set_defaults(func=cmd_feed)

    pr = sub.add_parser("probe", help="re-check every recorded source")
    pr.set_defaults(func=cmd_probe)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
