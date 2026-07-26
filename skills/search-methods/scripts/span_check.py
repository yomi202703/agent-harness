"""Deterministic verification that a quoted span exists in its source.

Three-valued on purpose. `unfetchable` is a normal outcome, not a soft failure:
the X surface cannot be fetched at all, and rounding it up to `verified` or down
to `mismatch` would both be lies. A mismatch never deletes a sighting; it lowers
its grade, because the owner's preference is to keep false positives rather than
lose true ones.

A non-empty body that yields no visible text at all (for example a page that is
entirely script) returns unfetchable, not mismatch: nothing readable came back,
so there is nothing to compare against, and calling it mismatch would accuse the
worker of misquoting a page that showed no text.

The never-raises property belongs to Ledger.record_sighting, not to this module:
non-string span, url, or surface raise ValueError. KeyboardInterrupt and
SystemExit escape the fetch path on purpose; they are not fetch failures and
swallowing them would break interruption.
"""

import html
import re
import urllib.request
from html.parser import HTMLParser

UNFETCHABLE_SURFACES = ("x",)

# Kept for unit tests that exercise tag stripping in isolation.
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")

# Inline elements contribute no forced word break on the tight haystack.
_INLINE = frozenset({
    "a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "dfn", "em",
    "i", "kbd", "mark", "q", "s", "samp", "small", "span", "strong", "sub",
    "sup", "time", "u", "var", "wbr",
})
# script/style/template/noscript are not text a reader saw on the page.
_SKIP = frozenset({"script", "style", "template", "noscript"})


def normalise(text):
    return _WS.sub(" ", text).strip()


def strip_html(raw):
    """Remove tags, replacing each with a space (separates adjacent words)."""
    return _TAG.sub(" ", raw)


class VisibleTextParser(HTMLParser):
    """Collect visible text with inline vs block boundaries in one walk.

    Character references are converted by the parser after markup is understood
    (convert_charrefs=True), so an entity that decodes to angle brackets stays
    literal text and is never re-parsed as a tag.

    CDATA mode is disabled so nested script/style emit start and end events;
    skip depth then keeps an outer script's tail hidden, and an unclosed script
    swallows the rest of the document.
    """

    # Nested script/style must fire start/end so depth tracking can work.
    CDATA_CONTENT_ELEMENTS = ()

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        # seps[i] is the break between parts[i] and parts[i+1]: "inline" or "block"
        self.seps = []
        self._pending = None
        self._skip_depth = 0
        self.saw_start_tag = False

    def _note_break(self, kind):
        if self._skip_depth:
            return
        # Block always wins over a pending inline break.
        if kind == "block" or self._pending is None:
            self._pending = kind

    def _emit_text(self, data):
        if self._skip_depth or not data:
            return
        if not self.parts:
            # Leading breaks (before any text) are discarded.
            self.parts.append(data)
            self._pending = None
            return
        if self._pending is None:
            # Consecutive data events with no element between: same piece.
            self.parts[-1] += data
            return
        self.seps.append(self._pending)
        self.parts.append(data)
        self._pending = None

    def _open_skip(self, tag):
        if tag in _SKIP:
            self._skip_depth += 1
            return True
        return False

    def _close_skip(self, tag):
        if tag in _SKIP:
            if self._skip_depth:
                self._skip_depth -= 1
            return True
        return False

    def handle_starttag(self, tag, attrs):
        # Attribute values are intentionally never collected.
        self.saw_start_tag = True
        t = tag.lower()
        if self._open_skip(t):
            return
        if self._skip_depth:
            return
        self._note_break("inline" if t in _INLINE else "block")

    def handle_endtag(self, tag):
        t = tag.lower()
        if self._close_skip(t):
            return
        if self._skip_depth:
            return
        self._note_break("inline" if t in _INLINE else "block")

    def handle_startendtag(self, tag, attrs):
        self.saw_start_tag = True
        t = tag.lower()
        if t in _SKIP:
            # Self-closing script/style carries no content.
            return
        if self._skip_depth:
            return
        self._note_break("inline" if t in _INLINE else "block")

    def handle_data(self, data):
        self._emit_text(data)

    # handle_comment / handle_decl / handle_pi left unimplemented so those
    # constructs contribute no text.

    def haystacks(self):
        """Return (tight, space) joined strings from collected pieces.

        Inline boundaries: tight joins with nothing, space joins with a space.
        Block boundaries: both forms always insert a space.
        """
        if not self.parts:
            return "", ""
        tight = [self.parts[0]]
        space = [self.parts[0]]
        for i, sep in enumerate(self.seps):
            piece = self.parts[i + 1]
            if sep == "block":
                tight.append(" ")
                space.append(" ")
            else:
                space.append(" ")
            tight.append(piece)
            space.append(piece)
        return "".join(tight), "".join(space)


def _extract(raw):
    parser = VisibleTextParser()
    parser.feed(raw)
    parser.close()
    return parser.saw_start_tag, parser.haystacks()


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

    saw_start_tag, (hay_tight, hay_space) = _extract(body)

    # Body-shape guard: no markup means never rewrite the body into a form it
    # does not say (JSON, plain text, comparison operators that look like tags).
    # Unescape entities only; do not strip. A plain or JSON body is never rewritten.
    if not saw_start_tag:
        haystack = normalise(html.unescape(body))
        if not haystack:
            return "unfetchable"
        needle = normalise(span)
        if not needle:
            return "mismatch"
        if needle in haystack:
            return "verified"
        return "mismatch"

    haystack_space = normalise(hay_space)
    haystack_tight = normalise(hay_tight)
    # Nothing readable after extraction: not a content mismatch.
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
