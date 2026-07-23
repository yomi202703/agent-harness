#!/usr/bin/env python3
"""Vocabulary mine over GitHub repository search (Task 7).

    mine.py harvest --query-file query.txt --out mined.json
    mine.py sheet mined.json --out approval.md

This is a MINE, not a coverage claim. GitHub's own search API saturates at
1000 retrievable results (reference/api-facts.md's "search saturation"
measurement: total_count 239 in the worked example, but the same hard wall
sits at a fixed offset regardless of total_count -- page 10 (per_page=100)
is the last addressable page, page 11 always 422s with "Only the first 1000
search results are available"). A query broad enough to describe a topic in
one sentence routinely returns a total_count in the tens or hundreds of
thousands, so `harvest` never claims to have looked at everything matching
the want -- it pages through a best-match-ranked sample (up to `--want`,
hard-capped at 1000) and tallies which topics and name-tokens recur in that
sample. Those tallies are candidate ARMS for sweep.py, not a result set.

Field scope, measured (2026-07-23, this task, not yet in api-facts.md since
that file is another agent's to amend): the interface calls for searching
name/description/readme. GitHub's `in:name,description,readme` qualifier
does reach all three fields, but on an unquoted multi-word query it degrades
to a loose per-term match across those fields rather than tightening
anything -- the same 4-word want went from total_count 483 (no `in:`
qualifier, GitHub's own default field set) to 114196 (`in:name,description,
readme`, same words, unquoted) to 1 (the whole sentence force-quoted as one
phrase, too narrow to be useful). Sampling the loose-`in:` query's own top
results by best-match relevance still names real, on-topic repos (mem0ai/
mem0, langchain-ai/langgraph, TauricResearch/TradingAgents all appeared in
the top 10 for "LLM agent memory framework"), so the qualifier is kept: a
vocabulary mine cares about what recurs across a wide relevant-ish sample,
not about tightening total_count. What must NOT be done is quoting the
whole want as one literal phrase (the 1-result case above) -- `harvest`
never does that.

Every query parameter this module sends is `q` (plus `per_page`/`page`);
there is no equivalent here of hf's BROKEN_PARAMS trap, because repository
search takes no other mining-relevant parameter -- sort is asked for
explicitly by name in `sheet`'s live-count probe and by sweep.py's arm walk,
never left to silently do something else (see sweep.py's own docstring for
the sort=created finding).
"""
import argparse
import collections
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ghapi

CAP = 1000          # measured: reference/api-facts.md "## search saturation"
                    # -- hand-copied, not parsed from that file; re-check this
                    # number by eye if that section's own number ever moves.
PAGE = 100           # per_page ceiling GitHub accepts for /search/repositories
FIELD_QUALIFIER = "in:name,description,readme"

# A live-count sheet probe is one extra /search/repositories call per
# candidate (per_page=1, just to read total_count) -- see cmd_sheet. Spacing
# them out respects the measured `search` bucket (limit 30/min, api-facts.md
# "rate limits"): 30/min allows one call every 2s with room to spare.
SHEET_PROBE_SLEEP_S = 2

# Heuristic markers for the approval sheet, not measured thresholds and not
# filters -- nothing here drops a candidate, it only labels one for the human
# approving arms. "oversized" (> CAP) is informational: sweep.py's date-split
# handles it automatically. "generic" (>= GENERIC_LIVE_MIN) is a caution: a
# topic this broad would need dozens of date-slices to sweep and is unlikely
# to describe the want specifically. GENERIC_LIVE_MIN is picked, not
# measured -- documented here rather than smuggled in unlabeled.
GENERIC_LIVE_MIN = 20000

