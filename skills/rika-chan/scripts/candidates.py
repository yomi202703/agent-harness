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
DEF_RE = re.compile(r"^\s*(?:async\s+)?(?:def|class|function)\s+([A-Za-z_]\w{2,})"
                    r"|^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_]\w{2,})\s*=\s*"
                    r"(?:async\s*)?(?:function|\()")
HISTORY = (":(exclude,glob)**/decisions/**", ":(exclude,glob)**/archive/**",
           ":(exclude,glob)**/failures/**")
INLINE = 40
MAX_FILES = 200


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


def deadcode(repo: Path, center: Path) -> tuple[list[dict], int]:
    """Code files and top-level definitions under the center nobody else names.

    Language-agnostic and textual: a name that appears only where it is
    defined is a reachability candidate. Entry points, convention loading and
    cross-repo use all look dead here, which is why this only proposes.
    Returns the candidates and the number of files left unscanned past the
    cap, which the orchestrator counts as unobserved.
    """
    rel = "" if center == repo else center.relative_to(repo).as_posix()
    files = [f for f in _run(repo, "ls-files", "--", rel or ".").splitlines()
             if f.endswith(CODE_EXT) and "/tests/" not in f"/{f}"
             and not Path(f).name.startswith("test_")]
    out, skipped = [], max(0, len(files) - MAX_FILES)
    for f in files[:MAX_FILES]:
        stem = Path(f).stem
        others = [h for h in _grep(repo, stem, word=True) if not h.startswith(f + ":")]
        if not others and stem not in ("__init__", "main", "index"):
            out.append({"id": f"D{len(out) + 1}", "kind": "file", "name": f})
            continue
        try:
            text = (repo / f).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if line[:1].isspace():
                continue
            m = DEF_RE.match(line)
            name = m and (m.group(1) or m.group(2))
            if not name or name == "main":
                continue
            hits = _grep(repo, name, word=True)
            if len(hits) <= 1:
                out.append({"id": f"D{len(out) + 1}", "kind": "definition",
                            "name": name, "where": f"{f}:{n}"})
    return out, skipped


def brief(cands: list[dict]) -> list[dict]:
    """What goes inline in a request; the full list is in the run directory."""
    return cands[:INLINE]
