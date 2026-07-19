#!/usr/bin/env python3
"""dead-link + orphan lint for a superdeepresearch vault. Usage: lint.py --vault PATH

Also a phase-close hygiene check: a source carrying a settled refute
(survived/weakened/refuted) must record refute_by (which separate executor settled
it), so a self-stamp and a separate-executor verdict are auditable apart. Missing
provenance is surfaced (and counts toward the nonzero exit), not silently accepted."""
import os, re, glob, sys, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quotes

def _fm_field(text, key):
    m = re.search(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return ""
    # [ \t]* (not \s*) so an empty value does not let the match cross the newline
    # and capture the NEXT field's line (e.g. empty refute_by grabbing localization).
    mm = re.search(r"^%s:[ \t]*(.*)$" % re.escape(key), m.group(1), re.M)
    return mm.group(1).strip() if mm else ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    a = ap.parse_args()
    os.chdir(a.vault)
    # raw/ is the immutable primary layer, not wiki nodes; exclude it from both the
    # orphan check and the link scan (un-ingested primaries are gc's job, not lint's).
    files = [f for f in glob.glob("**/*.md", recursive=True)
             if os.path.basename(f) not in ("CLAUDE.md", "board.md") and not f.startswith("raw" + os.sep)]
    paths, bare = set(), set()
    for f in files:
        p = f[:-3]
        paths.add(p); bare.add(os.path.basename(p))
    link_re = re.compile(r"\[\[([^\]]+)\]\]")
    targets = {}
    for f in files:
        with open(f, encoding="utf-8") as fh:
            for m in link_re.finditer(fh.read()):
                t = m.group(1).split("|")[0].strip()
                targets.setdefault(t, set()).add(f)
    unresolved, inbound = [], set()
    for t in targets:
        if "<" in t:
            continue
        if t in paths or os.path.basename(t) in bare:
            inbound.add(os.path.basename(t))
        else:
            unresolved.append(t)
    orphans = []
    for f in files:
        b = os.path.basename(f)[:-3]
        if b in ("index", "overview", "log", "STATUS", "TODO", "decisions", "assumptions", "dictionary"):
            continue  # generated / governance / definition-layer docs, not wiki nodes
        if b not in inbound:
            orphans.append(f)
    # phase-close hygiene: a settled refute must carry refute_by (separate-executor provenance).
    refute_no_provenance = []
    for f in files:
        b = os.path.basename(f)[:-3]
        if b in ("index", "overview", "log", "STATUS", "TODO", "decisions", "assumptions", "dictionary"):
            continue
        text = open(f, encoding="utf-8").read()
        rf = _fm_field(text, "refute").lower()
        if rf in ("survived", "weakened", "refuted") and not _fm_field(text, "refute_by"):
            refute_no_provenance.append(f)
    # quote-verified citation hygiene: a cited verbatim span that does not occur in
    # the localized original means the claim was not read off the primary.
    q = quotes.scan()
    quote_not_found = ["%s:%d %r" % (x["file"], x["line"], x["quote"]) for x in q["quote_not_found"]]
    quote_unresolvable = ["%s:%d %s" % (x["file"], x["line"], x["reason"]) for x in q["quote_unresolvable"]]
    total_edges = sum(len(v) for v in targets.values())
    print("pages:", len(files))
    print("wikilink kinds:", len(targets), "/ edges:", total_edges)
    print("unresolved:", sorted(set(unresolved)) or "none")
    print("orphans:", sorted(orphans) or "none")
    print("refute_no_provenance:", sorted(refute_no_provenance) or "none")
    print("quote_not_found:", quote_not_found or "none")
    print("quote_unresolvable:", quote_unresolvable or "none")
    print("quotes_ok:", q["quotes_ok"], "/ claim_without_quote:", len(q["claim_without_quote"]))
    return 1 if (unresolved or orphans or refute_no_provenance
                 or quote_not_found or quote_unresolvable) else 0

if __name__ == "__main__":
    sys.exit(main())