# Tokens that recur in almost every repo name regardless of topic and would
# make a useless "query" arm on their own. Hand-picked, not measured; kept
# short and named here so a reader can see exactly what was dropped and why.
NAME_STOPWORDS = frozenset({
    "the", "and", "for", "with", "using", "from", "into", "a", "an", "of",
    "to", "in", "on", "app", "apps", "cli", "sdk", "api", "lib", "tool",
    "tools", "toolkit", "project", "projects", "demo", "example",
    "examples", "test", "tests", "new", "old", "v1", "v2", "v3", "official",
    "template", "boilerplate", "starter", "sample", "samples",
})

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize_name(name):
    """Split a repo name into lowercase alnum tokens, dropping stopwords and
    anything shorter than 3 characters (single/double-letter fragments from
    splitting kebab/snake/dot-case are not useful query candidates)."""
    if not name:
        return []
    tokens = _TOKEN_RE.findall(name.lower())
    return [t for t in tokens if len(t) >= 3 and t not in NAME_STOPWORDS]


def _topics_of(item):
    raw = item.get("topics")
    if isinstance(raw, list):
        return [t.strip() for t in raw if t and t.strip()]
    return []


def topic_tally(items):
    """Counter of topic strings across items' `topics` field, one count per
    repo per topic (a topic repeated on one repo's topics list -- it
    shouldn't be, but defensively -- is not double counted)."""
    counts = collections.Counter()
    for item in items:
        for topic in set(_topics_of(item)):
            counts[topic] += 1
    return counts


def name_token_tally(items):
    """Counter of name-tokens across items' `name` field, one count per repo
    per token."""
    counts = collections.Counter()
    for item in items:
        for tok in set(tokenize_name(item.get("name", ""))):
            counts[tok] += 1
    return counts


def candidate_tally(items):
    """Merge topic_tally and name_token_tally into one ranked candidate
    list: [{"value", "kind", "mined"}, ...], most-mined first. "topic"
    candidates and "query" candidates are disjoint namespaces here (a topic
    tally and a name-token tally are never merged into one count even if the
    same string appears in both), because they become different arm kinds
    in arms.json and a sweep walks them with different queries
    (`topic:value` vs a free-text `value`)."""
    out = []
    for value, n in topic_tally(items).items():
        out.append({"value": value, "kind": "topic", "mined": n})
    for value, n in name_token_tally(items).items():
        out.append({"value": value, "kind": "query", "mined": n})
    out.sort(key=lambda c: (-c["mined"], c["kind"], c["value"]))
    return out


def _search_url(q, page=1, per_page=PAGE, sort=None, order=None):
    params = [("q", q), ("per_page", str(per_page)), ("page", str(page))]
    if sort:
        params += [("sort", sort), ("order", order or "desc")]
    return "/search/repositories?" + urllib.parse.urlencode(params)


def harvest(query, want=500, fetch=None):
    """Pull up to `want` items (hard ceiling CAP) for `query`, over
    name/description/readme (FIELD_QUALIFIER), and report whether the query
    saturated the retrievable cap. `fetch(url) -> (status, headers, body)`,
    same contract as ghapi.get -- default is the real one."""
    fetch = fetch or ghapi.get
    want = min(want, CAP)
    q = f"{query} {FIELD_QUALIFIER}"
    items, total = [], None
    page = 1
    while len(items) < want:
        status, _headers, body = fetch(_search_url(q, page=page))
        if status != 200:
            raise RuntimeError(
                f"search failed status={status} q={q!r} body={str(body)[:200]}")
        if total is None:
            total = body.get("total_count", 0)
        page_items = body.get("items") or []
        if not page_items:
            break
        items.extend(page_items)
        if len(page_items) < PAGE:
            break
        page += 1
        time.sleep(SHEET_PROBE_SLEEP_S)  # same search quota as the sheet probes
        if page > 10:  # measured cap: page 11 always 422s
            break
    total = total or 0
    return {
        "query": query,
        "field_qualifier": FIELD_QUALIFIER,
        "total_count": total,
        "saturated": total >= CAP,
        "items": items[:want],
    }


