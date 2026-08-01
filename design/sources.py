#!/usr/bin/env python3
"""Pull candidates from the sources in skills/hallmark/references/sources.md.

Four subcommands:

    arena <query>     search Are.na channels, then read their contents for live site URLs
    feed <name|all>   pull a tier-A RSS feed and print its items
    probe             re-check every recorded source and print status beside the recorded one
    fetch <url>       render a page that urllib only sees as a shell, via Firecrawl

The first three are stdlib only, no key, no install. `fetch` is the one exception: it needs
`FIRECRAWL_API_KEY` and spends one credit per page, so it is never on the default path and
prints an error record rather than dying when the key is absent.

Every command prints one record per line as JSON so the caller can filter without parsing
prose. A source that fails prints a record with "error" rather than dying, because a run
that loses one feed should still return the others.
"""
import argparse
import html
import json
import os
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
    "landbook": ("https://land-book.com/feed", "the strongest filtering in the field"),
    "lapa": ("https://www.lapa.ninja/rss.xml", "large landing-page gallery"),
    "muuuuu": ("https://muuuuu.org/feed", "JP + overseas, tagged"),
    "onepagelove": ("https://onepagelove.com/feed", "one-page sites"),
    "saaslandingpage": ("https://saaslandingpage.com/feed/", "B2B SaaS landing pages"),
    "minimal": ("https://minimal.gallery/feed/", "minimal end"),
    "sankou": ("https://sankoudesign.com/feed/", "JP sites"),
    "pageflows": ("https://pageflows.com/feed", "UX: real product flows, screen by screen"),
    "nngroup": ("https://www.nngroup.com/feed/rss/", "UX principles"),
}

