#!/usr/bin/env python3
"""Turn one assertion into one verdict. No LLM, no network, no writes.

This is the module the whole of v2 rests on, so its limits are stated rather
than discovered. It decides five things and nothing else: does this literal
text sit on this line, does this literal symbol occur in this scope, how many
times, and does this allow-listed command exit and print as claimed.

Whether that fact SUPPORTS the seat's interpretation is not asked. That
question is undecidable and asking it is what v1 got wrong: the gate inspected
the evidence while the interpretation was what got promoted. Here the fact IS
the finding and the interpretation sits outside in `significance`, unchecked
and always shown.

Five verdicts, and only one of them kills:

  held                     the fact is true
  refuted                  the seat asserted a decidable fact and it was false
  interpretive             the seat declared assertion: null
  unverifiable:<reason>    the environment could not decide -- not the seat
  malformed:<reason>       the assertion breaks the convention -- the seat,
                           but a ledger row, not a kill

Charging an environment fault to the seat is the failure this split exists to
prevent, which is why the missing-file case is the one judgment call worth
reading twice: a file the seat named and that is not there is the seat's
error, but a file that MOVED between the seat's read and this pass is not.
run_verification (task 8) resolves that by refusing to emit refuted at all when
the tree changed under it.
"""

import os
import subprocess
import time
from dataclasses import dataclass, field
from functools import lru_cache

# Deliberately does NOT import dispatch. dispatch imports this module (task
# 13), so an import back would be a cycle, and verify.py does not need the
# field list: it reads named fields off the assertion and refuses what it does
# not recognise. The wire vocabulary lives in dispatch.ASSERTION_FIELDS
# because that is where the schema is handed out.

# Budgets, spec section 2.6.
PER_ASSERTION_S = 5
PER_COMMAND_S = 30
PER_SEAT_S = 120
PER_RUN_S = 600
MAX_COMMANDS_PER_RUN = 30
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_SCOPE_FILES = 20_000

# A `text` shorter than this matches too much to mean anything: "def" is on
# every second line of a Python file, so holding it is not evidence of
# anything and refuting it is not a defect. Counted over non-space characters
# so padding a short string with spaces does not buy a pass.
TEXT_MIN_NONSPACE = 8

# The environment every subprocess this module launches receives. Not
# inherited: inheriting makes the verdict depend on the operator's shell, and
# it hands whatever credentials are in the environment to a command a seat
# chose. RIPGREP_CONFIG_PATH is the specific one that would silently change a
# search result, and --no-config closes it a second time.
FIXED_ENV = {
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    "HOME": os.environ.get("HOME", "/"),
    "LANG": "C",
    "NO_COLOR": "1",
}

TYPES = ("text_at", "symbol_present", "symbol_absent", "count_relation",
         "command_result")


@dataclass(frozen=True)
class Verdict:
    verdict: str
    root: str
    checked_at_rev: str
    detail: dict = field(default_factory=dict)
    ms: int = 0


