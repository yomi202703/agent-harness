"""Deterministic verification that a quoted span exists in its source.

Three-valued on purpose. `unfetchable` is a normal outcome, not a soft failure:
the X surface cannot be fetched at all, and rounding it up to `verified` or down
to `mismatch` would both be lies. A mismatch never deletes a sighting; it lowers
its grade, because the owner's preference is to keep false positives rather than
lose true ones.

The never-raises property belongs to Ledger.record_sighting, not to this module:
non-string span, url, or surface raise ValueError. KeyboardInterrupt and
SystemExit escape the fetch path on purpose; they are not fetch failures and
swallowing them would break interruption.
"""

import html
import re
import urllib.request

UNFETCHABLE_SURFACES = ("x",)
_SCRIPT_STYLE = re.compile(
    r"<(script|style)\b[^>]*>.*?</\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def normalise(text):
    return _WS.sub(" ", text).strip()


def strip_html(raw):
    """Remove tags, replacing each with a space (separates adjacent words)."""
    return _TAG.sub(" ", raw)


def strip_html_tight(raw):
    """Remove tags entirely (rejoins a word split by a tag boundary)."""
    return _TAG.sub("", raw)


def _prepare_body(raw):
    """Drop script/style, unescape entities, then produce both tag-strip forms."""
    cleaned = _SCRIPT_STYLE.sub("", raw)
    cleaned = html.unescape(cleaned)
    return cleaned


def _default_fetcher(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def check(span, url, surface, fetcher=None):
    if not isinstance(span, str):
        raise ValueError("span must be a string")
    if not isinstance(url, str):
        raise ValueError("url must be a string")
    if not isinstance(surface, str):
        raise ValueError("surface must be a string")
    if surface in UNFETCHABLE_SURFACES:
        return "unfetchable"
    fetcher = fetcher or _default_fetcher
    try:
        body = fetcher(url)
    except (OSError, TimeoutError):
        return "unfetchable"
    # Non-string body is unreadable transport, same class as empty body.
    if not isinstance(body, str):
        return "unfetchable"
    if not body:
        return "unfetchable"
    prepared = _prepare_body(body)
    # Space form: tag separated two words. Tight form: tag split one word.
    haystack_space = normalise(strip_html(prepared))
    haystack_tight = normalise(strip_html_tight(prepared))
    # Nothing readable after stripping: not a content mismatch.
    if not haystack_space and not haystack_tight:
        return "unfetchable"
    needle = normalise(span)
    # Empty span cannot be verified against anything. The ledger already
    # rejects blank spans; this is a defensive floor.
    if not needle:
        return "mismatch"
    if needle in haystack_space or needle in haystack_tight:
        return "verified"
    return "mismatch"