# Rows probe re-checks. (name, url, what this script's own fetch returned on 2026-07-31)
# The recorded value is in classify()'s vocabulary, not a bare status, because a wall is
# invisible to a status code.
RECORDED = [
    ("arena.search", ARENA + "/search/channels?q=landing+page&per=1", "200 json"),
    ("arena.contents", ARENA + "/channels/web-landing-page-9yf71fgk5lu/contents?per=1", "200 json"),
    ("arena.v3", "https://api.are.na/v3/search?q=test", "401"),
] + [(f"feed.{n}", u, "200 feed") for n, (u, _) in FEEDS.items()] + [
    # Rows once recorded as walled. Ask a site's own machine-readable surface before concluding
    # anything about reachability: three of these publish a feed, and the sitemaps enumerate what
    # the HTML index would have shown.
    ("open.mobbin-sitemap", "https://mobbin.com/sitemap.xml", "200 feed"),
    ("open.refero", "https://refero.design/", "200 shell"),
    ("open.uxarchive", "https://uxarchive.com/", "403"),
    ("open.screensdesign", "https://screensdesign.com/", "200 html"),
    ("open.uisources", "https://uisources.com/", "200 html"),
    ("open.siteinspire", "https://www.siteinspire.com/websites.rss", "404"),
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
    rc = 0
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
            rc = 1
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
    return rc


ITEM = re.compile(r"<item[ >].*?</item>", re.S)
ENTRY = re.compile(r"<entry[ >].*?</entry>", re.S)


def _tag(chunk, name):
    m = re.search(r"<%s[^>]*>(.*?)</%s>" % (name, name), chunk, re.S)
    if not m:
        return ""
    text = m.group(1).strip()
    text = re.sub(r"^<!\[CDATA\[|\]\]>$", "", text).strip()
    text = re.sub(r"<[^>]+>", "", text).strip()
    # Feeds carry entity-encoded text, so a URL arrives as ...?a=1&amp;b=2 and stays broken for
    # every downstream fetch unless it is unescaped here.
    return html.unescape(text)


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
                link = html.unescape(m.group(1)) if m else ""
            tags = [html.unescape(re.sub(r"^<!\[CDATA\[|\]\]>$", "", t).strip())
                    for t in re.findall(r"<category[^>]*>(.*?)</category>", chunk, re.S)]
            emit({
                "source": name,
                "title": _tag(chunk, "title"),
                "url": link,
                "tags": tags,
                "date": _tag(chunk, "pubDate") or _tag(chunk, "updated"),
            })
    return rc


CHALLENGE = re.compile(
    r"cloudflare|attention required|just a moment|checking your browser|しばらくお待ち", re.I)


def classify(status, body):
    """Status alone cannot see a wall: a Cloudflare interstitial is served as 200.

    Reading a wall as reachable is the one error this table must not make, since the whole
    point of re-probing is to notice a wall dropping.
    """
    if status != 200:
        return str(status)
    head = body[:2000].decode("utf-8", "replace")
    if CHALLENGE.search(head):
        return "200 challenge"
    if head.lstrip()[:1] in ("{", "["):
        return "200 json"
    if re.search(r"<rss|<feed|<\?xml", head, re.I):
        return "200 feed"
    if len(body) < 8000:
        return "200 shell"
    return "200 html"


def cmd_probe(_args):
    rc = 0
    for name, url, recorded in RECORDED:
        extra = {}
        try:
            status, body = get(url, timeout=15)
            now = classify(status, body)
            extra = {"bytes": len(body)}
        except urllib.error.HTTPError as exc:
            now = str(exc.code)
        except Exception as exc:  # noqa: BLE001
            now = "error"
            extra = {"detail": str(exc)}
            rc = 1
        record = {"name": name, "url": url, "recorded": recorded, "now": now,
                  "match": recorded == now}
        record.update(extra)
        emit(record)
    return rc


FIRECRAWL = "https://api.firecrawl.dev/v2/scrape"

# One action, reused: several galleries put their whole page behind a single dismiss button
# and answer a plain GET with what looks like an empty shell. screensdesign is the case that
# proved it; the button's label varies, so match on text rather than on a selector.
DISMISS = (
    "[...document.querySelectorAll('button,a,[role=button]')]"
    ".find(b => /continue|enter|got it|accept|close/i.test(b.textContent||''))?.click()"
)


def cmd_fetch(args):
    """Render one page through Firecrawl and print its markdown length plus a screenshot URL.

    This is the hop the feeds cannot make. A gallery feed carries the entry page, not the
    site it is about, and several entry pages are SPAs that urllib sees as a shell.
    """
    key = os.environ.get("FIRECRAWL_API_KEY")
    if not key:
        emit({"url": args.url, "error": "FIRECRAWL_API_KEY is not set",
              "hint": "this command is optional; the rest of the script needs no key"})
        return 1

    payload = {
        "url": args.url,
        "formats": ["markdown"],
        "onlyMainContent": args.main_only,
        "timeout": args.timeout * 1000,
    }
    if args.shot:
        payload["formats"].append({"type": "screenshot", "fullPage": args.full_page})
    if args.dismiss:
        payload["actions"] = [
            {"type": "wait", "milliseconds": 3500},
            {"type": "executeJavascript", "script": DISMISS},
            {"type": "wait", "milliseconds": 3000},
        ]

    req = urllib.request.Request(
        FIRECRAWL, data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=args.timeout + 60) as r:
            body = json.loads(r.read())
    except urllib.error.HTTPError as exc:
        emit({"url": args.url, "error": f"http {exc.code}",
              "detail": exc.read()[:200].decode("utf-8", "replace")})
        return 1
    except Exception as exc:  # noqa: BLE001
        emit({"url": args.url, "error": f"{type(exc).__name__}: {exc}"})
        return 1

    doc = body.get("data", body)
    if not isinstance(doc, dict):
        emit({"url": args.url, "error": "unexpected response shape"})
        return 1
    md = doc.get("markdown") or ""
    meta = doc.get("metadata") or {}
    record = {
        "url": args.url,
        "status": meta.get("statusCode"),
        "title": meta.get("title"),
        "md_bytes": len(md),
        # A rendered page that still carries almost no text is a wall, not a page. Say so
        # rather than letting the caller read a 200 as success.
        "verdict": "content" if len(md) > 4000 else "thin - still gated?",
    }
    if doc.get("screenshot"):
        record["screenshot"] = doc["screenshot"]
    emit(record)
    if args.print_markdown:
        sys.stdout.write(md)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Pull candidates from the design sources.")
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

    fc = sub.add_parser("fetch", help="render a shell page via Firecrawl (needs FIRECRAWL_API_KEY)")
    fc.add_argument("url")
    fc.add_argument("--dismiss", action="store_true",
                    help="click a continue/enter/accept button before capturing")
    fc.add_argument("--shot", action="store_true", help="also return a hosted screenshot URL")
    fc.add_argument("--full-page", action="store_true", help="full-page screenshot instead of viewport")
    fc.add_argument("--main-only", action="store_true", help="strip nav and chrome")
    fc.add_argument("--print-markdown", action="store_true", help="write the markdown to stdout")
    fc.add_argument("--timeout", type=int, default=60, help="page timeout in seconds (default 60)")
    fc.set_defaults(func=cmd_fetch)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
