#!/usr/bin/env python3
"""Mine the community's tag vocabulary out of README full-text search.

    mine.py harvest "QUERY" --want 500 --out mined.json
    mine.py sheet mined.json --out approval.md          (Task 3)

Full-text search is the only instrument that reads model cards, and it is not
an enumerable one: `estimatedTotalHits` saturates at exactly 1000 and skip=1000
returns nothing, so a realistic topical query hands back a relevance-ranked
sample of unknown coverage. Eight of ten realistic queries measured saturate.
Adding words does not reliably narrow it either, and matching is fuzzy at the
token level.

So it is not used as the pool. It is used to learn which tags the community
actually writes, and those tags are then walked to exhaustion on /api/models,
which is enumerable. Terms like `dflash`, `eagle3` and `speculators` come out
of this and no one would have guessed them.

Every query parameter except q / limit / skip / type is a trap: `filter=` is
accepted and matches nothing at all, and pipeline_tag / author / library / sort
/ language / license / matchingStrategy are accepted and silently ignored,
returning a hit list identical to the unparameterised query. Passing one is
refused here rather than producing a result that looks filtered and is not.
"""
import argparse
import collections
import json
import sys
import urllib.parse

import hfapi

FULLTEXT = hfapi.API + "/search/full-text"
PAGE = 100          # the endpoint rejects limit>100 with HTTP 400
CAP = 1000          # skip=1000 returns nothing; estimatedTotalHits saturates here

BROKEN_PARAMS = frozenset({
    "filter", "pipeline_tag", "author", "library", "sort", "direction",
    "language", "license", "matchingStrategy", "facetFilters", "filters",
})

# Tag classes that are never candidate arms: they describe packaging, not topic.
NOISE_PREFIXES = ("license:", "region:", "base_model:", "dataset:", "deploy:")
NOISE_EXACT = frozenset({
    "transformers", "safetensors", "pytorch", "tf", "jax", "onnx", "gguf",
    "endpoints_compatible", "text-generation-inference", "autotrain_compatible",
    "custom_code", "conversational", "model-index", "eval-results",
    "text-embeddings-inference", "xet",
})


def refuse_broken(params):
    """Stop before the request. See the module docstring for why each one lies."""
    bad = sorted(set(params) & BROKEN_PARAMS)
    if bad:
        raise ValueError(
            "full-text search ignores or breaks on these parameters, so a run "
            "that passes them reports a filtered result that was never "
            "filtered: %s. Narrow the query text instead." % ", ".join(bad))


def fulltext_url(query, limit=PAGE, skip=0):
    params = [("q", query), ("type", "model"),
              ("limit", str(min(limit, PAGE))), ("skip", str(skip))]
    return FULLTEXT + "?" + urllib.parse.urlencode(params)


def harvest(query, want=500, fetch=None):
    """Pull up to `want` hits (hard ceiling 1000) and report whether it saturated."""
    fetch = fetch or hfapi.fetch_page
    want = min(want, CAP)
    hits, estimated, skip = [], None, 0
    while len(hits) < want:
        payload, _headers = fetch(fulltext_url(query, PAGE, skip))
        if estimated is None:
            estimated = payload.get("estimatedTotalHits")
        page = payload.get("hits") or []
        if not page:
            break
        hits.extend(page)
        skip += PAGE
        if skip >= CAP:
            break
    return {"query": query, "estimated": estimated or 0,
            "saturated": (estimated or 0) >= CAP, "hits": hits[:want]}


def _tags_of(hit):
    raw = hit.get("tags")
    if isinstance(raw, list):
        return [t.strip() for t in raw if t and t.strip()]
    return [t.strip() for t in (raw or "").split(",") if t.strip()]


def tag_frequency(hits, drop_prefixes=NOISE_PREFIXES, drop_exact=NOISE_EXACT):
    """Candidate arms, most frequent first. arxiv: ids survive; other prefixes do not."""
    counts = collections.Counter()
    for hit in hits:
        for tag in set(_tags_of(hit)):
            if tag.startswith("arxiv:"):
                counts[tag] += 1
                continue
            if tag in drop_exact or tag.startswith(drop_prefixes):
                continue
            counts[tag] += 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def _fulltext_params(args):
    """The subset of a CLI namespace that would actually reach full-text as
    query parameters. `harvest` only ever forwards the query text itself
    (`q`); everything else on the namespace - `want`, `out`, flags a later
    subcommand adds - is local to the CLI and never crosses the wire, so it
    must not be checked against BROKEN_PARAMS just because a name collides."""
    return {"q": args.query}


TAGS_BY_TYPE = hfapi.API + "/models-tags-by-type"
SWALLOW = 0.8       # |A cap B| / |B| at or above this makes A a superset arm


def neighbourhood(tag):
    """Case and separator variants of a tag, excluding the tag itself.

    Tag names are case-sensitive literal strings and the variants are disjoint
    populations, not aliases: eagle3=164 while Eagle3=13, mtp=1044 while MTP=55,
    dflash=244 while DFlash=4. The uppercase buckets are essentially NVIDIA's
    official speculative-decoding release line. Mining cannot surface them, and
    the "an arm returning 0 is an error" guard cannot either, because a case
    variant returns nonzero-but-wrong. Probing is the only thing that finds them.
    """
    if tag.startswith("arxiv:"):
        return []
    seeds = {tag, tag.lower(), tag.upper(), tag.title()}
    out = set()
    for seed in seeds:
        for sep in ("-", "_", " "):
            body = seed.replace("-", sep).replace("_", sep) if sep != " " else \
                seed.replace("-", " ").replace("_", " ")
            out.add(body)
    out.discard(tag)
    return sorted(out)


