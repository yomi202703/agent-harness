#!/usr/bin/env python3
"""grounding audit for a superdeepresearch run.

Was `gaps.py`, whose job was two things at once: generate the next frontier, and
audit grounding. The frontier half is gone ── the unattended loop it fed was
retired on 2026-07-20 (`_dev/archive/grill/linear-pipeline.md`), and enumeration
replaced frontier derivation outright: when a window is swept to
`total == returned`, "what did we miss" is answered by the sweep, not by reading
holes in the graph we already built. What survives is the audit half, because
with the gate and the cycle gone the ONLY things standing between a report and a
plausible-sounding lie are localization and the verbatim quote.

Emits JSON: sources_missing_verdict, missing_grounding, unrefuted_load_bearing,
grounding_claim_violation (fanout-independent: positive claim on non-primary
grounding), refute_missing_provenance (settled refute with no refute_by),
unlocalized, plus the quote checks imported from quotes.py.

Dropped with the loop: orphans, single_inbound, stale, arrival_gap,
assumption_risk, yield_by_via, frontier_size, progress_fingerprint. Each existed
to tell an unattended cycle what to do next; a human review does that now.

Usage: grounding.py --vault PATH
"""
import os, re, glob, json, argparse, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quotes

def frontmatter(path):
    t = open(path, encoding="utf-8").read()
    m = re.search(r"^---\n(.*?)\n---", t, re.S)
    d = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                d[k.strip()] = _unquote(v.strip())
    return d


def _unquote(v):
    """Strip YAML quoting from a scalar."""
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
        return v[1:-1]
    return v


# A source node is the primary-acquisition unit. It is NOT identified by
# `type: source` alone: vault-schema explicitly blesses extending `type` for
# non-paper primaries ("Add model / entity etc. to type"), and a live run wrote
# `type: web` for 12 of 25 sources. Keying the gate on the literal string made
# those 12 invisible to EVERY signal here -- verdict, grounding, refute --
# silently, which is the worst way for a gate to be wrong. Identify by ROLE:
# anything under sources/, or anything carrying a localization (the unconditional
# ingest invariant), is a source whatever its type says.
NON_SOURCE_TYPES = ("concept", "method", "query", "question")


