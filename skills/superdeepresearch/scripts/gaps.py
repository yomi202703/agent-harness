#!/usr/bin/env python3
"""frontier gap report for a superdeepresearch vault.
Emits JSON: orphans, single-inbound nodes, sources missing verdict, stale nodes,
assumption_risk, missing_grounding, unrefuted_load_bearing, grounding_claim_violation
(fanout-independent: positive claim on non-primary grounding), refute_missing_provenance
(settled refute with no refute_by), unlocalized, yield_by_via.
Usage: gaps.py --vault PATH [--today YYYY-MM-DD]
"""
import os, re, glob, json, argparse, datetime, sys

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
    """Strip YAML quoting from a scalar.

    Not cosmetic. `via: "seed | q"` and `via: seed | q` are the same value to a
    YAML reader, but this parser kept the quote, so the via tally bucketed them
    as `"seed` and `seed` separately. Measured on a live run, that split one
    generation source into two rows and made the yield numbers -- the input to
    yield-aware allocation -- wrong without any error.
    """
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
        return v[1:-1]
    return v


# A source node is the primary-acquisition unit. It is NOT identified by
# `type: source` alone: vault-schema explicitly blesses extending `type` for
# non-paper primaries ("Add model / entity etc. to type"), and a live run wrote
# `type: web` for 12 of 25 sources. Keying the gate on the literal string made
# those 12 invisible to EVERY signal here -- verdict, grounding, refute, yield --
# silently, which is the worst way for a gate to be wrong. Identify by ROLE:
# anything under sources/, or anything carrying a localization (the unconditional
# ingest invariant), is a source whatever its type says.
NON_SOURCE_TYPES = ("concept", "method", "query")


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
    ap.add_argument("--today", default=None)
    a = ap.parse_args()
    os.chdir(a.vault)
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    # raw/ un-ingested primaries ARE frontier fuel, but only where the layer is
    # one-file-per-item (raw/arxiv/<id>.md). A clone is already represented by ONE
    # source node, so its internal READMEs and vendored docs are not separate
    # un-ingested primaries ── counting them drowned a live frontier at 342 of 344
    # (Fast-dLLM's third_party/sglang alone contributed ~150).
    clones_dir = "raw" + os.sep + "clones" + os.sep
    files = [f for f in glob.glob("**/*.md", recursive=True)
             if os.path.basename(f) not in ("CLAUDE.md", "board.md")
             and not f.startswith(clones_dir)]
    link_re = re.compile(r"\[\[([^\]]+)\]\]")
    inbound = {}
    for f in files:
        b = os.path.basename(f)[:-3]
        inbound.setdefault(b, 0)
    for f in files:
        for m in link_re.finditer(open(f, encoding="utf-8").read()):
            t = os.path.basename(m.group(1).split("|")[0].strip())
            if t in inbound:
                inbound[t] += 1

    # assumption-audit: framing error は load-bearing(多くが依存)× grounding 明示的に脆弱
    # の交点で起きる。明示的に弱い grounding(abstract/assumption)だけ risk 重みにする。
    # grounding フィールド欠落は「未設定」で別扱い(legacy は暗黙 verified のこともあるので
    # backfill gap に回し、risk とは混ぜない)。node に現れない暗黙の前提は P5 critic の判断で拾う。
    GW_RISK = {"abstract": 3, "assumption": 4, "relaxed": 2, "lossy": 2}

    # A raw primary is "un-ingested" only if NO source node claims it. Source nodes
    # point at their original through the `source:` frontmatter field (not a
    # wikilink), so without this the already-ingested primaries keep showing up as
    # frontier fuel ── 46 of the live vault's 91 raw papers were already ingested.
    ingested_raw = set()
    for f in files:
        if f.startswith("raw" + os.sep):
            continue
        s = frontmatter(f).get("source", "").strip()
        if s:
            ingested_raw.add(os.path.normpath(s))

    orphans, single, missing_verdict, stale = [], [], [], []
    assumption_risk, missing_grounding, unrefuted_lb, unlocalized = [], [], [], []
    grounding_claim_violation, refute_missing_provenance = [], []
    yield_by_via = {}  # 生成源別の収率(yield-aware 配分の入力)
    for f in files:
        b = os.path.basename(f)[:-3]
        if b in ("index", "overview", "log", "STATUS", "TODO", "decisions", "assumptions", "dictionary"):
            continue  # generated / governance / definition-layer docs, not wiki nodes
        fm = frontmatter(f)
        typ = fm.get("type", "")
        n = inbound.get(b, 0)
        # via provenance を集計: source が生き残ったか(verdict 確定・load-bearing)を生成源別に
        if is_source(f, fm):
            via = fm.get("via", "").split("|")[0].strip().lower() or "(untagged)"
            y = yield_by_via.setdefault(via, {"count": 0, "verdict": 0, "load_bearing": 0})
            y["count"] += 1
            if fm.get("verdict") and fm.get("verdict") not in ("reference", "n/a"):
                y["verdict"] += 1
            if n >= 3:
                y["load_bearing"] += 1
        if n == 0 and os.path.normpath(f) not in ingested_raw:
            orphans.append(f)
        elif n == 1 and (typ == "method" or is_source(f, fm)):
            single.append(f)
        if is_source(f, fm) and not fm.get("verdict"):
            missing_verdict.append(f)
        # source の grounding 監査(concept/method は grounding 軸を持たないので対象外)
        if is_source(f, fm):
            g = fm.get("grounding", "").strip().lower()
            w = GW_RISK.get(g)
            if w and n >= 2:
                assumption_risk.append({"file": f, "inbound": n, "grounding": g, "risk": n * w})
            elif not g and n >= 3:
                missing_grounding.append({"file": f, "inbound": n})
            # refute gate: 依存される source(load-bearing)は反証パス生存の記録が要る。
            # refute フィールド(survived/weakened/refuted)未記録の高 inbound は gate 未通過。
            rf = fm.get("refute", "").strip().lower()
            vd = fm.get("verdict", "").strip().lower()
            if n >= 2 and not rf and vd not in ("reference", "context", "在圏外", "n/a"):
                unrefuted_lb.append({"file": f, "inbound": n, "verdict": vd or "(none)"})
            # fanout-INDEPENDENT claim/grounding invariant (does NOT gate on inbound):
            # a POSITIVE claim is legitimate only on primary-strength grounding.
            #   verdict=confirmed on non-primary grounding → promotion-gate violation
            #     (no confirmed / load-bearing from an abstract), regardless of fanout.
            #   refute=survived on non-primary grounding → mechanically impossible
            #     (a refutation pass cannot be *survived* on an abstract).
            # The n>=2 gates above miss low-fanout nodes; this one does not ── that is
            # exactly the hole a confirmed+survived abstract node at inbound<2 slips through.
            strong_g = g.startswith("pdf") or g == "code-read"
            if not strong_g and (vd == "confirmed" or rf == "survived"):
                claims = [c for c, on in (("verdict=confirmed", vd == "confirmed"),
                                          ("refute=survived", rf == "survived")) if on]
                grounding_claim_violation.append(
                    {"file": f, "grounding": g or "(none)", "claim": "+".join(claims), "inbound": n})
            # phase-close audit: a settled refute (survived/weakened/refuted) must record
            # WHICH separate executor settled it (refute_by), else a self-stamp and a
            # separate-executor verdict are indistinguishable after the fact. Forward
            # requirement; legacy nodes surface here as backfill (reported, not a switch).
            if rf in ("survived", "weakened", "refuted") and not fm.get("refute_by", "").strip():
                refute_missing_provenance.append({"file": f, "refute": rf, "inbound": n})
            # 一次取得の規律: ingest = ローカル化(無条件必須)。localization が pdf-saved:/cloned:
            # で始まらない source(未設定・空・unavailable:)は原典が手元に無い = 未ローカル。
            # load-bearing(inbound 大)ほど上に出す。unavailable は例外だが load-bearing 不可なので surface。
            loc = fm.get("localization", "").strip().lower()
            if not (loc.startswith("pdf-saved:") or loc.startswith("cloned:")):
                unlocalized.append({"file": f, "inbound": n, "localization": loc or "(none)"})
        ls = fm.get("last_searched")
        ttl = fm.get("refresh_ttl")
        if ls and ttl:
            try:
                due = datetime.date.fromisoformat(ls) + datetime.timedelta(days=int(re.sub(r"\D", "", ttl) or 0))
                if today >= due:
                    stale.append({"file": f, "last_searched": ls, "ttl": ttl})
            except Exception:
                pass

    # arrival-gap: the EXOGENOUS frontier source. The other four are all derived from
    # what the vault already holds (gap = holes in existing nodes, relatedness =
    # extensions of existing edges, citation = walking references BACKWARD in time,
    # freshness = REVISITING nodes already held). None of them can surface a recent
    # arrival that is unconnected to the current graph, so a loop running only on
    # those four silently stops seeing new work ── measured on a live vault: 32
    # papers across 2508-2512 but 11 across the six most recent months, and an
    # external survey named 15 relevant papers the frontier had never generated.
    # Signal: per-month corpus density over the recent window. A month at or below
    # the floor is frontier fuel ("sweep arrivals for <month>"), independent of
    # whether anything in the vault points at it.
    ARRIVAL_MONTHS, ARRIVAL_FLOOR = 6, 3
    month_counts = {}
    for f in files:
        m = re.match(r"(\d{2})(\d{2})\.\d{4,5}$", os.path.basename(f)[:-3])
        if m:
            month_counts[m.group(0)[:4]] = month_counts.get(m.group(0)[:4], 0) + 1
    recent = []
    y, mo = today.year % 100, today.month
    for _ in range(ARRIVAL_MONTHS):
        recent.append("%02d%02d" % (y, mo))
        mo -= 1
        if mo == 0: y, mo = y - 1, 12
    # Bootstrap guard: an empty/near-empty corpus is not arrival DEBT, it is cycle 1.
    # Debt means "this vault has a corpus but stopped seeing new months".
    arrival_gap = ([{"month": mm, "count": month_counts.get(mm, 0), "floor": ARRIVAL_FLOOR}
                    for mm in recent if month_counts.get(mm, 0) < ARRIVAL_FLOOR]
                   if sum(month_counts.values()) >= 10 else [])

    # quote-verified citation (scripts/quotes.py, imported so the normalization and
    # the quote syntax live in ONE place): a claim's verbatim span must actually
    # occur in its localized original. This is the check that makes "did you open
    # the original" machine-derivable instead of self-reported via `grounding`.
    q = quotes.scan()

    assumption_risk.sort(key=lambda x: -x["risk"])
    missing_grounding.sort(key=lambda x: -x["inbound"])
    unrefuted_lb.sort(key=lambda x: -x["inbound"])
    unlocalized.sort(key=lambda x: -x["inbound"])
    grounding_claim_violation.sort(key=lambda x: -x["inbound"])
    refute_missing_provenance.sort(key=lambda x: -x["inbound"])
    report = {
        "vault": a.vault,
        "today": today.isoformat(),
        "orphans": sorted(orphans),
        "single_inbound": sorted(single),
        "sources_missing_verdict": sorted(missing_verdict),
        "stale": stale,
        "assumption_risk": assumption_risk[:20],
        "missing_grounding": missing_grounding[:20],
        "unrefuted_load_bearing": unrefuted_lb[:20],
        "grounding_claim_violation": grounding_claim_violation[:20],
        "refute_missing_provenance": refute_missing_provenance[:20],
        # Lists are truncated to 20 like the other signals (they are a work queue,
        # not a census); the *_total scalars carry the true counts so the cycle
        # report does not silently understate how much citation debt is open.
        "sources_total": sum(y["count"] for y in yield_by_via.values()),
        # progress fingerprint: the counters that only move when a cycle does real
        # GROUNDED work (acquire a source, settle a verdict, land a checked quote).
        # gate.py carries it in its decaying trace and compares across cycles, so a
        # cycle that silently did nothing is distinguishable from one with nothing
        # left to do ── the donor (open_deep_research) conflates exactly these two:
        # a model that merely forgot to call a tool terminates the run identically
        # to one that deliberately finished (deep_researcher.py:248).
        "progress_fingerprint": {
            "sources": sum(y["count"] for y in yield_by_via.values()),
            "verdicts": sum(y["verdict"] for y in yield_by_via.values()),
            "quotes_ok": q["quotes_ok"],
        },
        "arrival_gap": arrival_gap,
        "quote_not_found": q["quote_not_found"][:20],
        "claim_without_quote": q["claim_without_quote"][:20],
        "quote_unresolvable": q["quote_unresolvable"][:20],
        "quote_not_found_total": len(q["quote_not_found"]),
        "claim_without_quote_total": len(q["claim_without_quote"]),
        "quote_unresolvable_total": len(q["quote_unresolvable"]),
        "quotes_ok": q["quotes_ok"],
        "unlocalized": unlocalized[:20],
        "yield_by_via": yield_by_via,
        "frontier_size": len(orphans) + len(single) + len(missing_verdict) + len(stale),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
