#!/usr/bin/env python3
"""frontier gap report for a superdeepresearch vault.
Emits JSON: orphans, single-inbound nodes, sources missing verdict, stale nodes,
assumption_risk, missing_grounding, unrefuted_load_bearing, grounding_claim_violation
(fanout-independent: positive claim on non-primary grounding), refute_missing_provenance
(settled refute with no refute_by), unlocalized, yield_by_via.
Usage: gaps.py --vault PATH [--today YYYY-MM-DD]
"""
import os, re, glob, json, argparse, datetime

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

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--today", default=None)
    a = ap.parse_args()
    os.chdir(a.vault)
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    files = [f for f in glob.glob("**/*.md", recursive=True) if os.path.basename(f) not in ("CLAUDE.md", "board.md")]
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
        if typ == "source":
            via = fm.get("via", "").split("|")[0].strip().lower() or "(untagged)"
            y = yield_by_via.setdefault(via, {"count": 0, "verdict": 0, "load_bearing": 0})
            y["count"] += 1
            if fm.get("verdict") and fm.get("verdict") not in ("reference", "n/a"):
                y["verdict"] += 1
            if n >= 3:
                y["load_bearing"] += 1
        if n == 0:
            orphans.append(f)
        elif n == 1 and typ in ("method", "source"):
            single.append(f)
        if typ == "source" and not fm.get("verdict"):
            missing_verdict.append(f)
        # source の grounding 監査(concept/method は grounding 軸を持たないので対象外)
        if typ == "source":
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
        "unlocalized": unlocalized[:20],
        "yield_by_via": yield_by_via,
        "frontier_size": len(orphans) + len(single) + len(missing_verdict) + len(stale),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
