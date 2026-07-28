#!/usr/bin/env python3
"""Tier-1 evidence collection for the gh-seek deep screen (reference/screen.md).

This module never emits a verdict. MALICIOUS / SUSPECT / CLEAR is the
reading agent's call, made from this script's output plus a look at the
tree itself -- see screen.md's "What the agent still has to do" section.

Named screen.py (not inspect.py, its original name during development):
`inspect` is a stdlib module, and having a same-named file sitting in
this scripts/ directory shadowed it for every sibling script invoked from
here -- Python auto-prepends a script's own directory to sys.path[0], so
any of these scripts' subprocess runs (e.g. probe.py via argparse, which
lazily imports the real `inspect` through `_colorize`/`dataclasses` the
first time an ArgumentParser is constructed on Python 3.14) would resolve
`import inspect` to the wrong file and crash before writing output. A
per-file sys.modules workaround only protects the file carrying it, not
its siblings in the same directory, so the fix is the rename, not more
import-time patching.

Subcommands:
  fetch <owner/name> --dest <dir> [--ref <ref>]
      Downloads the repo tarball via GitHub's
      /repos/{owner}/{repo}/tarball[/{ref}] endpoint and extracts it
      READ-ONLY into --dest. Nothing fetched here is ever executed,
      imported, or installed -- see the safety invariants below.

  flags <dir> --out flags.json
      Walks an already-extracted tree and writes
      {"payload": [...], "lifecycle": [...], "hidden_exec": [...]}.
      Every list can be legitimately empty; an all-empty result is
      evidence too (a clean tier-1 pass), not an error.

Safety invariants (absolute):
  - Extraction is read-only evidence collection, full stop.
  - Extraction uses tarfile's filter="data" (stdlib, Python 3.12+,
    default in 3.14) AND an explicit pre-extraction containment check on
    every member (including symlink/hardlink targets) -- belt and
    suspenders, not either alone: filter="data" is relied on for the
    parts of the CVE-class attack surface it covers, and the manual
    check exists so a refusal produces OUR clear error text and so the
    guard is exercised and testable independent of the stdlib's own
    (correct, but less legible) FilterError subclasses.
  - Any member that would resolve outside the destination directory
    aborts extraction of the WHOLE tarball, not just that member.
  - Extraction is capped at MAX_MEMBERS members and MAX_EXTRACT_BYTES of
    uncompressed content. Tripping either cap refuses the extraction with
    a clear error -- a tarball that trips a cap is itself evidence worth
    flagging to the owner, not something to silently truncate and move
    past.
"""
import argparse
import codecs
import io
import json
import os
import re
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

# screen.py needs to `import ghapi` from its own directory regardless of
# how it is invoked (direct script run, or loaded by path from a test).
# This insert is scoped to making that one import work and never touches
# a stdlib name.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ghapi  # noqa: E402


MAX_MEMBERS = 20000
MAX_EXTRACT_BYTES = 200 * 1024 * 1024  # 200MB


class ExtractionCapExceeded(Exception):
    """A tarball tripped the member-count or total-size cap."""


class PathTraversalRefused(Exception):
    """A tarball member (or a symlink/hardlink target) would resolve
    outside the extraction destination."""


# ---------------------------------------------------------------------------
# fetch: tarball download + safe extraction
# ---------------------------------------------------------------------------

def _raw_get(url):
    """Fetch raw bytes with the same rate-limit courtesy as ghapi.get
    (one retry on 403/429 honoring Retry-After, hard failure after that)
    -- but returning the response body untouched. ghapi.get is NOT reused
    here because it runs every body through json.loads-or-utf8-decode,
    which would corrupt a binary gzip tarball on the utf-8 decode
    fallback; a tarball is exactly the case ghapi.get was never meant to
    carry."""
    tok = ghapi.token()
    for attempt in (1, 2):
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "gh-seek",
        })
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                if attempt == 1:
                    wait = int(e.headers.get("Retry-After") or 60)
                    time.sleep(min(wait, 120))
                    continue
                raise RuntimeError(
                    f"rate limit not recovered after one retry: "
                    f"{e.code} on {url}")
            body = e.read()
            raise RuntimeError(
                f"tarball fetch failed: {e.code} on {url}: "
                f"{body[:300]!r}")


