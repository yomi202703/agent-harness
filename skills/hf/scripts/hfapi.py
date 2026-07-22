#!/usr/bin/env python3
"""HTTP layer for the HuggingFace Hub API: cursor walks that cannot truncate quietly.

Everything that touches the network in this skill goes through here, because
three of the API's failure modes produce plausible-looking wrong answers rather
than errors, and each one has to be handled once instead of at every call site.

- The next-page cursor arrives in a header whose name is `link` over HTTP/2 and
  `Link` over HTTP/1.1. A case-sensitive lookup sees no next page and stops at
  page 1, which reads as a small arm, not as a bug.
- `filter=a,b` is accepted and returns an empty array. It looks like "no model
  carries both tags". Repeat the parameter instead; that ANDs.
- The default sort keys the cursor on `trendingScore`, which is recomputed while
  a walk is running, so records can be skipped or returned twice. Sorting by
  `createdAt` keys the cursor on `_id`, which is immutable and monotonic. Every
  walk here sorts by createdAt for that reason, not for the ordering.

The window is 500 requests per 300 seconds and every response reports both the
remaining count and the seconds until reset, so the wait is exact rather than a
guess. RESERVE leaves headroom for the pages already in flight.
"""
import json
import time
import urllib.parse
import urllib.request

API = "https://huggingface.co/api"
RESERVE = 50          # start waiting once fewer than this many requests are left
UA = "hf-skill/0.1 (+agent-harness)"

EXPAND_DEFAULT = (
    "createdAt", "lastModified", "downloads", "downloadsAllTime", "likes",
    "tags", "pipeline_tag", "library_name", "gated", "cardData", "config",
    "safetensors", "baseModels",
)


class WalkTooLong(Exception):
    """A walk exceeded its page cap. Never return a short list instead."""


def _header(headers, name):
    lowered = name.lower()
    for key, value in headers.items():
        if key.lower() == lowered:
            return value
    return None


def next_from_headers(headers):
    """The rel=next URL, or None. Case-insensitive by necessity, see module docstring."""
    link = _header(headers, "link")
    if not link:
        return None
    for part in link.split(","):
        if 'rel="next"' not in part:
            continue
        start = part.find("<")
        end = part.find(">", start + 1)
        if start >= 0 and end > start:
            return part[start + 1:end]
    return None


def parse_ratelimit(value):
    """`"api";r=466;t=84` -> (466, 84). Missing pieces come back as None."""
    remaining = reset = None
    for part in (value or "").split(";"):
        part = part.strip()
        if part.startswith("r="):
            try:
                remaining = int(part[2:])
            except ValueError:
                remaining = None
        elif part.startswith("t="):
            try:
                reset = int(part[2:])
            except ValueError:
                reset = None
    return remaining, reset


def models_url(filters=(), sort="createdAt", direction=-1, limit=1000,
               expand=EXPAND_DEFAULT, path="/models", **extra):
    """Build a /api/models URL. `filters` is repeated, never comma-joined."""
    parts = []
    for tag in filters:
        parts.append(("filter", tag))
    for field in expand:
        parts.append(("expand[]", field))
    if sort:
        parts.append(("sort", sort))
        parts.append(("direction", str(direction)))
    if limit:
        parts.append(("limit", str(limit)))
    for key, value in extra.items():
        parts.append((key, str(value)))
    return API + path + "?" + urllib.parse.urlencode(parts)


def fetch_page(url):
    """One GET. Returns (payload, headers) and waits out the rate window if near it."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.load(resp)
        headers = dict(resp.headers.items())
    remaining, reset = parse_ratelimit(_header(headers, "ratelimit"))
    if remaining is not None and remaining < RESERVE:
        time.sleep((reset or 0) + 1)
    return payload, headers


def walk(url, fetch=None, page_cap=200):
    """Follow the cursor to exhaustion. Raises rather than returning a short list."""
    fetch = fetch or fetch_page
    out = []
    pages = 0
    while url:
        payload, headers = fetch(url)
        pages += 1
        if isinstance(payload, list):
            out.extend(payload)
        else:
            out.extend(payload.get("hits", []))
        url = next_from_headers(headers)
        if url and pages >= page_cap:
            raise WalkTooLong(
                "walk exceeded %d pages and the cursor is still live; refusing "
                "to return a truncated set" % page_cap)
    return out


def resolve_query(inline, path):
    """The want, from exactly one source, so two commands cannot disagree.

    The sentence has to be identical everywhere it is typed, and nothing used
    to check that: it reached `mine.py harvest` and `bake.py render --query` as
    two separately typed arguments, and a wording that drifted between them
    reported one search as another with no error anywhere. A vault holds it in
    `query.txt`; pointing both commands at that file is what makes the copy a
    contract rather than a record. Passing both forms is refused rather than
    ranked, because a caller who supplies two wants does not know which one
    this run used.
    """
    if inline and path:
        raise SystemExit(
            "pass the want inline or as --query-file, not both: with two "
            "sources nothing here can tell you which one the run used")
    if path:
        text = open(path, encoding="utf-8").read().strip()
        if not text:
            raise SystemExit("--query-file %s is empty; the want is the run's contract" % path)
        return text
    if not inline:
        raise SystemExit("no want given: pass it inline or as --query-file query.txt")
    return inline
