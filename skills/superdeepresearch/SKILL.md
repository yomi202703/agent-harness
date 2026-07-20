---
name: superdeepresearch
description: >-
  Exhaustive literature sweep on one question, run as a straight line: split the question, enumerate every arxiv hit in a date-partitioned window (never a top-N), union, triage abstracts, read the in-scope originals, append quoted ledger lines, write one report, hand it to the owner. Every reduction stage is named and reversible, and absence is claimable only from a proven partition. Fires when the owner wants a field covered exhaustively rather than sampled (「このテーマを網羅的に調べて」). Going further back in time happens only when the owner asks. Not for one-shot questions (use deep-strict / WebSearch).
---

# superdeepresearch

One run = one question = one report. The line is: split → enumerate → union → triage → read primaries → ledger → report → owner review. The owner is present at the end of every run; there is no unattended loop. The reasoning and the measurements behind every rule live in `_dev/decisions.md`, never inline here.

## Split
Turn the owner's question into 5-10 sub-questions before searching, and fix them for the run. They are the ledger's headings and the report's sections, so the axis you cut here is the axis the answer can be compared along. A flat list of topic phrases is not this: it looks like coverage and is not, because nothing tells you which part of the space it missed.

## Enumerate (never rank)
Agree the window before the first fetch. `sweep.py` refuses a span past one week unless `--window-days` states it on purpose, so the span appears in the command that ran. Offer spans with their counts and token cost; widen only on an explicit ask. Narrowing later costs no fetches, since date windows are disjoint and the shorter span is exactly the subset already enumerated, but it does not refund triage already spent.

Ranking does not concentrate a target, it spreads it: a paper's rank sits at a roughly constant fraction of the result set however the window is drawn, so a top-N sweep has `recall ~= N/total` and no other lever. Total hits is the only design variable.

    python3 ~/Projects/trawl/trawl.py enumerate --predicates preds.json \
        --since YYYY-MM-DD --out recs.json

- Narrowing axes divide in two. A semantic term (`abs:llm`, `abs:agent`) conditions on the very property being searched for, so it sheds count and coverage together. The date axis is independent of both, so it sheds count alone. Never buy count with a semantic term; never discard an over-budget predicate, bisect its window instead.
- Never put a bare year in a predicate. arxiv's `all:` spans the comments field, where venue acceptance lives, so a year promotes work that cleared review months ago and buries fresh preprints. `trawl.load_queries` rejects it.
- Absence is claimable from `total == returned` over a partition whose leaves sum to their parent. Never from "not in the top N".
- Prefer terms of art. Precision tracks the discriminative power of the rarest term, not query length: a distinctive term carries a long query, a polysemous one sinks a short one.
- Enumerate over `abs:`, never `all:`. `all:` spans comments and authors, where venue strings and surnames match words that say nothing about a paper's subject; it is the same seam that makes a year token match every accepted paper. When titles carry a term the abstracts phrase differently, add a `ti:` arm rather than widening back to `all:`. `sweep.py` rejects `all:`.
- Write the operator. A space is OR on this backend, not AND, so an unquoted multi-word predicate returns the union of its words and is dominated by the commonest one. Quote a phrase or spell out AND; `sweep.py` rejects a bare term sitting beside a field term.
- A quoted phrase loses its stopwords before matching, so a phrase distinguished only by them (`"speech-to-speech"`, `"any-to-any"`, `"end-to-end"`) collapses into a loose match on what remains. Anchor it with a content word. `sweep.py` rejects the collapsed form.
- Aim a phrase at two content words. Three or more demands an exact adjacency that is a titling convention rather than a topic boundary, so it sheds most of the field while looking precise. Correct it by dropping the generic word (`generation`, `model`, `language`), not by conjoining it: a generic word costs nothing to match, so AND'ing it back overshoots as far as the phrase undershot.

## Triage the abstracts
Enumeration returns an unordered set, so this layer is required, not an optimization. Abstracts ship free in the same response; never re-fetch them.

    python3 scripts/triage.py split recs.json --batch 200 --out batches/
    python3 scripts/triage.py check recs.json verdicts.json