def _is_contained(dest, member_name):
    """True if member_name, joined under dest, stays inside dest.
    Absolute paths (POSIX or a Windows drive letter) are refused
    outright before any join, because os.path.join silently discards
    the left side when the right side is absolute."""
    if member_name.startswith("/") or member_name.startswith("\\"):
        return False
    if len(member_name) >= 2 and member_name[1] == ":":
        return False
    normalized = os.path.normpath(os.path.join(str(dest), member_name))
    return normalized == str(dest) or normalized.startswith(str(dest) + os.sep)


def safe_extract(tar, dest):
    """Extract every member of an already-opened tarfile.TarFile into
    dest, read-only, refusing the WHOLE tarball if any member (or a
    symlink/hardlink target) would escape dest, or if the member count
    or total uncompressed size trips MAX_MEMBERS / MAX_EXTRACT_BYTES.
    Returns the number of members extracted."""
    dest = Path(dest).resolve()
    members = tar.getmembers()

    if len(members) > MAX_MEMBERS:
        raise ExtractionCapExceeded(
            f"{len(members)} members exceeds the cap of {MAX_MEMBERS} -- "
            "a tarball this large is itself evidence worth flagging")

    total = sum(m.size for m in members if m.isfile())
    if total > MAX_EXTRACT_BYTES:
        raise ExtractionCapExceeded(
            f"{total} uncompressed bytes exceeds the cap of "
            f"{MAX_EXTRACT_BYTES} -- a tarball this large is itself "
            "evidence worth flagging")

    for m in members:
        if not _is_contained(dest, m.name):
            raise PathTraversalRefused(
                f"member {m.name!r} would resolve outside the "
                "destination directory -- refusing the entire tarball")
        if (m.issym() or m.islnk()) and m.linkname:
            link_target = os.path.normpath(
                os.path.join(str(dest), os.path.dirname(m.name), m.linkname))
            if not (link_target == str(dest)
                    or link_target.startswith(str(dest) + os.sep)):
                raise PathTraversalRefused(
                    f"link member {m.name!r} -> {m.linkname!r} would "
                    "resolve outside the destination directory -- "
                    "refusing the entire tarball")

    tar.extractall(path=dest, members=members, filter="data")
    return len(members)


def cmd_fetch(args):
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)

    url_path = f"/repos/{args.full_name}/tarball"
    if args.ref:
        url_path += f"/{args.ref}"

    try:
        status, _headers, body = _raw_get(ghapi.API + url_path)
    except RuntimeError as e:
        sys.exit(str(e))

    if status != 200:
        sys.exit(f"tarball fetch failed: status {status} for {args.full_name}")

    try:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tar:
            n = safe_extract(tar, dest)
    except (ExtractionCapExceeded, PathTraversalRefused) as e:
        sys.exit(f"refusing to extract {args.full_name}: {e}")

    print(json.dumps({
        "full_name": args.full_name,
        "dest": str(dest),
        "members_extracted": n,
    }))


# ---------------------------------------------------------------------------
# flags: tier-1 evidence (payload / lifecycle / hidden_exec)
# ---------------------------------------------------------------------------

SUSPICIOUS_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bin", ".a", ".o", ".obj",
    ".class", ".jar", ".war", ".msi", ".deb", ".rpm", ".apk", ".wasm",
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar",
}

LIFECYCLE_SCRIPT_KEYS = {
    "preinstall", "install", "postinstall",
    "prepare", "preprepare", "postprepare",
    "prepublish", "prepublishOnly", "postpublish",
    "prepack", "postpack",
}

# Authoritative hidden-execution grep list -- must stay identical to the
# ```hidden-exec-patterns``` fence in reference/screen.md.
# _dev/tests/test_screen.py's sync test fails if the two drift apart.
# kind "literal": case-insensitive substring match.
# kind "curl_pipe_shell": curl/wget output piped into a shell on the same
#   line -- a regex, since "curl|sh" is shorthand for the pattern family,
#   not a literal 7-character string.
HIDDEN_EXEC_PATTERNS = [
    ("powershell -enc", "literal"),
    ("ExecutionPolicy Bypass", "literal"),
    ("curl|sh", "curl_pipe_shell"),
    ("base64 -d |", "literal"),
    ("eval(atob(", "literal"),
    ("Invoke-Expression", "literal"),
    ("rundll32", "literal"),
    ("regsvr32", "literal"),
    ("windowsHide", "literal"),
    ("detached", "literal"),
]

_CURL_PIPE_SHELL_RE = re.compile(
    r"\b(curl|wget)\b[^\n|]*\|\s*(sh|bash|zsh|dash)\b", re.IGNORECASE)

