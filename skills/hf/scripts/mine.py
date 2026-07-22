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
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