@lru_cache(maxsize=32)
def git_rev(root):
    """Return a short rev for root, or 'dirty', or 'unknown'.

    'dirty' rather than the rev when the tree has uncommitted changes: the rev
    would name a tree that is not the one being verified, which is worse than
    admitting the tree is unnamed. 'unknown' when root is not a repository at
    all -- a perfectly ordinary case for a scratch tree.

    Cached because a verification pass asks for this once per assertion and it
    costs two subprocesses each time -- a thirty-assertion seat would pay for
    sixty git invocations to learn the same fact. Caching is also the more
    correct answer: one pass should record one rev, not a rev that drifts
    part-way down a seat's findings. A process that outlives a pass must call
    git_rev.cache_clear() before the next one.
    """
    try:
        head = subprocess.run(
            ["git", "-C", root, "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
        )
        if head.returncode != 0:
            return "unknown"
        status = subprocess.run(
            ["git", "-C", root, "status", "--porcelain"],
            capture_output=True, text=True, timeout=10, env=FIXED_ENV,
        )
        if status.returncode != 0:
            return "unknown"
        if status.stdout.strip():
            return "dirty"
        return head.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def resolve_in_root(root, rel):
    """Return the absolute path of rel inside root, or None if it escapes.

    realpath on both sides, so a symlink pointing out of the tree is caught
    too. A seat that names ../../.ssh/id_rsa is not a seat with a typo.
    Paths that realpath cannot even consider (embedded NUL, and any other
    ValueError it raises) return None the same way an escaping path does:
    the caller turns that into unverifiable:out_of_scope. A crash here would
    take the whole verification pass with one hostile assertion.
    """
    if not isinstance(rel, str) or not rel:
        return None
    if os.path.isabs(rel):
        return None
    try:
        root_real = os.path.realpath(root)
        target = os.path.realpath(os.path.join(root_real, rel))
    except ValueError:
        return None
    if target == root_real:
        return target
    if not target.startswith(root_real + os.sep):
        return None
    return target


def _nonspace_len(text):
    return sum(1 for ch in text if not ch.isspace())


def _missing(assertion, *names):
    """Return True if any named field is absent or None."""
    return any(assertion.get(name) is None for name in names)


def _verify_text_at(assertion, root):
    if _missing(assertion, "path", "line", "text"):
        return "malformed:missing_field_for_type", {}
    text = assertion["text"]
    if not isinstance(text, str):
        return "malformed:missing_field_for_type", {}
    if _nonspace_len(text) < TEXT_MIN_NONSPACE:
        return "malformed:text_too_short", {"nonspace": _nonspace_len(text)}
    start = assertion["line"]
    # Absent or null line_end falls back to start. A present 0 (or False)
    # must not: `or start` would collapse them and silently verify one line.
    end = assertion.get("line_end")
    if end is None:
        end = start
    # bool is a subclass of int; reject it so True is not line 1 (same
    # discipline Task 4 applies to confidence).
    if (not isinstance(start, int) or isinstance(start, bool)
            or not isinstance(end, int) or isinstance(end, bool)):
        return "malformed:missing_field_for_type", {}
    if start < 1 or end < start:
        return "malformed:bad_line_range", {"line": start, "line_end": end}

    target = resolve_in_root(root, assertion["path"])
    if target is None:
        return "unverifiable:out_of_scope", {"path": assertion["path"]}
    try:
        size = os.path.getsize(target)
    except OSError:
        # Named a file that is not there. That is the seat's claim being
        # false, not the environment failing -- subject to the tree-moved
        # guard in run_verification.
        return "refuted", {"reason": "file not found",
                           "path": assertion["path"]}
    if size > MAX_FILE_BYTES:
        return "unverifiable:file_too_large", {"bytes": size}
    # A directory is not an unreadable file: the seat named something that
    # cannot hold a line of text. Check isdir explicitly so the verdict does
    # not depend on which errno open raises for a directory.
    if os.path.isdir(target):
        return "refuted", {"reason": "path is a directory",
                           "path": assertion["path"]}
    try:
        with open(target, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().split("\n")
    except OSError as exc:
        return "unverifiable:unreadable", {"error": str(exc)}

    needle = text.rstrip()
    hits = []
    actual = None
    for number in range(start, end + 1):
        if number > len(lines):
            break
        line = lines[number - 1].rstrip()
        if actual is None:
            actual = line
        if needle in line:
            hits.append(f"{assertion['path']}:{number}")
    if hits:
        return "held", {"match_count": len(hits), "hits": hits[:3]}
    if actual is None:
        return "refuted", {"reason": "line past end of file",
                           "lines": len(lines)}
    return "refuted", {"reason": "text not on line", "actual": actual}


_HANDLERS = {
    "text_at": _verify_text_at,
}


def verify_one(assertion, root, allowlist=None):
    """Return the Verdict for one assertion against root.

    assertion is the flat object dispatch.FINDINGS_SCHEMA describes, or None.
    allowlist is ignored by every type except command_result.
    """
    started = time.monotonic()
    rev = git_rev(root)

    def done(name, detail):
        return Verdict(
            verdict=name, root=root, checked_at_rev=rev, detail=detail,
            ms=int((time.monotonic() - started) * 1000),
        )

    if assertion is None:
        return done("interpretive", {})
    if not isinstance(assertion, dict):
        return done("malformed:not_an_object", {})
    kind = assertion.get("type")
    # type may be any JSON value. A list or dict is unhashable and would
    # crash .get; treat every unrecognised (or unusable) type the same way.
    try:
        handler = _HANDLERS.get(kind)
    except TypeError:
        handler = None
    if handler is None:
        return done("malformed:unknown_type", {"type": kind})
    # Task 8 will special-case command_result here; until then every handler
    # takes (assertion, root) only. Do not forward-reference a missing name.
    name, detail = handler(assertion, root)
    return done(name, detail)
