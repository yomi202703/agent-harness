#!/usr/bin/env python3
"""dead-link + orphan lint for a superdeepresearch vault. Usage: lint.py --vault PATH"""
import os, re, glob, sys, argparse

BOARD_COLUMNS = ["axis/regime", "champion", "margin", "evidence",
                 "dethrone_condition", "last_challenged", "refresh_ttl"]

def check_board(path):
    """Check a vault board.md against reference/board.md. Returns a list of violation
    strings (empty = valid). Absent board is a no-op (returns []): not every vault
    has one. Verifies row count <= 100 and that each champion row carries the
    required columns."""
    if not os.path.exists(path):
        return []
    viols, section, header, rows, saw_table = [], None, None, 0, False
    for ln in open(path, encoding="utf-8").read().splitlines():
        s = ln.strip()
        h = re.match(r"^#+\s+(.*)$", s)
        if h:
            section = h.group(1).strip().lower()
            continue
        if section and "champions" in section and s.startswith("|"):
            saw_table = True
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells and all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue  # separator row
            if any(c.lower() == "axis/regime" for c in cells):
                header = [c.lower() for c in cells]
                for col in BOARD_COLUMNS:
                    if col not in header:
                        viols.append("board: header missing required column '%s'" % col)
                continue
            rows += 1
            if header is None:
                viols.append("board: champion row %d before a header row" % rows)
            elif len(cells) != len(BOARD_COLUMNS):
                viols.append("board: champion row %d has %d cells, expected %d"
                             % (rows, len(cells), len(BOARD_COLUMNS)))
            elif not all(cells):
                viols.append("board: champion row %d has an empty required cell" % rows)
    if not saw_table:
        viols.append("board: no champions table found")
    if rows > 100:
        viols.append("board: %d champion rows exceeds the cap of 100" % rows)
    return viols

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
        if b in ("index", "overview", "log"):
            continue
        if b not in inbound:
            orphans.append(f)
    total_edges = sum(len(v) for v in targets.values())
    print("pages:", len(files))
    print("wikilink kinds:", len(targets), "/ edges:", total_edges)
    print("unresolved:", sorted(set(unresolved)) or "none")
    print("orphans:", sorted(orphans) or "none")
    board_viols = check_board("board.md")
    print("board:", board_viols or "ok (or absent)")
    return 1 if (unresolved or orphans or board_viols) else 0

if __name__ == "__main__":
    sys.exit(main())
