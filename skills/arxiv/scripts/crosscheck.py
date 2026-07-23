#!/usr/bin/env python3
"""Predicate-coverage crosscheck: one relevance-sort query over the swept window.

    crosscheck.py run VAULT_DIR --query "natural question text" [--k 100]

The enumerate line proves completeness PER PREDICATE; the one defect no
proof can see is a predicate set that never speaks part of the criterion's
own vocabulary (SKILL.md names this; measured live 2026-07-23: a criterion
whose default-in boundary class is benchmarks/measurement papers lost 39
in-window in-scope papers because every arm spoke store-and-reuse
vocabulary and none spoke "benchmark/evaluation/empirical study" -- see
_dev/decisions.md, "A/B vs gpt-researcher" entry).

This script fires one arxiv-API relevance-sorted query (the same window the
manifest declares, `submittedDate`-bounded) and diffs the hits against the
vault's own recs.json. (Named crosscheck, not canary: `triage.py split
--canary K` already owns that word for batch drift.) Hits already in the pool are fine; hits INSIDE the
window but OUTSIDE the pool are exactly the papers the predicate vocabulary
never matched. They are written to crosscheck-recs.json in recs.json's own row
shape so the standard triage line consumes them unchanged.

No alarm threshold constant exists here on purpose. The raw outside-pool
count is NOT the signal (measured: a sharp-criterion vault showed 79/100
outside-pool hits of which only 3 were in-scope; a broad one showed 56 with
39 in-scope) -- the signal is the post-triage `in` count over these rows,
which the existing triage machinery already produces. An `in` verdict on a
canary row means a real vocabulary leak: ship the paper with the other
survivors (labeled via=crosscheck) and widen the arms next round.

K defaults to 100, the largest single-call page the arxiv API serves and
the depth the 2026-07-23 measurement needed to expose the miss class
(top-30 surfaced 14 of the 39; top-100 surfaced 37). Relevance sort is a
term-match ranking, not popularity -- it complements predicate enumeration
precisely because it sees the window through different vocabulary.

The crosscheck WEIGHTS the coverage claim, it never rewrites it: a clean crosscheck
(zero in-scope leaks) does not upgrade "exhausted these predicates" into
"covered the topic"; one relevance query is itself just another arm with
unknown recall.
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"
API = "http://export.arxiv.org/api/query"
DEFAULT_K = 100      # measured 2026-07-23 (_dev/decisions.md): top-30 exposed
                     # 14/39 of a known miss class, top-100 exposed 37/39; 100
                     # is also the API's single-call page ceiling in practice.


def norm_id(raw):
    """http://arxiv.org/abs/2607.00334v2 -> 2607.00334 (recs.json id form)."""
    tail = raw.rsplit("/", 1)[-1]
    return tail.split("v")[0] if "v" in tail[-4:] else tail


def window_clause(since, until):
    s = since.replace("-", "")
    u = until.replace("-", "")
    return f"submittedDate:[{s}0000 TO {u}2359]"


def parse_atom(stream):
    """Atom feed -> rows in recs.json's own shape, so triage.py consumes
    crosscheck rows without a converter."""
    rows = []
    for e in ET.parse(stream).getroot().findall(f"{ATOM}entry"):
        rows.append({
            "id": norm_id(e.findtext(f"{ATOM}id", "")),
            "title": " ".join((e.findtext(f"{ATOM}title", "") or "").split()),
            "abstract": " ".join((e.findtext(f"{ATOM}summary", "") or "").split()),
            "published": e.findtext(f"{ATOM}published", ""),
            "categories": [c.get("term") for c in e.findall(f"{ATOM}category")],
            "comment": e.findtext(f"{ARXIV_NS}comment", "") or "",
            "via": "crosscheck:relevance",
        })
    return rows


def fetch_relevance(query, since, until, k, opener=None):
    q = f"({query}) AND {window_clause(since, until)}"
    url = API + "?" + urllib.parse.urlencode({
        "search_query": q, "sortBy": "relevance", "sortOrder": "descending",
        "start": 0, "max_results": k})
    opener = opener or urllib.request.urlopen
    with opener(url, timeout=60) as r:
        return parse_atom(r)


def diff_against_pool(rows, pool_ids):
    """(in_pool, outside_pool) -- outside_pool rows are the candidate leaks."""
    inside, outside = [], []
    for row in rows:
        (inside if row["id"] in pool_ids else outside).append(row)
    return inside, outside


def cmd_run(args):
    vault = Path(args.vault).expanduser()
    manifest = json.loads((vault / "manifest.json").read_text(encoding="utf-8"))
    since = manifest["since"]
    until = manifest.get("effective_until") or manifest["until"]
    recs = json.loads((vault / "recs.json").read_text(encoding="utf-8"))
    pool_ids = {r["id"] for r in recs}

    rows = fetch_relevance(args.query, since, until, args.k)
    inside, outside = diff_against_pool(rows, pool_ids)

    out_path = vault / "crosscheck-recs.json"
    out_path.write_text(json.dumps(outside, indent=1, ensure_ascii=False),
                        encoding="utf-8")
    print(f"crosscheck: window {since}..{until} k={args.k} fetched={len(rows)} "
          f"in-pool={len(inside)} outside-pool={len(outside)} -> {out_path.name}")
    print("outside-pool rows are candidates, not verdicts: run them through "
          "the standard triage line (triage.py split/check) under the same "
          "criterion. Post-triage `in` rows are real predicate-vocabulary "
          "leaks -- ship them labeled via=crosscheck and widen the arms next round.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="one relevance query over the swept window, "
                                   "diffed against recs.json")
    r.add_argument("vault")
    r.add_argument("--query", required=True,
                   help="natural question text: the criterion's subject in the "
                        "vocabulary a person would search with, INCLUDING any "
                        "default-in boundary class's own vocabulary")
    r.add_argument("--k", type=int, default=DEFAULT_K)
    r.set_defaults(func=cmd_run)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