_SKIP_DIR_NAMES = {".git"}


def _walk_files(root):
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIR_NAMES]
        for name in filenames:
            yield Path(dirpath) / name


def _looks_binary(path, sniff_bytes=8192):
    """True when the file looks non-text: a null byte in the sniff window,
    or bytes that are not valid UTF-8.

    A multibyte UTF-8 character that straddles the sniff boundary must not
    alone produce a binary verdict -- CJK text is 3 bytes/char, so a naive
    `chunk.decode("utf-8")` on a fixed window falsely flags roughly 2/3 of
    files over the window size (measured 2026-07-29: 17/18 live payload
    flags on .md/.txt were this boundary artifact). An incremental decoder
    with final=False accepts a truncated trailing sequence when the window
    is full; a short read is EOF and requires a complete decode.
    """
    try:
        with open(path, "rb") as f:
            chunk = f.read(sniff_bytes)
    except OSError:
        return False
    if b"\x00" in chunk:
        return True
    if not chunk:
        return False
    # Full window may end mid-character; short read is the real end of file.
    final = len(chunk) < sniff_bytes
    try:
        codecs.getincrementaldecoder("utf-8")("strict").decode(chunk, final=final)
    except UnicodeDecodeError:
        return True
    return False


def payload_inventory(root):
    """Tier-1 check 1: flag non-text artifacts (executables, installers,
    archives, minified/encoded blobs) by suspicious extension or by a
    null-byte / non-utf8 sniff."""
    root = Path(root)
    flags = []
    for path in _walk_files(root):
        rel = str(path.relative_to(root))
        ext = path.suffix.lower()
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if ext in SUSPICIOUS_EXTENSIONS:
            flags.append({
                "path": rel,
                "reason": f"suspicious extension {ext}",
                "size": size,
            })
            continue
        if _looks_binary(path):
            flags.append({
                "path": rel,
                "reason": "binary content (null byte or non-utf8 sniff)",
                "size": size,
            })
    return flags


def _rglob_files_outside_skip_dirs(root, pattern):
    """root.rglob(pattern), minus anything under a directory named in
    _SKIP_DIR_NAMES (currently just .git) -- the same VCS-internals skip
    the other tier-1 walkers apply, kept here as its own helper because
    Path.rglob has no built-in way to prune a directory name."""
    for p in sorted(root.rglob(pattern)):
        if any(part in _SKIP_DIR_NAMES for part in p.relative_to(root).parts[:-1]):
            continue
        yield p


