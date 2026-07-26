"""Deterministic verification that a quoted span exists in its source.

Three-valued on purpose. `unfetchable` is a normal outcome, not a soft failure:
the X surface cannot be fetched at all, and rounding it up to `verified` or down
to `mismatch` would both be lies. A mismatch never deletes a sighting; it lowers
its grade, because the owner's preference is to keep false positives rather than
lose true ones.
"""

import re
import urllib.request

UNFETCHABLE_SURFACES = ("x",)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def normalise(text):
    return _WS.sub(" ", text).strip()


def strip_html(raw):
    return _TAG.sub(" ", raw)


def _default_fetcher(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def check(span, url, surface, fetcher=None):
    if surface in UNFETCHABLE_SURFACES:
        return "unfetchable"
    fetcher = fetcher or _default_fetcher
    try:
        body = fetcher(url)
    except Exception:
        return "unfetchable"
    if not body:
        return "unfetchable"
    haystack = normalise(strip_html(body))
    return "verified" if normalise(span) in haystack else "mismatch"
