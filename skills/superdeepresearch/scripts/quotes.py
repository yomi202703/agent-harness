#!/usr/bin/env python3
"""quote-verified citation check for a superdeepresearch vault.

Every claim entering a ledger carries a VERBATIM span of its localized
original, and this checks that the span actually occurs there. A quote written
from executor memory (or from a paraphrase) fails here ── that is the point:
"did you open the original" stops being self-reported and becomes an artifact
the machine can re-derive. It is the one check here that is re-derived
rather than read off a field an executor wrote about itself.

Why this exists: the grounding field alone is a self-report, and a live audit
found every paper node parked one rung below the gate while a refutation was
recorded against a paper whose figure was stated in its own abstract, sitting
localized in the vault. A self-report that is never checked is not grounding.

Quote syntax (reference/vault-schema.md):
    ([[sources/<node>]], q: "<verbatim span>")          file-backed source
    ([[sources/<node>]], q@<relpath>: "<verbatim span>") directory-backed source (clone)
The span is matched against the original resolved from the cited source node's
`source:` frontmatter, after normalization (see normalize).

Emits JSON: quote_not_found, claim_without_quote, quote_unresolvable, quotes_ok.
Usage: quotes.py --vault PATH
"""
import os, re, glob, json, sys, argparse, unicodedata

# A ledger entry: "- [2026-07-18] reinforce ── ..." (the dated append-only
# argument line defined in reference/vault-schema.md "Sub-question page").
LEDGER_RE = re.compile(r"^\s*-\s*\[(\d{4}-\d{2}-\d{2})\]\s*(reinforce|refute|update)\b", re.I)
# q: "..." / q@path/to/file: "..." ── the quote payload is double-quoted.
QUOTE_RE = re.compile(r'\bq(?:@([^\s:"]+))?:\s*"([^"]+)"')
LINK_RE = re.compile(r"\[\[([^\]]+)\]\]")
# A dictionary entry: "- <term>: <definition> ...". The definition layer is NOT a
# wiki node (it is skipped by the orphan/link scans in gaps.py and lint.py), but it
# IS quote-checked here ── it is the layer that claims to be grounded in the
# localized primaries rather than in executor cutoff-memory, so leaving it
# unverified would exempt exactly the layer whose whole purpose is grounding.
# Phase 1 already caught one memory-sourced drift by hand ("Mimi codec" phrasing
# that appears nowhere in the Kyutai repo); this makes that check mechanical.
DICT_NAME = "dictionary"
DICT_ENTRY_RE = re.compile(r"^\s*-\s+[^:]{1,80}:\s+\S")
GOVERNANCE = ("index", "overview", "log", "STATUS", "TODO", "decisions", "assumptions")
# Dashes/minus signs PDF text extraction scatters (en/em/figure/minus/non-breaking
# hyphen). Unified so a hyphen typed by the executor matches an en-dash in the
# extracted original ── validated against a real arXiv extraction where
# "(e.g., 1-4)" would otherwise false-negative against "(e.g., 1–4)".
DASHES = "‐‑‒–—―−⁃"


def normalize(s):
    """Fold the differences PDF/markdown extraction introduces, keep the words.

    Deliberately does NOT fold word order or drop tokens: a paraphrase must
    still fail. Only rendering artifacts are folded."""
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("­", "")                      # soft hyphen
    s = re.sub("[" + DASHES + "]", "-", s)
    s = re.sub("[‘’‛]", "'", s)
    s = re.sub("[“”‟]", '"', s)
    s = re.sub(r"-\s*\n\s*", "", s)                  # hyphenation across a line break
    s = re.sub(r"\s+", " ", s)
    return s.lower().strip()


def frontmatter(path):
    t = open(path, encoding="utf-8").read()
    m = re.search(r"^---\n(.*?)\n---", t, re.S)
    d = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                d[k.strip()] = v.strip()
    return d


def _node_path(target):
    """Resolve a wikilink target to a vault-relative .md path (cwd = vault)."""
    t = target.split("|")[0].strip()
    for cand in (t + ".md", os.path.join("sources", os.path.basename(t) + ".md")):
        if os.path.isfile(cand):
            return cand
    hits = glob.glob("**/" + os.path.basename(t) + ".md", recursive=True)
    return hits[0] if hits else None


class _Originals:
    """Lazily load + normalize originals; each is read at most once per run."""

    def __init__(self):
        self.cache = {}

    def text(self, path):
        if path not in self.cache:
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    self.cache[path] = normalize(fh.read())
            except OSError:
                self.cache[path] = None
        return self.cache[path]


def scan(vault=None):
    """Check every quote in the vault. Assumes cwd is the vault unless given."""
    if vault:
        os.chdir(vault)
    files = [f for f in glob.glob("**/*.md", recursive=True)
             if not f.startswith("raw" + os.sep)
             and os.path.basename(f) not in ("CLAUDE.md", "board.md")
             and os.path.basename(f)[:-3] not in GOVERNANCE]
    originals = _Originals()
    not_found, without_quote, unresolvable = [], [], []
    ok = 0

    for f in files:
        own_source = frontmatter(f).get("source", "").strip()
        # In the dictionary, the unit that must be cited is a definition entry;
        # everywhere else it is a ledger line.
        needs_quote = DICT_ENTRY_RE if os.path.basename(f)[:-3] == DICT_NAME else LEDGER_RE
        with open(f, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        for i, line in enumerate(lines, 1):
            quotes = QUOTE_RE.findall(line)
            if needs_quote.match(line) and not quotes:
                without_quote.append({"file": f, "line": i, "text": line.strip()[:120]})
                continue
            if not quotes:
                continue
            # Candidate originals: the sources cited on this line, else the node's own.
            cited = [_node_path(m) for m in LINK_RE.findall(line)]
            srcs = [frontmatter(p).get("source", "").strip() for p in cited if p]
            srcs = [s for s in srcs if s] or ([own_source] if own_source else [])
            for relpath, span in quotes:
                if not srcs:
                    unresolvable.append({"file": f, "line": i, "quote": span[:80],
                                         "reason": "no source: resolvable from this line"})
                    continue
                targets, bad = [], []
                for s in srcs:
                    if os.path.isdir(s):
                        if not relpath:
                            bad.append("directory-backed source %s needs q@<relpath>" % s)
                            continue
                        targets.append(os.path.join(s, relpath))
                    else:
                        targets.append(s)
                hit = False
                for t in targets:
                    body = originals.text(t)
                    if body is None:
                        bad.append("unreadable original %s" % t)
                        continue
                    if normalize(span) in body:
                        hit = True
                        break
                if hit:
                    ok += 1
                elif targets:
                    not_found.append({"file": f, "line": i, "quote": span[:120],
                                      "originals": targets[:3]})
                else:
                    unresolvable.append({"file": f, "line": i, "quote": span[:80],
                                         "reason": "; ".join(bad) or "no resolvable original"})

    return {
        "quote_not_found": sorted(not_found, key=lambda x: (x["file"], x["line"])),
        "claim_without_quote": sorted(without_quote, key=lambda x: (x["file"], x["line"])),
        "quote_unresolvable": sorted(unresolvable, key=lambda x: (x["file"], x["line"])),
        "quotes_ok": ok,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    a = ap.parse_args()
    r = scan(a.vault)
    r["vault"] = a.vault
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 1 if (r["quote_not_found"] or r["quote_unresolvable"]) else 0


if __name__ == "__main__":
    sys.exit(main())