def lifecycle_hooks(root):
    """Tier-1 check 2: everything that runs on install rather than on
    use, plus the agent-harness surfaces that execute without a tool
    approval.

    Walked over the WHOLE extracted tree, not just the root: a live
    acceptance run proved a monorepo's nested package (e.g.
    apps/web/package.json with a postinstall) is exactly as live an
    install-time hook as one at the tree root, and a root-only check is
    blind to it. Every check below (package.json, setup.py, Makefile,
    .githooks, .github/workflows, Dockerfile) walks the same way, so the
    tree walk is uniform rather than root-only for some checks and
    tree-wide for others.

    node_modules is a deliberate non-exclusion, not an oversight: this
    function does NOT skip it (only .git is skipped, matching the other
    tier-1 walkers). A vendored node_modules package.json carrying its
    own postinstall/preinstall is itself suspicious -- why would a
    legitimate vendored dependency need an install hook the top-level
    project doesn't declare -- so silently exempting it here would be
    exactly the kind of unannounced skip this module promises not to do.
    If node_modules noise ever needs excluding from a DIFFERENT tier-1
    check (payload inventory or hidden-exec grep, both of which also
    currently walk into it), that must be its own documented decision at
    the point it happens, not a side effect of this one."""
    root = Path(root)
    flags = []

    for pkg in _rglob_files_outside_skip_dirs(root, "package.json"):
        if not pkg.is_file():
            continue
        rel = str(pkg.relative_to(root))
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore"))
        except ValueError:
            data = {}
        if isinstance(data, dict):
            scripts = data.get("scripts") or {}
            if isinstance(scripts, dict):
                for key, cmd in scripts.items():
                    if key in LIFECYCLE_SCRIPT_KEYS:
                        flags.append({
                            "path": rel,
                            "reason": f"lifecycle script '{key}'",
                            "detail": str(cmd)[:200],
                        })
            if data.get("bin"):
                flags.append({
                    "path": rel,
                    "reason": "declares 'bin' (installs an executable on PATH)",
                    "detail": str(data.get("bin"))[:200],
                })

    for setup_py in _rglob_files_outside_skip_dirs(root, "setup.py"):
        if setup_py.is_file():
            flags.append({
                "path": str(setup_py.relative_to(root)),
                "reason": "python setup.py runs arbitrary code at install time",
            })

    for makefile in _rglob_files_outside_skip_dirs(root, "Makefile"):
        if not makefile.is_file():
            continue
        try:
            text = makefile.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            text = ""
        if re.search(r"^install\s*:", text, re.MULTILINE):
            flags.append({
                "path": str(makefile.relative_to(root)),
                "reason": "has an 'install' target",
            })

    for githooks in _rglob_files_outside_skip_dirs(root, ".githooks"):
        if githooks.is_dir():
            for p in sorted(githooks.rglob("*")):
                if p.is_file():
                    flags.append({
                        "path": str(p.relative_to(root)),
                        "reason": "git hook (runs on a git lifecycle event)",
                    })

    for workflows in _rglob_files_outside_skip_dirs(root, ".github/workflows"):
        if workflows.is_dir():
            for p in sorted(workflows.iterdir()):
                if p.is_file() and p.suffix in (".yml", ".yaml"):
                    flags.append({
                        "path": str(p.relative_to(root)),
                        "reason": "CI workflow (executes on trigger)",
                    })

    for dockerfile in _rglob_files_outside_skip_dirs(root, "Dockerfile"):
        if not dockerfile.is_file():
            continue
        try:
            text = dockerfile.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            text = ""
        if re.search(r"^\s*(ENTRYPOINT|CMD)\b", text, re.MULTILINE):
            flags.append({
                "path": str(dockerfile.relative_to(root)),
                "reason": "declares ENTRYPOINT/CMD",
            })

    for surface_dir in ("hooks", "monitors"):
        d = root / surface_dir
        if d.is_dir():
            for p in sorted(d.rglob("*")):
                if p.is_file():
                    flags.append({
                        "path": str(p.relative_to(root)),
                        "reason": f"agent-harness lifecycle surface "
                                  f"({surface_dir}/, runs without a tool approval)",
                    })

    for md in sorted(root.rglob("*.md")):
        try:
            text = md.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if line.lstrip().startswith("!`"):
                flags.append({
                    "path": str(md.relative_to(root)),
                    "reason": "'!`...`' line (executes before the model reads the file)",
                    "line": lineno,
                    "detail": line.strip()[:200],
                })

    return flags


def hidden_exec_grep(root):
    """Tier-1 check 3: grep every non-binary file in the tree for the
    authoritative HIDDEN_EXEC_PATTERNS list (kept in sync with
    screen.md's fence, see the sync test)."""
    root = Path(root)
    hits = []
    for path in _walk_files(root):
        if _looks_binary(path):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = str(path.relative_to(root))
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, kind in HIDDEN_EXEC_PATTERNS:
                if kind == "curl_pipe_shell":
                    hit = _CURL_PIPE_SHELL_RE.search(line) is not None
                else:
                    hit = label.lower() in line.lower()
                if hit:
                    hits.append({
                        "path": rel,
                        "line": lineno,
                        "pattern": label,
                        "match": line.strip()[:200],
                    })
    return hits


def cmd_flags(args):
    root = Path(args.dir)
    if not root.is_dir():
        sys.exit(f"not a directory: {root}")

    result = {
        "payload": payload_inventory(root),
        "lifecycle": lifecycle_hooks(root),
        "hidden_exec": hidden_exec_grep(root),
    }

    out = Path(args.out)
    out.write_text(json.dumps(result, indent=2, sort_keys=True))
    print(json.dumps({k: len(v) for k, v in result.items()}))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    fetch_p = sub.add_parser(
        "fetch",
        help="download + extract a repo tarball, read-only, never executed")
    fetch_p.add_argument("full_name", help="owner/repo")
    fetch_p.add_argument("--dest", required=True, help="extraction destination directory")
    fetch_p.add_argument("--ref", default=None, help="branch/tag/sha (default: repo default branch)")
    fetch_p.set_defaults(func=cmd_fetch)

    flags_p = sub.add_parser(
        "flags",
        help="emit tier-1 evidence (payload/lifecycle/hidden_exec) as JSON")
    flags_p.add_argument("dir", help="extracted tree to scan")
    flags_p.add_argument("--out", required=True, help="where to write flags.json")
    flags_p.set_defaults(func=cmd_flags)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
