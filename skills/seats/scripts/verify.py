#!/usr/bin/env python3
"""Turn one assertion into one verdict. No LLM, no writes, and no network
except one GET per url_resolves.

This is the module the whole of v2 rests on, so its limits are stated rather
than discovered. It decides six things and nothing else: does this literal
text sit on this line, does this literal symbol occur in this scope, how many
times, does this allow-listed command exit and print as claimed, and does this
public URL answer with the status and text a web-only seat claimed.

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

A third reading of the same case was found in the record and is resolved the
same way, one level up: a root the run was never able to read is not the
seat's error either. A missing path is charged to the seat only when some
other path under that root did resolve, which is what proves the root could
have been answered from -- see _downgrade_unusable_roots, which measured that
all n=84 `file not found` verdicts ever recorded came from one loop where
nothing resolved at all.
"""

import errno
import hashlib
import ipaddress
import os
import re
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from functools import lru_cache

# Deliberately does NOT import dispatch. dispatch will import this module
# (task 13), so an import back would be a cycle. base_seat_id lives here for
# that reason: verify is the leaf, and catalogue lookup under instance ids is
# a verification concern. verify.py does not need the field list: it reads
# named fields off the assertion and refuses what it does not recognise. The
# wire vocabulary lives in dispatch.ASSERTION_FIELDS because that is where the
# schema is handed out.

# Budgets, spec section 2.6.
PER_ASSERTION_S = 5
PER_COMMAND_S = 30
PER_SEAT_S = 120
PER_RUN_S = 600
MAX_COMMANDS_PER_RUN = 30
# url_resolves: one assertion is one fetch, and the same per-run ceiling as
# commands so a seat cannot turn the verifier into a crawler. A fetch is not
# one request: every redirect followed is another, so the real request ceiling
# is MAX_URLS_PER_RUN * (1 + URL_MAX_REDIRECTS). The redirect limit is named
# here rather than left at urllib's default 10 so that ceiling is a number
# this file states instead of one a library decides.
PER_URL_S = 10
MAX_URLS_PER_RUN = 30
URL_MAX_REDIRECTS = 5
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_SCOPE_FILES = 20_000
# Captured command stdout/stderr (combined after stream select). Same ceiling
# as MAX_FILE_BYTES so cat of a file text_at can still read is not refused on
# size alone; the result is refused rather than held with a huge detail body.
MAX_OUTPUT_BYTES = 8 * 1024 * 1024

# A `text` shorter than this matches too much to mean anything: "def" is on
# every second line of a Python file, so holding it is not evidence of
# anything and refuting it is not a defect. Counted over non-space characters
# so padding a short string with spaces does not buy a pass.
TEXT_MIN_NONSPACE = 8

# The environment every subprocess this skill launches receives (verify and
# plan both use this single definition). Not inherited: inheriting makes the
# verdict depend on the operator's shell, and it hands whatever credentials
# are in the environment to a command a seat chose. RIPGREP_CONFIG_PATH is
# the specific one that would silently change a search result, and
# --no-config closes it a second time.
#
# Cost of the pin: GIT_CONFIG_GLOBAL is dropped. An operator config that sets
# status.showUntrackedFiles=no would hide ignored/untracked lines from an
# unpinned git; the pin keeps status complete. HOME is preserved so
# ~/.gitconfig still applies, but safe.directory (or other settings) that
# live only under GIT_CONFIG_GLOBAL or a relocated XDG_CONFIG_HOME are lost
# — git then exits non-zero and callers that require a worktree refuse.
FIXED_ENV = {
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    "HOME": os.environ.get("HOME", "/"),
    "LANG": "C",
    "NO_COLOR": "1",
}

@dataclass(frozen=True)
class Verdict:
    verdict: str
    root: str
    checked_at_rev: str
    detail: dict = field(default_factory=dict)
    # None means not measured (budget / root-unresolved rows that never ran).
    # 0 means ran in under 1 ms. None is not 0.
    ms: int | None = None


def base_seat_id(instance_id):
    """The catalogue id behind an instance id: 'refuter#1' -> 'refuter'."""
    return instance_id.split("#", 1)[0]