def language_codes(fetch=None):
    """The `language` bucket of the tag taxonomy, for collision checks.

    The tag namespace is flat, so a short community tag can collide with an
    ISO-639-3 code. `mtp` is both "multi-token prediction" and Wichi Lhamtes
    Nocten, and 14 massively multilingual models land in that arm as a result.
    """
    fetch = fetch or hfapi.fetch_page
    payload, _ = fetch(TAGS_BY_TYPE)
    return {entry.get("id") for entry in payload.get("language", [])}


def arm_members(tags, fetch=None):
    """id sets per arm, walked to exhaustion. The only way to know the real union."""
    out = {}
    for tag in tags:
        rows = hfapi.walk(hfapi.models_url(filters=[tag], expand=()), fetch=fetch)
        out[tag] = {row["id"] for row in rows}
    return out


def overlap_matrix(members):
    """m[a][b] = share of arm b that arm a already contains."""
    out = {}
    for a, ids_a in members.items():
        out[a] = {}
        for b, ids_b in members.items():
            if a == b or not ids_b:
                continue
            out[a][b] = len(ids_a & ids_b) / len(ids_b)
    return out


def render_sheet(mined, live, variants, collisions, members):
    """The approval sheet. Marginal counts alone do not describe what is being approved."""
    union = set()
    for ids in members.values():
        union |= ids
    rows = sum(len(ids) for ids in members.values())
    matrix = overlap_matrix(members)

    out = []
    out.append("# arm approval: %s" % mined["query"])
    out.append("")
    out.append("full-text estimatedTotalHits: %s%s" % (
        mined["estimated"], "  SATURATED" if mined["saturated"] else ""))
    if mined["saturated"]:
        out.append("")
        out.append("This query saturated the 1000-result ceiling, so the mining "
                   "below happened over a relevance-ranked sample of unknown "
                   "coverage, not over everything that matches.")
    out.append("")
    out.append("## candidates")
    out.append("")
    out.append("| tag | mined | live | variants found | note |")
    out.append("| --- | ----: | ---: | --- | --- |")
    for entry in mined["candidates"]:
        tag = entry["tag"]
        var = variants.get(tag) or {}
        var_text = ", ".join("%s=%d" % (k, v) for k, v in sorted(var.items())) or "-"
        note = "collides with a language code" if tag in collisions else ""
        out.append("| `%s` | %d | %s | %s | %s |" % (
            tag, entry["mined"], live.get(tag, "?"), var_text, note))
    flagged = {entry["tag"] for entry in mined["candidates"]} & collisions
    unflagged = collisions - flagged
    if unflagged:
        out.append("")
        out.append("Also flagged as language-code collisions: %s"
                   % ", ".join(sorted(unflagged)))
    out.append("")
    out.append("## what these arms actually produce")
    out.append("")
    out.append("- union: %d distinct models" % len(union))
    out.append("- rows if every arm gets its own section: %d (%.2fx duplication)"
               % (rows, (rows / len(union)) if union else 0))
    out.append("")
    out.append("## containment: share of the column arm already inside the row arm")
    out.append("")
    names = sorted(members)
    out.append("| | " + " | ".join("`%s`" % n for n in names) + " |")
    out.append("| --- |" + " ---: |" * len(names))
    for a in names:
        cells = ["-" if a == b else "%.2f" % matrix[a].get(b, 0.0) for b in names]
        out.append("| `%s` | " % a + " | ".join(cells) + " |")
    out.append("")
    out.append("An arm at or above %.2f against another, and larger than it, is a "
               "category rather than a method and will be rendered as a residual."
               % SWALLOW)
    return "\n".join(out) + "\n"


def cmd_sheet(args):
    mined = json.load(open(args.mined, encoding="utf-8"))
    tags = [c["tag"] for c in mined["candidates"][:args.top]]
    members = arm_members(tags)
    live = {t: len(ids) for t, ids in members.items()}
    langs = language_codes()
    collisions = {t for t in tags if t in langs}
    variants = {}
    for tag in tags:
        found = {}
        for variant in neighbourhood(tag):
            rows = hfapi.walk(hfapi.models_url(filters=[variant], expand=()))
            if rows:
                found[variant] = len(rows)
        if found:
            variants[tag] = found
    sheet = render_sheet(mined, live, variants, collisions, members)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(sheet)
    print(sheet)
    print("\nwritten to %s. Post it in full and stop for approval." % args.out)
    return 0


def cmd_harvest(args):
    refuse_broken(_fulltext_params(args))
    got = harvest(args.query, want=args.want)
    got["candidates"] = [{"tag": t, "mined": n} for t, n in tag_frequency(got["hits"])]
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(got, fh, ensure_ascii=False, indent=1)
    print("query      : %s" % got["query"])
    print("estimated  : %s%s" % (got["estimated"],
                                 "  SATURATED" if got["saturated"] else ""))
    print("hits read  : %d" % len(got["hits"]))
    print("candidates : %d  -> %s" % (len(got["candidates"]), args.out))
    return 0


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(required=True)
    h = sub.add_parser("harvest", help="mine candidate arms from README full-text")
    h.add_argument("query")
    h.add_argument("--want", type=int, default=500)
    h.add_argument("--out", required=True)
    h.set_defaults(func=cmd_harvest)
    s = sub.add_parser("sheet", help="build the approval sheet from mined candidates")
    s.add_argument("mined")
    s.add_argument("--top", type=int, default=12)
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_sheet)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
