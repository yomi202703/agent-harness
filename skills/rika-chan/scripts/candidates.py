"""Candidate generators for the cleanup ports (rika-chan Phase B).

Each generator reads the repository and returns a list of candidates, each a
dict with a stable `id`. The orchestrator hands the list to the port and the
answer must give every id a disposition, so the count of what was looked at
and what was not comes from here, not from the filler's own tally.

A generator proposes; it never decides. The lists are wide on purpose and
judgment stays in the port: a candidate the filler reads and finds fine is
`dismissed`, not an error in the generator.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

CODE_EXT = (".py", ".sh", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs",
            ".rs", ".go", ".rb", ".lua")
# Removed definitions, read from the `-` side of a unified diff. A name that
# is re-added on the `+` side was moved or edited, not removed.
DEF_RE = re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?"
                    r"(?:def|class|function\*?)\s+([A-Za-z_]\w{2,})"
                    r"|^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_]\w{2,})\s*=\s*"
                    r"(?:async\s*)?(?:function|\()")
HISTORY = (":(exclude,glob)**/decisions/**", ":(exclude,glob)**/archive/**",
           ":(exclude,glob)**/failures/**")
INLINE = 40
MAX_BYTES = 1_000_000
WORD_RE = re.compile(r"[A-Za-z_]\w*")
TEST_NAME_RE = re.compile(r"\.(?:spec|test)\.[A-Za-z]+$")
ENTRY_STEMS = frozenset({"__init__", "__main__", "main", "index", "cli", "setup", "conftest"})


def _run(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return p.stdout if p.returncode in (0, 1) else ""


def _grep(repo: Path, needle: str, *, word: bool) -> list[str]:
    flags = ["-n", "-F"] + (["-w"] if word else [])
    out = _run(repo, "grep", *flags, "-e", needle, "--", ".", *HISTORY)
    return out.splitlines()


def ripple(drift_output: str) -> list[dict]:
    """One candidate per (changed mechanism, unchanged doc that names it)."""
    out, mech = [], None
    for line in drift_output.splitlines():
        m = re.match(r"^  (\S.*)$", line)
        d = re.match(r"^    ↳ .*?(\d+)回参照\): (.+)$", line)
        if d and mech:
            out.append({"id": f"R{len(out) + 1}", "mechanism": mech, "doc": d.group(2),
                        "refs": int(d.group(1))})
        elif m:
            mech = m.group(1)
    return out


def supersession(repo: Path, rng: str) -> list[dict]:
    """Removed paths and removed definitions that something still names."""
    names: dict[str, str] = {}
    for line in _run(repo, "diff", "-M", "--name-status", rng).splitlines():
        parts = line.split("\t")
        if parts[0].startswith(("D", "R")):
            old = parts[1]
            names.setdefault(old, "path")
            stem = Path(old).name
            names.setdefault(stem, "basename")
    minus, plus = set(), set()
    for line in _run(repo, "diff", "-U0", rng, "--", *[f"*{e}" for e in CODE_EXT]).splitlines():
        if line.startswith(("---", "+++")):
            continue
        if line[:1] in "-+":
            m = DEF_RE.match(line[1:])
            if m:
                (minus if line[0] == "-" else plus).add(m.group(1) or m.group(2))
    for name in sorted(minus - plus):
        names.setdefault(name, "identifier")
    out = []
    for name, kind in sorted(names.items()):
        hits = _grep(repo, name, word=kind == "identifier")
        if hits:
            out.append({"id": f"S{len(out) + 1}", "kind": kind, "name": name,
                        "count": len(hits), "hits": hits[:5]})
    return out


def _is_test(path: str) -> bool:
    name = Path(path).name
    return ("/tests/" in f"/{path}" or "/__tests__/" in f"/{path}"
            or name.startswith("test_") or name.endswith("_test.py")
            or bool(TEST_NAME_RE.search(name)))


def _corpus(repo: Path) -> tuple[dict[str, str], int]:
    """Every tracked text file outside the history paths, read once.

    One read replaces a `git grep` per name, which is what made the first
    version cap itself at 200 files. A file too large or unreadable is
    counted, never silently dropped.
    """
    texts, skipped = {}, 0
    for f in _run(repo, "ls-files", "-z", "--", ".", *HISTORY).split("\0"):
        if not f:
            continue
        try:
            raw = (repo / f).read_bytes()
        except OSError:
            skipped += 1
            continue
        if len(raw) > MAX_BYTES:
            skipped += 1
            continue
        if b"\0" in raw[:8192]:
            continue  # binary: holds no name a reader could follow
        texts[f] = raw.decode("utf-8", errors="replace")
    return texts, skipped


def deadcode(repo: Path, center: Path) -> tuple[list[dict], int]:
    """Code files and top-level definitions under the center nobody else names.

    Language-agnostic and textual: a name that appears only where it is
    defined is a reachability candidate. Entry points, convention loading and
    cross-repo use all look dead here, which is why this only proposes. Test
    files are not candidates: a runner loads them by glob. Returns the
    candidates and the number of files that could not be read, which the
    orchestrator counts as unobserved.
    """
    texts, skipped = _corpus(repo)
    occurrences: dict[str, int] = {}
    holders: dict[str, set[str]] = {}
    for f, text in texts.items():
        for tok in WORD_RE.findall(text):
            occurrences[tok] = occurrences.get(tok, 0) + 1
            holders.setdefault(tok, set()).add(f)

    def named_elsewhere(stem: str, own: str) -> bool:
        if WORD_RE.fullmatch(stem):
            return bool(holders.get(stem, set()) - {own})
        return any(stem in t for f, t in texts.items() if f != own)

    rel = "" if center == repo else center.relative_to(repo).as_posix()
    files = [f for f in texts if f.endswith(CODE_EXT) and not _is_test(f)
             and (not rel or f == rel or f.startswith(rel + "/"))]
    out = []
    for f in sorted(files):
        stem = Path(f).stem
        if stem not in ENTRY_STEMS and not named_elsewhere(stem, f):
            out.append({"id": f"D{len(out) + 1}", "kind": "file", "name": f})
            continue
        for n, line in enumerate(texts[f].splitlines(), 1):
            if line[:1].isspace():
                continue
            m = DEF_RE.match(line)
            name = m and (m.group(1) or m.group(2))
            if not name or name in ENTRY_STEMS:
                continue
            if occurrences.get(name, 0) <= 1:
                out.append({"id": f"D{len(out) + 1}", "kind": "definition",
                            "name": name, "where": f"{f}:{n}"})
    return out, skipped


def brief(cands: list[dict]) -> list[dict]:
    """What goes inline in a request; the full list is in the run directory."""
    return cands[:INLINE]