@lru_cache(maxsize=32)
def git_rev(root):
    """Return a short rev for root, or 'dirty:<rev>:<12 hex>', or 'unknown'.

    A dirty tree is fingerprinted from `status --porcelain` plus `git diff
    HEAD`, not collapsed to the bare sentinel 'dirty': every dirty tree would
    otherwise compare equal, and the tree-moved guard that protects the only
    kill would never fire between two dirty states. 'unknown' when root is not
    a repository at all -- a perfectly ordinary case for a scratch tree.

    The fingerprint is over raw subprocess bytes, not decoded text. Decoding
    would raise UnicodeDecodeError on ordinary non-UTF-8 file content: git
    emits worktree bytes from `diff HEAD` and calls a file binary only if it
    finds a NUL in the first 8000 bytes, which latin-1 text does not have.
    Text mode also folds CR and CRLF to LF, so the bytes hashed would not be
    the bytes on disk; that folding is masked today by the blob hashes in the
    diff header, which differ anyway, but it is not a property to rely on.
    Only the short HEAD token is decoded (ascii), for the return string.

    The fingerprint does not catch an edit to the contents of a file that was
    already untracked. Such a file appears as `??` in porcelain before and
    after and never appears in `git diff HEAD`, so its content change is
    invisible here. Hashing untracked file contents is unbounded work on a
    tree we do not control, so that case stays invisible by design.

    Cached because a verification pass asks for this once per assertion and it
    costs subprocesses each time -- a thirty-assertion seat would pay for many
    git invocations to learn the same fact. Caching is also the more correct
    answer: one pass should record one rev, not a rev that drifts part-way
    down a seat's findings. A process that outlives a pass must call
    git_rev.cache_clear() before the next one.
    """
    try:
        head = subprocess.run(
            ["git", "-C", root, "rev-parse", "--short", "HEAD"],
            capture_output=True, timeout=10, env=FIXED_ENV,
        )
        if head.returncode != 0:
            return "unknown"
        status = subprocess.run(
            ["git", "-C", root, "status", "--porcelain"],
            capture_output=True, timeout=10, env=FIXED_ENV,
        )
        if status.returncode != 0:
            return "unknown"
        short = head.stdout.strip().decode("ascii", "replace")
        if status.stdout.strip():
            diff = subprocess.run(
                ["git", "-C", root, "diff", "HEAD"],
                capture_output=True, timeout=10, env=FIXED_ENV,
            )
            if diff.returncode != 0:
                return "unknown"
            h = hashlib.sha256()
            h.update(head.stdout)
            h.update(b"\0")
            h.update(status.stdout)
            h.update(b"\0")
            h.update(diff.stdout)
            return f"dirty:{short}:{h.hexdigest()[:12]}"
        return short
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

    An absolute path is judged by where it lands, not by its spelling. The
    rule here used to be `if os.path.isabs(rel): return None`, tested before
    anything was resolved, and it cost the mechanism half of its own output:
    measured 2026-10-01 across the whole seats-rounds record, 1601 of 3159
    scored findings were unverifiable:out_of_scope and all 1601 named an
    absolute path, of which 1552 named a file inside the root the verdict
    itself recorded (d-ah-20261001-135440). The containment test below is the
    boundary; the spelling never was. The old behaviour had a lock
    (test_absolute_path_inside_root_is_still_out_of_scope, added 5f9cd1e0 as
    one of five "untested guards") which pinned the status quo and stated no
    reason for it.

    A leading ~ is refused outright. Nothing here expands it, so `~/a/b` used
    to join into `<root>/~/a/b`, which realpaths inside the root, resolves,
    and then fails to open -- charging a spelling to the seat as
    `refuted: file not found`, the one verdict a panel is read for. Refusing
    it keeps that an environment boundary instead. No assertion in the record
    has ever used the form; this closes it before one does.

    A caller that must refuse an absolute path for its own reasons tests
    os.path.isabs itself. _command_path_escape does, and after this change
    that test is load-bearing there rather than a restatement of this one.
    """
    if not isinstance(rel, str) or not rel:
        return None
    if rel.startswith("~"):
        return None
    try:
        root_real = os.path.realpath(root)
        if os.path.isabs(rel):
            target = os.path.realpath(rel)
        else:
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
    # The needle is matched inside ONE line below, and line_end widens the
    # range searched rather than the unit matched, so a text spanning lines
    # cannot hold at any line in any range. Refusing it here keeps `refuted`
    # meaning the seat said something false: measured, 60 of 61 refutations
    # in the 2026-08-10 panel were this shape and 59 of them held when
    # retried with their own first line (d-ah-20260812-002). rstrip first,
    # because a trailing newline is stripped off the needle anyway and has
    # always been a single-line quote.
    if "\n" in text.rstrip():
        first = text.split("\n", 1)[0].strip()
        return "malformed:text_multiline", {
            "lines": text.rstrip().count("\n") + 1,
            "first_line": first[:200],
        }
    start = assertion["line"]
    # Absent or null line_end falls back to start. A present 0 (or False)
    # must not: `or start` would collapse them and silently verify one line.
    end = assertion.get("line_end")
    if end is None:
        end = start
    # bool is a subclass of int; reject it so True is not line 1.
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
    except OSError as exc:
        # ENOENT/ENOTDIR: the seat named something that is not there.
        # Any other OSError (EACCES included): the environment blocked the
        # read. os.path.exists reports every failure as absence, so we split
        # on errno here rather than trusting exists.
        if exc.errno in (errno.ENOENT, errno.ENOTDIR):
            return "refuted", {"reason": "file not found",
                               "path": assertion["path"]}
        return "unverifiable:unreadable", _error_detail(exc, root)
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
        return "unverifiable:unreadable", _error_detail(exc, root)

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


SYMBOL_MIN = 3
RELATIONS = {
    "==": lambda got, want: got == want,
    "!=": lambda got, want: got != want,
    "<": lambda got, want: got < want,
    "<=": lambda got, want: got <= want,
    ">": lambda got, want: got > want,
    ">=": lambda got, want: got >= want,
}
# Units count_relation may name. Counting is done from --vimgrep lines, not
# from a separate count-mode invocation: one rg call must yield both the
# total and the path:line evidence the verdict carries (spec §2.2).
COUNT_UNITS = frozenset({"matches", "matching_lines", "matching_files"})
DEFAULT_UNIT = "matching_lines"

# How the seat's string meets the file. Every search this module runs is
# --fixed-strings (rg_argv), so BOTH modes are literal and the only thing
# `match` decides is whether --word-regexp bounds it. The old vocabulary had
# one value, "literal", which read as if the default were something else --
# a field named `pattern` beside a field named `match: "literal"` says regex
# to anyone who has not read rg_argv. "substring" is the same mode named for
# what it does; "literal" stays accepted so records already written keep
# their meaning. An unknown value is refused rather than silently meaning
# word: `match: "regex"` used to read as the opposite of what it says
# (d-ah-20260812-002).
MATCH_MODES = {"word": True, "substring": False, "literal": False}
DEFAULT_MATCH = "word"

# A pattern that is shaped like a regular expression and was sent without a
# stated mode. It is searched as a literal, so it silently means something
# other than what it says, in both directions: a true count comes back
# `refuted` (17 of 22 checked in the 2026-08-10 panel), and a `== 0` claim
# comes back `held` no matter what the file contains (3 of that panel's 91
# held rows). Two signals, both measured against that panel's corpus at 0
# false positives on the patterns that held: backslash escapes of regex
# metacharacters and the class shorthands, and a leading ^ or trailing $.
# Neither is a sequence somebody searching for a verbatim string usually
# writes. A seat that does mean them, searching source that itself contains
# regexes, says so with `match`, and then this never fires.
_REGEX_ESCAPE = re.compile(r"\\[.()\[\]|+*?$^{}bdswBDSW]")
_REGEX_ANCHOR = re.compile(r"\A\^|\$\Z")


def _looks_like_regex(pattern):
    return bool(_REGEX_ESCAPE.search(pattern)) or bool(
        _REGEX_ANCHOR.search(pattern))

# --vimgrep --null records are `path<NUL>line:column:text`. Path is
# terminated by a NUL byte (impossible in a POSIX path), so colons inside the
# matched text or the filename cannot be confused with the field separators.
# A line with no NUL is not a record and is skipped -- there is no fallback
# colon-greedy regex, because two parsers would leave the ambiguous one
# deciding something.


def rg_argv(pattern, scope, word, unit=None):
    """Build the one rg invocation this module is allowed to make.

    Every flag here is load-bearing and none of them is a preference:

      --no-config       RIPGREP_CONFIG_PATH could otherwise rewrite the search
      --no-require-git  a scratch tree that is not a repo must search the same
      --no-ignore       .gitignore must not decide whether a fact is true
      --hidden          nor must a leading dot
      -a/--text         search binary content as text so a scope spelled as a
                        file and the same scope spelled as its parent directory
                        return the same answer (without this, --no-binary skips
                        binary files on directory traversal but still searches
                        an explicitly named file -- a true claim becomes a kill
                        or a survival depending only on how the seat wrote the
                        path)
      --encoding=none   search the file's raw bytes. Default --encoding=auto
                        sniffs a leading UTF-8/UTF-16 BOM and transcodes before
                        matching, so a fixed string present as ASCII after a
                        UTF-16 BOM is not found and a true symbol_present is
                        refuted. none disables that sniff.
      --glob !.git/     object files are not source and would inflate counts
      --fixed-strings   the seat's string is a string; regex is refused (2.2)
      --vimgrep         one invocation yields every match as path:line:col:text,
                        from which both match_count and the first three hits
                        are derived -- a second rg for counts would spend the
                        per-assertion budget twice for one answer
      --null            terminate the path with a NUL so a colon inside the
                        matched text (compiler output, pasted grep, stack
                        traces) cannot be read as path:line:col. Without this
                        a true matching_files == 1 claim is refuted when the
                        match text itself contains :<digits>:<digits>:

    ``unit`` is accepted for call-site compatibility; counting is applied to
    the vimgrep lines in ``_run_rg``, not by a count-mode flag here.

    Without the pin flags the same assertion at the same rev returns held on
    one machine and refuted on another, and the verifier stops being a
    function. Measured difference: scripts/probe_v2.py probe b.
    """
    del unit  # counted from vimgrep output, not a flag
    argv = [
        "rg", "--no-config", "--no-require-git", "--no-ignore", "--hidden",
        "--text", "--encoding=none", "--glob", "!.git/", "--fixed-strings",
        "--vimgrep", "--null",
    ]
    if word:
        argv.append("--word-regexp")
    argv.extend(["--", pattern, scope])
    return argv


def _remove_rooted_prefix(text, prefix):
    """Remove path-boundary occurrences of prefix from text.

    A match is a path boundary when the character after the prefix is a
    separator, ripgrep's field separator ``:``, or the end of the string.
    A longer path that merely starts with the prefix (root ``/tmp/foo`` vs
    ``/tmp/foo2`` or ``/tmp/foobar``) is left alone so a sibling absolute
    path is not mangled into a false relative. When the next character is a
    separator it is dropped with the prefix, so ``/tmp/foo/x`` becomes
    ``x`` — same as the old replace(prefix+sep).

    ``:`` is treated as a boundary because that is how rg writes stderr
    (``rg: <path>: <message>``): when the failing path *is* the root, the
    prefix is followed by ``:``, not a separator. Without this, the absolute
    root leaks into detail[\"error\"]. Trade: a sibling file genuinely named
    with a leading ``:`` under a root that is its string prefix
    (``/tmp/foo`` and ``/tmp/foo:bar``) would scrub to ``:bar``. That loses a
    character of a message; leaking the operator layout loses the invariant
    this function exists for. Do not widen further (in particular not on a
    plain space — that re-opens the sibling-collision class).
    """
    if not prefix:
        return text
    parts = []
    i = 0
    plen = len(prefix)
    sep = os.sep
    seplen = len(sep)
    while i < len(text):
        j = text.find(prefix, i)
        if j < 0:
            parts.append(text[i:])
            break
        parts.append(text[i:j])
        end = j + plen
        if end == len(text):
            # Bare prefix at end of string — drop it.
            i = end
        elif text.startswith(sep, end):
            # prefix + separator — drop both (path under root).
            i = end + seplen
        elif text[end] == ":":
            # rg field separator: path component ended, message begins.
            # Drop only the prefix; leave the ':' so "rg: /root: msg"
            # becomes "rg: : msg".
            i = end
        else:
            # Prefix is only a string prefix of a longer path component.
            parts.append(prefix)
            i = end
    return "".join(parts)


def _scrub_root_from_text(text, root):
    """Remove verification-root absolute prefixes from a free-text message.

    Hits already go through _rel_path; search_error's detail["error"] carries
    rg's stderr, which names the file with an absolute path. Same rule: the
    ledger is read elsewhere and the operator layout is not a finding.

    Only path-boundary matches are removed (separator, ``:``, end-of-string):
    a root that is a strict string prefix of a sibling path is left intact.
    See _remove_rooted_prefix for the ``:`` trade.
    """
    if not text or not root:
        return text
    prefixes = []
    for candidate in (root, os.path.abspath(root)):
        try:
            prefixes.append(os.path.realpath(candidate))
        except (OSError, ValueError):
            pass
        prefixes.append(candidate)
    # Longest first so a longer realpath wins over a shorter spelling.
    seen = set()
    ordered = []
    for prefix in sorted(prefixes, key=len, reverse=True):
        if not prefix or prefix in seen:
            continue
        seen.add(prefix)
        ordered.append(prefix)
    scrubbed = text
    for prefix in ordered:
        scrubbed = _remove_rooted_prefix(scrubbed, prefix)
    return scrubbed


# Cap free-text error details. Two sites already truncated at 200; scrubbing
# and truncating must share one path, so the bound lives with the helper.
ERROR_DETAIL_MAX = 200


def _error_detail(message, root):
    """Build detail[\"error\"] for free-text that may name paths under root.

    Every site that puts exception text or tool stderr into detail[\"error\"]
    goes through this helper so the layout rule is structural: scrub the
    verification root, then truncate. Scrub first — truncating a path
    mid-string can leave a head fragment that still names the operator
    layout. Sites with no root to scrub against (root_unresolved, where
    root_for itself failed) do not use this helper.
    """
    text = "" if message is None else str(message)
    text = _scrub_root_from_text(text, root)
    text = text[:ERROR_DETAIL_MAX]
    return {"error": text} if text else {}


def _rel_path(path, root):
    """Return path relative to root when it lives under root; else None.

    Verdict hits must not carry absolute paths: the ledger is read elsewhere
    and an operator home directory is not a finding. A path that does not
    resolve under root is refused (None) rather than passed through -- the
    last line of defence for the rule that a verdict never carries the
    operator's layout.
    """
    if not path:
        return None
    if path.startswith("./"):
        path = path[2:]
    try:
        root_real = os.path.realpath(root)
        path_real = os.path.realpath(path) if os.path.isabs(path) else (
            os.path.realpath(os.path.join(root_real, path)))
    except (OSError, ValueError):
        return None
    if path_real == root_real:
        return "."
    prefix = root_real + os.sep
    if path_real.startswith(prefix):
        return path_real[len(prefix):]
    return None


def _parse_vimgrep_null_record(raw):
    """Parse one --vimgrep --null stdout record.

    Split once on NUL for the path; the remainder splits on ':' at most twice
    for line, col, text. Returns (path, line_s) or None when the line is not
    a record (no NUL, or malformed remainder).
    """
    if "\0" not in raw:
        return None
    path, rest = raw.split("\0", 1)
    parts = rest.split(":", 2)
    if len(parts) < 3:
        return None
    line_s, _col, _text = parts
    if not path:
        return None
    return path, line_s


def _count_from_vimgrep(lines, unit, root):
    """Return (total, hits[:3] as relative path:line) from --vimgrep --null stdout."""
    match_keys = []  # ordered (path, line) per match, for hits
    file_set = set()
    line_set = set()
    for raw in lines:
        parsed = _parse_vimgrep_null_record(raw)
        if not parsed:
            continue
        path, line_s = parsed
        rel = _rel_path(path, root)
        if rel is None:
            # Out-of-root or unresolvable: drop the hit rather than leak an
            # absolute path into the verdict.
            continue
        try:
            line_n = int(line_s)
        except ValueError:
            continue
        key = (rel, line_n)
        match_keys.append(key)
        file_set.add(rel)
        line_set.add(key)
    if unit == "matching_files":
        total = len(file_set)
        # First three files, path only is not the contract -- path:line of the
        # first hit in each of the first three files, preserving match order.
        hits = []
        seen_files = set()
        for rel, line_n in match_keys:
            if rel in seen_files:
                continue
            seen_files.add(rel)
            hits.append(f"{rel}:{line_n}")
            if len(hits) >= 3:
                break
        return total, hits
    if unit == "matching_lines":
        total = len(line_set)
        hits = []
        seen = set()
        for rel, line_n in match_keys:
            if (rel, line_n) in seen:
                continue
            seen.add((rel, line_n))
            hits.append(f"{rel}:{line_n}")
            if len(hits) >= 3:
                break
        return total, hits
    # matches: every vimgrep line is one match
    total = len(match_keys)
    hits = []
    seen = set()
    for rel, line_n in match_keys:
        # hits are path:line evidence, de-duplicated; match_count keeps the
        # full match total (two hits on one line still count as two matches).
        if (rel, line_n) in seen:
            continue
        seen.add((rel, line_n))
        hits.append(f"{rel}:{line_n}")
        if len(hits) >= 3:
            break
    return total, hits


def _run_rg(pattern, scope_abs, word, unit, root, timeout=PER_ASSERTION_S):
    """Return (exit_code, total_count, hits) or (None, reason, detail).

    reason is one of search_timeout / search_error only -- the bounded
    vocabulary Task 9's ledger groups by. Stderr and exception text live in
    detail, never in the verdict string. hits is a list of relative path:line
    strings, length min(total relevant, 3).
    """
    try:
        # Capture bytes, then decode ourselves. text=True applies universal
        # newlines (bare CR -> LF) and strict UTF-8, so a match that contains
        # CR fabricates a second record and non-UTF-8 match text raises out of
        # verify_one. bytes.decode does neither; the CR stays in match text
        # where the LF-only split expects it, and no byte sequence can raise.
        proc = subprocess.run(
            rg_argv(pattern, scope_abs, word, unit),
            capture_output=True, timeout=timeout, env=FIXED_ENV,
        )
    except subprocess.TimeoutExpired:
        return None, "search_timeout", {}
    except OSError as exc:
        return None, "search_error", _error_detail(exc, root)
    stdout = (proc.stdout or b"").decode("utf-8", errors="replace")
    stderr = (proc.stderr or b"").decode("utf-8", errors="replace")
    if proc.returncode >= 2:
        return None, "search_error", _error_detail(stderr.strip(), root)
    # Split on LF only. str.splitlines() also breaks on NEL/U+2028/VT/CR and
    # fabricates a second hit when those appear inside match text (rg separates
    # records with \n alone; --text makes them reachable in binary content).
    total, hits = _count_from_vimgrep(stdout.split("\n"), unit, root)
    # exit 1 is "no match"; keep the code so callers that branch on presence
    # (symbol_*) still see the same shape as before.
    return proc.returncode, total, hits


def _scope_ok(assertion, root, key):
    """Resolve a scope/path field, or return the verdict that refuses it."""
    value = assertion.get(key)
    if value is None or not isinstance(value, str) or not value:
        # Name the field and the type. This refusal used to carry an empty
        # detail, and a seat that sent `path` (which text_at takes) instead
        # of `scope` got a verdict that named neither what was wanted nor
        # which type wanted it: 50 of 53 malformed rows in the 2026-08-10
        # panel (d-ah-20260812-002).
        return None, ("malformed:missing_field_for_type",
                      {"field": key, "type": assertion.get("type")})
    target = resolve_in_root(root, value)
    if target is None:
        return None, ("unverifiable:out_of_scope", {key: value})
    # resolve_in_root allows a name that is not on disk (text_at depends on
    # that so it can charge the seat). A missing scope is the same charge:
    # the seat named a path that is not there. Do not hand that to rg -- an
    # exit-2 from a missing path was being billed to the environment.
    # os.path.exists reports EACCES as absence; stat and split on errno so a
    # real but unreadable path is charged to the environment, not the seat.
    try:
        os.stat(target)
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR):
            return None, ("refuted",
                          {"reason": f"{key} not found", key: value})
        return None, ("unverifiable:unreadable", _error_detail(exc, root))
    # A single regular file over the budget is unverifiable, same as text_at.
    # The walk below only covers directories; without this check a 10 MiB
    # file scope goes straight to rg and can return held.
    if os.path.isfile(target):
        try:
            size = os.path.getsize(target)
        except OSError as exc:
            return None, ("unverifiable:unreadable", _error_detail(exc, root))
        if size > MAX_FILE_BYTES:
            return None, ("unverifiable:file_too_large", {"bytes": size})
    if os.path.isdir(target):
        count = 0
        for _dirpath, _dirnames, filenames in os.walk(target):
            count += len(filenames)
            if count > MAX_SCOPE_FILES:
                return None, ("unverifiable:scope_too_large", {"files": count})
    return target, None


def _match_mode(assertion):
    """Return (word, refusal). refusal is the verdict that refuses `match`."""
    mode = assertion.get("match")
    if mode is None:
        return MATCH_MODES[DEFAULT_MATCH], None
    # match may be any JSON value; an unhashable one would crash the lookup,
    # same idiom as the relation and unit guards.
    try:
        word = MATCH_MODES[mode]
    except (KeyError, TypeError):
        return None, ("malformed:bad_match", {"match": mode})
    return word, None


def _verify_symbol(assertion, root):
    symbol = assertion.get("symbol")
    if not isinstance(symbol, str) or not symbol:
        return "malformed:missing_field_for_type", {}
    if len(symbol) < SYMBOL_MIN:
        return "malformed:symbol_too_short", {"symbol": symbol}
    word, refusal = _match_mode(assertion)
    if refusal is not None:
        return refusal
    target, refusal = _scope_ok(assertion, root, "scope")
    if refusal is not None:
        return refusal
    code, result, third = _run_rg(symbol, target, word, "matches", root)
    # None is not 0. A search that could not run is not "zero hits"; reading
    # it as absent would hold every symbol_absent whose environment failed.
    if code is None:
        return f"unverifiable:{result}", third or {}
    hits = third or []
    present = code == 0
    want_present = assertion["type"] == "symbol_present"
    detail = {"match_count": result, "hits": hits[:3], "symbol": symbol}
    return ("held" if present == want_present else "refuted"), detail


def _verify_count_relation(assertion, root):
    pattern = assertion.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        return "malformed:missing_field_for_type", {}
    relation = assertion.get("relation")
    # relation may be any JSON value. A list or dict is unhashable and would
    # crash `not in`; same idiom as verify_one's _HANDLERS.get guard.
    try:
        known_relation = relation in RELATIONS
    except TypeError:
        known_relation = False
    if not known_relation:
        return "malformed:bad_relation", {"relation": relation}
    value = assertion.get("value")
    if isinstance(value, bool) or not isinstance(value, int):
        return "malformed:missing_field_for_type", {}
    # Absent or null unit falls back to the default. A present empty string
    # (or any non-key) must not: `or DEFAULT_UNIT` would collapse them and
    # silently accept a seat that sent a unit and got it wrong.
    unit = assertion.get("unit")
    if unit is None:
        unit = DEFAULT_UNIT
    # unit likewise: Task 4's payload floor does not validate assertion
    # contents, so an unhashable unit is an expected arrival.
    try:
        known_unit = unit in COUNT_UNITS
    except TypeError:
        known_unit = False
    if not known_unit:
        return "malformed:bad_unit", {"unit": unit}
    word, refusal = _match_mode(assertion)
    if refusal is not None:
        return refusal
    if assertion.get("match") is None and _looks_like_regex(pattern):
        return "malformed:pattern_looks_like_regex", {
            "pattern": pattern[:200],
            "hint": "every search is --fixed-strings; state match to mean it "
                    "literally",
        }
    target, refusal = _scope_ok(assertion, root, "scope")
    if refusal is not None:
        return refusal
    code, result, third = _run_rg(pattern, target, word, unit, root)
    if code is None:
        return f"unverifiable:{result}", third or {}
    hits = third or []
    # exit 1 is "no match". _run_rg already totals empty output to zero; this
    # keeps the exit-1 path explicit so a future change to the total cannot
    # re-brand "no match" as an error.
    count = 0 if code == 1 else result
    # match_count is the spec's key for every type (sample verdict §2.4); the
    # unit and relation stay so the refuted section can name what failed.
    detail = {"match_count": count, "hits": hits[:3],
              "relation": relation, "value": value, "unit": unit}
    return ("held" if RELATIONS[relation](count, value) else "refuted"), detail


# The commands a seat may name. python3 and node are deliberately absent: they
# write files without a shell (open(p, "w") needs no pipeline), so keeping
# them here while section 2.4 promises "does not change the tree" would make
# that promise false. A run that needs them adds them explicitly and the
# ledger records verifier_tree_guarantee: allowlist_only.
DEFAULT_ALLOWLIST = ("rg", "git", "ls", "cat")

# git is the one allow-listed binary that can also destroy a tree, so it is
# allow-listed at the subcommand. "worktree" is listed with its subcommand
# because `git worktree list` reads and `git worktree add` does not.
GIT_READONLY = frozenset({
    "status", "log", "show", "diff", "rev-parse", "ls-files", "grep",
})
GIT_READONLY_PAIRS = frozenset({("worktree", "list")})

# Flags a seat may pass. Positive per program, because a deny-list of the
# dangerous ones is a list of the ones we thought of: `rg --pre` runs an
# arbitrary program per file and `git diff --output` writes a file, and both
# sat inside an allow-list built to keep exactly those two things out.
# Fail closed. A legitimate flag that is missing here is refused, and a run
# that needs it adds it explicitly -- the same stance DEFAULT_ALLOWLIST
# already takes toward python3 and node.
COMMAND_FLAGS = {
    "rg": frozenset({
        "--", "-i", "--ignore-case", "-s", "--case-sensitive",
        "-S", "--smart-case", "-w", "--word-regexp",
        "-F", "--fixed-strings", "-c", "--count", "--count-matches",
        "-l", "--files-with-matches", "-n", "--line-number",
        "-N", "--no-line-number", "--no-heading", "--heading",
        "-a", "--text", "--color", "-v", "--invert-match",
        "-e", "--regexp", "-m", "--max-count", "--hidden",
    }),
    "git": frozenset({
        "--", "--porcelain", "--short", "--oneline", "--stat", "--numstat",
        "--shortstat", "--name-only", "--name-status", "--cached", "--staged",
        "-p", "--patch", "--no-patch", "--abbrev-ref", "--verify",
        "--pretty", "--format", "--max-count", "-n",
        # grep: exact-string-at-revision and the ordinary read-only shape.
        # Not admitted: -O / --open-files-in-pager, which runs an external
        # pager, and --textconv, which runs a configured filter program.
        # Both turn a read into an execution.
        "-F", "--fixed-strings", "-l", "--files-with-matches", "-e",
        "-i", "--ignore-case", "-w", "--word-regexp", "-v", "--invert-match",
        "-E", "--extended-regexp", "-G", "--basic-regexp", "-P", "--perl-regexp",
        "-a", "--text", "-I", "-L", "--files-without-match", "-c", "--count",
        "-h", "-H", "--full-name", "-z", "--null", "-o", "--only-matching",
        "--heading", "--break", "--column", "-q", "--quiet", "--all-match",
        "--color", "--no-color", "--show-function", "-W", "--function-context",
        "-A", "--after-context", "-B", "--before-context", "-C", "--context",
        "-m", "--untracked", "--no-index",
        "--exclude-standard", "--no-exclude-standard", "--recurse-submodules",
        "--max-depth", "-r", "--recursive", "--no-recursive",
        "--and", "--or", "--not", "--no-textconv",
    }),
    "ls": frozenset({"--", "-a", "-l", "-1", "-R", "-t", "-r", "-h", "-la", "-al"}),
    "cat": frozenset({"--", "-n", "-b", "-s", "-e", "-t"}),
}

# Only execute and repro may run anything (catalogue: both carry `shell`).
COMMAND_SEATS = frozenset({"execute", "repro"})

# url_resolves is for the seats whose only tool is `web`. A seat that can read
# the tree could write what it read into a URL and have the verifier carry it
# out of the sandbox after the seat has finished, so `primary` (read, web) is
# refused on purpose even though it also cites the outside world.
URL_SEATS = frozenset({"external", "outside"})
URL_SCHEMES = ("http", "https")
_URL_USER_AGENT = "seats-verify/1 (+url_resolves)"

STREAMS = ("stdout", "stderr", "combined")

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text):
    return _ANSI.sub("", text or "")


def command_permitted(argv, allowlist):
    """Return None if argv may run, else the malformed reason.

    Reason strings are returned rather than raised so the caller can put them
    straight in a verdict: a refused command is a ledger row, not an incident.
    """
    if not isinstance(argv, list) or not argv:
        return "malformed:missing_field_for_type"
    if not all(isinstance(part, str) for part in argv):
        return "malformed:missing_field_for_type"
    # An argv part with an embedded NUL raises ValueError inside Popen; refuse
    # it here so the row is malformed rather than an escaping exception.
    if any("\x00" in part for part in argv):
        return "malformed:missing_field_for_type"
    program = os.path.basename(argv[0])
    if program != argv[0] or program not in allowlist:
        return "malformed:command_not_allowed"
    if program == "git":
        if len(argv) < 2:
            return "malformed:command_not_allowed"
        if argv[1] in GIT_READONLY:
            pass
        elif len(argv) >= 3 and (argv[1], argv[2]) in GIT_READONLY_PAIRS:
            pass
        else:
            return "malformed:command_not_allowed"
    # Every flag (arg starting with '-') must be in COMMAND_FLAGS[program].
    # Name is the text before the first '=' so --max-count=1 matches
    # --max-count while --output=pwned does not slip past a bare --output
    # check that never existed. Operands (no leading '-') are left alone.
    # Missing table entry means zero permitted flags (fail closed), not "no
    # policy". An extended allow-list still needs an explicit COMMAND_FLAGS
    # entry before any flag may pass.
    flags = COMMAND_FLAGS.get(program, frozenset())
    for part in argv[1:]:
        if part.startswith("-"):
            name = part.split("=", 1)[0]
            if name not in flags:
                return "malformed:command_not_allowed"
    return None


# rg flags whose next argument is a value, not an operand. -e/--regexp carry
# the pattern; -m/--max-count/--color take a bound or colour mode.
_RG_VALUE_FLAGS = frozenset({
    "-e", "--regexp", "-m", "--max-count", "--color",
})
_RG_PATTERN_FLAGS = frozenset({"-e", "--regexp"})


def _rg_path_operands(argv):
    """Return the path operands of an rg argv (everything except the pattern).

    Walks argv once and classifies every token as flag, flag-value, or
    operand. The pattern is taken from the first ``-e``/``--regexp`` that
    supplies one (separate value or ``=``-attached), or from the first
    operand position -- including empty-string operands. Flag values for
    ``-m``/``--max-count``/``--color`` are not operands.

    When the pattern position cannot be determined, every collected operand
    is treated as a path (confined, never exempted). Confining a pattern is
    a usability gap; exempting a path is the failure this guard exists to
    prevent.
    """
    i = 1
    pattern_from_flag = False
    operands = []
    while i < len(argv):
        part = argv[i]
        if not isinstance(part, str):
            # Unknown token shape: keep it as an operand so a path cannot hide.
            operands.append(part)
            i += 1
            continue
        if part == "--":
            i += 1
            while i < len(argv):
                # Keep empty strings: they occupy the pattern slot positionally.
                operands.append(argv[i])
                i += 1
            break
        if part.startswith("-"):
            name = part.split("=", 1)[0]
            has_attached = "=" in part
            if name in _RG_PATTERN_FLAGS:
                # Pattern supplied by flag: separate value or --regexp=PAT / -e=PAT.
                pattern_from_flag = True
                i += 1
                if not has_attached and i < len(argv):
                    i += 1  # consume pattern value (including "")
                continue
            if name in _RG_VALUE_FLAGS:
                i += 1
                if not has_attached and i < len(argv):
                    i += 1  # consume flag value (including "")
                continue
            # Plain flag (no value slot).
            i += 1
            continue
        # Operand -- including empty string, which occupies a pattern slot.
        operands.append(part)
        i += 1
    if pattern_from_flag:
        # Every operand is a PATH; the pattern came from a flag.
        return [o for o in operands if isinstance(o, str)]
    if not operands:
        return []
    # First operand is PATTERN (including ""); the rest are PATHs.
    return [o for o in operands[1:] if isinstance(o, str)]


def _command_path_escape(argv, root):
    """Return a detail dict if any path operand escapes root, else None.

    Non-flag operands after the program (and after git's subcommand) are
    treated as potential paths. resolve_in_root refuses absolute paths and
    anything that walks out via ``..`` or a symlink -- the same rule the
    other four assertion types already apply. For ``rg``, the search pattern
    is not a path: in ``rg [flags] -- PATTERN PATH...`` only PATH is
    confined; PATTERN may look absolute or contain ``..`` and still run. Non-
    path tokens for other programs (``HEAD``) resolve as names under root and
    stay inside. An escape is unverifiable:out_of_scope, not a kill: the seat
    named a path the verifier will not open, which is an environment boundary,
    not a false claim about the tree.
    """
    if not isinstance(argv, list) or not argv:
        return None
    start = 1
    program = os.path.basename(argv[0]) if argv else ""
    if program == "git" and len(argv) >= 2 and not argv[1].startswith("-"):
        start = 2
        if (len(argv) >= 3
                and not argv[1].startswith("-")
                and not argv[2].startswith("-")
                and (argv[1], argv[2]) in GIT_READONLY_PAIRS):
            start = 3
    if program == "rg":
        path_parts = _rg_path_operands(argv)
    else:
        path_parts = []
        for part in argv[start:]:
            if not isinstance(part, str) or not part or part.startswith("-"):
                continue
            path_parts.append(part)
    for part in path_parts:
        # Absolute paths are always out of scope HERE, whatever
        # resolve_in_root makes of them: this isabs test is the guard, not a
        # restatement of one. resolve_in_root judges an absolute path by where
        # it lands, so `cat /Users/.../.aws/credentials` would resolve for a
        # root that happens to enclose it; a command seat does not get to name
        # one at all. Relative names go through the same realpath join.
        if os.path.isabs(part) or resolve_in_root(root, part) is None:
            return {"argv": argv, "path": part}
    return None


def _verify_command_result(assertion, root, allowlist=None, seat_id=None,
                           sandboxed=True):
    # seat_id may be any value a caller hands us: a catalogue id, an instance
    # id (`execute#0`), or an unhashable. An unhashable one must not take the
    # pass down with TypeError out of the frozenset membership test. Catalogue
    # membership is on the base id.
    try:
        catalogue_id = (
            base_seat_id(seat_id) if isinstance(seat_id, str) else seat_id
        )
        seat_ok = catalogue_id in COMMAND_SEATS
    except TypeError:
        seat_ok = False
    if not seat_ok:
        return "malformed:command_not_permitted_for_seat", {"seat": seat_id}
    # Only None falls back. An explicit empty allow-list means permit nothing;
    # `allowlist or DEFAULT` would fail open and hand the default four back.
    if allowlist is None:
        allowlist = DEFAULT_ALLOWLIST
    argv = assertion.get("argv")
    refusal = command_permitted(argv, allowlist)
    if refusal is not None:
        return refusal, {"argv": argv if isinstance(argv, list) else None}
    if not sandboxed:
        # Refusing to run is the honest answer. Running anyway and calling it
        # verified is the failure this branch exists to prevent.
        return "unverifiable:no_sandbox", {"argv": argv}

    expect_exit = assertion.get("expect_exit")
    contains = assertion.get("expect_contains")
    # Absent or null defaults to combined. A present falsy value ("" / [] / {})
    # must not: `or "combined"` would collapse them and skip bad_stream.
    stream = assertion.get("expect_stream")
    if stream is None:
        stream = "combined"
    if expect_exit is None and contains is None:
        return "malformed:no_expectation", {}
    # expect_exit: True == 1 in Python, so a bool must not be an exit code.
    # Same shape as the count_relation value on this branch.
    if expect_exit is not None and (
            isinstance(expect_exit, bool) or not isinstance(expect_exit, int)):
        return "malformed:missing_field_for_type", {"expect_exit": expect_exit}
    # expect_contains: any non-string raises from `in text`; empty / whitespace
    # is a free held (`"" in text` is always true). Present-but-empty is
    # malformed; absent or null keeps meaning "no containment expectation".
    if contains is not None and (
            not isinstance(contains, str) or not contains.strip()):
        return "malformed:missing_field_for_type", {
            "expect_contains": contains}
    try:
        known_stream = stream in STREAMS
    except TypeError:
        known_stream = False
    if not known_stream:
        return "malformed:bad_stream", {"stream": stream}

    # Operands that name filesystem paths must stay inside the verification
    # root -- the same boundary text_at / symbol_* / count_relation use via
    # resolve_in_root. Without this, `cat /Users/.../.aws/credentials` is a
    # one-bit oracle over any file the operator can read, run after the seat
    # has finished, outside whatever sandbox the seat had.
    escape = _command_path_escape(argv, root)
    if escape is not None:
        return "unverifiable:out_of_scope", escape

    try:
        # Capture bytes, then decode ourselves — same contract as _run_rg.
        # text=True applies universal newlines (bare CR -> LF) as a side
        # effect of capture; the deliberate CRLF normalisation below would
        # then be dead, and expect_contains would match text the verifier
        # silently edited. bytes.decode keeps bare CR intact; only the
        # explicit .replace turns CRLF into LF.
        proc = subprocess.run(
            argv, capture_output=True,
            timeout=PER_COMMAND_S, cwd=root, env=FIXED_ENV,
        )
    except subprocess.TimeoutExpired:
        return "unverifiable:command_timeout", {"argv": argv}
    except OSError as exc:
        return "unverifiable:command_error", _error_detail(exc, root)
    except ValueError:
        # Shared reason string with the pre-run missing_field_for_type
        # refusals (bad expect_exit / expect_contains). It sits in
        # _COMMAND_NOT_SPENT, so this post-run spelling is not charged for a
        # command that did start. That is a known inaccuracy, accepted because
        # command_permitted already refuses the argv shapes that raise
        # ValueError inside Popen (embedded NUL, non-string parts), so this
        # branch is effectively unreachable; inventing a new reason string
        # would spend a Task-9 ledger group on a path nobody can reach.
        return "malformed:missing_field_for_type", {"argv": argv}

    if stream == "stdout":
        raw = proc.stdout or b""
    elif stream == "stderr":
        raw = proc.stderr or b""
    else:
        raw = (proc.stdout or b"") + (proc.stderr or b"")
    text = raw.decode("utf-8", errors="replace")
    text = strip_ansi(text).replace("\r\n", "\n")

    # Measure UTF-8 bytes so the cap and the detail field named "bytes" agree
    # with on-disk size. errors=replace because the decode already replaced
    # undecodable bytes; a lone surrogate must not raise and turn a size
    # check into an escape.
    nbytes = len(text.encode("utf-8", "replace"))
    if nbytes > MAX_OUTPUT_BYTES:
        # Refuse rather than hold/refute with a multi-megabyte detail payload.
        # Bounded reason; size lives in detail, not the verdict string.
        return "unverifiable:output_too_large", {
            "bytes": nbytes, "stream": stream, "exit": proc.returncode,
        }

    detail = {"exit": proc.returncode, "stream": stream,
              "bytes": nbytes}
    if expect_exit is not None and proc.returncode != expect_exit:
        return "refuted", detail
    if contains is not None and contains not in text:
        detail["reason"] = "expected text not in stream"
        return "refuted", detail
    return "held", detail


class _FetchError(Exception):
    """A fetch that never produced a status: DNS, refused, TLS, reset."""


def _host_is_public(host):
    """False for loopback, link-local, private and site-local names.

    Only the literal host is judged; no DNS lookup is made here, so a public
    name that resolves privately is not caught. The verdict a seat gets back
    is held/refuted and nothing else, so what this closes is the verifier
    being pointed at a local service, not an information channel.
    """
    if not host:
        return False
    name = host.lower().rstrip(".")
    if name in ("localhost",) or name.endswith(
            (".localhost", ".local", ".internal", ".home", ".lan")):
        return False
    try:
        addr = ipaddress.ip_address(name.strip("[]"))
    except ValueError:
        return True
    return addr.is_global


class _PrivateRedirect(Exception):
    """A redirect whose next hop is not a public host."""

    def __init__(self, url):
        super().__init__(url)
        self.url = url


class _GuardedRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse a redirect whose next hop leaves the public internet.

    _host_is_public judges the URL the seat wrote, once, before the GET. A
    redirect is a second destination the seat did not write, and urlopen
    follows it without asking, so `http://public.example/r` answering 302 with
    `Location: http://127.0.0.1:8080/` reached a local service through a guard
    that had already passed. Refusing here stops the next request being made
    at all, rather than noticing afterwards from final_url.
    """

    max_redirections = URL_MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _host_is_public(urllib.parse.urlsplit(newurl).hostname):
            raise _PrivateRedirect(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_URL_OPENER = urllib.request.build_opener(_GuardedRedirectHandler)


def _url_needle_found(needle, text):
    """"literal", "whitespace", or None: how needle appears in text.

    Tried literally first, then with every run of whitespace on both sides
    collapsed to one space. A seat whose only tool is `web` can assert
    nothing but url_resolves, so the one form it has must not fail on a line
    break: measured 2026-10-01, the outside seat's first recorded run returned
    8 url_resolves and all 8 scored `refuted` -- "expected text not in body"
    -- because every needle carried the newline the seat's own output wrapped
    at, and all 8 matched once both sides were collapsed. text_at already
    refuses a multi-line needle as malformed:text_multiline rather than
    calling the seat a liar for it (d-ah-20260812-002: same shape, 59 of 60
    held when retried); that fix never reached the only type this seat can
    use. Collapsed rather than refused, because a quote from a rendered page
    wraps where the page wrapped and the seat cannot know where that was.
    """
    if needle in text:
        return "literal"
    if " ".join(needle.split()) in " ".join(text.split()):
        return "whitespace"
    return None


def _body_is_not_text(raw):
    """"pdf", "binary", or None: whether a needle can be decided against raw.

    A `text` needle is matched against the bytes the GET returned, and a PDF
    returns compressed streams, so a correct quote from a PDF cannot match and
    the seat was scored `refuted` for quoting one. Measured 2026-10-01, the
    external seat's first recorded run: 9 of its 16 url_resolves scored
    refuted, and 6 of those 9 named a PDF (NIST.IR.8503, the IIA standards,
    testingstandards.net, cs.umd.edu/~mvz). Extracting PDF text would be a new
    dependency and a new decision; saying the assertion is undecidable here
    costs nothing and stops charging it to the seat.
    """
    if raw[:5] == b"%PDF-":
        return "pdf"
    # A compressed or otherwise binary body: NUL never appears in text a seat
    # could have quoted, and a sample is enough -- the whole body may be 8MB.
    if b"\x00" in raw[:8192]:
        return "binary"
    return None


def _http_fetch(url, timeout=PER_URL_S):
    """GET url, following redirects. Return (status, final_url, text).

    A 4xx/5xx is a status, not an error: it is the answer the seat's claim
    is judged against. Only a fetch that produced no status raises.
    """
    req = urllib.request.Request(url, headers={"User-Agent": _URL_USER_AGENT})
    try:
        with _URL_OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_OUTPUT_BYTES + 1)
            return resp.status, resp.geturl(), raw
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read(MAX_OUTPUT_BYTES + 1)
        except Exception:  # noqa: BLE001 -- body of an error page is optional
            raw = b""
        return exc.code, exc.geturl() or url, raw
    except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise TimeoutError(str(reason)) from exc
        raise _FetchError(str(reason)[:200]) from exc
    except OSError as exc:
        raise _FetchError(str(exc)[:200]) from exc


def _verify_url_resolves(assertion, root, seat_id=None, fetcher=None):
    try:
        catalogue_id = (
            base_seat_id(seat_id) if isinstance(seat_id, str) else seat_id
        )
        seat_ok = catalogue_id in URL_SEATS
    except TypeError:
        seat_ok = False
    if not seat_ok:
        return "malformed:url_not_permitted_for_seat", {"seat": seat_id}

    url = assertion.get("url")
    if not isinstance(url, str) or not url.strip():
        return "malformed:missing_field_for_type", {"url": url}
    url = url.strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in URL_SCHEMES or not parts.hostname:
        return "malformed:missing_field_for_type", {"url": url}

    expect_status = assertion.get("expect_status")
    if expect_status is not None and (
            isinstance(expect_status, bool)
            or not isinstance(expect_status, int)
            or not 100 <= expect_status <= 599):
        return "malformed:missing_field_for_type", {
            "expect_status": expect_status}
    needle = assertion.get("text")
    if needle is not None and (
            not isinstance(needle, str) or not needle.strip()):
        return "malformed:missing_field_for_type", {"text": needle}

    if not _host_is_public(parts.hostname):
        return "unverifiable:out_of_scope", {"url": url,
                                             "host": parts.hostname}

    fetch = fetcher or _http_fetch
    try:
        status, final_url, raw = fetch(url, PER_URL_S)
    except _PrivateRedirect as exc:
        # Same verdict as a private host written into the assertion: the
        # destination is outside what this verifier reaches, and the seat is
        # not accused of anything for a redirect it did not write.
        return "unverifiable:out_of_scope", {
            "url": url, "redirect_to": exc.url, "reason": "private redirect"}
    except TimeoutError:
        return "unverifiable:url_timeout", {"url": url}
    except _FetchError as exc:
        detail = _error_detail(str(exc), root)
        detail["url"] = url
        return "unverifiable:network_error", detail

    if len(raw) > MAX_OUTPUT_BYTES:
        return "unverifiable:output_too_large", {
            "url": url, "status": status, "bytes": len(raw)}
    text = raw.decode("utf-8", errors="replace")
    detail = {"url": url, "status": status, "final_url": final_url,
              "bytes": len(raw)}
    if expect_status is None:
        status_ok = 200 <= status < 300
        detail["expected"] = "2xx"
    else:
        status_ok = status == expect_status
        detail["expected"] = expect_status
    if not status_ok:
        # A denial is the verifier being refused, not the seat being wrong, so
        # long as the seat did not name the status itself: one that passed
        # expect_status is asserting it and is judged on it, and one that gave
        # no needle asserted only that the URL resolves. Measured 2026-10-01:
        # the external seat's AS1105 assertion scored `refuted: status 403`,
        # the same URL returned 200 with the needle present minutes later, and
        # the outside seat quoted that same source successfully through a
        # browser in the same wave.
        if (needle is not None and expect_status is None
                and status in (401, 403, 407, 429)):
            detail["reason"] = "access denied to the verifier"
            return "unverifiable:url_access_denied", detail
        detail["reason"] = f"status {status}"
        return "refuted", detail
    if needle is not None:
        shape = _body_is_not_text(raw)
        if shape is not None:
            detail["reason"] = "body is not text"
            detail["body"] = shape
            return "unverifiable:url_body_not_text", detail
        how = _url_needle_found(needle, text)
        if how is None:
            detail["reason"] = "expected text not in body"
            return "refuted", detail
        detail["needle_match"] = how
    return "held", detail


_HANDLERS = {
    "text_at": _verify_text_at,
    "symbol_present": _verify_symbol,
    "symbol_absent": _verify_symbol,
    "count_relation": _verify_count_relation,
    "command_result": _verify_command_result,
    "url_resolves": _verify_url_resolves,
}

# Live vocabulary is _HANDLERS. Derive TYPES from it so a seventh handler cannot
# leave a stale constant silently wrong for anyone reading it as the list.
TYPES = tuple(_HANDLERS)


def verify_one(assertion, root, allowlist=None, seat_id=None, sandboxed=True,
               fetcher=None):
    """Return the Verdict for one assertion against root.

    seat_id is the catalogue id of the seat that produced the assertion, and
    only command_result and url_resolves read it. fetcher is url_resolves'
    GET, injectable so a test never touches the network; None means the
    real one. Passing it here rather than checking in the
    caller is deliberate: a permission check the caller owns is a check the
    next caller forgets, and the next caller is the ledger.

    A root that is not a non-empty str is unverifiable:root_unresolved (root
    recorded as "", checked_at_rev "unknown") before git_rev or any handler
    runs. A pathlib.Path used to raise TypeError out of _scrub_root_from_text
    on the rg-error path, which hid the fault until a search failed.
    """
    if not isinstance(root, str) or not root:
        return Verdict(
            verdict="unverifiable:root_unresolved",
            root="",
            checked_at_rev="unknown",
            detail={"root": repr(root)},
        )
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
    if handler is _verify_command_result:
        name, detail = handler(assertion, root, allowlist=allowlist,
                               seat_id=seat_id, sandboxed=sandboxed)
    elif handler is _verify_url_resolves:
        name, detail = handler(assertion, root, seat_id=seat_id,
                               fetcher=fetcher)
    else:
        name, detail = handler(assertion, root)
    return done(name, detail)


# Verdicts from _verify_command_result that are returned before subprocess.run
# is reached. They must not spend MAX_COMMANDS_PER_RUN: a seat that only emits
# refusals would otherwise exhaust the budget without running anything.
_COMMAND_NOT_SPENT = frozenset({
    "malformed:command_not_allowed",
    "malformed:command_not_permitted_for_seat",
    "malformed:no_expectation",
    "malformed:missing_field_for_type",
    "malformed:bad_stream",
    "unverifiable:no_sandbox",
    "unverifiable:out_of_scope",
})

# Same rule for url_resolves: a refusal before the GET does not spend
# MAX_URLS_PER_RUN.
_URL_NOT_SPENT = frozenset({
    "malformed:url_not_permitted_for_seat",
    "malformed:missing_field_for_type",
    "unverifiable:out_of_scope",
})


def _downgrade_for_moved_tree(verdict):
    """refuted -> unverifiable:tree_moved. Everything else is untouched.

    One-sided on purpose. refuted is the only kill, and a file that moved
    between the seat's read and this pass makes text_at's file-not-found and
    line-past-end branches fire for something the seat did not do. Section 2.5
    exists to keep the seat's fault and the environment's fault in different
    buckets, and this path is where they would mix. Losing a real kill is the
    cheaper error.
    """
    if verdict.verdict != "refuted":
        return verdict
    detail = dict(verdict.detail)
    detail["would_have_been"] = "refuted"
    return Verdict(verdict="unverifiable:tree_moved", root=verdict.root,
                   checked_at_rev=verdict.checked_at_rev, detail=detail,
                   ms=verdict.ms)


# The field a file-scoped assertion names its path in. command_result and
# url_resolves are absent on purpose: neither claims anything about the tree,
# so neither can vouch for a root or be excused by one.
PATH_FIELD_BY_TYPE = {
    "text_at": "path",
    "symbol_present": "scope",
    "symbol_absent": "scope",
    "count_relation": "scope",
}


def path_claim(assertion):
    """The path a file-scoped assertion names, or None if it names none."""
    if not isinstance(assertion, dict):
        return None
    try:
        field_name = PATH_FIELD_BY_TYPE.get(assertion.get("type"))
    except TypeError:
        return None
    if field_name is None:
        return None
    value = assertion.get(field_name)
    return value if isinstance(value, str) and value else None


def _downgrade_for_unusable_root(verdict, missing, asserted):
    """refuted -> unverifiable:file_missing, for a root nothing resolved in."""
    detail = dict(verdict.detail)
    detail["would_have_been"] = "refuted"
    detail["paths_missing"] = missing
    detail["paths_asserted"] = asserted
    return Verdict(verdict="unverifiable:file_missing", root=verdict.root,
                   checked_at_rev=verdict.checked_at_rev, detail=detail,
                   ms=verdict.ms)


def _downgrade_unusable_roots(out, path_claims):
    """Withhold the kill on a missing path when NOTHING resolved in that root.

    `refuted: file not found` is the right verdict for a seat that invented a
    citation and the wrong one for a run pointed at the wrong directory, and
    the two are indistinguishable one assertion at a time. They separate at
    the root: a root where some other path did resolve is a working root, so a
    path missing from it is the seat's error; a root where not one asserted
    path resolved is not a root anybody could have answered from.

    Measured 2026-10-02 over every ledger under `~/.claude/seats-rounds`,
    n=421 rounds and n=3633 scored rows: `file not found` was recorded n=84
    times, all of them in the nine rounds of one loop, and in every one of
    those rounds the count of paths that did resolve was 0. The only other
    verdict those rounds produced was `malformed:text_multiline`, which is
    decided before any file is opened. Not one of the 84 was a seat asserting
    something false -- the run root was a subdirectory of the repository the
    briefs were written against (d-ah-20261002-123142, d-ah-20261003-083729).
    Against the same
    record the rule costs nothing: n=192 of the 421 rounds resolved at least
    one path, so the kill stays available in every round that has ever shown
    it could look.

    The judgment it does NOT make is the one assertion standing alone. A
    round whose only file-scoped claim names a missing path has no evidence
    either way, and this calls that `unverifiable` rather than guess. n=29
    rounds in the record carry exactly one file-scoped row; exactly one of
    them is a missing path, round 9 of that same loop, where withholding the
    kill is right. A seat that fabricates its only citation is charged
    nothing, and that is the price of not charging a bad root to the panel.

    Deliberately after the moved-tree pass, not before: a tree that changed
    under the verifier is the more specific environment fact, and a row
    already downgraded to tree_moved is no longer `refuted` and is left alone.
    """
    asserted = {}
    resolved = {}
    missing_keys = {}
    for key, root, value in path_claims:
        root_key = os.path.abspath(root)
        asserted[root_key] = asserted.get(root_key, 0) + 1
        target = resolve_in_root(root, value)
        if target is not None and os.path.exists(target):
            resolved[root_key] = resolved.get(root_key, 0) + 1
        elif out.get(key) is not None and out[key].verdict == "refuted":
            missing_keys.setdefault(root_key, []).append(key)
    for root_key, keys in missing_keys.items():
        if resolved.get(root_key):
            continue
        for key in keys:
            out[key] = _downgrade_for_unusable_root(
                out[key], len(keys), asserted.get(root_key, 0))
    return out


def run_verification(seat_rows, root_for, dispatch_revs, allowlist=None,
                     sandboxed=True, fetcher=None):
    """Verify every finding of every landed seat. Returns {(seat, i): Verdict}.

    root_for maps a seat id to the tree its assertions are about. Inspection
    seats get the run root; a writing seat gets its own worktree, because
    plan.py already required one and verifying its claims against the main
    tree would check the wrong tree entirely.

    dispatch_revs maps each verification root (absolute path) to the git_rev
    captured at dispatch time for THAT root -- before the seats ran. Comparing
    every seat against one run-root rev is wrong twice: a mid-run edit is
    invisible when the rev is read after the seats finish, and a writing
    seat's worktree never equals the run root once the seat has written, so
    every refuted it earned becomes tree_moved. Per-root, pre-run is the
    contract.

    A seat whose root is absent from the mapping cannot be judged for tree
    movement. Every finding of that seat is unverifiable:dispatch_rev_missing
    -- an explicit environment verdict, not a silent moved=True or moved=False.

    A hole contributes nothing: it has no payload, and inventing empty
    verdicts for it would make a seat that never ran look like a seat that
    asserted nothing.

    Budgets are charged in findings order so the set that gets dropped is a
    function of the run, not of which thread finished first. What was dropped
    is never silent -- every dropped assertion gets its own
    unverifiable:budget_exceeded row.
    """
    # One pass, one rev. A process that outlives a pass must not reuse the
    # previous pass's cached revs (see git_rev docstring).
    git_rev.cache_clear()

    if not isinstance(dispatch_revs, dict):
        raise TypeError(
            f"dispatch_revs must be a dict of root -> rev, "
            f"got {type(dispatch_revs).__name__}"
        )
    # Lookup by abspath so a root_for that returns a relative path and a
    # mapping keyed by the absolute form still meet.
    revs_by_root = {os.path.abspath(k): v for k, v in dispatch_revs.items()}

    out = {}
    commands_used = 0
    urls_used = 0
    # (key, root, path) per file-scoped assertion, for the unusable-root pass
    # below. Collected rather than re-walked: root_for may raise, and calling
    # it twice for one seat could answer differently the second time.
    path_claims = []
    run_started = time.monotonic()

    for row in seat_rows:
        if not row.get("ok"):
            continue
        payload = row.get("payload") or {}
        findings = payload.get("findings")
        if not isinstance(findings, list):
            continue
        seat_id = row.get("seat")

        # Contain a root_for fault to this seat's findings. Raising here would
        # take the whole run down for one bad seat mapping.
        root_error = None
        try:
            root = root_for(seat_id)
        except Exception as exc:  # noqa: BLE001 -- containment boundary
            root = None
            root_error = str(exc)[:200]
        if root_error is not None or not isinstance(root, str) or not root:
            # No trusted root here: root_for failed, so _error_detail has
            # nothing to scrub against. Leave the message unscrubbed rather
            # than invent a root or drop the fault text.
            detail = {"error": root_error} if root_error else {
                "root": root if not isinstance(root, str) else repr(root),
            }
            for index, _finding in enumerate(findings):
                out[(seat_id, index)] = Verdict(
                    verdict="unverifiable:root_unresolved",
                    root=root if isinstance(root, str) else "",
                    checked_at_rev="unknown",
                    detail=detail,
                )
            continue

        # Capture once per seat: moved and budget rows share the same rev.
        rev = git_rev(root)
        root_key = os.path.abspath(root)
        if root_key not in revs_by_root:
            # Explicit: missing is not "assume moved" and not "assume still".
            for index, _finding in enumerate(findings):
                out[(seat_id, index)] = Verdict(
                    verdict="unverifiable:dispatch_rev_missing",
                    root=root,
                    checked_at_rev=rev,
                    detail={"root": root},
                )
            continue
        moved = revs_by_root[root_key] != rev
        seat_started = time.monotonic()

        for index, finding in enumerate(findings):
            key = (seat_id, index)
            assertion = (finding or {}).get("assertion")
            is_command = (isinstance(assertion, dict)
                          and assertion.get("type") == "command_result")
            is_url = (isinstance(assertion, dict)
                      and assertion.get("type") == "url_resolves")

            over_run = time.monotonic() - run_started > PER_RUN_S
            over_seat = time.monotonic() - seat_started > PER_SEAT_S
            over_commands = is_command and commands_used >= MAX_COMMANDS_PER_RUN
            over_urls = is_url and urls_used >= MAX_URLS_PER_RUN
            if over_run or over_seat or over_commands or over_urls:
                out[key] = Verdict(
                    verdict="unverifiable:budget_exceeded", root=root,
                    checked_at_rev=rev,
                    detail={"commands_used": commands_used,
                            "urls_used": urls_used,
                            "over": ("run" if over_run else
                                     "seat" if over_seat else
                                     "commands" if over_commands else "urls")},
                )
                continue

            # fetcher is passed only when set, so a caller that stubs
            # verify_one with the older signature keeps working.
            extra = {"fetcher": fetcher} if fetcher is not None else {}
            try:
                verdict = verify_one(assertion, root, allowlist=allowlist,
                                     seat_id=seat_id, sandboxed=sandboxed,
                                     **extra)
            except Exception as exc:  # noqa: BLE001 -- containment boundary
                verdict = Verdict(
                    verdict="unverifiable:verifier_error",
                    root=root,
                    checked_at_rev=rev,
                    detail=_error_detail(
                        f"{type(exc).__name__}: {exc}", root),
                )
            if is_command and verdict.verdict not in _COMMAND_NOT_SPENT:
                commands_used += 1
            if is_url and verdict.verdict not in _URL_NOT_SPENT:
                urls_used += 1
            out[key] = _downgrade_for_moved_tree(verdict) if moved else verdict
            claimed = path_claim(assertion)
            if claimed is not None:
                path_claims.append((key, root, claimed))
    return _downgrade_unusable_roots(out, path_claims)
