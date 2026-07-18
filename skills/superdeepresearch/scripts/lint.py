#!/usr/bin/env python3
"""dead-link + orphan lint for a superdeepresearch vault. Usage: lint.py --vault PATH"""
import os, re, glob, sys, argparse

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
        if b in ("index", "overview", "log", "STATUS", "TODO", "decisions", "assumptions"):
            continue  # generated / governance docs, not wiki nodes
        if b not in inbound:
            orphans.append(f)
    total_edges = sum(len(v) for v in targets.values())
    print("pages:", len(files))
    print("wikilink kinds:", len(targets), "/ edges:", total_edges)
    print("unresolved:", sorted(set(unresolved)) or "none")
    print("orphans:", sorted(orphans) or "none")
    return 1 if (unresolved or orphans) else 0

if __name__ == "__main__":
    sys.exit(main())