def _live_total_count(kind, value, fetch=None):
    fetch = fetch or ghapi.get
    q = f"topic:{value}" if kind == "topic" else f"{value} {FIELD_QUALIFIER}"
    status, _headers, body = fetch(_search_url(q, page=1, per_page=1))
    if status != 200:
        return None
    return body.get("total_count", 0)


def render_sheet(mined, live_counts):
    """The candidate-arms approval sheet. `live_counts` is {value: total_count
    or None} for every candidate actually probed (mirrors mine's own
    "not measured" convention: a probe that failed is None, never a silent
    zero)."""
    out = []
    out.append("# arm approval: %s" % mined["query"])
    out.append("")
    out.append("This is a vocabulary mine, not a coverage claim: the table "
                "below tallies topics and name-tokens across a best-match "
                "sample of the search below, not an exhaustive result set.")
    out.append("")
    out.append("mined query: `%s %s`" % (mined["query"], mined["field_qualifier"]))
    out.append("")
    out.append("total_count: %d%s  --  items actually read: %d" % (
        mined["total_count"],
        "  SATURATED (sample only, not the full result set)" if mined["saturated"] else "",
        len(mined["items"])))
    out.append("")
    out.append("## candidate arms")
    out.append("")
    out.append("| value | kind | mined | live total_count | flags |")
    out.append("| --- | --- | ---: | ---: | --- |")
    for c in mined["candidates"]:
        value, kind = c["value"], c["kind"]
        live = live_counts.get(value)
        flags = []
        if live is None:
            live_text = "?"
        else:
            live_text = str(live)
            if live > CAP:
                flags.append("oversized (needs date-split, see sweep.py)")
            if live >= GENERIC_LIVE_MIN:
                flags.append("generic (>= %d live -- likely too broad to "
                             "usefully bound a sweep)" % GENERIC_LIVE_MIN)
        out.append("| `%s` | %s | %d | %s | %s |" % (
            value, kind, c["mined"], live_text, "; ".join(flags)))
    if mined["candidates"]:
        out.append("")
        out.append("Approving a row here means adding `{\"kind\": \"%s\", "
                    "\"value\": \"...\"}` to arms.json for sweep.py -- a table "
                    "row is not itself a sweep." % mined["candidates"][0]["kind"])
    return "\n".join(x for x in out if x is not None) + "\n"


def cmd_harvest(args):
    query = Path(args.query_file).read_text(encoding="utf-8").strip()
    if not query:
        sys.exit(f"--query-file {args.query_file} is empty; the want is the run's contract")
    got = harvest(query, want=args.want)
    got["candidates"] = candidate_tally(got["items"])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(got, indent=1))
    print(f"query      : {got['query']}")
    print(f"total_count: {got['total_count']}"
          + ("  SATURATED" if got["saturated"] else ""))
    print(f"items read : {len(got['items'])}")
    print(f"candidates : {len(got['candidates'])} -> {args.out}")
    return 0


def cmd_sheet(args):
    mined = json.loads(Path(args.mined).read_text())
    mined = dict(mined, candidates=mined["candidates"][:args.top])
    live_counts = {}
    for c in mined["candidates"]:
        live_counts[c["value"]] = _live_total_count(c["kind"], c["value"])
        time.sleep(SHEET_PROBE_SLEEP_S)
    sheet = render_sheet(mined, live_counts)
    Path(args.out).write_text(sheet)
    print(sheet)
    print(f"\nwritten to {args.out}. Post it in full and stop for approval.")
    return 0


def main():
    ap = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    h = sub.add_parser("harvest", help="mine candidate arms from a search sample")
    h.add_argument("--query-file", required=True, dest="query_file",
                   help="path to a one-sentence want")
    h.add_argument("--want", type=int, default=500)
    h.add_argument("--out", required=True)
    h.set_defaults(func=cmd_harvest)

    s = sub.add_parser("sheet", help="build the approval sheet from mined candidates")
    s.add_argument("mined")
    s.add_argument("--top", type=int, default=15)
    s.add_argument("--out", required=True)
    s.set_defaults(func=cmd_sheet)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
