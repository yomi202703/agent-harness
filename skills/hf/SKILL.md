---
name: hf
description: >-
  Find models on the HuggingFace Hub for a stated purpose, and hand back one folded page rather than a ranked list. Full-text search over model cards saturates at 1000 and cannot be paged past it, so it is mined for the tags the community actually writes; those tags, plus arxiv paper-id tags as a second orthogonal instrument, are walked to exhaustion on the enumerable endpoint. Per-arm exhaustion is proved and said so; topical coverage is never claimed, because the arms are voluntary strings rather than a partition. Nothing is dropped for being off-topic: rows are labelled and folded by upstream lineage, and only what is measurably dead or stale is cut, offline, so the line can move without refetching. One approval stop, on the arms. Fires when the owner wants candidates for a capability (「こういうことができるモデル探して」, "what is out there for X"). Not for looking up one model already known by name (fetch it directly), and not for papers (use arxiv).
---

# hf

Find models on the HuggingFace Hub for a stated purpose. Two orthogonal
instruments over an enumerable index, one approval stop, and a page that folds
rather than filters. Reasoning lives in `_dev/decisions.md`; the measurements
behind every number here are in `reference/api-facts.md`.

## What this proves and what it does not

An arm walked until its cursor runs out is complete, and that is the only
completeness claim available. Arms are voluntary strings in an unmoderated label
space, not a partition, so topical coverage is never claimed. Do not let a report
sentence upgrade the first into the second.

The cost of blurring them was measured: the seven-tag union for speculative
decoding holds 1,727 models and excludes `yuhuili/EAGLE-LLaMA3.1-Instruct-8B`
(619,972 downloads) and `yuhuili/EAGLE3-LLaMA3.1-Instruct-8B` (395,881), the
EAGLE authors' own reference checkpoints, whose tags are `pytorch`, `llama`,
three `arxiv:` ids and a license. The union's own top model has 24,460.

## Settle the want first

Ask a few questions and write the settled want verbatim into the vault
`STATUS.md` under `## want`. Every prompt downstream is generated from that
section, never hand-written. One question at a time.

## Mine the vocabulary, do not pool it

    python3 scripts/mine.py harvest "QUERY" --want 500 --out mined.json
    python3 scripts/mine.py sheet mined.json --top 12 --out approval.md

Full-text search reads model cards and is the only thing that does, but it
saturates at 1,000 on eight of ten realistic queries and `skip=1000` returns
nothing. So it is a vocabulary mine, not a pool: it tells you the community
writes `dflash`, `eagle3` and `speculators`, and those walk to exhaustion.

Post `approval.md` in full and stop. That stop is the approval, and it holds
because an agent cannot author the owner's turn. The sheet carries the union,
the row count, the containment matrix, the case and separator variants, and the
language-code collisions, because per-arm counts alone do not distinguish seven
arms totalling 3,111 distinct models from seven totalling 1,727 with 58% overlap.

Two things on the sheet always need a ruling. Variants like `Eagle3` (13),
`MTP` (55) and `DFlash` (4) are disjoint populations holding NVIDIA's official
line, and mining cannot see them. A tag that collides with an ISO-639-3 code
(`mtp` is also Wichi Lhamtes Nocten) drags multilingual models into the arm.

Always add `arxiv:<paper-id>` arms. One instrument is not enough to look at a
topic, and paper ids are what the arxiv skill already produces.

## Enumerate

    python3 scripts/enumerate.py sweep --arms arms.json --out recs.json --manifest manifest.json
    python3 scripts/enumerate.py lineage recs.json --out lineage.json

Walks sort by `createdAt`, always. The default sort keys the cursor on
`trendingScore`, which is recomputed while the walk runs, so records can be
skipped or repeated; `createdAt` keys it on the immutable `_id`, and hands you
the watermark for free. An arm that returns nothing stops the run.

## Floor, label, bake

    python3 scripts/floor.py apply recs.json --today YYYY-MM-DD --out kept.json --stats floor.json
    python3 scripts/label.py prompt "QUERY" --out label-prompt.md
    python3 scripts/label.py split kept.json --batch 100 --out batches/
    python3 scripts/label.py check kept.json labels.json
    python3 scripts/mine.py residue mined.json recs.json --out residue.json
    python3 scripts/bake.py render --kept kept.json --labels labels.json \
        --manifest manifest.json --lineage lineage.json --floor floor.json \
        --query "QUERY" --out report.html --residue residue.json

The floor drops what is measurably dead or stale, never what is off-topic, and
it runs offline so moving the line costs zero requests. Its six constants are
measured, not chosen; they live in `floor.py` and a run does not move them. A
record whose `createdAt` cannot be read as a complete date is dropped too, but
under a third reason of its own, `unknown-date`, kept apart from the two
reasons that mean provably old and unused, so the breakdown never overstates
how much of the drop was actually staleness.

Labelling never drops a row. That is what makes a dirty arm usable: `filter=eagle`
holds 67 draft models no other arm reaches alongside two unrelated NVIDIA
vision-language models, and a label lets both onto the page in different places.
`label.py check` must exit 0 before baking, because a silent drop is the one
catastrophic failure.

`bake.py` puts no model in its path. Sections are arms, except that a category
arm renders as a residual and a zero-contribution arm gets none. Two arms that
each swallow the other completely are both zero-contribution, and any row that
survives under one of those and nowhere else still needs a page: a final
catch-all section holds whatever no rendered section claimed, so folding rows
by arm can never make one vanish from the report the way a silent label could.

`mine.py residue` closes the other gap: names the full-text mine already read
but that no approved arm's enumeration ever claimed, hydrated with the columns
`bake.py` needs. Its lookup treats a 401 as gone-or-private either way, since an
anonymous caller cannot tell them apart, but anything else the wire returns is
not folded into that guess; it is skipped and reported back as a failure so the
run's summary can say the result is short rather than pretend it is complete.
Feed that file to `bake.py render --residue` and those rows get their own
section, held out of every arm count and out of the catch-all above, since they
were never part of the arm population to begin with.
