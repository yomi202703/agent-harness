---
name: superdeepresearch
description: >-
  Exhaustive literature sweep on one question, run as a straight line: split the question, enumerate every arxiv hit in a date-partitioned window (never a top-N), union, triage abstracts, read the in-scope originals, append quoted ledger lines, write one report, hand it to the owner. Every reduction stage is named and reversible, and absence is claimable only from a proven partition. Fires when the owner wants a field covered exhaustively rather than sampled (「このテーマを網羅的に調べて」). Going further back in time happens only when the owner asks. Not for one-shot questions (use deep-strict / WebSearch).
---

# superdeepresearch

One run = one question = one report. The line is: split → enumerate → union →
triage → read primaries → ledger → report → owner review. The owner is present at
the end of every run; there is no unattended loop. The WHY and the measurements
behind every rule live in `_dev/decisions.md`, never inline here.

## Split
Turn the owner's question into 5-10 sub-questions before searching, and fix them
for the run. They are the ledger's headings and the report's sections, so the
axis you cut here is the axis the answer can be compared along. A flat list of
topic phrases is not this: it looks like coverage and is not, because nothing
tells you which part of the space it missed.

## Enumerate (never rank)
Ranking does not concentrate a target, it spreads it: a paper's rank sits at a
roughly constant fraction of the result set however the window is drawn, so a
top-N sweep has `recall ~= N/total` and no other lever. Total hits is the only
design variable.

    python3 ~/Projects/trawl/trawl.py enumerate --predicates preds.json \
        --since YYYY-MM-DD --out recs.json

- Narrowing axes divide in two. A SEMANTIC term (`abs:llm`, `abs:agent`)
  conditions on the very property being searched for, so it sheds count and
  coverage together. The DATE axis is independent of both, so it sheds count
  alone. Never buy count with a semantic term; never discard an over-budget
  predicate, bisect its window instead.
- Never put a bare year in a predicate. arxiv's `all:` spans the comments field,
  where venue acceptance lives, so a year promotes work that cleared review
  months ago and buries fresh preprints. `trawl.load_queries` rejects it.
- Absence is claimable from `total == returned` over a partition whose leaves sum
  to their parent. Never from "not in the top N".
- Prefer terms of art. Precision tracks the discriminative power of the RAREST
  term, not query length: a distinctive term carries a long query, a polysemous
  one sinks a short one.

## Triage the abstracts
Enumeration returns an unordered set, so this layer is required, not an
optimization. Abstracts ship free in the same response; never re-fetch them.

    python3 scripts/triage.py split recs.json --batch 200 --out batches/
    python3 scripts/triage.py check recs.json verdicts.json

Every enumerated id gets exactly one verdict (`in`/`out`) and one sentence of
why, including the ones dropped. `check` must exit 0 before anything downstream
runs: an agent handed hundreds of abstracts can silently drop some, and an
unexplained drop breaks the one promise this skill makes about reduction.

When the abstract budget cannot cover the window (~55k tokens per 150 abstracts,
so a broad month can reach ~900k), NARROW THE PERIOD and say so: report "this
period holds N, the readable ceiling is M" and let the owner choose how far back
to go. Never buy the shortfall with a semantic filter, and never sample silently.

## Read the primaries
Localize first, unconditionally: `trawl.py localize <id> --vault <v>` for arxiv,
`trawl.py clone` for a repo or model (same `~/Projects/trawl` checkout as above;
it is not on PATH). Then read the full text at `raw/arxiv/<id>.md` -- not the
`abstract` field in the meta json, which is the one thing handed to you
unprompted and therefore the easy way to skip the paper. Before recording that an
implementation contradicts a paper, open the paper: different numbers are usually
different configurations, not a refutation.

A positive claim needs primary grounding. `verdict: confirmed` and
`refute: survived` each require `grounding >= pdf_read`/`code-read`, whatever the
fanout. A source carrying no result of its own takes `verdict: reference`, never
`confirmed`. A settled `refute` names the separate executor that settled it in
`refute_by` -- a verdict a reader cannot tell apart from a self-stamp is not one.

## Ledger
Append one dated line per finding under the sub-question it bears on, citing a
VERBATIM span of the localized original. Format: `reference/vault-schema.md`.
Never rewrite a past line; a reversal is a new `update` line. This layer is what
survives the run, and the quote is what makes "did you open the original"
machine-checkable instead of self-reported.

## Report
Name the form before choosing a template (`design/forms.md`). Body form is 12
(comparison across many instances); form 16 (reduction as an explicit, named,
reversible stage) is REQUIRED -- open with `enumerated N → unique M → in-scope K
→ read J` so the owner can see what was dropped and where to push back. Skeleton
`design/templates/editorial.html`, register logic, then `design/predelivery.py`.

## Check, then hand it over
    python3 scripts/grounding.py --vault <v>      # localization, verdicts, quotes, dead links
    python3 scripts/current_numbers.py --vault <v>  # every number in the report is carried by a quote

Numbers get rounded and qualifiers get dropped in the SUMMARY, not in the quoted
lines -- a live run put four wrong claims in prose while every quote beside them
was correct. That layer is the report now, which is why it is checked here.

The owner review is a gate, not a courtesy: the run ends by handing over the
report, and going further back in time happens only when the owner asks for it.

## Open (decide from a real run, not from argument)
Three A/B questions, judged by diffing real outputs -- no answer key, a fresh
agent argues which is better and the owner confirms. Plan:
`_dev/plan/linear-pipeline.md`.
- Ledger anchor: sub-question / paper / claim. Default sub-question.
- Triage batch size: one reader for the whole set vs several splits.
- Triage input: abstract only vs abstract + comments.