Every enumerated id gets exactly one verdict (`in`/`out`) and one sentence of why, including the ones dropped. `check` must exit 0 before anything downstream runs: an agent handed hundreds of abstracts can silently drop some, and an unexplained drop breaks the one promise this skill makes about reduction.

Reading abstracts costs roughly 55k tokens per 150, so a broad month runs to several hundred thousand. When the window exceeds the budget, narrow the period and say so: report "this period holds N, the readable ceiling is M" and let the owner choose how far back to go. Never buy the shortfall with a semantic filter, and never sample silently.

## Read the primaries
Localize first, unconditionally: `trawl.py localize <id> --vault <v>` for arxiv, `trawl.py clone` for a repo or model (same `~/Projects/trawl` checkout as above; it is not on PATH). Then read the full text at `raw/arxiv/<id>.md`, not the `abstract` field in the meta json, which is the one thing handed to you unprompted and therefore the easy way to skip the paper. Before recording that an implementation contradicts a paper, open the paper: different numbers are usually different configurations, not a refutation.

A positive claim needs primary grounding. `verdict: confirmed` and `refute: survived` each require `grounding >= pdf_read`/`code-read`, whatever the fanout. A source carrying no result of its own takes `verdict: reference`, never `confirmed`. A settled `refute` names the separate executor that settled it in `refute_by`: a verdict a reader cannot tell apart from a self-stamp is not one.

## Ledger
Pick the span FIRST, then write the line it supports. A ledger line is one act, not a claim with a citation attached afterwards: choose a verbatim span of the localized original, then say what that span says and nothing wider. Writing the claim first and hunting a quote for it afterwards is how a span from the introduction ends up cited for a result in the ablations -- verbatim, so every check passes, and unrelated to the sentence the claim came from.

One span, one line. When a sentence carries two findings, it makes two lines with two spans; merging them is where a qualifier gets redistributed across results that do not share it.

Append the line under the sub-question it bears on. Format: `reference/vault-schema.md`. Never rewrite a past line; a reversal is a new `update` line. This layer is what survives the run, and the quote is what makes "did you open the original" machine-checkable instead of self-reported.

## Refute (a separate executor, before the report)
The executor that wrote a ledger line cannot settle whether it survives. Hand the load-bearing subset -- the sources two or more ledger lines depend on -- to a SECOND executor that reads the same localized originals adversarially and records `refute: survived | weakened | refuted` plus `refute_by` naming itself. A phase closes on an artifact from a separate executor, never on a self-stamp.

This is the stage that carries the weight the retired gate used to. Skipping it leaves `unrefuted_load_bearing` firing, which is the correct signal and not a nuisance: it says the claims the report leans hardest on have been read once, by the reader who already believed them.

## Report
Name the form before choosing a template (`design/forms.md`). Body form is 12 (comparison across many instances); form 16 (reduction as an explicit, named, reversible stage) is required, so open with `enumerated N → unique M → in-scope K → read J` and let the owner see what was dropped and where to push back. Skeleton `design/templates/editorial.html`, register logic, then `design/predelivery.py`.

## Check, then hand it over
Run from the skill directory; `scripts/` lives with the skill, not in the vault.

    python3 scripts/grounding.py --vault <v>        # localization, verdicts, quotes, dead links
    python3 scripts/current_numbers.py --vault <v>  # every report number is carried by a quote

Numbers get rounded and qualifiers get dropped when claims are summarized, not when they are quoted, so the report is the layer that needs auditing against the ledger.

The owner review is a gate, not a courtesy: the run ends by handing over the report, and going further back in time happens only when the owner asks.

## Open (decide from a real run, not from argument)
Three A/B questions, judged by diffing real outputs, with no answer key: a fresh agent argues which is better and the owner confirms. Plan: `_dev/plan/linear-pipeline.md`.
- Ledger anchor: sub-question / paper / claim. Default sub-question.
- Triage batch size: one reader for the whole set vs several splits.
- Triage input: abstract only vs abstract + comments.