def is_source(path, fm):
    typ = fm.get("type", "").strip().lower()
    if typ in NON_SOURCE_TYPES:
        return False
    if typ == "source" or fm.get("localization"):
        return True
    return os.path.normpath(path).startswith("sources" + os.sep)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    a = ap.parse_args()
    os.chdir(a.vault)
    # A clone is already represented by ONE source node, so its internal READMEs
    # and vendored docs are not separate primaries ── counting them drowned a live
    # frontier at 342 of 344 (Fast-dLLM's third_party/sglang alone contributed ~150).
    clones_dir = "raw" + os.sep + "clones" + os.sep
    files = [f for f in glob.glob("**/*.md", recursive=True)
             if os.path.basename(f) not in ("CLAUDE.md", "board.md")
             and not f.startswith(clones_dir)]
    link_re = re.compile(r"\[\[([^\]]+)\]\]")
    paths, inbound = set(), {}
    for f in files:
        paths.add(f[:-3])
        inbound.setdefault(os.path.basename(f)[:-3], 0)
    # Dead-link scan, absorbed from the retired lint.py. Its orphan half went with
    # the frontier (an unlinked page was frontier fuel; pages are run-fixed now), but
    # a ledger line citing `[[sources/2601.01234]]` that resolves to nothing is still
    # a real defect ── it is a citation with no source behind it, which is precisely
    # what the quote check exists to make impossible.
    unresolved = set()
    for f in files:
        for m in link_re.finditer(open(f, encoding="utf-8").read()):
            t = m.group(1).split("|")[0].strip()
            if "<" in t:
                continue  # schema placeholder, e.g. [[sources/<node>]]
            b = os.path.basename(t)
            if t in paths or b in inbound:
                inbound[b] = inbound.get(b, 0) + 1
            else:
                unresolved.add(t)

    # Explicitly weak grounding. Kept as the set a POSITIVE claim may not stand on.
    WEAK_GROUNDING = ("abstract", "assumption", "relaxed", "lossy")

    missing_verdict, missing_grounding, unrefuted_lb, unlocalized = [], [], [], []
    grounding_claim_violation, refute_missing_provenance = [], []
    sources_total = 0
    for f in files:
        b = os.path.basename(f)[:-3]
        if b in ("index", "overview", "log", "STATUS", "TODO", "decisions",
                 "assumptions", "dictionary", "report"):
            continue  # generated / governance / definition-layer docs, not nodes
        fm = frontmatter(f)
        if not is_source(f, fm):
            continue
        sources_total += 1
        n = inbound.get(b, 0)
        g = fm.get("grounding", "").strip().lower()
        rf = fm.get("refute", "").strip().lower()
        vd = fm.get("verdict", "").strip().lower()
        if not vd:
            missing_verdict.append(f)
        if not g and n >= 3:
            missing_grounding.append({"file": f, "inbound": n})
        # refute gate: a load-bearing source needs a record that it survived a
        # refutation pass. An unrecorded `refute` at high inbound is un-gated.
        if n >= 2 and not rf and vd not in ("reference", "context", "n/a"):
            unrefuted_lb.append({"file": f, "inbound": n, "verdict": vd or "(none)"})
        # fanout-INDEPENDENT claim/grounding invariant (does NOT gate on inbound):
        # a POSITIVE claim is legitimate only on primary-strength grounding.
        #   verdict=confirmed on non-primary grounding → promotion-gate violation
        #     (no confirmed / load-bearing from an abstract), regardless of fanout.
        #   refute=survived on non-primary grounding → mechanically impossible
        #     (a refutation pass cannot be *survived* on an abstract).
        # The n>=2 gates above miss low-fanout nodes; this one does not ── that is
        # exactly the hole a confirmed+survived abstract node at inbound<2 slips
        # through. This one matters MORE now, not less: with enumeration the run
        # reads far more abstracts than before, so the abstract→confirmed shortcut
        # has more chances to fire.
        strong_g = g.startswith("pdf") or g == "code-read"
        if not strong_g and (vd == "confirmed" or rf == "survived"):
            claims = [c for c, on in (("verdict=confirmed", vd == "confirmed"),
                                      ("refute=survived", rf == "survived")) if on]
            grounding_claim_violation.append(
                {"file": f, "grounding": g or "(none)", "claim": "+".join(claims),
                 "inbound": n, "weak": g in WEAK_GROUNDING})
        # phase-close audit: a settled refute (survived/weakened/refuted) must
        # record WHICH separate executor settled it (refute_by), else a self-stamp
        # and a separate-executor verdict are indistinguishable after the fact.
        if rf in ("survived", "weakened", "refuted") and not fm.get("refute_by", "").strip():
            refute_missing_provenance.append({"file": f, "refute": rf, "inbound": n})
        # ingest = localize, unconditionally. A source whose `localization` does not
        # start with pdf-saved:/cloned: has no original on disk, so nothing it
        # claims can be quote-checked.
        loc = fm.get("localization", "").strip().lower()
        if not (loc.startswith("pdf-saved:") or loc.startswith("cloned:")):
            unlocalized.append({"file": f, "inbound": n, "localization": loc or "(none)"})

    # quote-verified citation (scripts/quotes.py, imported so the normalization and
    # the quote syntax live in ONE place): a claim's verbatim span must actually
    # occur in its localized original. This is the check that makes "did you open
    # the original" machine-derivable instead of self-reported via `grounding`.
    q = quotes.scan()

    missing_grounding.sort(key=lambda x: -x["inbound"])
    unrefuted_lb.sort(key=lambda x: -x["inbound"])
    unlocalized.sort(key=lambda x: -x["inbound"])
    grounding_claim_violation.sort(key=lambda x: -x["inbound"])
    refute_missing_provenance.sort(key=lambda x: -x["inbound"])
    report = {
        "vault": a.vault,
        "sources_total": sources_total,
        "unresolved_links": sorted(unresolved),
        "sources_missing_verdict": sorted(missing_verdict),
        "missing_grounding": missing_grounding[:20],
        "unrefuted_load_bearing": unrefuted_lb[:20],
        "grounding_claim_violation": grounding_claim_violation[:20],
        "refute_missing_provenance": refute_missing_provenance[:20],
        "unlocalized": unlocalized[:20],
        "quote_not_found": q["quote_not_found"][:20],
        "claim_without_quote": q["claim_without_quote"][:20],
        "quote_unresolvable": q["quote_unresolvable"][:20],
        "quote_not_found_total": len(q["quote_not_found"]),
        "claim_without_quote_total": len(q["claim_without_quote"]),
        "quote_unresolvable_total": len(q["quote_unresolvable"]),
        "quotes_ok": q["quotes_ok"],
        # The one number a human review reads first: how many audit signals fired.
        "violations_total": (len(unresolved) + len(missing_verdict) + len(missing_grounding)
                             + len(unrefuted_lb) + len(grounding_claim_violation)
                             + len(refute_missing_provenance) + len(unlocalized)
                             + len(q["quote_not_found"]) + len(q["claim_without_quote"])
                             + len(q["quote_unresolvable"])),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
